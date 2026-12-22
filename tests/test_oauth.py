"""SwitchBot account OAuth: token exchange, the HA implementation and the flow branches."""

from __future__ import annotations

import asyncio
from typing import Any
from unittest.mock import AsyncMock, MagicMock, patch

from homeassistant.exceptions import (
    OAuth2TokenRequestReauthError,
    OAuth2TokenRequestTransientError,
)
from homeassistant.helpers.config_entry_oauth2_flow import MY_AUTH_CALLBACK_PATH
import pytest

from custom_components.ha_switchbot_ble import application_credentials as ac, config_flow
from custom_components.ha_switchbot_ble.sbble import (
    AccountConnectionError,
    Advertisement,
    ApiError,
    AuthenticationError,
    Model,
)
from custom_components.ha_switchbot_ble.sbble.core.cloud import (
    OAUTH_SCOPE,
    OAUTH_TOKEN_URL,
    Account,
    exchange_oauth_code,
)

from .helpers import BLE


def _lock_adv() -> Advertisement:
    return Advertisement(BLE.address, Model.LOCK_ULTRA, "Lock Ultra", {}, -60, True, BLE)


class _Response:
    def __init__(self, status: int, body: Any) -> None:
        self.status, self._body = status, body

    async def json(self, content_type: Any = None) -> Any:
        if isinstance(self._body, Exception):
            raise self._body
        return self._body

    async def __aenter__(self) -> _Response:
        return self

    async def __aexit__(self, *exc: object) -> None:
        return None


def _session(status: int, body: Any) -> MagicMock:
    session = MagicMock()
    session.post = MagicMock(return_value=_Response(status, body))
    return session


def _exchange(session: MagicMock, code: str = "the-code") -> dict[str, Any]:
    return asyncio.run(exchange_oauth_code(session, "client", MY_AUTH_CALLBACK_PATH, code))


# --- token exchange --------------------------------------------------------------


def test_exchange_ok() -> None:
    session = _session(200, {"access_token": "tok", "expires_in": "7200"})
    token = _exchange(session)
    assert token == {"access_token": "tok", "expires_in": 7200}
    url = session.post.call_args.args[0]
    data = session.post.call_args.kwargs["data"]
    assert url == OAUTH_TOKEN_URL
    assert data == {"code": "the-code", "client_id": "client",
                    "grant_type": "authorization_code", "redirect_uri": MY_AUTH_CALLBACK_PATH}


@pytest.mark.parametrize(("status", "body", "exc"), [
    (401, {}, AuthenticationError),
    (400, {"error": "invalid_grant"}, AuthenticationError),
    (400, {"error": "invalid_request"}, ApiError),
    (429, None, AccountConnectionError),
    (503, ValueError("not json"), AccountConnectionError),
    (200, {"expires_in": 10}, ApiError),  # no access token
    (200, {"access_token": "tok"}, ApiError),  # no expiry
    (200, ValueError("not json"), ApiError),
])
def test_exchange_errors(status: int, body: Any, exc: type[Exception]) -> None:
    with pytest.raises(exc):
        _exchange(_session(status, body))


def test_exchange_error_redacts_the_code() -> None:
    body = {"error": "invalid_grant", "error_description": "code the-code expired"}
    with pytest.raises(AuthenticationError) as err:
        _exchange(_session(400, body))
    assert "the-code" not in str(err.value) and "<redacted>" in str(err.value)


# --- Home Assistant implementation -------------------------------------------------


def _impl() -> ac.SwitchbotOAuth2Implementation:
    return asyncio.run(ac.async_get_auth_implementation(
        MagicMock(), config_flow.DOMAIN, ac.ClientCredential("client", "")
    ))


def test_implementation_uses_my_home_assistant_callback() -> None:
    impl = _impl()
    assert impl.redirect_uri == MY_AUTH_CALLBACK_PATH
    assert impl.extra_authorize_data == {"scope": OAUTH_SCOPE}


