"""SwitchBot account API: the encryption keys of locks, keypads …, the keypad
credential lists and the RGBIC lights' effect lists the app keeps in the cloud
(imported on demand).

Signing in works with the account e-mail and password, or with an OAuth access
token (``authorization`` header as is). Endpoints and the client id are the
ones the SwitchBot app uses.
"""

from __future__ import annotations

import logging
from typing import Any

import aiohttp

from .errors import AccountConnectionError, ApiError, AuthenticationError

_LOGGER = logging.getLogger(__name__)

API_DOMAIN = "api.switchbot.net"
APP_CLIENT_ID = "5nnwmhmsa9xxskm14hd85lm9bm"
TIMEOUT = aiohttp.ClientTimeout(total=10)

OAUTH_AUTHORIZE_URL = "https://sp.oauth.switchbot.net"
OAUTH_TOKEN_URL = "https://account.api.switchbot.net/merchant/v1/oauth/token"
OAUTH_SCOPE = "api_login"


class Account:
    """Signed-in account: ``await Account.login(...)`` or ``Account(session, token)``."""

    def __init__(self, session: aiohttp.ClientSession, token: str) -> None:
        self._session = session
        self._headers = {"authorization": token}
        self._region: str | None = None

    @classmethod
    async def login(
        cls, session: aiohttp.ClientSession, username: str, password: str
    ) -> Account:
        try:
            body = await _post(session, "account", "account/api/v1/user/login", {
                "clientId": APP_CLIENT_ID,
                "username": username,
                "password": password,
                "grantType": "password",
                "verifyCode": "",
            })
        except ApiError as err:  # the login was refused (wrong e-mail or password …)
            raise AuthenticationError(f"Authentication failed: {err}") from err
        except (aiohttp.ClientError, TimeoutError, ValueError) as err:
            raise AccountConnectionError(f"SwitchBot account login failed: {err}") from err
        token = body.get("access_token") if isinstance(body, dict) else None
        if not isinstance(token, str) or not token:
            raise AuthenticationError("Authentication failed: no access token")
        return cls(session, token)

    async def check(self) -> None:
        """Confirm that the account answers (a rejected token raises AuthenticationError)."""
        await self._region_host()

    async def _region_host(self) -> str:
        if self._region is None:
            info = await self._call("account", "account/api/v1/user/userinfo", {})
            region = info.get("botRegion") if isinstance(info, dict) else None
            if not isinstance(region, str) or not region:
                _LOGGER.warning("SwitchBot account region missing; using us")
                region = "us"
            self._region = region
        return f"wonderlabs.{self._region}"

    async def _call(self, host: str, path: str, data: dict[str, Any]) -> Any:
        try:
            return await _post(self._session, host, path, data, self._headers)
        except (AuthenticationError, ApiError, AccountConnectionError):
            raise
        except Exception as err:  # network, JSON …
            raise AccountConnectionError(f"SwitchBot account request failed: {err}") from err

    async def encryption_key(self, mac: str) -> dict[str, str]:
        """``{"key_id": "xx", "encryption_key": "32 hex"}`` of a device."""
        body = await self._call(await self._region_host(), "wonder/keys/v1/communicate", {
            "device_mac": _mac(mac),
            "keyType": "user",
        })
        key = body.get("communicationKey") if isinstance(body, dict) else None
        if not isinstance(key, dict) or not isinstance(key.get("keyId"), str) \
                or not isinstance(key.get("key"), str):
            raise ApiError("Invalid encryption key response from SwitchBot API")
        return {"key_id": key["keyId"], "encryption_key": key["key"]}

    async def keypad_keys(self, mac: str, category: str) -> list[dict[str, Any]]:
        """The app's list of one kind of keypad credential (``password``, ``nfc``,
        ``fingerprint``, ``face``, ``vein``): slot ``id``, ``name``, ``keyType``, times …
        Each entry also carries the passcode itself (``value``); it is dropped here and
        never reaches Home Assistant."""
        body = await self._call(await self._region_host(), "wonder/deviceInfo/v1/keypad/listKey", {
            "deviceID": _mac(mac),
            "keyCategory": category,
        })
        if not isinstance(body, dict):
            raise ApiError("Invalid keypad key list from SwitchBot API")
        # field names and list sizes only: entries hold names and the passcodes
        _LOGGER.debug("Keypad key list %s: %s", category, {
            k: len(v) if isinstance(v, list) else type(v).__name__ for k, v in body.items()})
        items = body.get(KEY_LISTS[category])
        if items is None:
            return []
        if not isinstance(items, list):
            raise ApiError("Invalid keypad key list from SwitchBot API")
        return [{k: v for k, v in item.items() if k not in SECRET_KEY_FIELDS}
                for item in items if isinstance(item, dict)]


    async def light_effects(self, mac: str) -> list[dict[str, Any]]:
        """An RGBIC light's effect list as the app shows it: ``name``, ``mode`` (effect id),
        ``color`` (0xRRGGBB list), ``type`` and ``index``; the built-in effects first,
        the user's own after them. The light's ``groupID`` from the device list is sent
        too when it can be found, as the app sends it."""
        device_mac = _mac(mac)
        data: dict[str, Any] = {"deviceMac": device_mac, "action": "getColorfulEffect",
                                "version": "V1"}
        if (group := await self._group_id(device_mac)) is not None:
            data["groupID"] = group
        body = await self._call(await self._region_host(), "wonder/devicestatus/v1/userExternal", data)
        items = body.get("result") if isinstance(body, dict) else None
        if not isinstance(items, list):
            raise ApiError("Invalid light effect list from SwitchBot API")
        _LOGGER.debug("Light effect list: %d entries, fields %s", len(items),
                      sorted({k for item in items if isinstance(item, dict) for k in item}))
        return [item for item in items if isinstance(item, dict)]

    async def _group_id(self, device_mac: str) -> Any:
        """The device's ``groupID`` in the account's device list; None when not found."""
        try:
            body = await self._call(await self._region_host(), "wonder/device/v3/getdevice",
                                    {"required_type": "All"})
        except (ApiError, AccountConnectionError) as err:
            _LOGGER.debug("Device list not read: %s", err)
            return None
        return _find_group(body, device_mac)


