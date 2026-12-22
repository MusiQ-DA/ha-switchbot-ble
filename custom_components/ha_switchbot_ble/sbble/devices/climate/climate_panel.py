"""Climate Panel (W1111000): temperature, humidity, motion, light, two buttons.

Advertisement (manufacturer data after the MAC): battery, climate with the
temperature / humidity alarms (as the meters), PIR, light level and the ON / OFF
button key states. A key state byte is bits 7-5 press mode (0 power-on, 1 single,
2 double, 3 long) and bits 4-0 a 1-30 counter; the raw byte changes with every
press (0 = power-on state).

Settings from the app 10.12, not tried on a real panel (docs/climate-panel.md). Every
command is encrypted; without the key the panel works from its advertisements:

* ``5702``    [4] motion byte, [7] key sound, [12] backlight
* ``5703`` + motion, mode, beep, key sound, unit, backlight; ``FF`` keeps a value
"""

from __future__ import annotations

from typing import Any, ClassVar

from ...core.advertisement import device
from ...core.const import Model
from ...core.device import BASIC_INFO, Device, code_of
from ..optional_encryption import OptionallyEncryptedDevice
from ..sensors.motion_sensor import DETECTION_DISTANCES
from ..sensors.thermo_hygrometer_base import AlarmSignal, climate_alerts

SET_BASIC = "5703"
MOTION, KEY_SOUND, BACKLIGHT = 0, 3, 5  # positions in 5703
# of the motion byte: bit 1 test mode, bits 2-3 distance, bits 5-6 a light-sensor
# calibration request; a write must not start the test mode or a calibration
MOTION_KEPT_BITS = 0x91

PRESS_TYPES = {1: "single", 2: "double", 3: "long"}


def press_type(keystate: int) -> str | None:
    """How the button was pressed, from its key state byte."""
    return PRESS_TYPES.get(keystate >> 5)


def parse_climate_panel(service: bytes | None, mfr: bytes | None) -> dict[str, Any]:
    if mfr is None or len(mfr) < 16:
        return {}
    temperature = (mfr[9] & 0x7F) + (mfr[8] & 0x0F) / 10
    return {
        "sequence_number": mfr[6],
        "encrypted": True,
        "isOn": bool(mfr[7] & 0x80),
        "battery": mfr[7] & 0x7F,
        "temperature": temperature if mfr[9] & 0x80 else -temperature,
        "humidity": mfr[10] & 0x7F,
        **climate_alerts(mfr[8]),
        "motion_detected": bool(mfr[15] & 0x80),
        "is_light": ((mfr[15] >> 1) & 0x03) == 0x02,
        "on_keystate": mfr[13],
        "off_keystate": mfr[14],
    }


@device("Climate Panel", b"\x00\x10\xf3\xd8", b"\x01\x10\xf3\xd8")
class ClimatePanel(AlarmSignal, OptionallyEncryptedDevice):
    model = Model.CLIMATE_PANEL
    parse = staticmethod(parse_climate_panel)
    calibration_frames: ClassVar[tuple[str, str]] = ("570f7503", "570f7402")
    alarm_signal_frames: ClassVar[tuple[str, str]] = ("570f750204", "570f740104")

    @staticmethod
    def parse_basic_info(reply: bytes) -> dict[str, Any]:
        data = Device.parse_basic_info(reply)
        if len(reply) > 12:
            data |= {
                "detection_distance": DETECTION_DISTANCES.get(reply[4] >> 2 & 0x03),
                "sound_enabled": reply[7] == 1,
                "backlight": reply[12] == 1,
            }
        return data

    async def read_settings(self) -> None:
        if r := await self.try_read(BASIC_INFO, "reading the settings", 3):
            self.merge(self.parse_basic_info(r))
        await self.read_alarm_volume()

    async def _set_basic(self, position: int, value: int, updates: dict[str, Any]) -> None:
        payload = bytearray(b"\xff" * 6)
        payload[position] = value
        await self.command(f"{SET_BASIC}{payload.hex()}", "changing the settings")
        self.merge(updates)

    async def set_sound(self, enabled: bool) -> None:
        await self._set_basic(KEY_SOUND, int(enabled), {"sound_enabled": enabled})

    async def set_backlight(self, enabled: bool) -> None:
        await self._set_basic(BACKLIGHT, int(enabled), {"backlight": enabled})

    async def set_detection_distance(self, distance: str) -> None:
        """The distance shares its byte with other bits: read it first."""
        code = code_of(DETECTION_DISTANCES, distance)
        reply = await self.command(BASIC_INFO, "reading the settings", min_length=5)
        await self._set_basic(MOTION, reply[4] & MOTION_KEPT_BITS | code << 2,
                              {"detection_distance": distance})
