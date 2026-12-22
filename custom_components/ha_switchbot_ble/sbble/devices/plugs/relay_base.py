"""Shared by the encrypted relays and plugs, see docs/plugs-relays.md.

Encrypted like a lock (core/crypto.py). Advertisement (manufacturer data):
mfr[6] sequence number, mfr[7] bit 7 relay on, bit 5 garage door closed, bit 2
overload, bit 1 overheating; mfr[9] relay mode; mfr[10-11] power in 0.1 W. The
two-channel layout is in ``relay_switch_2pm.py``.

* ``570f7001 <op> 01``   switch; op = relay 1 + relay 2 * 4, each 0 off, 1 on,
  3 keep; 01 = sent by an app
* ``570f7181``           state (17 bytes)
* ``570f7106 00|01 <now u32> <local midnight u32>``  metering of channel 1 / 2
* ``570f7004 <ch1> <ch2>``  relay mode, ff = keep
* ``570f700c <ch> <type> <seconds u32>``  momentary mode: type 0 switches off by
  itself, 1 does not; ``570f710c <ch>`` -> ``st type seconds``
* ``570f7010 <ch1> <ch2>``  state after a power cut, ff = keep; ``570f7110`` ->
  ``st ch1 ch2``
* ``570f7002 01|02``     indicator light on / off (plugs), ``570f7102`` -> ``st 00|01``
"""

from __future__ import annotations

from dataclasses import replace
import logging
from typing import Any, ClassVar

from ...core.advertisement import Advertisement
from ...core.device import REFUSED, EncryptedDevice, code_of
from .plug_base import POWER_KEYS, SwitchState, meter_window, parse_meter, power_value

_LOGGER = logging.getLogger(__name__)

CONTROL = "570f70"
TURN_ON = f"{CONTROL}010d01"
TURN_OFF = f"{CONTROL}010c01"
READ_STATE = "570f7181"
READ_METER = "570f7106"  # + what (00 / 01 / ff) + now + start of day
SET_MODE = "570f7004"
SET_MOMENTARY = "570f700c"
READ_MOMENTARY = "570f710c"
SET_LED = "570f7002"
READ_LED = "570f7102"
SET_POWER_ON_STATE = "570f7010"
READ_POWER_ON_STATE = "570f7110"

SWITCH1_ON, SWITCH2_ON, DOOR_CLOSED = 0x80, 0x40, 0x20
OVERLOAD_2, OVERLOAD_1, OVERHEATING = 0x08, 0x04, 0x02

RELAY_MODES = {0: "toggle", 1: "edge", 2: "detached", 3: "momentary"}
# as the device reports it: 0 is on, 1 is off
POWER_ON_STATES = {0: "on", 1: "off", 2: "last_state"}
RELAY_POWER_ON_STATES = POWER_ON_STATES | {3: "follow_switch"}


def parse_relay(service: bytes | None, mfr: bytes | None) -> dict[str, Any]:
    """Relay Switch 1 (and the base of the others)."""
    if mfr is None:
        return {}
    return {
        "switchMode": True,  # always a real switch
        "sequence_number": mfr[6],
        "isOn": bool(mfr[7] & SWITCH1_ON),
        "overload": bool(mfr[7] & OVERLOAD_1),
        "overheating": bool(mfr[7] & OVERHEATING),
    }


def parse_relay_mode(service: bytes | None, mfr: bytes | None) -> dict[str, Any]:
    """Relay Switch 1: plus the relay mode."""
    if mfr is None:
        return {}
    data = parse_relay(service, mfr)
    if len(mfr) > 9:
        data["relay_mode"] = RELAY_MODES.get(mfr[9] & 0x0F)
    return data


def advertised_power(mfr: bytes) -> dict[str, Any]:
    """The live power (W); the meter keeps its last value when the relay is off."""
    return {"power": power_value(mfr, 10, 10.0) if mfr[7] & SWITCH1_ON else 0}


def parse_state(r: bytes) -> dict[str, Any]:
    """570f7181 reply (channel 1)."""
    return {
        "sequence_number": r[1],
        "isOn": bool(r[2] & SWITCH1_ON),
        "overload": bool(r[2] & OVERLOAD_1),
        "overheating": bool(r[2] & OVERHEATING),
        "firmware": r[16] / 10.0,
    }


def zero_when_off(data: dict[str, Any]) -> dict[str, Any]:
    """A switched-off channel draws nothing (the meter keeps the last values)."""
    if not data.get("isOn"):
        data |= {"power": 0, "current": 0, "voltage": 0}
    return data


def power_on_options(data: dict[str, Any]) -> list[str]:
    """The states after a power cut the relay takes in its current mode."""
    if data.get("relay_mode") == "momentary" and data.get("auto_off"):
        return ["off"]
    states = RELAY_POWER_ON_STATES if data.get("relay_mode") == "toggle" else POWER_ON_STATES
    return list(states.values())


