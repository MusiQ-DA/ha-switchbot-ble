"""Config flow: Bluetooth discovery, encryption keys (OAuth, account login or manual),
import from core."""

from __future__ import annotations

from collections.abc import Awaitable
import logging
from typing import Any, Literal, override

from homeassistant.components import bluetooth
from homeassistant.components.application_credentials import (
    ClientCredential,
    async_import_client_credential,
)
from homeassistant.components.bluetooth import (
    BluetoothServiceInfoBleak,
    async_discovered_service_info,
)
from homeassistant.config_entries import (
    ConfigEntry,
    ConfigEntryState,
    ConfigFlowResult,
    OptionsFlow,
)
from homeassistant.const import (
    CONF_ACCESS_TOKEN,
    CONF_ADDRESS,
    CONF_PASSWORD,
    CONF_SENSOR_TYPE,
    CONF_TOKEN,
    CONF_USERNAME,
)
from homeassistant.core import callback
from homeassistant.data_entry_flow import AbortFlow
from homeassistant.helpers import config_entry_oauth2_flow, issue_registry as ir, selector
from homeassistant.helpers.aiohttp_client import async_get_clientsession
import probatio as vol

from .catalog import BY_MODEL, ENCRYPTED_MODELS, MODELS, PASSIVE_MODELS, needs_connection
from .catalog.climate import STORED_REMOTE_TYPES
from .catalog.keypad import KEYPAD_TYPES
from .catalog.locks import HISTORY_LOCK_TYPES, paired_keypads_issue
from .const import (
    CONF_CURTAIN_SPEED,
    CONF_ENCRYPTION_KEY,
    CONF_HUB_REMOTES,
    CONF_KEY_ID,
    CONF_LOCK_NIGHTLATCH,
    CONF_PAIRED_KEYPADS,
    CONF_RETRY_COUNT,
    CURTAIN_SPEEDS,
    DEFAULT_CURTAIN_SPEED,
    DEFAULT_LOCK_NIGHTLATCH,
    DEFAULT_RETRY_COUNT,
    DOMAIN,
    OAUTH_CLIENT_ID,
    curtain_speed_option,
)
from .migration import CONF_IMPORT_FROM, importable_core_entries
from .panel.keypad import CONF_IMPORTED_KEYS, async_fetch_keys, async_import_keys, is_keypad
from .sbble import (
    AccountConnectionError,
    Advertisement,
    ApiError,
    AuthenticationError,
    EncryptedDevice,
    KeyRejectedError,
    OperationError,
    parse as parse_advertisement,
)
from .sbble.core.cloud import Account

_LOGGER = logging.getLogger(__name__)

OPTION_DEFAULTS = {
    CONF_LOCK_NIGHTLATCH: DEFAULT_LOCK_NIGHTLATCH,
    CONF_CURTAIN_SPEED: DEFAULT_CURTAIN_SPEED,
}
OPTION_SCHEMAS = {
    CONF_LOCK_NIGHTLATCH: bool,
    CONF_CURTAIN_SPEED: selector.SelectSelector(
        selector.SelectSelectorConfig(options=list(CURTAIN_SPEEDS), translation_key="curtain_speed",
                                      mode=selector.SelectSelectorMode.DROPDOWN)
    ),
}


def format_unique_id(address: str) -> str:
    return address.replace(":", "").lower()


def short_address(address: str) -> str:
    parts = address.replace("-", ":").split(":")
    return f"{parts[-2].upper()}{parts[-1].upper()}"[-4:]


def name_from_discovery(discovery: Advertisement) -> str:
    return f"{discovery.name} {short_address(discovery.address)}"


