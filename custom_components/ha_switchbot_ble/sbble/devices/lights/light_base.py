"""What every light shares: on / off, brightness, colour, effects, state reads.

Each light family sets the command templates (``{}`` = hex arguments), the
state read (``basic_info_commands``: version, then state) and its colour modes.
The sequence number in the advertisement changes with every change of state;
the light then reads its full state, like the app.
"""

from __future__ import annotations

from enum import Enum
import logging
import time
from typing import Any, ClassVar

from ...core.device import Device
from ...core.errors import OperationError

_LOGGER = logging.getLogger(__name__)

MIN_TEMP = 2700
MAX_TEMP = 6500

# power-loss behaviour, named like the plugs' power-on state (same translation)
POWER_ON_STATES = {0: "last_state", 1: "on", 2: "off"}
# fade lengths of the app's sleep timer page, seconds (strips and bulb)
TIMER_FADES = (0, 5, 15, 30, 60, 300, 600, 900, 1800, 2700, 3600)
TIMER_MAX_MINUTES = 24 * 60


class ColorMode(Enum):
    """Colour mode as the integration sees it (the devices have their own codes)."""

    OFF = 0
    COLOR_TEMP = 1
    RGB = 2
    EFFECT = 3
    BRIGHTNESS = 4


def parse_strip(service: bytes | None, mfr: bytes | None) -> dict[str, Any]:
    """Light strip layout, shared by most lights."""
    if mfr is None or len(mfr) < 9:
        return {}
    return {
        "sequence_number": mfr[6],
        "isOn": bool(mfr[7] & 0x80),
        "brightness": mfr[7] & 0x7F,
        "color_mode": mfr[8] & 0x0F,
    }


def _validate_brightness(brightness: int) -> None:
    if not 0 <= brightness <= 100:
        raise ValueError("Brightness must be between 0 and 100")


def _validate_rgb(r: int, g: int, b: int) -> None:
    for name, value in (("r", r), ("g", g), ("b", b)):
        if not 0 <= value <= 255:
            raise ValueError(f"{name} must be between 0 and 255")


def _validate_color_temp(color_temp: int) -> None:
    if not MIN_TEMP <= color_temp <= MAX_TEMP:
        raise ValueError(f"Color Temp must be between {MIN_TEMP} and {MAX_TEMP}")


class LightBase(Device):
    """A SwitchBot light."""

    refresh_on_sequence = True

    turn_on_command: ClassVar[str | None] = None
    turn_off_command: ClassVar[str | None] = None
    brightness_command: ClassVar[str] = ""  # {brightness}
    color_temp_command: ClassVar[str] = ""  # {brightness}{kelvin:04X}
    rgb_command: ClassVar[str] = ""  # {brightness}{r}{g}{b}
    basic_info_commands: ClassVar[tuple[str, ...]] = ()
    effects: ClassVar[dict[str, list[str]]] = {}
    color_modes: ClassVar[frozenset[ColorMode]] = frozenset()

    def __init__(self, *args: Any, **kwargs: Any) -> None:
        super().__init__(*args, **kwargs)
        # values read over the connection that advertisements do not carry
        self._state: dict[str, Any] = {}

    # --- state -----------------------------------------------------------------------------

    @property
    def on(self) -> bool | None:
        return self.is_on()

    def is_on(self) -> bool | None:
        return self.data.get("isOn")

    @property
    def brightness(self) -> int:
        return self.data.get("brightness") or 0

    @property
    def rgb(self) -> tuple[int, int, int] | None:
        if not all(k in self._state for k in "rgb"):
            return None
        return self._state["r"], self._state["g"], self._state["b"]

    @property
    def color_temp(self) -> int | None:
        return self._state.get("cw") or self.min_temp

    @property
    def color_mode(self) -> ColorMode:
        raise NotImplementedError

    @property
    def min_temp(self) -> int:
        return MIN_TEMP

    @property
    def max_temp(self) -> int:
        return MAX_TEMP

    def effect_keys(self) -> list[str]:
        """Effect names, in the app's order."""
        return list(self.effects)

    @property
    def get_effect_list(self) -> list[str] | None:
        return self.effect_keys() or None

    def get_effect(self) -> str | None:
        return self.data.get("effect")

    # --- reading -------------------------------------------------------------------------------

    async def update(self) -> None:
        if (info := await self.get_basic_info()) is not None:
            self._last_full_update = time.monotonic()
            self.merge(info)

    async def _read_all(self) -> list[bytes] | None:
        """Every ``basic_info_commands`` reply; None when one is not accepted."""
        replies = []
        for command in self.basic_info_commands:
            reply = await self.request(command)
            if not self._accepted(reply):
                return None
            replies.append(reply)
        return replies

    async def get_basic_info(self) -> dict[str, Any] | None:
        """State and firmware (``basic_info_commands``: version, then state)."""
        if not (replies := await self._read_all()):
            return None
        return self.parse_state(replies[0], replies[1])

    def parse_state(self, version: bytes, data: bytes) -> dict[str, Any]:
        raise NotImplementedError

    def _accepted(self, reply: bytes) -> bool:
        if not reply:
            raise OperationError(f"{self.name}: no reply")
        return reply[0] == 0x01

    # --- operations ------------------------------------------------------------------------------

    async def _operate(self, command: str | None) -> bool:
        """Send ``command``, then read the state (as the app does)."""
        if not command:
            raise OperationError(f"{self.model} does not support this")
        accepted = self._accepted(await self.request(command))
        await self.update()
        return accepted

    async def turn_on(self) -> bool:
        return await self._operate(self.turn_on_command)

    async def turn_off(self) -> bool:
        return await self._operate(self.turn_off_command)

    async def set_brightness(self, brightness: int) -> bool:
        _validate_brightness(brightness)
        return await self._operate(self.brightness_command and
                                   self.brightness_command.format(f"{brightness:02X}"))

    async def set_color_temp(self, brightness: int, color_temp: int) -> bool:
        _validate_brightness(brightness)
        _validate_color_temp(color_temp)
        return await self._operate(self.color_temp_command and
                                   self.color_temp_command.format(
                                       f"{brightness:02X}{color_temp:04X}"))

    async def set_rgb(self, brightness: int, r: int, g: int, b: int) -> bool:
        _validate_brightness(brightness)
        _validate_rgb(r, g, b)
        return await self._operate(self.rgb_command and
                                   self.rgb_command.format(f"{brightness:02X}{r:02X}{g:02X}{b:02X}"))

    def effect_frames(self, effect: str, brightness: int | None) -> list[str] | None:
        """The frames that start ``effect``; None when the model has no such effect."""
        return self.effects.get(effect.lower())

    async def set_effect(self, effect: str, brightness: int | None = None) -> bool:
        """Play a built-in effect: several commands, any accepted one counts.

        ``brightness`` (0-100) is the brightness asked for with the effect; models
        whose effect frames carry no brightness ignore it.
        """
        if brightness is not None:
            _validate_brightness(brightness)
        if not (commands := self.effect_frames(effect, brightness)):
            raise OperationError(f"Effect {effect} not supported")
        accepted = False
        for command in commands:
            accepted |= self._accepted(await self.request(command))
        if accepted:
            self.merge({"effect": effect})
        await self.update()
        return accepted


