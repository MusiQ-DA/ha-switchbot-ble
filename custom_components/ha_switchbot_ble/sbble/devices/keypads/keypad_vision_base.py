"""What Keypad Vision and Keypad Vision Pro add to the Keypad (docs/keypad-vision.md).

The Vision family speaks the Keypad protocol (``keypad_base``: basic info, clock,
alarms, passcodes, NFC cards, history). Extra here:

* the advertisement: high / low temperature, doorbell, motion sensor (per model)
* ``570f5301 <reg>`` / ``570f5201 <reg> …``  registers 07 (quick unlock: on / off, or
  never / always / auto on newer firmware), 08 (recognition
  sensitivity), 0A (trigger), 0B (deactivation interval), 0C (volume), 0D (voice language)
* ``570f530703`` face module version (``570f530901`` on a radar Vision),
  ``570f530803`` radar version
* ``57004f`` / ``57004e`` the recognition schedule ("Custom" trigger), in UTC
* ``570f5204`` / ``05`` / ``06`` (+ ``570f53xx01``) fingerprints, faces, palm veins:
  enrollment on the keypad, validity, confirm, delete, existence check

Register 04 (backlight, key sound) is hidden in the app for both models, so it is
neither read nor offered here.

Firmware thresholds compare the raw firmware byte (``5702`` reply[2]), as the app does.
"""

from __future__ import annotations

import logging
from typing import Any

from ...core.device import code_of
from ...core.errors import OperationError
from .keypad_base import (
    ENROLL_STATUS,
    ENROLL_STATUSES,
    SETTING,
    KeypadBase,
    parse_keypad,
    u32,
)

_LOGGER = logging.getLogger(__name__)

SETTING_READ = "570f5301"
VOLUME_LEVELS = {1: "mute", 2: "low", 3: "medium", 4: "high"}
VOLUME_CHANNELS = {"signal_tone_volume": 1, "voice_volume": 2}
SENSITIVITIES = {1: "low", 2: "medium", 3: "high"}
TRIGGERS = {1: "auto", 2: "manual", 3: "schedule"}
INTERVALS = (0, 5, 15, 30, 60)
LANGUAGES = {1: "english", 2: "japanese", 4: "german", 6: "italian"}
# quick unlock on newer firmware: the app offers never / always / smart ("auto") instead of
# on / off (confirmed in the app on a Vision with firmware 28, 2026-12-14)
QUICK_UNLOCK_TYPES = {0: "off", 1: "always", 2: "auto"}
# Settings every unit answers; quick unlock (only while bound to a lock (?)) and the
# module versions are left out quietly when refused.
REQUIRED_READS = ("08", "0a", "0b", "0c", "0d")
SCHEDULE_READ = "57004f"
SCHEDULE_WRITE = "57004e"
# the period index is one nibble of the frame; (?) the app's own limit is unknown
MAX_PERIODS = 16
DAY_MINUTES = 1440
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
# Register 04 values of the Keypad's basic info; the app hides them for Vision.
HIDDEN_BASIC_INFO = ("backlight_mode", "backlight_level", "sound_enabled")


def parse_keypad_vision_common(service: bytes | None, mfr: bytes | None) -> dict[str, Any]:
    """The Keypad fields plus temperature and doorbell (mfr 13+ bytes)."""
    if service is None or mfr is None or len(service) < 3 or len(mfr) < 14:
        return {}
    # battery from svc[2] (parse_keypad), as the app reads it; (?) mfr[7] & 0x7F
    # seems to carry a copy (docs/keypad-vision.md, section 8)
    return parse_keypad(service, mfr) | {
        "high_temperature": bool(mfr[8] & 0x40),
        # (?) low temperature and the doorbell bits are not read by the app
        "low_temperature": bool(mfr[8] & 0x80),
        "doorbell": bool(mfr[12] & 0x08),
        "doorbell_seq": mfr[12] & 0x07,
    }


def _period_frame(header: str, index: int) -> str:
    return f"{header}{index << 4 | 0x02:02x}"