async def verify_key(adv: Advertisement, key_id: str, encryption_key: str) -> str | None:
    """None when the device answers with this key pair, else a config flow error key.

    ``encryption_key_invalid``: malformed, or the device refused the session for
    this key ID. ``key_not_confirmed``: the session works but the device refused
    the status read (a wrong key, or a reply this model is not known to give).
    ``cannot_connect``: the device could not be reached.
    """
    cls = BY_MODEL[adv.model].device_cls
    assert issubclass(cls, EncryptedDevice)
    try:
        device = cls(adv.ble_device, key_id=key_id, encryption_key=encryption_key)
    except ValueError:
        return "encryption_key_invalid"
    try:
        await device.verify_key()
    except KeyRejectedError as err:
        _LOGGER.debug("%s: the device refused the key ID: %s", adv.address, err)
        return "encryption_key_invalid"
    except OperationError as err:
        _LOGGER.warning("%s: the key ID was accepted but the status read failed: %s", adv.address, err)
        return "key_not_confirmed"
    except Exception:  # BLE / connection errors
        _LOGGER.debug("%s: verifying the key failed", adv.address, exc_info=True)
        return "cannot_connect"
    finally:
        await device.disconnect()
    return None


def _credentials_schema(username: str | None = None) -> vol.Schema:
    return vol.Schema({
        vol.Required(CONF_USERNAME, default=username): str,
        vol.Required(vol.Secret(CONF_PASSWORD)): str,
    })


