"""What Ceiling Light and Ceiling Light Pro share (docs/ceiling-lights.md section 2).

Plain frames, no password. Light control is
``570F5401 {status} {type} {channel} {brightness} {colour temperature 2 B BE}``
(type 00 daylight, 01 night light, FF keep), the status read ``570F5581``.

The advertisement carries everything the light shows: on, the light type
(``mfr[10]`` bit 6: 0 daylight, 1 night light), the brightness (``mfr[7]``)
and the colour temperature (``mfr[8..9]``). Like the app, a command does not
read the status afterwards: the light keeps what was sent and the next
advertisement confirms it. Only a reply that is not accepted is followed by a
status read. The firmware is read with the settings (:meth:`read_settings`).

The built-in scenes of the control page are the effects (:data:`CEILING_SCENES`).
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import Enum
import time
from typing import Any

from ...core.errors import OperationError
from .light_base import (
    MAX_TEMP,
    MIN_TEMP,
    ColorMode,
    LightBase,
    _validate_brightness,
    _validate_color_temp,
)
from .strip_base import floor_lamp_accepted

HEADER = "570F5401"
STATUS = "570F5581"
FIRMWARE = "5702"
CHANNEL_APP = 0x01
KEEP_BRIGHTNESS = 0xFF
KEEP_COLOR_TEMP = 0xFFFF
# the app always sends 0x14 (20) with the night type (CeilingCmdGenerator.d);
# what the firmware does with another value is not known (?)
NIGHT_BRIGHTNESS = 0x14
# colour temperature when none is known yet (the advertisement normally has one)
DEFAULT_COLOR_TEMP = 4001

# settings (section 2, "Settings")
KEY_SOUND = "570F550301"  # [1] == 1: on; write 570F540301 {01 on | 02 off}
TIMER = "570F550204"  # [2..5] end time (Unix s, BE), [6] == 1: turn on at the end
POWER_LOSS = "570F550302"  # [1]: 0 previous, 1 on, 2 off; write 570F540302 {v}
TIME_SYNC = "57000503"  # + {UTC offset h + 12} {Unix s, 8 B BE} (TimeStoneAction)
POWER_ON_STATES = {0: "last_state", 1: "on", 2: "off"}  # as the strips' select
# the app's delay page: an hour wheel and a minute wheel (0-23 h assumed (?))
TIMER_MAX_MINUTES = 23 * 60 + 59


@dataclass(frozen=True)
class CeilingScene:
    """A built-in scene of the control page: daylight, brightness and K."""

    key: str  # ours, fixed (automations use it)
    name: str  # label in the app
    brightness: int
    color_temp: int


# CeilingCommonUtils.p(), in the app's order (English names from its strings)
CEILING_SCENES: tuple[CeilingScene, ...] = (
    CeilingScene("full_light", "Full light", 100, 6200),
    CeilingScene("midnight", "Midnight", 1, 2700),
    CeilingScene("sleeping", "Sleeping", 20, 2700),
    CeilingScene("reading", "Reading", 100, 6200),
    CeilingScene("leisure", "Leisure", 50, 2700),
    CeilingScene("dining", "Dining", 70, 3000),
)


class CeilingLightColorMode(Enum):
    """Light type: one bit in the advertisement and the status (sun / night)."""

    COLOR_TEMP = 0  # daylight
    NIGHT = 1
    UNKNOWN = 10

    @classmethod
    def _missing_(cls, value: object) -> CeilingLightColorMode:
        return cls.UNKNOWN  # never fail on a value the light should not send


COLOR_MODES = {
    CeilingLightColorMode.COLOR_TEMP: ColorMode.COLOR_TEMP,
    CeilingLightColorMode.NIGHT: ColorMode.COLOR_TEMP,
    CeilingLightColorMode.UNKNOWN: ColorMode.OFF,
}


def _kelvin(value: int) -> int | None:
    return value if MIN_TEMP <= value <= MAX_TEMP else None


def parse_ceiling(service: bytes | None, mfr: bytes | None) -> dict[str, Any]:
    """``mfr[7]`` brightness, ``[8..9]`` colour temperature (BE), ``[10]`` bit 7 on,
    bit 6 light type (``WoCeilingLightProParser`` in the app)."""
    if mfr is None or len(mfr) < 11:
        return {}
    data = {
        "sequence_number": mfr[6],
        "isOn": bool(mfr[10] & 0x80),
        "brightness": mfr[7],
        "color_mode": (mfr[10] >> 6) & 0x01,
    }
    if (kelvin := _kelvin(int.from_bytes(mfr[8:10], "big"))) is not None:
        data["cw"] = kelvin
    return data


class CeilingLightBase(LightBase):
    parse = staticmethod(parse_ceiling)
    # the advertisement has the whole state: no read on a new sequence number
    refresh_on_sequence = False
    turn_on_command = f"{HEADER}01FF01FFFFFF"
    turn_off_command = f"{HEADER}02FF01FFFFFF"
    basic_info_commands = (FIRMWARE, STATUS)
    color_modes = frozenset({ColorMode.COLOR_TEMP})

    # --- state ---------------------------------------------------------------------

    @property
    def light_type(self) -> CeilingLightColorMode | None:
        value = self.data.get("color_mode")
        return None if value is None else CeilingLightColorMode(value)

    @property
    def color_mode(self) -> ColorMode:
        return COLOR_MODES[self.light_type or CeilingLightColorMode.UNKNOWN]

    @property
    def color_temp(self) -> int | None:
        return self.data.get("cw")

    def is_night_light_on(self) -> bool | None:
        """Night light on (from the advertisement or the status read)."""
        if (mode := self.light_type) is None or self.data.get("isOn") is None:
            return None
        return bool(self.data["isOn"]) and mode is CeilingLightColorMode.NIGHT

    def merge(self, updates: dict[str, Any], *, notify: bool = True) -> bool:
        changed = super().merge(updates, notify=notify)
        self._remember_daylight()
        return changed

    def _remember_daylight(self) -> None:
        """Keep the last daylight brightness and K: brightness changes and leaving
        the night light go back to them, like the app's control page."""
        if self.light_type is CeilingLightColorMode.COLOR_TEMP:
            if self.data.get("brightness"):
                self._state["day_brightness"] = self.data["brightness"]
            if self.data.get("cw"):
                self._state["day_cw"] = self.data["cw"]

    def _day_color_temp(self) -> int:
        self._remember_daylight()
        return self._state.get("day_cw") or self.data.get("cw") or DEFAULT_COLOR_TEMP

    def _day_brightness(self) -> int:
        self._remember_daylight()
        return min(100, self._state.get("day_brightness") or 100)

    # --- scenes (effects) -------------------------------------------------------

    def effect_keys(self) -> list[str]:
        return [scene.key for scene in CEILING_SCENES]

    def get_effect(self) -> str | None:
        """The scene whose brightness and K the light has now, in daylight. Like
        the app (``CeilingCommonUtils.w``) the first match wins, so Reading
        (the same values as Full light) is shown as Full light."""
        if not self.data.get("isOn") or self.light_type is not CeilingLightColorMode.COLOR_TEMP:
            return None
        brightness, kelvin = self.data.get("brightness"), self.data.get("cw")
        return next((scene.key for scene in CEILING_SCENES
                     if (scene.brightness, scene.color_temp) == (brightness, kelvin)), None)

    async def set_effect(self, effect: str, brightness: int | None = None) -> bool:
        """A built-in scene: daylight with its brightness and K, as the app sends
        it. The scene sets the brightness, so ``brightness`` is not used."""
        scene = next((s for s in CEILING_SCENES if s.key == effect.lower()), None)
        if scene is None:
            raise OperationError(f"Effect {effect} not supported")
        return await self.set_daylight(scene.brightness, scene.color_temp)

    # --- reading -------------------------------------------------------------------

    def _accepted(self, reply: bytes) -> bool:
        """01, 06, 0C and 80-FE, as the app's ceiling actions (docs, Bugs 3)."""
        if not reply:
            raise OperationError(f"{self.name}: no reply")
        return bool(floor_lamp_accepted(reply[0]))

    def parse_status(self, data: bytes) -> dict[str, Any]:
        """``570F5581``: [1] bit 7 on, bit 6 type, [2] brightness, [3..4] K."""
        status = {
            "isOn": bool(data[1] & 0x80),
            "color_mode": (data[1] >> 6) & 0x01,
            # the app takes the full byte; values are 0-100 (Mismatches, (?))
            "brightness": data[2] & 0x7F,
        }
        if (kelvin := _kelvin(int.from_bytes(data[3:5], "big"))) is not None:
            status["cw"] = kelvin
        return status

    def parse_state(self, version: bytes, data: bytes) -> dict[str, Any]:
        return self.parse_status(data) | {"firmware": version[2] / 10.0}

    async def update(self) -> None:
        """The status only (``570F5581``); the firmware is a setting."""
        reply = await self.request(STATUS)
        if self._accepted(reply) and len(reply) >= 5:
            self._last_full_update = time.monotonic()
            self.merge(self.parse_status(reply))

    async def read_firmware(self) -> float | None:
        reply = await self.request(FIRMWARE)
        if not self._accepted(reply) or len(reply) < 3:
            return None
        self.merge({"firmware": reply[2] / 10.0})
        return self.data["firmware"]

    async def _read(self, command: str, min_length: int) -> bytes | None:
        reply = await self.request(command)
        return reply if self._accepted(reply) and len(reply) >= min_length else None

    async def read_settings(self) -> dict[str, Any]:
        """What changes rarely: read after startup, every 6 h and on request. A read
        the light does not answer is skipped (its entity is not created)."""
        await self.read_firmware()
        if (reply := await self._read(KEY_SOUND, 2)) is not None:
            self.merge({"sound": reply[1] == 1})
        if (reply := await self._read(TIMER, 7)) is not None:
            self.merge(self._parse_timer(reply))
        if (reply := await self._read(POWER_LOSS, 2)) is not None:
            self.merge({"power_on_state": POWER_ON_STATES.get(reply[1])})
        return self.data

    @staticmethod
    def _parse_timer(reply: bytes) -> dict[str, Any]:
        """``570F550204``: [2..5] end time; a past end time is no timer, and so is
        one beyond the app's range (a light clock that was never set (?))."""
        minutes = -(-(int.from_bytes(reply[2:6], "big") - int(time.time())) // 60)
        return {"off_timer": minutes if 0 < minutes <= TIMER_MAX_MINUTES else 0,
                "timer_turn_on": reply[6] == 1}

    # --- settings ------------------------------------------------------------------

    async def _write(self, command: str, what: str) -> None:
        reply = await self.request(command)
        if not self._accepted(reply):
            raise OperationError(f"{self.name}: {what} failed ({reply.hex() or 'empty'})")

    async def set_key_sound(self, on: bool) -> None:
        """Key / prompt sound (``sbVoiceTouch`` in the app's settings)."""
        await self._write(f"570F540301{1 if on else 2:02X}", "key sound")
        self.merge({"sound": on})

    async def sync_time(self) -> None:
        """Set the light's clock (local UTC offset in hours + 12, Unix seconds), as
        the app does on connect; the sleep timer is an end time on that clock."""
        now = time.time()
        offset = round(time.localtime(now).tm_gmtoff / 3600) + 12
        await self._write(f"{TIME_SYNC}{offset:02X}{int(now):016X}", "time sync")

    async def set_off_timer(self, minutes: int, turn_on: bool = False) -> None:
        """Sleep timer: after ``minutes`` turn the light off (or on); 0 cancels it
        (end time 0, as the app's delete button). The light's clock is set first.
        Not tested on a device (?)."""
        if not 0 <= minutes <= TIMER_MAX_MINUTES:
            raise ValueError(f"timer must be 0-{TIMER_MAX_MINUTES} minutes")
        await self.sync_time()
        end = int(time.time()) + minutes * 60 if minutes else 0
        await self._write(f"570F54020401{end:08X}{1 if turn_on else 2:02X}", "timer")
        self.merge({"off_timer": minutes, "timer_turn_on": turn_on})

    async def set_power_on_state(self, state: str) -> None:
        """Behaviour after a power cut (``570F540302``). The frames exist in the app,
        but its 10.12 ceiling settings page does not offer them (?)."""
        code = next((k for k, v in POWER_ON_STATES.items() if v == state), None)
        if code is None:
            raise ValueError(f"unknown power-on state {state}")
        await self._write(f"570F540302{code:02X}", "power-on state")
        self.merge({"power_on_state": state})

    # --- operations ----------------------------------------------------------------

    def _frame(self, status: int, light_type: int, brightness: int, kelvin: int) -> str:
        return f"{HEADER}{status:02X}{light_type:02X}{CHANNEL_APP:02X}{brightness:02X}{kelvin:04X}"

    async def _send(self, command: str, assumed: dict[str, Any]) -> bool:
        """Send ``command``; keep ``assumed`` when accepted (as the app does), else
        read the status to learn what the light really did."""
        accepted = self._accepted(await self.request(command))
        if accepted:
            self.merge(assumed)
        else:
            await self.update()
        return accepted

    async def turn_on(self) -> bool:
        return await self._send(self.turn_on_command, {"isOn": True})

    async def turn_off(self) -> bool:
        return await self._send(self.turn_off_command, {"isOn": False})

    async def set_daylight(self, brightness: int, color_temp: int) -> bool:
        """Daylight (type 00) with this brightness and colour temperature: what the
        app's sliders and scenes send. It also leaves the night light (?)."""
        _validate_brightness(brightness)
        _validate_color_temp(color_temp)
        return await self._send(
            self._frame(0x01, CeilingLightColorMode.COLOR_TEMP.value, brightness, color_temp),
            {"isOn": True, "color_mode": CeilingLightColorMode.COLOR_TEMP.value,
             "brightness": brightness, "cw": color_temp},
        )

    async def set_brightness(self, brightness: int) -> bool:
        """Brightness in daylight, keeping the last colour temperature."""
        _validate_brightness(brightness)
        return await self.set_daylight(brightness, self._day_color_temp())

    async def set_color_temp(self, brightness: int, color_temp: int) -> bool:
        return await self.set_daylight(brightness, color_temp)

    async def set_night_light(self, is_on: bool) -> bool:
        """Night light on, or back to the last daylight brightness and colour
        temperature. The night frame always carries brightness 20 like the app's;
        no other brightness is offered, as the app has none (?)."""
        if is_on:
            return await self._send(
                self._frame(0x01, CeilingLightColorMode.NIGHT.value, NIGHT_BRIGHTNESS,
                            self._day_color_temp()),
                {"isOn": True, "color_mode": CeilingLightColorMode.NIGHT.value},
            )
        return await self.set_daylight(self._day_brightness(), self._day_color_temp())