@pytest.mark.parametrize(("raised", "expected"), [
    (AuthenticationError("no"), OAuth2TokenRequestReauthError),
    (AccountConnectionError("down"), OAuth2TokenRequestTransientError),
])
def test_implementation_maps_errors(raised: Exception, expected: type[Exception]) -> None:
    external = {"code": "c", "state": {"redirect_uri": MY_AUTH_CALLBACK_PATH}}
    with (patch.object(ac, "async_get_clientsession"),
          patch.object(ac, "exchange_oauth_code", AsyncMock(side_effect=raised)),
          pytest.raises(expected)):
        asyncio.run(_impl().async_resolve_external_data(external))


def test_implementation_invalid_token_data_gives_empty_result() -> None:
    external = {"code": "c", "state": {"redirect_uri": MY_AUTH_CALLBACK_PATH}}
    with (patch.object(ac, "async_get_clientsession"),
          patch.object(ac, "exchange_oauth_code", AsyncMock(side_effect=ApiError("x")))):
        assert asyncio.run(_impl().async_resolve_external_data(external)) == {}


# --- flow branches after signing in ---------------------------------------------------


def _flow() -> config_flow.SwitchbotConfigFlow:
    flow = config_flow.SwitchbotConfigFlow()
    flow.hass = MagicMock()
    return flow


def _token(access: str | None = "tok") -> dict[str, Any]:
    return {"token": {"access_token": access, "expires_in": 3600}}


def test_flow_signed_in_checks_the_token_without_storing_it() -> None:
    flow = _flow()
    flow._oauth_next = "select_device"
    with (patch.object(config_flow, "async_get_clientsession"),
          patch.object(Account, "check", AsyncMock()) as fetch,
          patch.object(flow, "async_step_select_device", AsyncMock(return_value="next"))):
        assert asyncio.run(flow.async_oauth_create_entry(_token())) == "next"
    fetch.assert_awaited_once()
    assert flow._token == "tok"


@pytest.mark.parametrize(("status", "body", "error"), [
    (200, {"statusCode": 190, "message": "wrong password"}, AuthenticationError),
    (401, {}, AuthenticationError),
    (200, {"statusCode": 100, "body": {}}, AuthenticationError),  # no token
    (503, {}, AccountConnectionError),
    (200, TimeoutError(), AccountConnectionError),
])
def test_login_errors(status: int, body: Any, error: type[Exception]) -> None:
    """Only a refused login is an authentication error, not an outage."""
    with pytest.raises(error):
        asyncio.run(Account.login(_session(status, body), "user", "pass"))


def test_login_returns_a_signed_in_account() -> None:
    session = _session(200, {"statusCode": 100, "body": {"access_token": "tok"}})
    account = asyncio.run(Account.login(session, "user", "pass"))
    assert account._headers == {"authorization": "tok"}


def test_flow_signed_in_fetches_the_encryption_key() -> None:
    flow = _flow()
    flow._oauth_next = "encrypted_key"
    flow._adv = _lock_adv()
    key = {"key_id": "ab", "encryption_key": "00" * 16}
    accounts: list[Account] = []
    real_init = Account.__init__

    def init(self, session, token) -> None:
        real_init(self, session, token)
        accounts.append(self)

    with (patch.object(config_flow, "async_get_clientsession"),
          patch.object(Account, "__init__", init),
          patch.object(Account, "encryption_key", AsyncMock(return_value=key)) as get,
          patch.object(flow, "async_step_encrypted_key", AsyncMock(return_value="created")) as step):
        assert asyncio.run(flow.async_oauth_create_entry(_token())) == "created"
    assert get.call_args.args == (flow._adv.address,)
    assert accounts[0]._headers == {"authorization": "tok"}
    step.assert_awaited_once_with(key)


def test_flow_rejected_token_aborts() -> None:
    flow = _flow()
    flow._oauth_next = "select_device"
    with (patch.object(config_flow, "async_get_clientsession"),
          patch.object(Account, "check", AsyncMock(side_effect=AuthenticationError("no")))):
        result = asyncio.run(flow.async_oauth_create_entry(_token()))
    assert result["type"] == "abort" and result["reason"] == "oauth_unauthorized"