def _shift(period: dict[str, Any], start: int) -> dict[str, Any]:
    """The period moved to ``start`` minutes from its old day: weekdays follow midnight."""
    days = (start // DAY_MINUTES) % 7
    return period | {"start": start % DAY_MINUTES,
                     "days": sorted((d + days) % 7 for d in period["days"])}


def schedule_to_local(periods: list[dict[str, Any]], offset: int) -> list[dict[str, Any]]:
    """Device periods (UTC start + duration) as local start / end; ``offset`` in minutes."""
    result = []
    for period in periods:
        local = _shift(period, period["start"] + offset)
        end = (local["start"] + local.pop("duration")) % DAY_MINUTES
        result.append(local | {"end": end})
    return result


def schedule_to_utc(periods: list[dict[str, Any]], offset: int) -> list[dict[str, Any]]:
    """Local start / end periods as the device keeps them (UTC start, duration)."""
    result = []
    for period in periods:
        duration = (period["end"] - period["start"]) % DAY_MINUTES or DAY_MINUTES
        utc = _shift({k: period[k] for k in ("enabled", "days", "start")},
                     period["start"] - offset)
        result.append(utc | {"duration": duration})
    return result


class KeypadVisionBase(KeypadBase):
    """Keypad Vision / Vision Pro."""

    def firmware_at_least(self, raw: int) -> bool:
        """Whether the firmware byte is ``raw`` or newer (False while unknown)."""
        return round((self.data.get("firmware") or 0) * 10) >= raw

    @property
    def separate_volumes(self) -> bool:
        """Voice and signal tone have their own volume (else one level)."""
        return True

    @property
    def languages(self) -> dict[int, str]:
        """Voice language codes of this unit."""
        return LANGUAGES

    @property
    def periodic_passcode_firmware(self) -> int:
        return 30

    @property
    def quick_unlock_type_firmware(self) -> int:
        """Firmware from which quick unlock has the Smart ("auto") type."""
        return 26

    @property
    def quick_unlock_types(self) -> bool:
        """Quick unlock is Never / Always / Auto (else on / off)."""
        return self.firmware_at_least(self.quick_unlock_type_firmware)

    @property
    def radar_vision(self) -> bool:
        """A standard Vision with the radar module (its face module answers another frame)."""
        return False

    @property
    def has_radar(self) -> bool:
        return self.radar_vision

    @property
    def schedule_supported(self) -> bool:
        """The "Custom" trigger with its recognition schedule."""
        return self.firmware_at_least(15)

    @property
    def biometric_kinds(self) -> tuple[str, ...]:
        return ("fingerprint", "face")

    @staticmethod
    def biometric_types(kind: str) -> tuple[str, ...]:
        """Credential types of a kind: only a fingerprint can be a duress ("emergency") one."""
        return tuple(BIOMETRIC_TYPES) if kind == "fingerprint" else ("permanent", "time_limited")

    @property
    def passcode_types(self) -> tuple[str, ...]:
        types = super().passcode_types
        if self.firmware_at_least(self.periodic_passcode_firmware):
            return types
        return tuple(t for t in types if t != "periodic")

    @staticmethod
    def parse_basic_info(reply: bytes) -> dict[str, Any]:
        info = KeypadBase.parse_basic_info(reply)
        for key in HIDDEN_BASIC_INFO:
            info.pop(key, None)
        if len(reply) > 15:
            # the app shows a tip: recognition wakes up too often (battery)
            info["frequent_wakeups"] = reply[15] > 0
        return info

    # --- registers 07..0D ----------------------------------------------------------------

    def _decode(self, register: str, reply: bytes) -> dict[str, Any]:
        value = reply[1]
        match register:
            case "07" if self.quick_unlock_types:
                return {"quick_unlock_type": QUICK_UNLOCK_TYPES.get(value)}
            case "07":
                return {"quick_unlock": value != 0}
            case "08":
                return {"detection_sensitivity": SENSITIVITIES.get(value)}
            case "0a":
                return {"detection_trigger": TRIGGERS.get(value)}
            case "0b":
                return {"deactivation_interval": value if value in INTERVALS else None}
            case "0c" if self.separate_volumes:
                if len(reply) < 3:
                    raise OperationError(f"{self.name}: short volume reply ({reply.hex()})")
                return {"voice_volume": VOLUME_LEVELS.get(value),
                        "signal_tone_volume": VOLUME_LEVELS.get(reply[2])}
            case "0c":
                return {"voice_volume": VOLUME_LEVELS.get(value)}
            case _:
                return {"voice_language": self.languages.get(value)}

    async def _read_register(self, register: str) -> dict[str, Any]:
        reply = await self.command(f"{SETTING_READ}{register}", f"reading setting {register}",
                                   min_length=2)
        return self._decode(register, reply)

    async def _read_face_version(self) -> dict[str, Any]:
        if self.radar_vision:
            reply = await self.command("570f530901", "reading the face module version",
                                       min_length=6)
            return {"face_module_version": int("".join(f"{b:02d}" for b in reply[2:6]))}
        reply = await self.command("570f530703", "reading the face module version", min_length=9)
        # one decimal digit per byte, as the app reads it (?) layout unconfirmed
        return {"face_module_version": int("".join(str(b) for b in reply[1:9]))}

    async def _read_radar_version(self) -> dict[str, Any]:
        reply = await self.command("570f530803", "reading the radar version", min_length=3)
        return {"radar_version": int.from_bytes(reply[1:3], "big")}

    async def read_vision_settings(self) -> None:
        """Registers 07..0D and the module versions; a read that fails keeps its known
        values, the others are still read."""
        failed = []
        reads = {r: lambda r=r: self._read_register(r) for r in ("07", "08", "0a", "0b", "0c", "0d")}
        reads["face"] = self._read_face_version
        if self.has_radar:
            reads["radar"] = self._read_radar_version
        for name, read in reads.items():
            try:
                self.merge(await read())
            except OperationError as err:
                _LOGGER.debug("%s", err)
                if name in REQUIRED_READS:
                    failed.append(name)
        if failed:
            raise OperationError(f"{self.name}: reading settings {', '.join(failed)} failed")

    async def _write_register(self, register: str, payload: str, updates: dict[str, Any]) -> None:
        """Write, then read the register back: a write the keypad did not apply is an error.

        Seen on a real Vision (2026-12-11): one volume write was acknowledged but not
        applied; the read-back catches that.
        """
        await self.command(f"{SETTING}{register}{payload}", f"writing setting {register}",
                           retry=0)
        current = await self._read_register(register)
        self.merge(current)
        if any(current.get(k) != v for k, v in updates.items()):
            raise OperationError(f"{self.name}: the keypad did not apply setting {register}")

    async def set_volume(self, channel: str, level: str) -> None:
        code = code_of(VOLUME_LEVELS, level)
        if self.separate_volumes:
            await self._write_register("0c", f"{code:02x}{VOLUME_CHANNELS[channel]:02x}",
                                       {channel: level})
        elif channel == "voice_volume":
            await self._write_register("0c", f"{code:02x}", {channel: level})
        else:
            raise OperationError(f"{self.name}: this firmware has a single volume")

    async def set_quick_unlock(self, enabled: bool) -> None:
        await self._write_register("07", "01" if enabled else "00", {"quick_unlock": enabled})

    async def set_quick_unlock_type(self, value: str) -> None:
        """Never / always / auto, on firmware that has the smart type."""
        if not self.quick_unlock_types:
            raise OperationError(f"{self.name}: this firmware has quick unlock on / off only")
        await self._write_register("07", f"{code_of(QUICK_UNLOCK_TYPES, value):02x}",
                                   {"quick_unlock_type": value})

    async def set_voice_language(self, language: str) -> None:
        await self._write_register("0d", f"{code_of(self.languages, language):02x}",
                                   {"voice_language": language})

    async def set_detection_sensitivity(self, value: str) -> None:
        await self._write_register("08", f"{code_of(SENSITIVITIES, value):02x}",
                                   {"detection_sensitivity": value})

    async def set_detection_trigger(self, value: str) -> None:
        if value == "schedule":
            if not self.schedule_supported:
                raise OperationError(f"{self.name}: this firmware has no custom schedule")
            # as the app: only with at least one enabled period on the keypad
            periods = self.data.get("recognition_schedule")
            if periods is None:
                periods = await self.read_schedule()
            if not any(p["enabled"] for p in periods):
                raise OperationError(f"{self.name}: add an enabled schedule period first")
        await self._write_register("0a", f"{code_of(TRIGGERS, value):02x}",
                                   {"detection_trigger": value})

    async def set_deactivation_interval(self, seconds: int) -> None:
        if seconds not in INTERVALS:
            raise OperationError(f"{self.name}: unsupported interval {seconds}")
        await self._write_register("0b", f"{seconds:02x}", {"deactivation_interval": seconds})

    # --- recognition schedule ------------------------------------------------------------

    async def read_schedule(self) -> list[dict[str, Any]]:
        """The periods as the keypad keeps them: UTC start and duration in minutes; days
        0 = Monday … 6 = Sunday, none = once."""
        reply = await self.command(f"{SCHEDULE_READ}01", "reading the schedule", min_length=2)
        periods = []
        for index in range(min(reply[1], MAX_PERIODS)):
            item = await self.command(_period_frame(SCHEDULE_READ, index),
                                      "reading a schedule period", min_length=7)
            periods.append({
                # (?) written as 0/1 but read from bit 7, as the app does
                "enabled": bool(item[1] >> 7),
                "days": [] if item[2] & 0x80 else [d for d in range(7) if item[2] >> (6 - d) & 1],
                "start": item[3] * 60 + item[4],
                "duration": int.from_bytes(item[5:7], "big"),
            })
        self.merge({"recognition_schedule": periods})
        return periods

    async def write_schedule(self, periods: list[dict[str, Any]]) -> None:
        """Replace the periods (device form, see read_schedule): the count, then each one."""
        if len(periods) > MAX_PERIODS:
            raise OperationError(f"{self.name}: at most {MAX_PERIODS} periods")
        frames = []
        for index, period in enumerate(periods):
            start, duration = int(period["start"]), int(period["duration"])
            if not (0 <= start < DAY_MINUTES and 0 < duration <= DAY_MINUTES):
                raise OperationError(f"{self.name}: invalid schedule period {index + 1}")
            days = sum(1 << (6 - d) for d in set(period["days"])) if period["days"] else 0x80
            frames.append(f"{_period_frame(SCHEDULE_WRITE, index)}"
                          f"{1 if period['enabled'] else 0:02x}{days:02x}"
                          f"{start // 60:02x}{start % 60:02x}{duration:04x}")
        if self.data.get("detection_trigger") == "schedule" and not any(
                p["enabled"] for p in periods):
            raise OperationError(f"{self.name}: the custom trigger needs an enabled period")
        await self.command(f"{SCHEDULE_WRITE}01{len(periods):02x}", "writing the schedule")
        for frame in frames:
            await self.command(frame, "writing a schedule period")
        self.merge({"recognition_schedule": [
            {k: p[k] for k in ("enabled", "days", "start", "duration")} for p in periods]})

    # --- fingerprints, faces, palm veins ---------------------------------------------------
    # Enrolled at the keypad: start, poll the status once a second while the user presents
    # the finger / face / palm, then (time-limited) the validity and the confirmation.
    # Names and the list live in Home Assistant; the keypad answers only "slot N exists".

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

    async def biometric_exists(self, kind: str, index: int) -> bool:
        reply = await self.command(f"570f53{self._register(kind)}01{index:02x}",
                                   f"checking a {kind} slot", ok=(1, 2))
        return reply[0] == 1
