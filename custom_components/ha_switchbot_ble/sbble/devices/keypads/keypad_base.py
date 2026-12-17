"""What every keypad shares: settings, alarms, passcodes, NFC cards, biometrics, history.

The app talks to the keypad directly, encrypted like a lock with the keypad's
own key (docs/keypad.md). Commands before encryption:

* ``5702``                          basic info and settings
* ``57000501 00000000 <u32>``       set the UTC time (seconds)
* ``57000502 <h+12> <m>``           set the time zone
* ``570f5201 01..07``               settings and alarm actions
* ``570f5202 01/02/03/05``          passcodes: periodic add, add, validity, delete
* ``570f5203 01/03/04/07``          NFC cards: enroll, validity, delete, confirm
* ``570f5301 00/06``                credential counts / enrollment status
* ``570f5302 01`` / ``570f5303 01``  does a passcode / card slot exist
* ``570f5204`` / ``05`` / ``06``      fingerprints (Keypad Touch, Vision family), faces
  (Vision family), palm veins (Vision Pro): enroll, validity, delete, confirm, leave.
  ``570f53xx 01 <slot>`` is not used: a Keypad Vision (fw 28) answers 01 for every slot,
  empty or not (fingerprint: ``01 slot slot type [start end]``, face: ``01 slot 00``), so it
  cannot tell which slots are in use. The list comes from HA or the app import.
* history, see keypad_history.py

Advertisement, manufacturer data:
mfr[6] event counter (changes with every event), mfr[7] bit 7 charging,
mfr[8] flags (0 lockout, 1 tamper, 2 duress), mfr[9] which credential.
"""

from __future__ import annotations

import logging
import re
import time
from typing import Any

from ...core import history
from ...core.device import SET_UTC, EncryptedDevice, code_of
from ...core.errors import OperationError
from . import keypad_history

_LOGGER = logging.getLogger(__name__)

SET_TIMEZONE = "57000502"
SETTING = "570f5201"
PASSCODE = "570f5202"
NFC = "570f5203"
COUNTS = "570f530100"
ENROLL_STATUS = "570f530106"

PASSCODE_RE = re.compile(r"^\d{6,12}$")
NO_END = 0xF4865700  # 2100-01-01, the app's "forever"
CHUNK = 11  # payload bytes per packet

PASSCODE_TYPES = {"permanent": 0, "time_limited": 1, "one_time": 2, "emergency": 3,
                  "periodic": 4}
NFC_TYPES = {"permanent": 0, "time_limited": 1, "emergency": 2}
LOCK_BUTTON_MODES = {1: "off", 2: "always", 3: "timed"}
BACKLIGHT_MODES = {1: "off", 2: "auto", 3: "on"}
BACKLIGHT_LEVEL_DEFAULT = {"off": 0, "auto": 1, "on": 5}
LOCKOUT_TARGETS = {"passcode": 1, "nfc": 2, "fingerprint": 4}  # bits, as the app sends them
ENROLL_STATUSES = {0: "idle", 1: "success", 2: "failed", 3: "already_exists", 4: "timeout",
                   5: "not_dedicated_card"}
COUNT_KEYS = ("passcodes", "nfc_cards", "fingerprints", "duress_passcodes",
              "duress_fingerprints")

# biometric credentials: the register of each kind in 570f52xx / 570f53xx
BIOMETRIC_REGISTERS = {"fingerprint": "04", "face": "05", "palm_vein": "06"}
BIOMETRIC_TYPES = {"permanent": 0, "time_limited": 1, "emergency": 2}  # emergency: fingerprint
FINGERPRINT_PRESSES = 4
# enrollment status [6] while a face / palm is being read: what the user should do
FACE_HINTS = {1: "no_face", 6: "closer", 17: "closer", 7: "further", 10: "uncover_face",
              18: "clean_camera", 19: "clean_camera", 20: "turn_right", 21: "turn_left",
              22: "turn_down", 23: "turn_up"}