def test_flow_missing_access_token_aborts() -> None:
    result = asyncio.run(_flow().async_oauth_create_entry(_token(None)))
    assert result["type"] == "abort" and result["reason"] == "oauth_error"


def test_menus_offer_oauth_first() -> None:
    flow = _flow()
    flow._adv = _lock_adv()
    with patch.object(config_flow, "importable_core_entries", return_value=[]):
        assert asyncio.run(flow.async_step_user())["menu_options"][0] == "oauth_login"
    assert asyncio.run(flow.async_step_encrypted_choose_method())["menu_options"][0] == "encrypted_oauth"


def test_hub_asks_for_a_key_only_when_it_encrypts() -> None:
    """Hub 2 / Hub Mini Matter: newer firmware flags encryption in its advertisement."""
    for model in (Model.HUB2, Model.HUBMINI_MATTER):
        flow = _flow()
        plain = Advertisement(BLE.address, model, "Hub", {"encrypted": False}, -60, True, BLE)
        assert asyncio.run(flow._async_next_step(plain, confirm=True))["step_id"] == "confirm"
        flow = _flow()
        encrypted = Advertisement(BLE.address, model, "Hub", {"encrypted": True}, -60, True, BLE)
        result = asyncio.run(flow._async_next_step(encrypted, confirm=True))
        assert result["type"] == "menu" and result["step_id"] == "encrypted_choose_method"


def test_indoor_outdoor_meter_can_be_added_without_its_key() -> None:
    """Its readings need no key: asked for only when it encrypts, and it can be skipped."""
    def adv(data: dict) -> Advertisement:
        return Advertisement(BLE.address, Model.INDOOR_OUTDOOR_THERMO_HYGROMETER, "Meter", data,
                             -60, True, BLE)
    for data in ({}, {"encrypted": False}):  # {}: a passive scan, not known
        assert asyncio.run(_flow()._async_next_step(adv(data), confirm=True))["step_id"] == "confirm"
    flow = _flow()
    result = asyncio.run(flow._async_next_step(adv({"encrypted": True}), confirm=True))
    assert result["menu_options"][-1] == "encrypted_skip"
    result = asyncio.run(flow.async_step_encrypted_skip())
    assert result["type"] == "create_entry" and "key_id" not in result["data"]
    flow._adv = _lock_adv()  # a lock does nothing without its key
    result = asyncio.run(flow.async_step_encrypted_choose_method())
    assert "encrypted_skip" not in result["menu_options"]


def test_curtain_track_4_is_added_like_a_lock() -> None:
    """Always encrypted: the flow asks for the key; the key is checked with the home info."""
    flow = _flow()
    adv = Advertisement(BLE.address, Model.CURTAIN_TRACK_4, "Curtain Track 4", {}, -60, True, BLE)
    result = asyncio.run(flow._async_next_step(adv, confirm=True))
    assert result["type"] == "menu" and result["step_id"] == "encrypted_choose_method"

    from custom_components.ha_switchbot_ble.sbble import KeyRejectedError
    from custom_components.ha_switchbot_ble.sbble.devices.covers.curtain_track_4 import (
        CurtainTrack4,
    )

    home = bytes.fromhex("01 50 00 16 00 80 00 00 00 00 00 00 00 00 00 20 00")
    cases = (
        (AsyncMock(return_value=home), None),
        # session works, every status read refused: not reported as a wrong key
        (AsyncMock(return_value=b"\x07"), "key_not_confirmed"),
        (AsyncMock(side_effect=KeyRejectedError("session request rejected")),
         "encryption_key_invalid"),
        (AsyncMock(side_effect=TimeoutError), "cannot_connect"),
    )
    for request, error in cases:
        with (patch.object(CurtainTrack4, "request", request),
              patch.object(CurtainTrack4, "disconnect", AsyncMock())):
            assert asyncio.run(config_flow.verify_key(adv, "ab", "00" * 16)) == error
    assert asyncio.run(config_flow.verify_key(adv, "ab", "xyz")) == "encryption_key_invalid"


