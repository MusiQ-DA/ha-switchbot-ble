"""Bot: press, or on / off in switch mode; optional password (core Device).

Service data: data[1] bit 7 switch mode, bit 6 off (in switch mode),
data[2] battery.

* ``570100`` press, ``570101`` on, ``570102`` off; reply 01 / 05 = done
* ``5702`` basic info: battery, firmware, data[9] bit 4 switch mode
"""

from __future__ import annotations

from typing import Any

from ...core.advertisement import device
from ...core.const import Model
from ...core.device import BASIC_INFO, Device
from ...core.errors import OperationError

PRESS = "570100"
TURN_ON = "570101"
TURN_OFF = "570102"
DONE = frozenset({0x01, 0x05})


def parse_bot(service: bytes | None, mfr: bytes | None) -> dict[str, Any]:
    if service is None or len(service) < 3:
        return {"switchMode": None, "isOn": None, "battery": None}
    switch_mode = bool(service[1] & 0x80)
    return {
        "switchMode": switch_mode,
        "isOn": not service[1] & 0x40 if switch_mode else False,
        "battery": service[2] & 0x7F,
    }


@device("Bot", "H")
class Bot(Device):
    model = Model.BOT
    parse = staticmethod(parse_bot)

    def is_on(self) -> bool | None:
        return self.data.get("isOn")

    def switch_mode(self) -> bool | None:
        return self.data.get("switchMode")

    def _accepts_advertisements(self) -> bool:
        # the Bot keeps advertising the old state while connected
        return not self._conn.connected

    async def read_basic_info(self) -> dict[str, Any]:
        reply = await self.read(BASIC_INFO, "reading basic info", 10)
        return {
            "battery": reply[1], "firmware": reply[2] / 10.0,
            "switchMode": bool(reply[9] & 0x10),
            "motor_strength": reply[3],
            "reverse_direction": bool(reply[9] & 1),
            "hold_duration": reply[10] if len(reply) > 10 else None,
        }

    async def set_operating_mode(self, mode: str) -> None:
        if mode not in ("press", "switch"):
            raise OperationError(f"Unknown Bot mode: {mode}")
        settings = await self.read_basic_info()
        inverse = settings["reverse_direction"]
        strength = settings["motor_strength"]
        flags = (0x10 if mode == "switch" else 0) | int(inverse)
        await self.command("57090200", "clearing Bot timers", ok={0x01})
        await self.command(f"5703{strength:02x}{flags:02x}", "setting Bot mode", ok={0x01})
        self.merge({"switchMode": mode == "switch", "reverse_direction": inverse})
        await self.update_quietly()

    async def set_hold_duration(self, seconds: float) -> None:
        if not 0 <= seconds <= 60 or int(seconds) != seconds:
            raise OperationError("Bot hold time must be a whole number from 0 to 60")
        await self.command(f"570f08{int(seconds):02x}", "setting Bot hold time", ok={0x01})
        self.merge({"hold_duration": int(seconds)})
        await self.update_quietly()

    async def set_reverse_direction(self, enabled: bool) -> None:
        reply = await self.read(BASIC_INFO, "reading basic info", 10)
        if reply[9] & 0x30 not in (0, 0x10):
            raise OperationError("Bot direction cannot be set in Customise mode")
        flags = (reply[9] & 0x30) | int(enabled)
        await self.command(f"5703{reply[3]:02x}{flags:02x}", "setting Bot direction", ok={0x01})
        self.merge({"reverse_direction": enabled})
        await self.update_quietly()

    async def press(self) -> bool:
        return await self._operate(PRESS, None)

    async def turn_on(self) -> bool:
        return await self._operate(TURN_ON, True)

    async def turn_off(self) -> bool:
        return await self._operate(TURN_OFF, False)

    async def _operate(self, command: str, on: bool | None) -> bool:
        # not retried: a press whose reply was lost has already moved the arm
        reply = await self.request(command, retry=0)
        if not reply or reply[0] not in DONE:
            raise OperationError(f"{self.name}: {command} failed ({reply.hex() or 'empty'})")
        if on is not None:
            self.merge({"isOn": on})
        await self.update_quietly()
        return True