PALM_HINTS = {**dict.fromkeys((42, 43, 47, 53, 54, 60), "dry_palm"),
              **dict.fromkeys((46, 52), "show_whole_palm"), 50: "avoid_bright_light",
              51: "more_light", 56: "palm_back", 57: "palm_forward", 58: "real_palm",
              **dict.fromkeys(range(61, 69), "center_palm_or_back")}


def parse_keypad(service: bytes | None, mfr: bytes | None) -> dict[str, Any]:
    if service is None or mfr is None or len(service) < 3 or len(mfr) < 7:
        return {"battery": None}
    data: dict[str, Any] = {"battery": service[2] & 0x7F, "event_counter": mfr[6]}
    if len(mfr) >= 10:
        flags, detail = mfr[8], mfr[9]
        lockout = bool(flags & 0x01)
        data |= {
            "battery_charging": bool(mfr[7] & 0x80),
            "lockout": lockout,
            "tamper_alarm": bool(flags & 0x02),
            "duress_alarm": bool(flags & 0x04),
            "passcode_locked_out": lockout and bool(detail & 0x10),
            "nfc_locked_out": lockout and bool(detail & 0x20),
            "fingerprint_locked_out": lockout and bool(detail & 0x40),
        }
    return data


def packets(header: str, payload: bytes) -> list[str]:
    """``payload`` in 11 byte chunks: header + (count << 4 | index) + chunk."""
    chunks = [payload[i : i + CHUNK] for i in range(0, len(payload), CHUNK)] or [b""]
    return [f"{header}{len(chunks) << 4 | i:02x}{c.hex()}" for i, c in enumerate(chunks)]


def weekday_mask(weekdays: list[int]) -> int:
    """0 = Monday … 6 = Sunday -> bit 0 Monday … bit 6 Sunday."""
    mask = 0
    for day in weekdays:
        if not 0 <= int(day) <= 6:
            raise ValueError(f"weekday {day} out of range 0-6")
        mask |= 1 << int(day)
    return mask


def u32(value: float) -> str:
    return f"{int(value) & 0xFFFFFFFF:08x}"


def passcode_digits(code: str) -> bytes:
    if not PASSCODE_RE.fullmatch(code):
        raise ValueError("passcode must be 6-12 digits")
    return bytes(int(ch) for ch in code)