def test_candle_warmer_lamp_cloud_import_creates_an_entry() -> None:
    """The key fetched from the account is confirmed with the status read and
    the entry is created."""
    from custom_components.ha_switchbot_ble.sbble.devices.lights.candle_warmer_lamp import (
        CandleWarmerLamp,
    )

    flow = _flow()
    flow._adv = Advertisement(BLE.address, Model.CANDLE_WARMER_LAMP, "Candle Warmer Lamp", {},
                              -60, True, BLE)
    key = {"key_id": "ab", "encryption_key": "00" * 16}
    request = AsyncMock(return_value=bytes.fromhex("06 80 1e"))
    with (patch.object(CandleWarmerLamp, "request", request),
          patch.object(CandleWarmerLamp, "disconnect", AsyncMock())):
        result = asyncio.run(flow.async_step_encrypted_key(key))
    assert request.call_args_list[0].args == ("570F4A01",)
    assert result["type"] == "create_entry"
    assert result["data"]["sensor_type"] == "candle_warmer_lamp"
    assert result["data"]["key_id"] == "ab"


# --- keypad credentials imported from the account (reconfigure) ------------------------


def test_keypad_keys_request_and_secrets_dropped() -> None:
    """listKey per category; the passcode itself (value) never leaves the client."""
    key = {"id": 3, "name": "Anna", "keyType": "permanent", "value": "123456", "magic": 7}
    session = _session(200, {"statusCode": 100, "body": {"passwordList": [key], "nfcList": []}})
    account = Account(session, "tok")
    account._region = "eu"
    keys = asyncio.run(account.keypad_keys("aa:bb:cc:dd:ee:ff", "password"))
    assert keys == [{"id": 3, "name": "Anna", "keyType": "permanent"}]
    url, body = session.post.call_args.args[0], session.post.call_args.kwargs["json"]
    assert url == "https://wonderlabs.eu.api.switchbot.net/wonder/deviceInfo/v1/keypad/listKey"
    assert body == {"deviceID": "AABBCCDDEEFF", "keyCategory": "password"}
    assert asyncio.run(account.keypad_keys("aa:bb:cc:dd:ee:ff", "face")) == []  # no list
    with pytest.raises(ApiError):
        asyncio.run(_bad_list())


async def _bad_list() -> None:
    account = Account(_session(200, {"statusCode": 100, "body": {"nfcList": "x"}}), "t")
    account._region = "eu"
    await account.keypad_keys("aa", "nfc")


def _keypad_entry(kinds: tuple[str, ...] = ("fingerprint", "face")) -> MagicMock:
    from homeassistant.config_entries import ConfigEntryState

    entry = MagicMock(entry_id="e", title="Front keypad", state=ConfigEntryState.LOADED,
                      data={"address": "AA:BB:CC:DD:EE:FF"})
    entry.runtime_data.device.biometric_kinds = kinds
    return entry


