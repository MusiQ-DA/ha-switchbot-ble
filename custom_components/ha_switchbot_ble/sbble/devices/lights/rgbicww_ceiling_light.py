"""RGBICWW Ceiling Light (W1162000): a white main light and an RGBIC colour ring.

docs/ceiling-lights.md section 3 (the app's JS codec ``woCeilingLight2.js``,
app 10.12; no device tested). Always encrypted. The colour ring is the RGBIC
strip protocol (:class:`RgbicLightBase`: colour, brightness, effects, effect
speed, effect read-back); the white light has its own commands:

- ``570F490101 {flag << 7 | ring << 2 | white}``: each part 0 keep, 1 on,
  2 off; the flag is 1 in every app call, its meaning is not known (?)
- ``570F490109 {bri}`` white brightness, ``570F490110 {K}`` white colour
  temperature, ``570F490111 {bri} {K}`` both
- ``5701{01|02}`` the whole light on / off

This device's own data keys: ``isOn`` / ``brightness`` / ``color_mode`` / RGB /
``effect`` are the ring's (as on the strips), ``main_isOn`` /
``main_brightness`` / ``cw`` the white light's. Like the app, a command keeps
the state it sent instead of reading the status; only a reply that is not
accepted is followed by a status read.
"""

from __future__ import annotations

import time
from typing import Any

from ...core.advertisement import device
from ...core.const import Model
from ...core.errors import OperationError
from .light_base import (
    MAX_TEMP,
    MIN_TEMP,
    POWER_ON_STATES,
    ColorMode,
    _validate_brightness,
    _validate_color_temp,
    _validate_rgb,
)
from .rgbic_base import EFFECT_PARAMS, RgbicLightBase
from .strip_base import POWER_LOSS, StripLightColorMode, strip_parser

HEADER = "570F4901"
KEEP, ON, OFF = 0, 1, 2
CONTROL_FLAG = 1  # bit 7 of the part mask: 1 in every app call (?)
_ring_parser = strip_parser(cw_at=10)


def parse_rgbicww_ceiling(service: bytes | None, mfr: bytes | None) -> dict[str, Any]:
    """Rule group ``ceilingLight2``: ``mfr[7]`` ring on / brightness, ``[8]`` timer
    (bit 7) and ring mode (bits 0-3), ``[10..11]`` white K, ``[13]`` white on /
    brightness. Each value needs only its own bytes."""
    if not (data := _ring_parser(service, mfr)):
        return {}
    assert mfr is not None
    if not MIN_TEMP <= data.get("cw", MIN_TEMP) <= MAX_TEMP:
        del data["cw"]  # not a colour temperature the light can have
    if len(mfr) >= 14:
        data |= {"main_isOn": bool(mfr[13] & 0x80), "main_brightness": mfr[13] & 0x7F}
    return data


def accepted(status: int) -> bool:
    """01, 06, 0C, 0E and 80-FE: the JS codec takes 01 / 06 / 0E, the app's
    native actions 01 / 06 / 0C / 80-FE; both are accepted here (?)."""
    return status in (0x01, 0x06, 0x0C, 0x0E) or (status & 0x80 and status != 0xFF)