class LightSettings:
    """Power-loss behaviour and sleep timer with fade: one layout for the strips
    (write ``570F49``, read ``570F4A``) and the Color Bulb (``570F47`` /
    ``570F48``). Mixed into a :class:`LightBase`.

    - power loss: read ``{read}02`` -> ``[1]``; write ``{write}02 {0|1|2}``;
    - timer: read ``{read}05`` -> ``[6..9]`` value, ``[10]`` 1 turn on, ``[12..13]``
      fade s (only when the reply is > 13 bytes); write
      ``{write}05 {value 4 B} {01 on | 00 off} {fade > 0} {fade s 2 B}``, value 0
      deletes the timer.
    """

    write_prefix: ClassVar[str]
    read_prefix: ClassVar[str]
    # the value is the end time (Unix s) rather than a duration (?) for others
    timer_end_time: ClassVar[bool] = True

    # provided by LightBase / Device
    data: dict[str, Any]
    name: str
    request: Any
    merge: Any
    _accepted: Any

    async def _read(self, command: str, min_length: int) -> bytes | None:
        reply = await self.request(command)
        return reply if self._accepted(reply) and len(reply) >= min_length else None

    async def _write(self, command: str, what: str) -> bytes:
        reply = await self.request(command)
        if not self._accepted(reply):
            raise OperationError(f"{self.name}: {what} failed ({reply.hex() or 'empty'})")
        return reply

    async def read_power_loss_and_timer(self) -> None:
        """Both reads; one the light does not answer is skipped (no entity)."""
        if (reply := await self._read(f"{self.read_prefix}02", 2)) is not None:
            self.merge({"power_on_state": POWER_ON_STATES.get(reply[1])})
        if (reply := await self._read(f"{self.read_prefix}05", 11)) is not None:
            self.merge(self._parse_timer(reply))

    def _parse_timer(self, reply: bytes) -> dict[str, Any]:
        """End time (past = none) or the timer length in s; fade only when the
        reply is > 13 bytes."""
        value = int.from_bytes(reply[6:10], "big")
        seconds = max(0, value - int(time.time())) if self.timer_end_time else value
        fade = self.data.get("timer_fade", "0")
        if len(reply) > 13 and (value := int.from_bytes(reply[12:14], "big")) in TIMER_FADES:
            fade = str(value)
        return {"off_timer": -(-seconds // 60), "timer_fade": fade}

    async def set_power_on_state(self, state: str) -> None:
        """Behaviour after a power cut: ``last_state``, ``on`` or ``off``."""
        code = next((k for k, v in POWER_ON_STATES.items() if v == state), None)
        if code is None:
            raise ValueError(f"unknown power-on state {state}")
        await self._write(f"{self.write_prefix}02{code:02X}", "power-on state")
        self.merge({"power_on_state": state})

    async def set_off_timer(self, minutes: int, fade: int | None = None,
                            turn_on: bool = False) -> None:
        """Sleep timer: after ``minutes`` turn off (or on); 0 cancels. ``fade`` in
        seconds, one of :data:`TIMER_FADES` (default: the stored choice)."""
        if not 0 <= minutes <= TIMER_MAX_MINUTES:
            raise ValueError(f"timer must be 0-{TIMER_MAX_MINUTES} minutes")
        fade = int(self.data.get("timer_fade") or 0) if fade is None else fade
        if fade not in TIMER_FADES:
            raise ValueError(f"fade must be one of {TIMER_FADES}")
        seconds = minutes * 60
        value = int(time.time()) + seconds if self.timer_end_time and seconds else seconds
        await self._write(f"{self.write_prefix}05{value:08X}{int(turn_on):02X}"
                          f"{int(fade > 0):02X}{fade:04X}", "timer")
        self.merge({"off_timer": minutes, "timer_running": bool(minutes)})

    async def set_timer_fade(self, fade: str) -> None:
        """Fade of the next timer (kept here, sent with :meth:`set_off_timer`)."""
        if int(fade) not in TIMER_FADES:
            raise ValueError(f"fade must be one of {TIMER_FADES}")
        self.merge({"timer_fade": fade})
