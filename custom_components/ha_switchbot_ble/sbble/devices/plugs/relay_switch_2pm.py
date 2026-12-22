"""Relay Switch 2PM: two metered relays, or the two directions of a roller motor.

Channel mode: data per channel under keys 1 and 2. Roller mode (relay mode 4 of
channel 1, chosen in the app): a cover, all data at the top level. The two
relays must not be switched one by one then, they are the motor's directions.

Advertisement (manufacturer data): mfr[7] bits 7 / 6 relay 1 / 2 on, bits 3 / 2
overload of channel 2 / 1, bit 1 overheating; mfr[9] mode of channel 1 / 2 (low
/ high half). Roller mode: mfr[8] bit 6 calibrated, bits 4-5 = 1 jammed, bits
2-3 motion; mfr[14] position, 0 open ... 100 closed.

Roller frames (docs/plugs-relays.md, "Roller mode"):

* ``570f700d00`` stop, ``04 <position> 01`` move to, ``05`` / ``06`` up / down
* ``570f710d00`` -> [1] bit 7 calibrated, bits 5-6 motion, bits 3-4 result of
  the calibration, [2] position
* ``570f700a 00 <invert> <end>`` wall buttons swapped, up / down swapped;
  ``570f710a`` -> ``st invert end``
* ``570f700e <time u16> <power u16> <obstacle u16>`` limits, ``570f710e`` read;
  obstacle: bit 15 detect, bit 14 reverse (else stop), bits 0-13 W
* ``570f7013 00|01`` wall switch latching / momentary, ``570f7113`` read;
  firmware that knows it also has the manual calibration
"""

from __future__ import annotations

from typing import Any

from ...core.advertisement import device
from ...core.const import Model
from ...core.device import code_of
from ...core.errors import OperationError
from ..covers.cover_base import CLOSING, OPENING, STOPPED, CoverBase, clamp
from .relay_base import (
    CONTROL,
    OVERHEATING,
    OVERLOAD_1,
    OVERLOAD_2,
    READ_STATE,
    RELAY_MODES,
    SWITCH1_ON,
    SWITCH2_ON,
    RelaySwitchBase,
    zero_when_off,
)

# channel -> (on, off); the other relay keeps its state
SWITCH = {1: (f"{CONTROL}010d01", f"{CONTROL}010c01"),
          2: (f"{CONTROL}010701", f"{CONTROL}010301")}
ON_BITS = {1: SWITCH1_ON, 2: SWITCH2_ON}
OVERLOAD_BITS = {1: OVERLOAD_1, 2: OVERLOAD_2}

ROLLER_MODE = 4
ROLLER = f"{CONTROL}0d"
READ_ROLLER = "570f710d00"
ROLLER_METER = 0xFF
SET_DIRECTION = f"{CONTROL}0a00"
READ_DIRECTION = "570f710a"
SET_LIMITS = f"{CONTROL}0e"
READ_LIMITS = "570f710e"
SET_WALL_SWITCH = f"{CONTROL}13"
READ_WALL_SWITCH = "570f7113"

MOTION = {0: STOPPED, 1: OPENING, 2: CLOSING}
CALIBRATION_RESULTS = {0: "running", 1: "done", 2: "timeout", 3: "failed"}
WALL_SWITCH_TYPES = {0: "latching", 1: "momentary"}
OBSTACLE_ACTIONS = {0: "stop", 1: "reverse"}
DETECT, REVERSE, THRESHOLD = 0x8000, 0x4000, 0x3FFF
JAMMED = 1


def _channel(bits: int, modes: int, channel: int) -> dict[str, Any]:
    """One relay of a state byte and a mode byte."""
    mode = modes & 0x0F if channel == 1 else modes >> 4
    return {
        "switchMode": True,
        "isOn": bool(bits & ON_BITS[channel]),
        "overload": bool(bits & OVERLOAD_BITS[channel]),
        "relay_mode": RELAY_MODES.get(mode),
    }


def _roller(calibrated: bool, motion: int, position: int) -> dict[str, Any]:
    data: dict[str, Any] = {"calibration": calibrated, "motion": MOTION.get(motion, STOPPED)}
    if calibrated:  # without a calibration the position means nothing
        data["position"] = 100 - clamp(position)
    return data


def parse_relay_2pm(service: bytes | None, mfr: bytes | None) -> dict[Any, Any]:
    if mfr is None or len(mfr) < 10:
        return {}
    data: dict[Any, Any] = {
        "sequence_number": mfr[6],
        "overheating": bool(mfr[7] & OVERHEATING),
        "roller_mode": mfr[9] & 0x0F == ROLLER_MODE,
    }
    if not data["roller_mode"]:
        return data | {ch: _channel(mfr[7], mfr[9], ch) for ch in (1, 2)}
    if len(mfr) > 14:
        data |= _roller(bool(mfr[8] & 0x40), mfr[8] >> 2 & 0x03, mfr[14])
    return data | {
        "overload": bool(mfr[7] & (OVERLOAD_1 | OVERLOAD_2)),
        "stuck": mfr[8] >> 4 & 0x03 == JAMMED,
    }


