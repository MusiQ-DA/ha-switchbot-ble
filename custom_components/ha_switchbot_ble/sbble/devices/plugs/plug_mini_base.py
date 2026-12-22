"""Plug Mini (US / JP): on / off, metering and indicator light, unencrypted.

Advertisement (manufacturer data): mfr[7] bit 7 on, mfr[9] Wi-Fi RSSI
(negated), mfr[10-11] power in 0.1 W (15 bits); mfr[10] bit 7 overload, the
power is not valid then.

* ``570f50010180`` on, ``570f50010100`` off; reply byte 1 is 0x80 on success
* ``570f5106 <now u32> <local midnight u32>``  metering, see ``parse_meter``
* ``570f5181``                                 state: [1] bit 7 on
* ``570f5002 01|02`` indicator light on / off, ``570f5102`` read -> ``st 00|01``
"""

from __future__ import annotations

from typing import Any

from ...core.device import OK
from ...core.errors import OperationError
from .plug_base import (
    SwitchState,
    ignore_while_connected,
    meter_window,
    parse_meter,
    power_value,
)

TURN_ON = "570f50010180"
TURN_OFF = "570f50010100"
READ_METER = "570f5106"  # + now + start of day
READ_STATE = "570f5181"
SET_LED = "570f5002"
READ_LED = "570f5102"

ON = 0x80
OVERLOAD = 0x80  # of mfr[10]


def parse_plug_mini(service: bytes | None, mfr: bytes | None) -> dict[str, Any]:
    if mfr is None or len(mfr) < 12:
        return {}
    overload = bool(mfr[10] & OVERLOAD)
    return {
        "switchMode": True,
        "isOn": bool(mfr[7] & ON),
        "wifi_rssi": -mfr[9],
        "overload": overload,
        "power": None if overload else power_value(mfr, 10, 10.0),  # W
    }


class PlugMini(SwitchState):
    parse = staticmethod(parse_plug_mini)

    def _accepts_advertisements(self) -> bool:
        return ignore_while_connected(self)

    async def read_basic_info(self) -> dict[str, Any]:
        """Metering, then the state: it may change while advertisements are ignored."""
        meter = await self.request(READ_METER + meter_window())
        state = await self.request(READ_STATE)
        info: dict[str, Any] = {}
        if len(meter) >= 15 and meter[0] in OK:
            info |= parse_meter(meter)
        if len(state) >= 2 and state[0] in OK:
            info["isOn"] = bool(state[1] & ON)
        return info

    async def update(self) -> None:
        """Read the meter and hang up, so that advertisements count again."""
        try:
            await super().update()
        finally:
            await self.disconnect()

    def poll_needed(self, seconds_since_last_poll: float | None) -> bool:
        return False  # the meter is read on a timer, the rest is in the advertisement

    async def read_settings(self) -> None:
        if (led := await self._read_setting(READ_LED, "reading LED")) is not None:
            self.merge({"led_enabled": bool(led[1])})
        await self.update()

    async def set_led(self, enabled: bool) -> None:
        await self.command(f"{SET_LED}{1 if enabled else 2:02x}", "setting LED")
        self.merge({"led_enabled": enabled})

    async def turn_on(self) -> None:
        await self._switch(TURN_ON, True)

    async def turn_off(self) -> None:
        await self._switch(TURN_OFF, False)

    async def _switch(self, command: str, on: bool) -> None:
        reply = await self.request(command)
        if len(reply) < 2 or reply[1] != 0x80:
            raise OperationError(f"{self.name}: switching failed ({reply.hex() or 'empty'})")
        self.merge({"isOn": on})