def test_import_keys_merges_into_the_store() -> None:
    from custom_components.ha_switchbot_ble.panel import keypad as panel_keypad
    from custom_components.ha_switchbot_ble.storage import EntryStore

    store = EntryStore(MagicMock())
    store._store = MagicMock()
    store.async_set("e", "passcodes", 12, {"name": "HA code", "type": "time_limited",
                                           "end": "2026-12-20T00:00:00+00:00"})
    store.async_set("e", "faces", 1, {"name": "Named in HA", "type": "unknown"})
    store.async_set("e", "faces", 9, {"name": "", "type": "unknown"})  # not in the app
    lists = {
        "password": [
            {"id": 1, "name": "Cleaner", "keyType": "cycle", "startTime": 1765000000000,
             "endTime": 0, "repeatWeekdays": 0b0011111, "cycleBeginMinute": 480,
             "cycleEndMinute": 1020},
            {"id": 12, "name": "App name", "keyType": "permanent"},
        ],
        "nfc": [{"id": 0, "name": "Badge", "keyType": "timeLimit", "startTime": 1765000000,
                 "endTime": 1766000000}],
        "fingerprint": [{"id": 2, "name": "Thumb", "keyType": "urgent", "enhancedId": 5}],
        "face": [{"id": 1, "name": "Anna", "keyType": "permanent"}, {"name": "no id"}],
    }
    account = MagicMock()
    account.keypad_keys = AsyncMock(side_effect=lambda mac, category: lists.get(category, []))
    entry = _keypad_entry()
    with (patch.object(panel_keypad, "entry_store", return_value=store),
          patch.object(panel_keypad, "notify") as notify):
        counts = asyncio.run(panel_keypad.async_import_keys(None, entry, account))
    assert counts == {"passcodes": 2, "cards": 1, "fingerprints": 2, "faces": 1}
    assert [c.args for c in account.keypad_keys.await_args_list] == [
        ("AA:BB:CC:DD:EE:FF", "password"), ("AA:BB:CC:DD:EE:FF", "nfc"),
        ("AA:BB:CC:DD:EE:FF", "fingerprint"), ("AA:BB:CC:DD:EE:FF", "face")]
    notify.assert_called_once_with(entry)
    codes = store.section("e", "passcodes")
    assert codes["1"]["type"] == "periodic" and codes["1"]["weekdays"] == [0, 1, 2, 3, 4]
    assert (codes["1"]["begin_minute"], codes["1"]["end_minute"]) == (480, 1020)
    assert codes["1"]["start"].startswith("2025-12-06") and codes["1"]["end"] is None
    assert codes["12"] == {"name": "HA code", "type": "time_limited",
                           "end": "2026-12-20T00:00:00+00:00"}  # added in HA: untouched
    card = store.section("e", "cards")["0"]
    assert card["type"] == "time_limited" and card["end"].startswith("2025-12-17")
    prints = store.section("e", "fingerprints")
    assert prints["2"]["type"] == "emergency" and prints["5"]["sample_of"] == 2
    faces = store.section("e", "faces")
    assert faces["1"]["name"] == "Named in HA" and faces["1"]["type"] == "permanent"
    assert faces["9"] == {"name": "", "type": "unknown"}  # left alone
    assert all("value" not in item for item in codes.values())


def test_reconfigure_offers_import_for_keypads_only() -> None:
    flow = _flow()
    entry = _keypad_entry()
    with (patch.object(flow, "_get_reconfigure_entry", return_value=entry),
          patch.object(config_flow, "is_keypad", return_value=True)):
        result = asyncio.run(flow.async_step_reconfigure())
    assert result["type"] == "menu"
    assert result["menu_options"] == ["import_keys_oauth", "import_keys_auth"]
    with (patch.object(flow, "_get_reconfigure_entry", return_value=entry),
          patch.object(config_flow, "is_keypad", return_value=False)):
        result = asyncio.run(flow.async_step_reconfigure())
    assert result["type"] == "abort" and result["reason"] == "reconfigure_not_supported"


@patch.object(config_flow, "is_keypad", return_value=True)
def test_reconfigure_oauth_imports_and_reports(_keypad: MagicMock) -> None:
    flow = _flow()
    flow._oauth_next = "import_keys"
    entry = _keypad_entry()
    counts = {"passcodes": 2, "cards": 1, "fingerprints": 2, "faces": 3}
    with (patch.object(config_flow, "async_get_clientsession"),
          patch.object(flow, "_get_reconfigure_entry", return_value=entry),
          patch.object(config_flow, "async_import_keys", AsyncMock(return_value=counts)) as imp):
        result = asyncio.run(flow.async_oauth_create_entry(_token()))
    assert result["type"] == "abort" and result["reason"] == "keys_imported"
    assert result["description_placeholders"] == {
        "name": "Front keypad", "passcodes": "2", "cards": "1", "biometrics": "5"}
    assert imp.await_args.args[2]._headers == {"authorization": "tok"}
    with (patch.object(config_flow, "async_get_clientsession"),
          patch.object(flow, "_get_reconfigure_entry", return_value=entry),
          patch.object(config_flow, "async_import_keys",
                       AsyncMock(side_effect=AuthenticationError("no")))):
        result = asyncio.run(flow.async_oauth_create_entry(_token()))
    assert result["reason"] == "oauth_unauthorized"