class SwitchbotConfigFlow(config_entry_oauth2_flow.AbstractOAuth2FlowHandler, domain=DOMAIN):
    DOMAIN = DOMAIN
    VERSION = 2
    MINOR_VERSION = 1

    @staticmethod
    @callback
    @override
    def async_get_options_flow(config_entry: ConfigEntry) -> SwitchbotOptionsFlow:
        return SwitchbotOptionsFlow()

    def __init__(self) -> None:
        super().__init__()
        self._adv: Advertisement | None = None
        self._advs: dict[str, Advertisement] = {}
        self._cloud: dict[str, str] | None = None  # credentials for this flow only
        self._token: str | None = None  # OAuth access token for this flow only
        self._oauth_next: Literal["select_device", "encrypted_key", "import_keys"] = "select_device"
        self._method_chosen = False
        self._imported_keys: dict[str, list] | None = None  # a keypad's list from the app
        self._paired_keypads: dict[str, str] | None = None  # a lock's keypads, by key id
        self._hub_remotes: dict[str, dict] | None = None  # remotes stored on a Hub 2

    @property
    @override
    def logger(self) -> logging.Logger:
        return _LOGGER

    # --- the device to add ----------------------------------------------------------

    async def _async_next_step(self, adv: Advertisement, *, confirm: bool) -> ConfigFlowResult:
        """Ask for what the device needs: encryption key, password or nothing."""
        self._adv = adv
        # hubs and the Indoor/Outdoor meter encrypt only on newer firmware; their
        # advertisement says which
        if adv.model in ENCRYPTED_MODELS and adv.data.get(
                "encrypted", not BY_MODEL[adv.model].key_optional):
            return await self.async_step_encrypted_choose_method()
        if adv.password:
            return await self.async_step_password()
        return await (self.async_step_confirm() if confirm else self._async_create(None))

    async def _async_set_device(self, adv: Advertisement) -> None:
        await self.async_set_unique_id(format_unique_id(adv.address), raise_on_progress=False)
        self._abort_if_unique_id_configured()

    async def _async_create(self, user_input: dict[str, Any] | None) -> ConfigFlowResult:
        assert self._adv is not None
        spec = BY_MODEL[self._adv.model]
        return self.async_create_entry(
            title=name_from_discovery(self._adv),
            data={**(user_input or {}), CONF_ADDRESS: self._adv.address, CONF_SENSOR_TYPE: spec.type}
            | ({CONF_IMPORTED_KEYS: self._imported_keys} if self._imported_keys else {})
            | ({CONF_PAIRED_KEYPADS: self._paired_keypads} if self._paired_keypads else {})
            | ({CONF_HUB_REMOTES: self._hub_remotes} if self._hub_remotes else {}),
            options={CONF_RETRY_COUNT: DEFAULT_RETRY_COUNT}
            | {k: OPTION_DEFAULTS[k] for k in spec.options if k == CONF_CURTAIN_SPEED},
        )

    def _show(self, step_id: str, schema: vol.Schema, errors: dict | None = None,
              **placeholders: str) -> ConfigFlowResult:
        assert self._adv is not None
        return self.async_show_form(
            step_id=step_id, data_schema=schema, errors=errors or {},
            description_placeholders={"name": name_from_discovery(self._adv), **placeholders},
        )

    # --- discovery --------------------------------------------------------------------

    @override
    async def async_step_bluetooth(self, discovery_info: BluetoothServiceInfoBleak) -> ConfigFlowResult:
        await self.async_set_unique_id(format_unique_id(discovery_info.address))
        self._abort_if_unique_id_configured()
        parsed = parse_advertisement(discovery_info.device, discovery_info.advertisement)
        model = parsed.model if parsed else None
        if model not in BY_MODEL or (not discovery_info.connectable and needs_connection(model)):
            return self.async_abort(reason="not_supported")
        self.context["title_placeholders"] = {
            "name": parsed.name,
            "address": short_address(discovery_info.address),
        }
        return await self._async_next_step(parsed, confirm=True)

    async def async_step_confirm(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        if user_input is not None:
            return await self._async_create(user_input)
        return self._show("confirm", vol.Schema({}))

    async def async_step_password(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        # the password cannot be checked without operating the device
        if user_input is not None:
            return await self._async_create(user_input)
        return self._show("password", vol.Schema({vol.Required(vol.Secret(CONF_PASSWORD)): str}))

    # --- encrypted devices: key from the SwitchBot account or typed in -----------------

    async def async_step_encrypted_choose_method(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        assert self._adv is not None
        self._method_chosen = True
        return self.async_show_menu(
            step_id="encrypted_choose_method",
            menu_options=["encrypted_oauth", "encrypted_auth", "encrypted_key",
                          *(["encrypted_skip"] if BY_MODEL[self._adv.model].key_optional else [])],
            description_placeholders={"name": name_from_discovery(self._adv)},
        )

    async def async_step_encrypted_skip(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        """Without the key: readings only, no calibration stored in the sensor."""
        return await self._async_create(None)

    async def _async_cloud(self, call: Awaitable[Any]) -> tuple[Any, dict[str, str], dict[str, str]]:
        """Run a SwitchBot account request: (result, errors, placeholders)."""
        try:
            return await call, {}, {}
        except (ApiError, AccountConnectionError) as ex:
            raise AbortFlow("api_error", description_placeholders={"error_detail": str(ex)}) from ex
        except AuthenticationError as ex:
            self._cloud = None
            return None, {"base": "auth_failed"}, {"error_detail": str(ex)}
        except Exception:
            _LOGGER.exception("Unexpected error talking to the SwitchBot account")
            return None, {"base": "unknown"}, {}

    async def async_step_encrypted_auth(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        assert self._adv is not None
        if user_input is None:
            if not self._method_chosen and not self._cloud:
                return await self.async_step_encrypted_choose_method()
            self._method_chosen = False
            user_input = self._cloud  # credentials from the cloud login, if any
        errors: dict[str, str] = {}
        placeholders: dict[str, str] = {}
        if user_input is not None:
            key, errors, placeholders = await self._async_cloud(self._async_key(
                Account.login(async_get_clientsession(self.hass),
                                            user_input[CONF_USERNAME], user_input[CONF_PASSWORD]),
            ))
            if not errors:
                return await self.async_step_encrypted_key(key)
        return self._show("encrypted_auth", _credentials_schema((user_input or {}).get(CONF_USERNAME)),
                          errors, **placeholders)

    async def async_step_encrypted_oauth(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        if self._token is None:
            return await self._async_start_oauth("encrypted_key")
        return await self._async_key_by_token()

    async def _async_key_by_token(self) -> ConfigFlowResult:
        assert self._adv is not None and self._token is not None
        key, errors, _ = await self._async_cloud(self._async_key(
            Account(async_get_clientsession(self.hass), self._token),
        ))
        if errors:
            return self.async_abort(reason="oauth_unauthorized")
        return await self.async_step_encrypted_key(key)

    async def _async_key(self, account: Account | Awaitable[Account]) -> dict[str, str]:
        """The device's key pair from the account (signed in, or signing in now)."""
        assert self._adv is not None
        if not isinstance(account, Account):
            account = await account
        key = await account.encryption_key(self._adv.address)
        type_ = BY_MODEL[self._adv.model].type
        if type_ in KEYPAD_TYPES:
            await self._async_fetch_keys(account)
        elif type_ in HISTORY_LOCK_TYPES:
            await self._async_fetch_paired(account, self._adv.address,
                                           name_from_discovery(self._adv))
        elif type_ in STORED_REMOTE_TYPES:
            await self._async_fetch_remotes(account, self._adv.address,
                                            name_from_discovery(self._adv))
        return key

    async def _async_fetch_keys(self, account: Account) -> None:
        """Signed in for a keypad's key: also take the app's credential list (names, types,
        validity; never the codes). Best effort: the keypad is added without it."""
        assert self._adv is not None
        try:
            self._imported_keys = await async_fetch_keys(account, self._adv.address)
        except (ApiError, AccountConnectionError, AuthenticationError) as err:
            _LOGGER.warning("%s: credential list not imported from the SwitchBot app: %s",
                            name_from_discovery(self._adv), err)

    async def _async_fetch_paired(self, account: Account, address: str, name: str) -> bool:
        """Signed in for a lock: also take which keypad is behind each key id the lock
        logs, to name the credentials in its history. Best effort, like the keypad list."""
        try:
            paired = await account.paired_keypads(address)
        except (ApiError, AccountConnectionError, AuthenticationError) as err:
            _LOGGER.warning("%s: paired keypads not read from the SwitchBot app: %s", name, err)
            return False
        self._paired_keypads = {str(key_id): mac for key_id, mac in paired.items()}
        return True

    async def _async_fetch_remotes(self, account: Account, address: str, name: str) -> bool:
        """Signed in for a Hub 2: also take the infrared remotes the app stored on it and
        their key maps. Best effort, like the keypad list."""
        try:
            self._hub_remotes = await account.hub_remotes(address)
        except (ApiError, AccountConnectionError, AuthenticationError) as err:
            _LOGGER.warning("%s: stored remotes not read from the SwitchBot app: %s", name, err)
            return False
        return True

    # --- OAuth (application_credentials.py) --------------------------------------------

    async def _async_start_oauth(
        self, then: Literal["select_device", "encrypted_key", "import_keys"]
    ) -> ConfigFlowResult:
        self._oauth_next = then
        await async_import_client_credential(
            self.hass, DOMAIN, ClientCredential(OAUTH_CLIENT_ID, "", name="SwitchBot")
        )
        return await self.async_step_pick_implementation()

    async def async_step_oauth_login(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        return await self._async_start_oauth("select_device")

    @override
    async def async_oauth_create_entry(self, data: dict[str, Any]) -> ConfigFlowResult:
        """Signed in: continue the device setup (the token is not stored)."""
        token = data[CONF_TOKEN].get(CONF_ACCESS_TOKEN)
        if not isinstance(token, str) or not token:
            return self.async_abort(reason="oauth_error")
        self._token = token
        if self._oauth_next == "encrypted_key":
            return await self._async_key_by_token()
        if self._oauth_next == "import_keys":
            return await self._async_import_keys(Account(async_get_clientsession(self.hass), token))
        _, errors, _ = await self._async_cloud(
            Account(async_get_clientsession(self.hass), token).check()
        )
        if errors:
            return self.async_abort(reason="oauth_unauthorized")
        return await self.async_step_select_device()

    async def async_step_encrypted_key(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        assert self._adv is not None
        if user_input is None and not self._method_chosen:
            return await self.async_step_encrypted_choose_method()
        self._method_chosen = False
        errors: dict[str, str] = {}
        if user_input is not None:
            error = await verify_key(self._adv, user_input[CONF_KEY_ID],
                                     user_input[CONF_ENCRYPTION_KEY])
            if error is None:
                return await self._async_create(user_input)
            errors = {"base": error}
        return self._show("encrypted_key", vol.Schema({
            vol.Required(CONF_KEY_ID): str,
            vol.Required(vol.Secret(CONF_ENCRYPTION_KEY)): str,
        }), errors)

    # --- reconfigure: import a keypad's credential list from the SwitchBot account ------

    @override
    async def async_step_reconfigure(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        """Keypads: copy the names, types and validity the app keeps in the cloud.
        Locks with a history: read which keypads are paired with them.
        Hub 2: read the infrared remotes the app stored on it.
        On demand; the token or password is used for this import only."""
        entry = self._get_reconfigure_entry()
        type_ = entry.data.get(CONF_SENSOR_TYPE)
        if entry.state is not ConfigEntryState.LOADED or not (
                is_keypad(entry) or type_ in HISTORY_LOCK_TYPES or type_ in STORED_REMOTE_TYPES):
            return self.async_abort(reason="reconfigure_not_supported")
        return self.async_show_menu(
            step_id="reconfigure" if is_keypad(entry)
            else "reconfigure_hub" if type_ in STORED_REMOTE_TYPES else "reconfigure_lock",
            menu_options=["import_keys_oauth", "import_keys_auth"],
            description_placeholders={"name": entry.title},
        )

    async def async_step_import_keys_oauth(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        return await self._async_start_oauth("import_keys")

    async def async_step_import_keys_auth(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        errors: dict[str, str] = {}
        placeholders: dict[str, str] = {}
        if user_input is not None:
            account, errors, placeholders = await self._async_cloud(Account.login(
                async_get_clientsession(self.hass), user_input[CONF_USERNAME],
                user_input[CONF_PASSWORD]))
            if not errors:
                return await self._async_import_keys(account)
        return self.async_show_form(
            step_id="import_keys_auth", errors=errors, description_placeholders=placeholders,
            data_schema=_credentials_schema((user_input or {}).get(CONF_USERNAME)),
        )

    async def _async_import_keys(self, account: Account) -> ConfigFlowResult:
        entry = self._get_reconfigure_entry()
        if entry.data.get(CONF_SENSOR_TYPE) in STORED_REMOTE_TYPES:
            return await self._async_link_remotes(entry, account)
        if not is_keypad(entry):
            return await self._async_link_keypads(entry, account)
        counts, errors, _ = await self._async_cloud(async_import_keys(self.hass, entry, account))
        if errors:
            return self.async_abort(reason="oauth_unauthorized")
        return self.async_abort(reason="keys_imported", description_placeholders={
            "name": entry.title,
            "passcodes": str(counts.get("passcodes", 0)),
            "cards": str(counts.get("cards", 0)),
            "biometrics": str(sum(n for section, n in counts.items()
                                  if section not in ("passcodes", "cards"))),
        })

    async def _async_link_keypads(self, entry: ConfigEntry, account: Account) -> ConfigFlowResult:
        if not await self._async_fetch_paired(account, entry.data[CONF_ADDRESS], entry.title):
            return self.async_abort(reason="api_error", description_placeholders={
                "error_detail": "the paired keypads could not be read"})
        ir.async_delete_issue(self.hass, DOMAIN, paired_keypads_issue(entry.entry_id))
        # the entry update reloads the lock
        self.hass.config_entries.async_update_entry(
            entry, data=entry.data | {CONF_PAIRED_KEYPADS: self._paired_keypads or {}})
        return self.async_abort(reason="keypads_linked", description_placeholders={
            "name": entry.title, "keypads": str(len(self._paired_keypads or {}))})

    async def _async_link_remotes(self, entry: ConfigEntry, account: Account) -> ConfigFlowResult:
        if not await self._async_fetch_remotes(account, entry.data[CONF_ADDRESS], entry.title):
            return self.async_abort(reason="api_error", description_placeholders={
                "error_detail": "the stored remotes could not be read"})
        # the entry update reloads the hub
        self.hass.config_entries.async_update_entry(
            entry, data=entry.data | {CONF_HUB_REMOTES: self._hub_remotes or {}})
        return self.async_abort(reason="remotes_read", description_placeholders={
            "name": entry.title, "remotes": str(len(self._hub_remotes or {}))})

    # --- user: cloud login, pick a device, or import from the core integration ----------

    @override
    async def async_step_user(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        menu = ["oauth_login", "cloud_login", "select_device"]
        if importable_core_entries(self.hass):
            menu.append("import_core")
        return self.async_show_menu(step_id="user", menu_options=menu)

    async def async_step_cloud_login(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        errors: dict[str, str] = {}
        placeholders: dict[str, str] = {}
        if user_input is not None:
            _, errors, placeholders = await self._async_cloud(Account.login(
                async_get_clientsession(self.hass), user_input[CONF_USERNAME],
                user_input[CONF_PASSWORD]))
            if not errors:
                self._cloud = {k: user_input[k] for k in (CONF_USERNAME, CONF_PASSWORD)}
                return await self.async_step_select_device()
        return self.async_show_form(
            step_id="cloud_login", errors=errors, description_placeholders=placeholders,
            data_schema=_credentials_schema((user_input or {}).get(CONF_USERNAME)),
        )

    @callback
    def _async_discover_devices(self) -> None:
        configured = self._async_current_ids(include_ignore=False)
        for connectable in (True, False):
            for info in async_discovered_service_info(self.hass, connectable):
                if format_unique_id(info.address) in configured or info.address in self._advs:
                    continue
                parsed = parse_advertisement(info.device, info.advertisement)
                model = parsed.model if parsed else None
                if model in BY_MODEL and (info.connectable or model in PASSIVE_MODELS):
                    self._advs[info.address] = parsed
        if not self._advs:
            raise AbortFlow("no_devices_found")

    async def async_step_select_device(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        if user_input is not None:
            adv = self._advs[user_input[CONF_ADDRESS]]
            await self._async_set_device(adv)
            return await self._async_next_step(adv, confirm=False)
        await bluetooth.async_request_active_scan(self.hass)
        self._async_discover_devices()
        if len(self._advs) == 1:
            adv = next(iter(self._advs.values()))
            await self._async_set_device(adv)
            return await self._async_next_step(adv, confirm=True)
        return self.async_show_form(step_id="select_device", data_schema=vol.Schema({
            vol.Required(CONF_ADDRESS): vol.In(
                {address: name_from_discovery(adv) for address, adv in self._advs.items()}
            ),
        }))

    async def async_step_import_core(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        """Take over a device from the built-in SwitchBot integration (entities, history)."""
        entries = {e.entry_id: e for e in importable_core_entries(self.hass)}
        if not entries:
            return self.async_abort(reason="no_devices_found")
        if user_input is None:
            return self.async_show_form(step_id="import_core", data_schema=vol.Schema({
                vol.Required(CONF_IMPORT_FROM): vol.In({i: e.title for i, e in entries.items()}),
            }))
        core = entries[user_input[CONF_IMPORT_FROM]]
        if core.data.get(CONF_SENSOR_TYPE) not in MODELS:
            return self.async_abort(reason="not_supported")
        # a Bluetooth discovery of the same device may be waiting: the import wins
        await self.async_set_unique_id(core.unique_id, raise_on_progress=False)
        self._abort_if_unique_id_configured()
        # the core entry has to be unloaded before its entities can move over
        await self.hass.config_entries.async_unload(core.entry_id)
        return self.async_create_entry(
            title=core.title,
            data={**core.data, CONF_IMPORT_FROM: core.entry_id},
            options=dict(core.options),
        )


class SwitchbotOptionsFlow(OptionsFlow):
    async def async_step_init(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        if user_input is not None:
            return self.async_create_entry(title="", data=user_input)
        current = self.config_entry.options
        if (spec := MODELS.get(self.config_entry.data[CONF_SENSOR_TYPE])) is None:
            return self.async_abort(reason="model_not_supported")
        schema: dict[Any, Any] = {
            vol.Optional(CONF_RETRY_COUNT, default=current.get(CONF_RETRY_COUNT, DEFAULT_RETRY_COUNT)): int
        }
        for key in spec.options:
            value = current.get(key, OPTION_DEFAULTS[key])
            if key == CONF_CURTAIN_SPEED:
                value = curtain_speed_option(value)
            schema[vol.Optional(key, default=value)] = OPTION_SCHEMAS[key]
        return self.async_show_form(step_id="init", data_schema=vol.Schema(schema))