class RelayBase(EncryptedDevice, SwitchState):
    """Encrypted relay with on / off and the state read."""

    refresh_on_sequence = True

    # metering models keep the last read values across advertisements
    metering: ClassVar[bool] = False

    # --- advertisements --------------------------------------------------------------------

    def update_from_advertisement(self, adv: Advertisement) -> None:
        if self.metering:
            adv = replace(adv, data=self._with_meter(adv.data))
        super().update_from_advertisement(adv)

    def _with_meter(self, data: dict[Any, Any]) -> dict[Any, Any]:
        """Name every metered value (None until it was read), so its sensor is created."""
        return dict.fromkeys(POWER_KEYS) | data

    # --- reading -----------------------------------------------------------------------------

    async def _read(self, command: str, min_length: int) -> bytes | None:
        """A read reply, None when refused (07 / 00) or too short."""
        reply = await self.request(command)
        if reply in REFUSED:
            return None
        if len(reply) < min_length:
            _LOGGER.warning("%s: short reply to %s: %s", self.name, command, reply.hex())
            return None
        return reply

    async def _read_meter(self, what: int, energy_size: int = 3) -> dict[str, Any] | None:
        reply = await self._read(f"{READ_METER}{what:02x}{meter_window()}", 9 + 2 * energy_size)
        return None if reply is None else parse_meter(reply, energy_size)

    async def _read_state(self) -> tuple[bytes, dict[str, Any], dict[str, Any]] | None:
        """(raw 7181 reply, its parsed state, channel 1 values: metering models
        only), None when refused."""
        if (raw := await self._read(READ_STATE, 17)) is None:
            return None
        channel: dict[str, Any] | None = {}
        if self.metering and (channel := await self._read_meter(0)) is None:
            return None
        return raw, parse_state(raw), channel

    async def read_basic_info(self) -> dict[str, Any]:
        read = await self._read_state()
        return {} if read is None else self._compose(*read)

    def _compose(self, raw: bytes, state: dict[str, Any], channel: dict[str, Any]) -> dict[str, Any]:
        return zero_when_off(state | channel)

    # --- switching -------------------------------------------------------------------------------

    async def _operate(self, command: str, *, retry: int | None = None) -> None:
        await self.command(command, "switching", retry=retry)
        await self.update_quietly()

    async def turn_on(self) -> None:
        await self._operate(TURN_ON)

    async def turn_off(self) -> None:
        await self._operate(TURN_OFF)


class RelaySwitchBase(RelayBase):
    """Relay Switch 1 / 1PM / 2PM: relay mode and state after a power cut, per channel."""

    channels: ClassVar[tuple[int, ...]] = (1,)

    def _channel_data(self, channel: int) -> dict[str, Any]:
        return self.data

    def _merge_channel(self, channel: int, values: dict[str, Any]) -> None:
        self.merge(values)

    @staticmethod
    def _pair(channel: int, value: int) -> str:
        """``value`` for one channel, the other one keeps its own."""
        return f"{value:02x}ff" if channel == 1 else f"ff{value:02x}"

    async def read_settings(self) -> None:
        power = await self._read_setting(READ_POWER_ON_STATE, "reading power-on state")
        for channel in self.channels:
            values: dict[str, Any] = {}
            if power is not None and len(power) > channel:
                values["power_on_state"] = RELAY_POWER_ON_STATES.get(power[channel])
            # as the app: only momentary mode has this setting
            if self._channel_data(channel).get("relay_mode") == "momentary":
                reply = await self._read_setting(
                    f"{READ_MOMENTARY}{channel - 1:02x}", "reading momentary mode", 6)
                if reply is not None:
                    values["auto_off"] = 0 if reply[1] else int.from_bytes(reply[2:6], "big")
            self._merge_channel(channel, values)

    async def set_relay_mode(self, mode: str, channel: int = 1) -> None:
        code = code_of(RELAY_MODES, mode)
        await self.command(f"{SET_MODE}{self._pair(channel, code)}", "setting relay mode")
        self._merge_channel(channel, {"relay_mode": mode})
        if mode == "momentary":  # as the app: starts without a time
            await self.set_auto_off(0, channel)

    async def set_auto_off(self, seconds: float, channel: int = 1) -> None:
        """Momentary mode: switch off by itself after 1-60 s, 0 = follow the button."""
        seconds = int(seconds)
        await self.command(
            f"{SET_MOMENTARY}{channel - 1:02x}{0 if seconds else 1:02x}{seconds:08x}",
            "setting momentary mode")
        self._merge_channel(channel, {"auto_off": seconds})

    async def set_power_on_state(self, state: str, channel: int = 1) -> None:
        code = code_of(RELAY_POWER_ON_STATES, state)
        await self.command(f"{SET_POWER_ON_STATE}{self._pair(channel, code)}",
                           "setting power-on state")
        self._merge_channel(channel, {"power_on_state": state})


class PlugRelayBase(RelayBase):
    """Plug Mini (EU / IT), Outdoor Plug (EU): indicator light and state after a power cut."""

    metering = True

    async def read_settings(self) -> None:
        led = await self._read_setting(READ_LED, "reading LED")
        power = await self._read_setting(READ_POWER_ON_STATE, "reading power-on state")
        settings: dict[str, Any] = {}
        if led is not None:
            settings["led_enabled"] = bool(led[1])
        if power is not None:
            settings["power_on_state"] = POWER_ON_STATES.get(power[1])
            if settings["power_on_state"] is None:
                _LOGGER.warning("%s: unknown power-on state %s, please report it",
                                self.name, power[1])
        self.merge(settings)

    async def set_led(self, enabled: bool) -> None:
        await self.command(f"{SET_LED}{1 if enabled else 2:02x}", "setting LED")
        self.merge({"led_enabled": enabled})

    async def set_power_on_state(self, state: str) -> None:
        code = code_of(POWER_ON_STATES, state)
        await self.command(f"{SET_POWER_ON_STATE}{code:02x}ff", "setting power-on state")
        self.merge({"power_on_state": state})