AUTO_CALIBRATION = {
    "start_auto": (f"{ROLLER}01",),
    "more_time": (),  # composed from the limits read
    "set_end": (),  # composed from the direction read
    "exit": (f"{ROLLER}03",),
}
MANUAL_CALIBRATION = {
    "start_manual": (f"{ROLLER}08",),
    "jog_up": (),  # up or down frame, by the direction read
    "jog_down": (),
    "pause": (f"{ROLLER}00",),
    "swap_direction": (),
    "set_open": (f"{ROLLER}10",),
    "start_closing": (f"{ROLLER}11",),
    "set_closed": (f"{ROLLER}12",),
    "start_opening": (f"{ROLLER}13",),
    "confirm_open": (f"{ROLLER}14",),
    "swap_wall_buttons": (),
}


@device("Relay Switch 2PM", "=", b"\x1d")
class RelaySwitch2PM(RelaySwitchBase, CoverBase):
    model = Model.RELAY_SWITCH_2PM
    parse = staticmethod(parse_relay_2pm)
    metering = True
    channels = (1, 2)
    sync_clock_on_connect = False

    @property
    def roller_mode(self) -> bool:
        return bool(self.data.get("roller_mode"))

    # --- channels ----------------------------------------------------------------------------

    def get_parsed_data(self, channel: int) -> dict[str, Any]:
        """The data of one channel (1 or 2)."""
        return self.data.get(channel, {})

    def _channel_data(self, channel: int) -> dict[str, Any]:
        return self.get_parsed_data(channel)

    def _merge_channel(self, channel: int, values: dict[str, Any]) -> None:
        self.merge({channel: values})

    def is_on(self, channel: int) -> bool | None:  # type: ignore[override]
        return self.get_parsed_data(channel).get("isOn")

    def switch_mode(self, channel: int) -> bool | None:  # type: ignore[override]
        return self.get_parsed_data(channel).get("switchMode")

    async def turn_on(self, channel: int) -> None:  # type: ignore[override]
        await self._operate(SWITCH[channel][0])

    async def turn_off(self, channel: int) -> None:  # type: ignore[override]
        await self._operate(SWITCH[channel][1])

    # --- reading -------------------------------------------------------------------------------

    def _with_meter(self, data: dict[Any, Any]) -> dict[Any, Any]:
        if data.get("roller_mode"):
            return super()._with_meter(data)
        return data | {ch: super(RelaySwitch2PM, self)._with_meter(data[ch])
                       for ch in (1, 2) if ch in data}

    async def read_basic_info(self) -> dict[Any, Any]:
        if (raw := await self._read(READ_STATE, 17)) is None:
            return {}
        info: dict[Any, Any] = {
            "sequence_number": raw[1],
            "overheating": bool(raw[2] & OVERHEATING),
            "roller_mode": raw[8] & 0x0F == ROLLER_MODE,
            "firmware": raw[16] / 10.0,
        }
        if info["roller_mode"]:
            info |= _roller(bool(raw[3] & 0x40), raw[10] & 0x03, raw[9] >> 1)
            info |= {"isOn": bool(raw[2] & (SWITCH1_ON | SWITCH2_ON)),
                     "overload": bool(raw[2] & (OVERLOAD_1 | OVERLOAD_2))}
            if (meter := await self._read_meter(ROLLER_METER, 4)) is not None:
                info = zero_when_off(info | meter)
            return info
        for channel in (1, 2):
            if (meter := await self._read_meter(channel - 1)) is None:
                return {}
            info[channel] = zero_when_off(_channel(raw[2], raw[8], channel) | meter)
        return info

    async def read_settings(self) -> None:
        if not self.roller_mode:
            await super().read_settings()
            return
        wall = await self._read_setting(READ_WALL_SWITCH, "reading wall switch type")
        if wall is not None:
            self.merge({"wall_switch_type": WALL_SWITCH_TYPES.get(wall[1])})
        limits = await self._read_setting(READ_LIMITS, "reading limits", 7)
        if limits is not None:
            self._merge_obstacle(int.from_bytes(limits[5:7], "big"))

    # --- roller mode: moves ------------------------------------------------------------------------

    async def _read_direction(self) -> tuple[int, int]:
        """(wall buttons swapped, up / down swapped)."""
        reply = await self.command(READ_DIRECTION, "reading direction", min_length=3)
        return reply[1], reply[2]

    async def _set_direction(self, invert: int, end: int) -> None:
        """Written and read back, as the app does: a wrong one moves the shade the wrong way."""
        await self.command(f"{SET_DIRECTION}{invert:02x}{end:02x}", "setting direction")
        if await self._read_direction() != (invert, end):
            raise OperationError(f"{self.name}: the device did not take the direction")

    async def _run_frame(self, up: bool) -> str:
        _, swapped = await self._read_direction()
        return f"{ROLLER}{5 if up != bool(swapped) else 6:02x}"

    async def _run(self, up: bool) -> None:
        if self.data.get("calibration"):
            await self.set_position(100 if up else 0)
        else:  # runs until its limit switch or a stop
            await self._move(await self._run_frame(up), None)

    async def open(self) -> None:
        await self._run(True)

    async def close(self) -> None:
        await self._run(False)

    async def set_position(self, position: int) -> None:
        await self._move(f"{ROLLER}04{self._adjust(position):02x}01", position)

    async def stop(self) -> None:
        await self._stop(f"{ROLLER}00")

    async def read_motion(self) -> bool:
        reply = await self.command(READ_ROLLER, "reading roller state", min_length=3)
        state = _roller(bool(reply[1] & 0x80), reply[1] >> 5 & 0x03, reply[2])
        state["calibration_result"] = CALIBRATION_RESULTS[reply[1] >> 3 & 0x03]
        self.merge(state, notify=False)
        self._set_motion(state["motion"])
        return state["motion"] != STOPPED

    # --- roller mode: settings -----------------------------------------------------------------------

    def _merge_obstacle(self, value: int) -> None:
        self.merge({
            "obstacle_detection": bool(value & DETECT),
            "obstacle_action": OBSTACLE_ACTIONS[int(bool(value & REVERSE))],
            "obstacle_power": value & THRESHOLD,
        })

    async def _limits(self) -> list[int]:
        """[time limit s, power, obstacle word]."""
        reply = await self.command(READ_LIMITS, "reading limits", min_length=7)
        return [int.from_bytes(reply[at : at + 2], "big") for at in (1, 3, 5)]

    async def _set_limits(self, limits: list[int]) -> None:
        await self.command(SET_LIMITS + "".join(f"{v:04x}" for v in limits), "setting limits")
        self._merge_obstacle(limits[2])

    async def _set_obstacle(self, mask: int, bits: int) -> None:
        """Change ``mask`` of the obstacle word; the other limits go back as read."""
        *others, word = await self._limits()
        await self._set_limits([*others, word & ~mask | bits])

    async def set_obstacle_detection(self, enabled: bool) -> None:
        await self._set_obstacle(DETECT, DETECT if enabled else 0)

    async def set_obstacle_action(self, action: str) -> None:
        await self._set_obstacle(REVERSE, REVERSE if code_of(OBSTACLE_ACTIONS, action) else 0)

    async def set_obstacle_power(self, watts: float) -> None:
        await self._set_obstacle(THRESHOLD, int(watts))

    async def set_wall_switch_type(self, kind: str) -> None:
        code = code_of(WALL_SWITCH_TYPES, kind)
        await self.command(f"{SET_WALL_SWITCH}{code:02x}", "setting wall switch type")
        self.merge({"wall_switch_type": kind})

    # --- roller mode: calibration ----------------------------------------------------------------------

    calibration_values = {"set_end": (0, 1)}

    @property
    def calibration_steps(self) -> dict[str, tuple[str, ...]]:  # type: ignore[override]
        if not self.roller_mode:
            return {}
        manual = MANUAL_CALIBRATION if self.data.get("wall_switch_type") else {}
        return AUTO_CALIBRATION | manual

    def calibration_abort_frames(self) -> tuple[str, ...]:
        return (f"{ROLLER}00", f"{ROLLER}03")

    async def calibration_command(self, step: str, value: int | None = None) -> None:
        if step == "start_auto":  # not the result of the last run
            self.merge({"calibration_result": "running"})
        await super().calibration_command(step, value)
        if step == "more_time":
            time_limit, *others = await self._limits()
            await self._set_limits([min(time_limit * 2, 0xFFFF), *others])
        elif step == "set_end":  # where the shade stands after the automatic run
            if value not in self.calibration_values[step]:
                raise ValueError(f"set_end needs 0 or 1, got {value!r}")
            invert, _ = await self._read_direction()
            await self._set_direction(invert, value)
        elif step in ("jog_up", "jog_down"):
            if await self.read_motion():
                await self._send(f"{ROLLER}00", "calibration stop", retry=0)
            frame = await self._run_frame(step == "jog_up")
            await self._send(frame, f"calibration {step}", retry=0)
        elif step == "swap_direction":
            invert, end = await self._read_direction()
            await self._set_direction(invert, 1 - end)
        elif step == "swap_wall_buttons":
            invert, end = await self._read_direction()
            await self._set_direction(1 - invert, end)