@device("RGBICWW Ceiling Light", b"\x00\x11\xbb\x10", b"\x01\x11\xbb\x10")
class RgbicwwCeilingLight(RgbicLightBase):
    model = Model.RGBICWW_CEILING_LIGHT
    parse = staticmethod(parse_rgbicww_ceiling)
    # the ring: RGB and effects; the white light is a second entity
    color_modes = frozenset({ColorMode.RGB})
    turn_on_command = f"{HEADER}01{CONTROL_FLAG << 7 | ON << 2:02X}"
    turn_off_command = f"{HEADER}01{CONTROL_FLAG << 7 | OFF << 2:02X}"
    rgb_command = f"{HEADER}12{{}}00FF"
    color_temp_command = ""
    # no music mode in the codec; no set command is known to answer with the status
    has_music = False
    status_replies = frozenset()

    def _accepted(self, reply: bytes) -> bool:
        if not reply:
            raise OperationError(f"{self.name}: no reply")
        return bool(accepted(reply[0]))

    # --- state ------------------------------------------------------------------------

    @property
    def color_temp(self) -> int | None:
        return None  # the ring has no white; see :attr:`main_color_temp`

    @property
    def main_on(self) -> bool | None:
        return self.data.get("main_isOn")

    @property
    def main_brightness(self) -> int:
        return self.data.get("main_brightness") or 0

    @property
    def main_color_temp(self) -> int | None:
        kelvin = self.data.get("cw")
        return kelvin if kelvin and self.min_temp <= kelvin <= self.max_temp else None

    def parse_status(self, data: bytes) -> dict[str, Any]:
        """``570F4A01``: [1] bit 7 ring on, [2] ring brightness, [3..5] RGB, [6] bit 7
        white on, bits 0-6 white brightness, [7..8] white K, [10] ring mode."""
        self._state.update(r=data[3], g=data[4], b=data[5])
        status: dict[str, Any] = {
            "isOn": bool(data[1] & 0x80),
            "brightness": data[2],
            "r": data[3],
            "g": data[4],
            "b": data[5],
            "main_isOn": bool(data[6] & 0x80),
            "main_brightness": data[6] & 0x7F,
            "color_mode": data[10] & 0x0F,
        }
        if self.min_temp <= (kelvin := int.from_bytes(data[7:9], "big")) <= self.max_temp:
            status["cw"] = kelvin
        return status

    # --- reading -------------------------------------------------------------------------

    async def read_settings(self) -> dict[str, Any]:
        """Firmware, power-loss behaviour and effect speed. The sleep timer
        (``570F4905`` / ``570F4A05``) is left out: its action codes come from the
        app's control page, which is not in the APK."""
        await self.read_firmware()
        if (reply := await self._read(POWER_LOSS, 2)) is not None:
            self.merge({"power_on_state": POWER_ON_STATES.get(reply[1])})
        if (params := await self._read(EFFECT_PARAMS, 5)) is not None:
            self.merge({"effect_speed": params[3]})
        return self.data

    # --- operations ----------------------------------------------------------------------

    async def _send(self, command: str, assumed: dict[str, Any]) -> bool:
        reply = await self.request(command)
        if accepted_ := self._accepted(reply):
            self._last_full_update = time.monotonic()
            self.merge(assumed)
        else:
            await self.update()
        return accepted_

    async def set_parts(self, white: bool | None = None, ring: bool | None = None) -> bool:
        """Switch the white light and / or the ring; None keeps a part as it is."""
        def code(on: bool | None) -> int:
            return KEEP if on is None else ON if on else OFF

        assumed: dict[str, Any] = {}
        if white is not None:
            assumed["main_isOn"] = white
        if ring is not None:
            assumed["isOn"] = ring
        mask = CONTROL_FLAG << 7 | code(ring) << 2 | code(white)
        return await self._send(f"{HEADER}01{mask:02X}", assumed)

    async def turn_on(self) -> bool:
        """The ring on (the ring is this device's light entity)."""
        return await self.set_parts(ring=True)

    async def turn_off(self) -> bool:
        return await self.set_parts(ring=False)

    async def set_power(self, on: bool) -> bool:
        """The whole light (``5701``); which parts come on is the light's choice (?),
        so the status is read afterwards."""
        accepted_ = self._accepted(await self.request(f"5701{ON if on else OFF:02X}"))
        await self.update()
        return accepted_

    # ring ------------------------------------------------------------------------------

    async def set_brightness(self, brightness: int) -> bool:
        """Ring brightness; assumed to switch the ring on, as on the strips (?)."""
        _validate_brightness(brightness)
        return await self._send(f"{HEADER}14{brightness:02X}",
                                {"isOn": True, "brightness": brightness})

    async def set_rgb(self, brightness: int, r: int, g: int, b: int) -> bool:
        _validate_brightness(brightness)
        _validate_rgb(r, g, b)
        self._state.update(r=r, g=g, b=b)
        return await self._send(
            self.rgb_command.format(f"{brightness:02X}{r:02X}{g:02X}{b:02X}"),
            {"isOn": True, "brightness": brightness, "r": r, "g": g, "b": b,
             "color_mode": StripLightColorMode.RGB.value})

    async def set_color_temp(self, brightness: int, color_temp: int) -> bool:
        raise OperationError(f"{self.model}: the ring has no colour temperature")

    # white -----------------------------------------------------------------------------

    async def set_main_brightness(self, brightness: int) -> bool:
        """White brightness; assumed to switch the white light on (?)."""
        _validate_brightness(brightness)
        return await self._send(f"{HEADER}09{brightness:02X}",
                                {"main_isOn": True, "main_brightness": brightness})

    async def set_main_color_temp(self, color_temp: int) -> bool:
        _validate_color_temp(color_temp)
        return await self._send(f"{HEADER}10{color_temp:04X}",
                                {"main_isOn": True, "cw": color_temp})

    async def set_main(self, brightness: int, color_temp: int) -> bool:
        _validate_brightness(brightness)
        _validate_color_temp(color_temp)
        return await self._send(f"{HEADER}11{brightness:02X}{color_temp:04X}",
                                {"main_isOn": True, "main_brightness": brightness,
                                 "cw": color_temp})