class KeypadBase(EncryptedDevice):
    """Keypad / Keypad Touch."""

    parse = staticmethod(parse_keypad)
    # the history records carry the keypad's clock, read with the cursor "now"; set it on
    # every connection, as for the locks (a lock with an unset clock returned an empty log)
    sync_clock_on_connect = True

    @property
    def passcode_types(self) -> tuple[str, ...]:
        """Passcode types this unit accepts (the panel offers only these)."""
        return tuple(PASSCODE_TYPES)

    @property
    def schedule_supported(self) -> bool:
        """A recognition schedule (Keypad Vision family)."""
        return False

    @property
    def biometric_kinds(self) -> tuple[str, ...]:
        """Biometric credentials enrolled from Home Assistant: fingerprints on the Keypad
        Touch, faces too on the Vision family, palm veins on the Vision Pro."""
        return ()

    @staticmethod
    def biometric_types(kind: str) -> tuple[str, ...]:
        """Credential types of a kind: only a fingerprint can be a duress ("emergency") one."""
        return tuple(BIOMETRIC_TYPES) if kind == "fingerprint" else ("permanent", "time_limited")

    @staticmethod
    def parse_basic_info(reply: bytes) -> dict[str, Any]:
        info: dict[str, Any] = {
            "battery": reply[1] & 0x7F,
            "firmware": reply[2] / 10.0,
            "supports_fingerprint": bool(reply[4]),
            "hardware_revision": reply[3],
        }
        if len(reply) > 12:
            info |= {
                "lock_button_mode": LOCK_BUTTON_MODES.get(reply[5], "off"),
                "lock_button_time": int.from_bytes(reply[6:8], "big"),
                "keypad_enabled": reply[8] != 2,
                "tamper_alarm_enabled": reply[9] == 2,
                "backlight_mode": BACKLIGHT_MODES.get(reply[10], "auto"),
                "backlight_level": reply[11],
                "sound_enabled": reply[12] == 2,
            }
        if len(reply) > 14:
            info["battery_charging"] = bool(reply[14] & 0x06)
        return info

    async def read_basic_info(self) -> dict[str, Any]:
        reply = await self.command("5702", "reading settings", min_length=5)
        return self.parse_basic_info(reply)

    # --- settings ------------------------------------------------------------------------

    async def set_lock_button(self, mode: str, seconds: int | None = None) -> None:
        payload = f"{code_of(LOCK_BUTTON_MODES, mode):02x}"
        updates: dict[str, Any] = {"lock_button_mode": mode}
        if mode == "timed":
            seconds = int(seconds if seconds is not None
                          else self.data.get("lock_button_time") or 10)
            if not 1 <= seconds <= 0xFFFF:
                raise ValueError("lock button time out of range")
            payload += f"{seconds:04x}"
            updates["lock_button_time"] = seconds
        await self.command(f"{SETTING}01{payload}", "setting the lock button")
        self.merge(updates)

    async def set_keypad_enabled(self, enabled: bool) -> None:
        await self.command(f"{SETTING}02{1 if enabled else 2:02x}", "enabling the keypad")
        self.merge({"keypad_enabled": enabled})

    async def set_tamper_alarm(self, enabled: bool) -> None:
        await self.command(f"{SETTING}03{2 if enabled else 1:02x}", "setting the tamper alarm")
        self.merge({"tamper_alarm_enabled": enabled})

    async def clear_tamper_alarm(self) -> None:
        await self.command(f"{SETTING}0303", "clearing the tamper alarm")
        self.merge({"tamper_alarm": False})

    async def set_backlight_and_sound(self, mode: str | None = None, level: int | None = None,
                                      sound: bool | None = None) -> None:
        mode = mode or self.data.get("backlight_mode") or "auto"
        if level is None:
            level = (self.data.get("backlight_level", BACKLIGHT_LEVEL_DEFAULT[mode])
                     if mode == self.data.get("backlight_mode")
                     else BACKLIGHT_LEVEL_DEFAULT[mode])
        sound = self.data.get("sound_enabled", True) if sound is None else sound
        await self.command(
            f"{SETTING}04{code_of(BACKLIGHT_MODES, mode):02x}{int(level) & 0xFF:02x}"
            f"{2 if sound else 1:02x}",
            "setting backlight and sound",
        )
        self.merge({"backlight_mode": mode, "backlight_level": int(level), "sound_enabled": sound})

    async def cancel_lockout(self, target: str) -> None:
        """Lift the lockout after too many wrong attempts (passcode / nfc / fingerprint)."""
        await self.command(f"{SETTING}05{LOCKOUT_TARGETS[target]:02x}", "cancelling the lockout")
        self.merge({f"{target}_locked_out": False})

    async def cancel_duress_alarm(self) -> None:
        await self.command(f"{SETTING}0601", "cancelling the duress alarm")
        self.merge({"duress_alarm": False})

    async def sync_time(self, now: int | None = None, utc_offset: int | None = None) -> None:
        """Set the clock (needed before time-limited credentials); ``utc_offset`` in s."""
        now = int(time.time()) if now is None else int(now)
        if utc_offset is None:
            utc_offset = int(time.localtime().tm_gmtoff)
        await self.command(f"{SET_UTC}00000000{u32(now)}", "setting the time")
        hours, minutes = divmod(abs(utc_offset) // 60, 60)
        await self.set_time_zone(hours if utc_offset >= 0 else -hours, minutes)

    async def set_time_zone(self, hours: int, minutes: int) -> None:
        await self.command(f"{SET_TIMEZONE}{hours + 12:02x}{minutes:02x}", "setting the time zone")

    # --- credentials -----------------------------------------------------------------------

    async def get_credential_counts(self) -> dict[str, int]:
        reply = await self.command(COUNTS, "reading credential counts")
        counts = {k: reply[i + 1] for i, k in enumerate(COUNT_KEYS) if len(reply) > i + 1}
        self.merge({f"{k}_count": v for k, v in counts.items()})
        return counts

    async def add_passcode(self, code: str, kind: str = "permanent", start: int | None = None,
                           end: int | None = None, index: int | None = None) -> int:
        """Add (with ``index``: overwrite) a passcode; returns its slot.

        ``start`` / ``end`` in Unix seconds (UTC); default now … 2100-01-01.
        """
        if kind == "periodic":
            raise ValueError("use add_periodic_passcode for periodic codes")
        digits = passcode_digits(code)
        start = int(time.time()) - 60 if start is None else int(start)
        end = NO_END if end is None else int(end)
        if end <= start:
            raise ValueError("end must be after start")
        head = bytes((0xFF if index is None else index, PASSCODE_TYPES[kind], len(digits)))
        # not retried: a resent packet would start a second code on a new connection
        reply = await self.commands(packets(f"{PASSCODE}02", head + digits), "adding a passcode",
                                    retry=0)
        slot = index if index is not None else (reply[2] if len(reply) > 2 else None)
        if slot is None:
            raise OperationError(f"{self.name}: the keypad returned no slot")
        await self.set_passcode_validity(slot, start, end)
        return slot

    async def set_passcode_validity(self, index: int, start: int, end: int) -> None:
        await self.command(f"{PASSCODE}03{index:02x}{u32(start)}{u32(end)}",
                           "setting passcode validity")

    async def add_periodic_passcode(self, code: str, weekdays: list[int], begin_minute: int,
                                    end_minute: int, start: int | None = None,
                                    end: int | None = None) -> int:
        """Valid on ``weekdays`` (0 = Monday) between two times of day (keypad time,
        minutes after midnight; an end before the begin wraps past midnight)."""
        digits = passcode_digits(code)
        if not (mask := weekday_mask(weekdays)):
            raise ValueError("select at least one weekday")
        if not (0 <= begin_minute < 1440 and 0 <= end_minute < 1440):
            raise ValueError("time of day out of range")
        duration = (end_minute - begin_minute) % 1440
        start = int(time.time()) - 60 if start is None else int(start)
        end = NO_END if not end else int(end)
        payload = (
            bytes((0x00, PASSCODE_TYPES["periodic"], len(digits))) + digits
            + start.to_bytes(4, "big") + end.to_bytes(4, "big")
            + bytes((mask, begin_minute // 60, begin_minute % 60)) + duration.to_bytes(2, "big")
        )
        reply = await self.commands(packets(f"{PASSCODE}01", payload), "adding a periodic passcode",
                                    retry=0)
        if len(reply) < 3:
            raise OperationError(f"{self.name}: the keypad returned no slot")
        return reply[2]

    async def delete_passcode(self, index: int) -> None:
        await self.command(f"{PASSCODE}05{index:02x}", "deleting a passcode")

    async def passcode_exists(self, index: int) -> bool:
        """The app reads [3] != 0; a status 2 (as the card / biometric checks) is taken as
        "no" (?)."""
        reply = await self.command(f"570f530201{index:02x}00", "checking a passcode slot",
                                   ok=(1, 2))
        return reply[0] == 1 and len(reply) > 3 and reply[3] != 0

    async def nfc_start_enroll(self, kind: str = "permanent") -> int:
        """Enrollment mode; returns the temporary card slot."""
        reply = await self.command(f"{NFC}01{NFC_TYPES[kind]:02x}0201", "starting NFC enrollment",
                                   min_length=2, retry=0)
        return reply[1]

    async def nfc_enroll_status(self) -> str:
        reply = await self.command(ENROLL_STATUS, "reading the enrollment status")
        return ENROLL_STATUSES.get(reply[2] if len(reply) > 2 else 0, "unknown")

    async def nfc_set_validity(self, index: int, start: int, end: int) -> None:
        await self.command(f"{NFC}03{index:02x}{u32(start)}{u32(end)}", "setting card validity")

    async def nfc_confirm(self, index: int) -> None:
        await self.command(f"{NFC}07{index:02x}", "confirming a card")

    async def nfc_delete(self, index: int) -> None:
        await self.command(f"{NFC}04{index:02x}", "deleting a card")

    async def nfc_exists(self, index: int) -> bool:
        reply = await self.command(f"570f530301{index:02x}", "checking a card slot", ok=(1, 2))
        return reply[0] == 1

    # --- fingerprints, faces, palm veins ---------------------------------------------------
    # Enrolled at the keypad: start, poll the status once a second while the user presents
    # the finger / face / palm, then (time-limited) the validity and the confirmation.
    # Names and the list live in Home Assistant (or are imported from the SwitchBot app).

    def _register(self, kind: str) -> str:
        if kind not in self.biometric_kinds:
            raise OperationError(f"{self.name}: no {kind} credentials on this model")
        return BIOMETRIC_REGISTERS[kind]

    async def biometric_start(self, kind: str, kind_type: str = "permanent") -> int:
        """Enrollment mode; returns the slot of the new credential."""
        if kind_type not in self.biometric_types(kind):
            raise OperationError(f"{self.name}: no {kind_type} {kind} credentials")
        frame = f"570f52{self._register(kind)}01{BIOMETRIC_TYPES[kind_type]:02x}02"
        if kind == "fingerprint":
            frame += "00"  # 01 would add a sample to an existing fingerprint (not offered)
        reply = await self.command(frame, f"starting {kind} enrollment", min_length=2, retry=0)
        return reply[1]

    async def biometric_status(self, kind: str) -> dict[str, Any]:
        """``status`` (idle while in progress, success, failed, already_exists, timeout);
        fingerprint: ``step`` (presses done) and ``step_error``; face / palm: ``hint``."""
        self._register(kind)
        if kind == "fingerprint":
            reply = await self.command(ENROLL_STATUS, "reading the enrollment status", min_length=5)
            step = reply[3] >> 4
            quality = reply[4] >> (2 * step) & 3 if step < FINGERPRINT_PRESSES else 0
            return {"status": ENROLL_STATUSES.get(reply[3] & 0x0F, "unknown"), "step": step,
                    "step_error": quality == 3}
        reply = await self.command(ENROLL_STATUS, "reading the enrollment status", min_length=7)
        hints = PALM_HINTS if kind == "palm_vein" else FACE_HINTS
        return {"status": ENROLL_STATUSES.get(reply[5], "unknown"), "hint": hints.get(reply[6])}

    async def biometric_finish(self, kind: str, index: int, kind_type: str = "permanent",
                               start: int | None = None, end: int | None = None) -> None:
        """After a successful read: the validity (time-limited), then the confirmation."""
        register = self._register(kind)
        if kind_type == "time_limited":
            if not end:
                raise OperationError(f"{self.name}: a time-limited {kind} needs an end time")
            await self.command(f"570f52{register}02{index:02x}{u32(start or 0)}{u32(end)}",
                               f"setting {kind} validity")
        reply = await self.command(f"570f52{register}05{index:02x}", f"confirming the {kind}")
        if len(reply) > 2 and reply[2] == 2:
            raise OperationError(f"{self.name}: confirming the {kind} timed out")

    async def biometric_cancel(self, kind: str) -> None:
        """Leave enrollment mode; the app ignores the reply."""
        await self.request(f"570f52{self._register(kind)}06", retry=0)

    async def biometric_delete(self, kind: str, index: int) -> None:
        await self.command(f"570f52{self._register(kind)}03{index:02x}", f"deleting a {kind}")

    async def get_log_records(self, after_key: int | None = None,
                              max_records: int = 20) -> list[history.Record]:
        return await history.read_records(
            self, keypad_history.READ_NEXT, keypad_history.parse_keypad_record, after_key, max_records,
            none_ends=True,
        )