def _mac(mac: str) -> str:
    return mac.replace(":", "").replace("-", "").upper()


def _find_group(node: Any, device_mac: str) -> Any:
    """``groupID`` of the entry that names this MAC anywhere in the device list."""
    if isinstance(node, dict):
        if "groupID" in node and any(isinstance(v, str) and _mac(v) == device_mac
                                     for v in node.values()):
            return node["groupID"]
        node = list(node.values())
    if isinstance(node, list):
        for item in node:
            if (group := _find_group(item, device_mac)) is not None:
                return group
    return None


# response list of each credential category (KeypadDeviceKeyListResp)
KEY_LISTS = {"password": "passwordList", "nfc": "nfcList", "fingerprint": "fingerprintList",
             "face": "faceList", "vein": "veinList"}
SECRET_KEY_FIELDS = ("value", "magic")


async def _post(
    session: aiohttp.ClientSession,
    host: str,
    path: str,
    data: dict[str, Any],
    headers: dict[str, str] | None = None,
) -> Any:
    url = f"https://{host}.{API_DOMAIN}/{path}"
    async with session.post(url, json=data, headers=headers, timeout=TIMEOUT) as response:
        _LOGGER.debug("SwitchBot API %s -> HTTP %s", path, response.status)
        if response.status in (401, 403):
            raise AuthenticationError("Authentication rejected by SwitchBot API")
        if response.status == 429 or response.status >= 500:
            raise AccountConnectionError(f"SwitchBot API unavailable: {response.status}")
        if response.status > 299:
            raise ApiError(f"Unexpected status code returned by SwitchBot API: {response.status}")
        result = await response.json()
    if result.get("statusCode") != 100:
        raise ApiError(f"{result.get('message')}, status code: {result.get('statusCode')}")
    return result.get("body")


# --- OAuth ----------------------------------------------------------------------------


def _oauth_error(data: Any, code: str) -> str:
    """``error: description`` from an OAuth error body, the code redacted."""
    if not isinstance(data, dict):
        return ""
    parts = [" ".join(v.split())[:256] for k in ("error", "error_description")
             if isinstance(v := data.get(k), str) and v]
    text = ": ".join(parts)
    return text.replace(code, "<redacted>") if code else text


async def exchange_oauth_code(
    session: aiohttp.ClientSession, client_id: str, redirect_uri: str, code: str
) -> dict[str, Any]:
    """Authorization code -> token dict (``access_token``, ``expires_in`` …)."""
    try:
        async with session.post(
            OAUTH_TOKEN_URL,
            data={"code": code, "client_id": client_id,
                  "grant_type": "authorization_code", "redirect_uri": redirect_uri},
            timeout=TIMEOUT,
        ) as response:
            status = response.status
            try:
                data = await response.json(content_type=None)
            except (aiohttp.ClientError, ValueError, TypeError):
                data = None
    except (aiohttp.ClientError, TimeoutError) as err:
        raise AccountConnectionError(f"Failed to connect to SwitchBot OAuth token API: {err}") from err
    if status >= 400:
        detail = _oauth_error(data, code)
        suffix = f": {detail}" if detail else ""
        error = data.get("error") if isinstance(data, dict) else None
        if status in (401, 403) or (status == 400 and error in ("invalid_client", "invalid_grant")):
            raise AuthenticationError(f"SwitchBot OAuth token request rejected ({status}){suffix}")
        if status == 429 or status >= 500:
            raise AccountConnectionError(f"SwitchBot OAuth token service unavailable ({status}){suffix}")
        raise ApiError(f"SwitchBot OAuth token request failed ({status}){suffix}")
    if not isinstance(data, dict) or not isinstance(data.get("access_token"), str) \
            or not data["access_token"]:
        raise ApiError("Invalid token data from SwitchBot OAuth token API")
    token = dict(data)
    try:
        token["expires_in"] = int(token["expires_in"])
    except (KeyError, TypeError, ValueError) as err:
        raise ApiError("Invalid token data from SwitchBot OAuth token API") from err
    return token