def test_reconfigure_password_login_errors_stay_on_the_form() -> None:
    flow = _flow()
    with (patch.object(config_flow, "async_get_clientsession"),
          patch.object(Account, "login", AsyncMock(side_effect=AuthenticationError("no")))):
        result = asyncio.run(flow.async_step_import_keys_auth({"username": "u", "password": "p"}))
    assert result["type"] == "form" and result["errors"] == {"base": "auth_failed"}


def _keypad_adv() -> Advertisement:
    return Advertisement(BLE.address, Model.KEYPAD_VISION, "Keypad Vision", {}, -60, True, BLE)


def test_adding_a_keypad_takes_the_app_list_with_the_key() -> None:
    """Signed in for a keypad's key: the app's list rides along in the entry data."""
    flow = _flow()
    flow._adv = _keypad_adv()
    key = {"key_id": "ab", "encryption_key": "00" * 16}
    account = MagicMock(spec=Account)
    account.encryption_key = AsyncMock(return_value=key)
    account.keypad_keys = AsyncMock(side_effect=lambda mac, category: (
        [{"id": 1, "name": "Anna", "keyType": "permanent"}] if category == "face" else []))
    assert asyncio.run(flow._async_key(account)) == key
    assert flow._imported_keys["faces"] == [{"id": 1, "name": "Anna", "keyType": "permanent"}]
    assert set(flow._imported_keys) == {"passcodes", "cards", "fingerprints", "faces",
                                        "palm_veins"}
    with patch.object(flow, "async_create_entry", side_effect=lambda **kw: kw):
        data = asyncio.run(flow._async_create(key))["data"]
    assert data["imported_keys"] == flow._imported_keys and data["key_id"] == "ab"
    # a lock: no list; a failing list: the keypad is still added, without one
    lock = _flow()
    lock._adv = _lock_adv()
    account.keypad_keys.reset_mock()
    account.paired_keypads = AsyncMock(return_value={0x6F: KEYPAD})
    asyncio.run(lock._async_key(account))
    account.keypad_keys.assert_not_awaited()
    # ... but the keypads paired with it
    assert lock._paired_keypads == {"111": KEYPAD}
    with patch.object(lock, "async_create_entry", side_effect=lambda **kw: kw):
        assert asyncio.run(lock._async_create(key))["data"]["paired_keypads"] == {"111": KEYPAD}
    failing = _flow()
    failing._adv = _keypad_adv()
    account.keypad_keys = AsyncMock(side_effect=ApiError("down"))
    assert asyncio.run(failing._async_key(account)) == key
    assert failing._imported_keys is None
    with patch.object(failing, "async_create_entry", side_effect=lambda **kw: kw):
        assert "imported_keys" not in asyncio.run(failing._async_create(key))["data"]


def test_setup_moves_the_list_into_the_store() -> None:
    from custom_components.ha_switchbot_ble.panel import keypad as panel_keypad
    from custom_components.ha_switchbot_ble.storage import EntryStore

    store = EntryStore(MagicMock())
    store._store = MagicMock()
    hass = MagicMock()
    entry = _keypad_entry()
    entry.data = {"address": "AA", "imported_keys": {
        "faces": [{"id": 1, "name": "Anna", "keyType": "permanent"}], "cards": []}}
    with patch.object(panel_keypad, "entry_store", return_value=store):
        panel_keypad.async_apply_setup_import(hass, entry)
        assert store.section("e", "faces")["1"]["name"] == "Anna"
        hass.config_entries.async_update_entry.assert_called_once_with(entry, data={"address": "AA"})
        # imported names alone do not choose "Home Assistant": the panel still asks
        assert panel_keypad._manager(hass, entry) is None
        entry.data = {"address": "AA"}
        hass.config_entries.async_update_entry.reset_mock()
        panel_keypad.async_apply_setup_import(hass, entry)
        hass.config_entries.async_update_entry.assert_not_called()


# --- keypads paired with a lock (lock history names) -----------------------------------

KEYPAD = "AA:BB:CC:DD:EE:01"


def test_paired_keypads_asks_every_home() -> None:
    """The home list answers resultCode / data; a home without the lock fails (HTTP 500)."""
    session = MagicMock()
    session.post = MagicMock(side_effect=[
        _Response(200, {"resultCode": 100, "message": "success",
                        "data": [{"groupID": "G1"}, {"groupID": "G2"}]}),
        _Response(500, None),
        _Response(200, {"statusCode": 100, "body": [
            {"encryptKeyID": "6f", "deviceID": "AABBCCDDEE01", "deviceType": "WoKeypadTouch"},
            {"deviceID": "AABBCCDDEE02"},  # no key id: skipped
        ]}),
    ])
    account = Account(session, "tok")
    account._region = "eu"
    assert asyncio.run(account.paired_keypads(BLE.address)) == {0x6F: KEYPAD}
    calls = session.post.call_args_list
    assert calls[0].args[0] == "https://wonderlabs.eu.api.switchbot.net/groupshare/api/v2/group"
    assert calls[2].args[0].endswith("/homepage/v1/lock/pairedDevices/detail")
    assert calls[2].kwargs["json"] == {"groupID": "G2",
                                       "deviceID": BLE.address.replace(":", "").upper()}
    # no home answers: the error is raised
    session.post = MagicMock(side_effect=[
        _Response(200, {"resultCode": 100, "data": [{"groupID": "G1"}]}), _Response(500, None)])
    with pytest.raises(AccountConnectionError):
        asyncio.run(account.paired_keypads(BLE.address))


# --- infrared remotes stored on a Hub 2 ------------------------------------------------

REMOTE_ID = "01-202612201234-56789012"


def test_hub_remotes_keeps_this_hubs_stored_remotes() -> None:
    """A GET without a body; remotes of other hubs, not stored or without keys are dropped."""
    hub = BLE.address.replace(":", "")
    item = {"remoteID": REMOTE_ID, "remoteName": "TV", "parentHubMac": hub, "type": 1,
            "offLineCommandEnable": True, "keyMap": "power:0:120;volume up:120:96;broken;mute:216:0"}
    session = MagicMock()
    session.get = MagicMock(return_value=_Response(200, {"statusCode": 100, "body": {"Count": 5, "Items": [
        item,
        item | {"remoteID": "other hub", "parentHubMac": "AABBCCDDEE01"},
        item | {"remoteID": "only in the cloud", "offLineCommandEnable": False},
        item | {"remoteID": "never stored", "type": 15},
        item | {"remoteID": "no keys", "keyMap": "noKeyMap"},
    ]}}))
    account = Account(session, "tok")
    account._region = "eu"
    assert asyncio.run(account.hub_remotes(BLE.address)) == {
        REMOTE_ID: {"name": "TV", "keys": {"power": [0, 120], "volume up": [120, 96]}}}
    assert session.get.call_args.args[0] == "https://wonderlabs.eu.api.switchbot.net/wonder/remote/v2/getremote"
    assert "json" not in session.get.call_args.kwargs
    session.get = MagicMock(return_value=_Response(200, {"statusCode": 100, "body": "x"}))
    with pytest.raises(ApiError):
        asyncio.run(account.hub_remotes(BLE.address))


def test_reconfigure_hub_reads_the_stored_remotes() -> None:
    from homeassistant.config_entries import ConfigEntryState

    remotes = {REMOTE_ID: {"name": "TV", "keys": {"power": [0, 120]}}}
    entry = MagicMock(entry_id="h", title="Hub 2", state=ConfigEntryState.LOADED,
                      data={"address": BLE.address, "sensor_type": "hub2"})
    flow = _flow()
    with (patch.object(flow, "_get_reconfigure_entry", return_value=entry),
          patch.object(config_flow, "is_keypad", return_value=False)):
        result = asyncio.run(flow.async_step_reconfigure())
        assert result["type"] == "menu" and result["step_id"] == "reconfigure_hub"
        account = MagicMock(spec=Account)
        account.hub_remotes = AsyncMock(return_value=remotes)
        result = asyncio.run(flow._async_import_keys(account))
    assert result["reason"] == "remotes_read"
    assert result["description_placeholders"] == {"name": "Hub 2", "remotes": "1"}
    flow.hass.config_entries.async_update_entry.assert_called_once_with(
        entry, data=entry.data | {"hub_remotes": remotes})
    account.hub_remotes = AsyncMock(side_effect=ApiError("down"))
    assert asyncio.run(_flow()._async_link_remotes(entry, account))["reason"] == "api_error"
    # Hub 3 and Hub Mini Matter store no remotes
    entry.data = {"address": BLE.address, "sensor_type": "hub3"}
    with (patch.object(flow, "_get_reconfigure_entry", return_value=entry),
          patch.object(config_flow, "is_keypad", return_value=False)):
        assert asyncio.run(flow.async_step_reconfigure())["reason"] == "reconfigure_not_supported"


def test_hub_key_from_the_account_also_takes_its_remotes() -> None:
    """Best effort: the hub is added with its key when the remote list fails."""
    remotes = {REMOTE_ID: {"name": "TV", "keys": {"power": [0, 120]}}}
    for answer, stored in ((AsyncMock(return_value=remotes), remotes),
                           (AsyncMock(side_effect=AccountConnectionError("down")), None)):
        flow = _flow()
        flow._adv = Advertisement(BLE.address, Model.HUB2, "Hub 2", {"encrypted": True}, -60, True, BLE)
        account = MagicMock(spec=Account)
        account.encryption_key = AsyncMock(return_value={"key_id": "01", "encryption_key": "00" * 16})
        account.hub_remotes = answer
        assert asyncio.run(flow._async_key(account))["key_id"] == "01"
        assert flow._hub_remotes == stored


def _lock_entry() -> MagicMock:
    from homeassistant.config_entries import ConfigEntryState

    return MagicMock(entry_id="l", title="Front door", state=ConfigEntryState.LOADED,
                     data={"address": BLE.address, "sensor_type": "lock_ultra"})


def test_reconfigure_lock_reads_the_paired_keypads() -> None:
    flow = _flow()
    entry = _lock_entry()
    with (patch.object(flow, "_get_reconfigure_entry", return_value=entry),
          patch.object(config_flow, "is_keypad", return_value=False)):
        result = asyncio.run(flow.async_step_reconfigure())
        assert result["type"] == "menu" and result["step_id"] == "reconfigure_lock"
        account = MagicMock(spec=Account)
        account.paired_keypads = AsyncMock(return_value={0x6F: KEYPAD})
        with patch.object(config_flow.ir, "async_delete_issue") as delete:
            result = asyncio.run(flow._async_import_keys(account))
        assert result["type"] == "abort" and result["reason"] == "keypads_linked"
        assert result["description_placeholders"] == {"name": "Front door", "keypads": "1"}
        flow.hass.config_entries.async_update_entry.assert_called_once_with(
            entry, data=entry.data | {"paired_keypads": {"111": KEYPAD}})
        delete.assert_called_once_with(flow.hass, "ha_switchbot_ble", "paired_keypads_l")
        account.paired_keypads = AsyncMock(side_effect=ApiError("down"))
        result = asyncio.run(_flow()._async_link_keypads(entry, account))
        assert result["reason"] == "api_error"
