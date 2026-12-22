"""Connection + encryption end to end, against a simulated encrypted lock."""

from __future__ import annotations

import asyncio
from unittest.mock import AsyncMock, patch

from bleak.backends.device import BLEDevice

from custom_components.ha_switchbot_ble.sbble import LockStatus
from custom_components.ha_switchbot_ble.sbble.core import connection as conn_mod
from custom_components.ha_switchbot_ble.sbble.core.crypto import AesMode, Session
from custom_components.ha_switchbot_ble.sbble.core.errors import OperationError
from custom_components.ha_switchbot_ble.sbble.core.history import record_key
from custom_components.ha_switchbot_ble.sbble.devices.hubs.hub2 import Hub2
from custom_components.ha_switchbot_ble.sbble.devices.keypads.keypad_vision import KeypadVision
from custom_components.ha_switchbot_ble.sbble.devices.lights.ceiling_light import CeilingLight
from custom_components.ha_switchbot_ble.sbble.devices.lights.color_bulb import ColorBulb
from custom_components.ha_switchbot_ble.sbble.devices.lights.neon_lamp import NeonLamp
from custom_components.ha_switchbot_ble.sbble.devices.lights.rgbicww_ceiling_light import (
    RgbicwwCeilingLight,
)
from custom_components.ha_switchbot_ble.sbble.devices.lights.rgbicww_strip_light import (
    RgbicwwStripLight,
)
from custom_components.ha_switchbot_ble.sbble.devices.lights.strip_light_3 import StripLight3
from custom_components.ha_switchbot_ble.sbble.devices.locks.lock_ultra import LockUltra
from custom_components.ha_switchbot_ble.sbble.devices.sensors.indoor_outdoor_thermo_hygrometer import (
    IndoorOutdoorThermoHygrometer,
)

BLE = BLEDevice("AA:BB:CC:DD:EE:FF", "dev", {})
KEY = "0123456789abcdef0123456789abcdef"
IV = bytes(range(16))


class FakeClient:
    """Answers like the device would; ``respond(plain) -> plain reply``."""

    def __init__(self, respond, encrypted: bool) -> None:
        self.respond, self.encrypted = respond, encrypted
        self.is_connected = True
        self.written: list[bytes] = []
        self.services = self
        self._notify = None
        self.session = Session(bytes.fromhex(KEY), AesMode.CTR, IV)

    def get_characteristic(self, uuid):
        return uuid

    async def start_notify(self, _char, callback) -> None:
        self._notify = callback

    async def disconnect(self) -> None:
        self.is_connected = False

    async def clear_cache(self) -> None:
        pass

    def push(self, payload: bytes) -> None:
        asyncio.get_running_loop().call_soon(self._notify, None, bytearray(payload))

    async def write_gatt_char(self, _char, frame: bytes, _response: bool) -> None:
        self.written.append(frame)
        if not self.encrypted:
            self.push(self.respond(frame))
        elif frame.startswith(bytes.fromhex("570000000f2103")):
            self.push(b"\x01\x00\x00\x00" + IV)
        else:
            assert frame[1] == 0xAB and frame[2:4] == IV[:2]
            plain = frame[:1] + self.session.decrypt(frame[4:])
            reply = self.respond(plain)
            self.push(reply[:1] + b"\x00\x00\x00" + self.session.encrypt(reply[1:])[1])


def _connect(clients: list[FakeClient]):
    async def establish(*_args, **_kwargs):
        return clients.pop(0)
    return patch.object(conn_mod, "establish_connection", establish)


LOCK_STATUS = bytes.fromhex("01" + "08" + "10" + "00" * 4 + "2d")  # unlocked, door open


def _lock_device(plain: bytes) -> bytes:
    if plain[:4] == bytes.fromhex("57000501"):  # clock, first on every connection
        return b"\x01"
    assert plain[:4] == bytes.fromhex("570f4f81")
    return LOCK_STATUS


def test_encrypted_status_read_and_reconnect() -> None:
    async def run() -> None:
        first, second = FakeClient(_lock_device, True), FakeClient(_lock_device, True)
        lock = LockUltra(BLE, key_id="ab", encryption_key=KEY)
        with _connect([first, second]):
            data = await lock.refresh_status()
            assert data["status"] is LockStatus.UNLOCKED
            assert data["door_open"] and data["knob_angle"] == 90
            await lock.refresh_status()  # same connection, same session, clock set once
            assert len(first.written) == 4
            await lock.disconnect()
            await lock.refresh_status()  # new connection: new session request
            assert second.written[0].startswith(bytes.fromhex("570000000f2103ab"))
    asyncio.run(run())


def test_lock_notification_is_not_taken_as_reply() -> None:
    async def run() -> None:
        client = FakeClient(_lock_device, True)
        lock = LockUltra(BLE, key_id="ab", encryption_key=KEY)
        seen: list[int] = []
        lock.subscribe(lambda: seen.append(1))
        with _connect([client]):
            await lock.refresh_status()
            locked = bytes.fromhex("00" + "00" * 5 + "00")
            client.push(b"\x0f\x00\x00\x00" + client.session.encrypt(locked)[1])
            await asyncio.sleep(0)
            await asyncio.sleep(0)
        assert lock.status is LockStatus.LOCKED
        assert seen
        await lock.disconnect()
    asyncio.run(run())


def test_notification_while_waiting_is_not_the_reply() -> None:
    """A frame starting with 0f is a notification even while a request waits (#20)."""
    holder: list[FakeClient] = []

    def thermo(frame: bytes) -> bytes:
        holder[0].push(bytes.fromhex("0f 10 00 d5"))  # arrives before the reply
        return bytes.fromhex("01 81 03 05")

    async def run() -> None:
        device = IndoorOutdoorThermoHygrometer(BLE)  # no notification hook
        client = FakeClient(thermo, False)
        holder.append(client)
        with _connect([client]):
            calibration = await device.get_calibration()
        assert calibration.as_dict() == {"temperature": 1.5, "humidity": -3}
        await device.disconnect()
    asyncio.run(run())


def test_plain_device_calibration() -> None:
    def thermo(frame: bytes) -> bytes:
        if frame == bytes.fromhex("570f37"):
            return bytes.fromhex("01 81 03 05")
        assert frame == bytes.fromhex("570f36 01 85 05")
        return b"\x01"

    async def run() -> None:
        device = IndoorOutdoorThermoHygrometer(BLE)
        client = FakeClient(thermo, False)
        with _connect([client]):
            calibration = await device.get_calibration()
            assert calibration.as_dict() == {"temperature": 1.5, "humidity": -3}
            await device.set_calibration(-1.5, 5)
        await device.disconnect()
    asyncio.run(run())


def test_humidifier_found_by_manufacturer_data_length() -> None:
    from bleak.backends.scanner import AdvertisementData

    from custom_components.ha_switchbot_ble.sbble import Model, parse

    adv = AdvertisementData(None, {741: bytes.fromhex("aabbcc80b3ff")}, {}, [], None, -60, ())
    result = parse(BLE, adv)
    assert result is not None and result.model is Model.HUMIDIFIER


def test_universal_remote_never_connects() -> None:
    """Battery from service data [2]; new advertisements start no read."""
    from bleak.backends.scanner import AdvertisementData

    from custom_components.ha_switchbot_ble.sbble.devices.buttons.universal_remote import (
        UniversalRemote,
    )

    async def refuse(*_args, **_kwargs):
        raise AssertionError("the Universal Remote must not be connected to")

    async def run() -> None:
        remote = UniversalRemote(BLE)
        with patch.object(conn_mod, "establish_connection", refuse):
            for battery in (90, 0x80 | 85, 84):
                service = bytes((0x27, 0x00, battery))
                adv = AdvertisementData(
                    None, {}, {"0000fd3d-0000-1000-8000-00805f9b34fb": service}, [], None, -60, ()
                )
                parsed = remote.parse_advertisement(BLE, adv)
                assert parsed is not None
                remote.update_from_advertisement(parsed)
                await asyncio.sleep(0)
            assert remote.data == {"battery": 84}
            assert not remote._tasks
    asyncio.run(run())


def _curtain(seen: list[str], moving_polls: int = 2, home: str = "01 50 16 00 80 00 00 1e 00 00 00 00 00 10 00"):
    """A Curtain 3 / Track 4 that moves for ``moving_polls`` motion reads."""
    left = [moving_polls]

    def respond(plain: bytes) -> bytes:
        seen.append(plain.hex())
        if plain.startswith(bytes.fromhex("570f460100")):
            left[0] -= 1
            return bytes.fromhex("01 02" if left[0] >= 0 else "01 00")
        if plain == bytes.fromhex("570f460403"):
            return bytes.fromhex(home)
        return b"\x01"
    return respond


def test_curtain_3_move_is_followed_until_it_stops() -> None:
    from custom_components.ha_switchbot_ble.sbble.devices.covers import cover_base
    from custom_components.ha_switchbot_ble.sbble.devices.covers.curtain_3 import Curtain3

    async def run() -> None:
        seen: list[str] = []
        device = Curtain3(BLE)
        device.data = {"position": 100, "firmware": 2.2}
        client = FakeClient(_curtain(seen), False)
        with _connect([client]), patch.object(cover_base, "POLL_INTERVAL", 0):
            await device.close()
            assert device.is_closing()
            await device.wait_motion()
        assert seen[0].startswith("57000501")  # clock first on a new connection
        assert seen[1:] == ["570f45010401ff64", "570f460100", "570f460100", "570f460100",
                            "570f460403"]
        assert not device.is_closing() and device.data["position"] == 70
        await device.disconnect()
    asyncio.run(run())


def test_curtain_track_4_is_encrypted() -> None:
    from custom_components.ha_switchbot_ble.sbble.devices.covers import cover_base
    from custom_components.ha_switchbot_ble.sbble.devices.covers.curtain_track_4 import (
        CurtainTrack4,
    )

    async def run() -> None:
        seen: list[str] = []
        device = CurtainTrack4(BLE, key_id="ab", encryption_key=KEY)
        device.data = {"position": 0}
        client = FakeClient(_curtain(seen, 1, "01 50 c4 16 00 80 00 00 00 00 00 00 00 00 00 20 00"),
                            True)
        with _connect([client]), patch.object(cover_base, "POLL_INTERVAL", 0):
            await device.open("quietdrift")
            await device.wait_motion()
        # session request in clear, everything else encrypted (FakeClient checks the header)
        assert client.written[0].startswith(bytes.fromhex("570000000f2103ab"))
        assert all(frame[1] == 0xAB for frame in client.written[1:])
        assert seen[0].startswith("57000501")
        assert seen[1:] == ["570f450104010100", "570f460100", "570f460100", "570f460403"]
        assert device.data["battery"] == 71 and device.data["position"] == 100
        await device.disconnect()
    asyncio.run(run())


def test_roller_shade_follows_reported_motion() -> None:
    from custom_components.ha_switchbot_ble.sbble.devices.covers import cover_base
    from custom_components.ha_switchbot_ble.sbble.devices.covers.roller_shade import RollerShade

    states = iter(["01 03 12 4b 01 01 1e", "01 03 12 4b 01 01 28", "01 03 12 4b 01 20 32",
                   "01 03 12 4b 01 20 32"])
    seen: list[str] = []

    def respond(plain: bytes) -> bytes:
        seen.append(plain.hex())
        return bytes.fromhex(next(states)) if plain.hex() == "570f48041100" else b"\x01"

    async def run() -> None:
        device = RollerShade(BLE)
        device.data = {"position": 80}
        with _connect([FakeClient(respond, False)]), patch.object(cover_base, "POLL_INTERVAL", 0):
            await device.open()
            await device.wait_motion()
        assert seen[1:] == ["570f470105010000", "570f48041100", "570f48041100", "570f48041100",
                            "570f48041100"]
        assert not device.is_opening() and device.data["position"] == 50
        assert device.data["motor_stop_reason"] == "target_reached"
        await device.disconnect()
    asyncio.run(run())


def test_curtain_3_manual_calibration_step_by_step() -> None:
    """docs/curtain-3.md 4.C: start manual, open side, magnet skipped, open end with
    jogs, closed end, finish; then the distance read."""
    from custom_components.ha_switchbot_ble.sbble.devices.covers.curtain_3 import Curtain3

    seen: list[str] = []

    def respond(plain: bytes) -> bytes:
        seen.append(plain.hex())
        if plain.hex() == "570f460500":
            return bytes.fromhex("01 00 00 c8 00 f0")
        return bytes.fromhex("01 00") if plain.hex() == "570f460100" else b"\x01"

    async def run() -> None:
        device = Curtain3(BLE)
        with _connect([FakeClient(respond, False)]):
            for step, value in (("start_manual", None), ("open_side", 0), ("magnet_off", None),
                                ("drive_open", None), ("jog_left", None), ("pause", None),
                                ("drive_closed", None), ("jog_right", None), ("pause", None),
                                ("exit", None)):
                await device.calibration_command(step, value)
                await device.calibration_poll()
            info = await device.calibration_read("distance")
        assert info == {"distance_cm": 200, "steps": 240, "route_too_short": False}
        steps = [f for f in seen[1:] if f != "570f460100"]
        assert steps == ["570f45050a02", "570f4504060100", "570f4504020101", "570f4509040100",
                         "570f4505080101", "570f4505040001", "570f45050500", "570f4505080102",
                         "570f4505040002", "570f45050500", "570f450502", "570f460500"]
        await device.disconnect()
    asyncio.run(run())


def test_calibration_rejects_unknown_steps_and_values() -> None:
    import pytest

    from custom_components.ha_switchbot_ble.sbble.devices.covers.blind_tilt import BlindTilt
    from custom_components.ha_switchbot_ble.sbble.devices.covers.curtain_track_4 import (
        CurtainTrack4,
    )

    device = BlindTilt(BLE)
    with pytest.raises(ValueError):
        asyncio.run(device.calibration_command("save", 4))  # only 1, 2, 3, 5
    with pytest.raises(ValueError):
        asyncio.run(device.calibration_command("reset"))
    track = CurtainTrack4(BLE, key_id="ab", encryption_key=KEY)
    with pytest.raises(ValueError):
        asyncio.run(track.calibration_command("magnet_on"))  # no magnet on the Track 4
    assert track._calibration_frames("mount_side", 1) == ("570f450406010001",)


def test_blind_tilt_calibration_notifications_and_exit() -> None:
    from custom_components.ha_switchbot_ble.sbble.devices.covers.blind_tilt import BlindTilt

    seen: list[str] = []
    holder: list[FakeClient] = []

    def respond(plain: bytes) -> bytes:
        seen.append(plain.hex())
        if plain.hex() == "570f450509" "01":
            # 2026-12-19 (#20): a notification came before the reply, of the same length
            holder[0].push(bytes.fromhex("0f 10 00 d5"))
            return bytes.fromhex("01 00 00 00")
        if plain.hex() == "570f460100":
            # the user turned the wand far enough: the device notifies (not a reply)
            holder[0].push(bytes.fromhex("0f 11 00 00"))
            return bytes.fromhex("01 00 00 00 00 00 0a 00")
        return b"\x01"

    async def run() -> None:
        device = BlindTilt(BLE)
        client = FakeClient(respond, False)
        holder.append(client)
        with _connect([client]):
            await device.calibration_command("start")
            assert device.data["calibration_next"] is False
            device.merge({"calibration_next": True})
            await device.calibration_command("save", 1)
            assert device.data["calibration_next"] is False
            await device.calibration_poll()
            assert device.data["calibration_next"] is True and device.data["calibration_step"] == 1
            assert device.data["tilt"] == 10
            await device.calibration_abort()  # cancel: exit + notifications off
        assert seen[1:] == ["570f450501", "570e01000affff460900", "570f45050901", "570f460100",
                            "570f450502", "570e00"]
        assert not device._calibrating
        await device.disconnect()
    asyncio.run(run())


def test_roller_shade_abort_depends_on_the_wizard() -> None:
    from custom_components.ha_switchbot_ble.sbble.devices.covers.roller_shade import RollerShade

    device = RollerShade(BLE)
    device.request = AsyncMock(return_value=b"\x01")
    asyncio.run(device.calibration_command("start", 1))
    assert device.calibration_abort_frames() == ("570f470502",)
    asyncio.run(device.calibration_command("route_start"))
    assert device.calibration_abort_frames() == ("570f47010a01",)
    assert [c.args[0] for c in device.request.call_args_list] == [
        "570f470501", "570f4704020001", "570f47010b010100"]


def test_lock_ultra_half_lock_refused_from_full_lock() -> None:
    """From full lock the lock ignores 0x08 but reports half locked; refuse like the app."""
    import pytest

    from custom_components.ha_switchbot_ble.sbble import OperationError

    async def run() -> None:
        lock = LockUltra(BLE, key_id="ab", encryption_key=KEY)
        lock.merge({"half_lock_calibration": True, "status": LockStatus.LOCKED})
        lock._operate = AsyncMock(return_value=True)
        with pytest.raises(OperationError, match="unlock it first"):
            await lock.half_lock()
        lock.merge({"status": LockStatus.UNLOCKING_STOP})
        with pytest.raises(OperationError):
            await lock.half_lock()
        lock._operate.assert_not_awaited()
        lock.merge({"status": LockStatus.UNLOCKED})
        assert await lock.half_lock()
        lock._operate.assert_awaited_once()
    asyncio.run(run())


class FakeStrip:
    """A floor-lamp family light as docs/light-strips.md describes it: set commands
    answer with the status frame, scenes and effects with a bare result."""

    def __init__(self, mode: int = 2, brightness: int = 40) -> None:
        self.mode, self.brightness, self.rgb = mode, brightness, (0, 0, 0)
        self.effect_id, self.speed, self.colours = 0, 0, []
        self.seen: list[str] = []

    def status(self) -> bytes:
        return bytes((0x01, 0x80, self.brightness, *self.rgb, 0, 0x0B, 0xB8, 0xFF, self.mode))

    def __call__(self, plain: bytes) -> bytes:
        cmd = plain.hex()
        self.seen.append(cmd)
        if cmd.startswith("570f490114"):
            self.brightness = plain[5]
            return self.status()
        if cmd.startswith("570f490112"):
            self.brightness, self.rgb, self.mode = plain[5], tuple(plain[6:9]), 2
            return self.status()
        if cmd.startswith("570f4907"):
            self.mode = 3
            return b"\x01"
        if cmd.startswith("570f490d01"):
            # 57 0f 49 0d 01 {id lo} {id hi << 4 | count} {offset} RGB...
            if plain[7] == 0:
                self.colours = []
            self.effect_id = plain[5] | (plain[6] >> 4) << 8
            self.colours += [plain[i:i + 3] for i in range(8, len(plain), 3)]
            return b"\x06"  # accepted by the floor-lamp family
        if cmd.startswith("570f490d03"):
            self.mode, self.speed = 7, plain[5]
            return b"\x01"
        if cmd == "570f4a01":
            return self.status()
        if cmd == "570f4a0d02":
            return b"\x01" + self.effect_id.to_bytes(2, "big") + bytes((self.speed, len(self.colours)))
        if cmd.startswith("570f4a0d01"):
            offset, n = plain[5], plain[6]
            return bytes((0x01, offset)) + b"".join(self.colours[offset:offset + n])
        raise AssertionError(f"unexpected {cmd}")


def test_neon_lamp_is_encrypted_and_takes_the_state_from_the_reply() -> None:
    async def run() -> None:
        strip = FakeStrip()
        client = FakeClient(strip, True)
        lamp = NeonLamp(BLE, key_id="ab", encryption_key=KEY)
        with _connect([client]):
            await lamp.set_rgb(60, 255, 0, 0)
        assert client.written[0].startswith(bytes.fromhex("570000000f2103ab"))
        assert client.written[1][:2] == bytes.fromhex("57ab")  # encrypted frame
        assert strip.seen == ["570f4901123cff0000"]  # no status read afterwards
        assert lamp.rgb == (255, 0, 0) and lamp.brightness == 60 and lamp.color_temp is None
        await lamp.disconnect()
    asyncio.run(run())


def test_scene_uses_the_current_brightness() -> None:
    async def run() -> None:
        strip = FakeStrip(brightness=40)
        light = StripLight3(BLE, key_id="ab", encryption_key=KEY)
        light.merge({"brightness": 40, "isOn": True, "color_mode": 2})
        with _connect([FakeClient(strip, True)]):
            await light.set_effect("forest")
        assert strip.seen == ["570f49070200032806",
                              "570f490701000400006400228b223cb371",
                              "570f49070100040390ee90", "570f4a01"]
        assert light.get_effect() == "forest" and light.data["color_mode"] == 3
        await light.disconnect()
    asyncio.run(run())


def test_rgbic_effect_frames_and_read_back() -> None:
    async def run() -> None:
        strip = FakeStrip()
        light = RgbicwwStripLight(BLE, key_id="ab", encryption_key=KEY)
        with _connect([FakeClient(strip, True)]):
            await light.set_effect("rainbow")
            # colours first (3 a packet), the speed once at the end
            assert strip.seen == ["570f490d01160600ff0000ff7f00ffff00",
                                  "570f490d0116060300ff000000ff9400d3",
                                  "570f490d03fa", "570f4a01"]
            light.data.pop("effect")  # as after a restart
            strip.seen.clear()
            await light.refresh()  # new advertisement sequence
            assert strip.seen == ["570f4a01", "570f4a0d02", "570f4a0d010005", "570f4a0d010501"]
            assert light.get_effect() == "rainbow" and light.data["effect_speed"] == 250
        await light.disconnect()
    asyncio.run(run())


class FakeCeiling:
    """A Ceiling Light as docs/ceiling-lights.md section 2 describes it: plain
    frames, a bare result for every write."""

    def __init__(self) -> None:
        self.seen: list[str] = []

    def __call__(self, plain: bytes) -> bytes:
        cmd = plain.hex()
        self.seen.append(cmd)
        if cmd.startswith("570f5401"):
            return b"\x01"
        if cmd == "570f5581":
            return bytes.fromhex("01 80 32 0bb8")
        raise AssertionError(f"unexpected {cmd}")


def test_ceiling_light_is_plain_and_reads_nothing_after_a_command() -> None:
    async def run() -> None:
        lamp = CeilingLight(BLE)
        lamp.merge({"isOn": True, "color_mode": 0, "brightness": 40, "cw": 3000})
        client = FakeClient(FakeCeiling(), False)
        with _connect([client]):
            await lamp.set_brightness(70)
            await lamp.set_night_light(True)
            await lamp.turn_off()
        assert client.written == [bytes.fromhex(f) for f in (
            "570f5401010001460bb8", "570f5401010101140bb8", "570f540102ff01ffffff")]
        assert lamp.is_night_light_on() is False and lamp.data["isOn"] is False
        await lamp.disconnect()
    asyncio.run(run())


def test_rgbicww_ceiling_light_is_encrypted_and_plays_effects_in_order() -> None:
    class FakeCeiling2(FakeStrip):
        """The ring answers like the RGBIC strips; the part mask and the white
        commands answer with a bare result."""

        def __call__(self, plain: bytes) -> bytes:
            cmd = plain.hex()
            if cmd.startswith(("570f490101", "570f490109", "570f490110", "570f490111")):
                self.seen.append(cmd)
                return b"\x0e"  # accepted by the JS codec
            return super().__call__(plain)

    async def run() -> None:
        lamp = FakeCeiling2()
        client = FakeClient(lamp, True)
        light = RgbicwwCeilingLight(BLE, key_id="ab", encryption_key=KEY)
        with _connect([client]):
            await light.set_parts(white=True)
            await light.set_main(80, 4000)
            # kept from the frames sent, nothing read
            assert light.main_on and light.main_brightness == 80
            assert light.main_color_temp == 4000
            await light.set_effect("rainbow")
        assert client.written[0].startswith(bytes.fromhex("570000000f2103ab"))
        assert all(frame[:2] == bytes.fromhex("57ab") for frame in client.written[1:])
        assert lamp.seen == ["570f49010181", "570f490111500fa0",
                             "570f490d01160600ff0000ff7f00ffff00",
                             "570f490d0116060300ff000000ff9400d3",
                             "570f490d03fa", "570f4a01"]
        assert light.get_effect() == "rainbow"
        await light.disconnect()
    asyncio.run(run())



class FakeBulb:
    """A Color Bulb as docs/color-bulb.md describes it: plain frames, a bare
    result for every write, the status and the reads of section 3."""

    def __init__(self, presets: int = 3, loop: int = 2) -> None:
        self.seen: list[str] = []
        self.presets, self.loop = presets, loop

    def __call__(self, plain: bytes) -> bytes:
        cmd = plain.hex()
        self.seen.append(cmd)
        assert not cmd.startswith("570f4704"), "never write the preset memory"
        if cmd.startswith("570f47") or cmd.startswith("570005"):
            return b"\x01"
        replies = {
            "570f4801": "01 80 32 ff8000 0bb8 03 01",
            "570003": "01 64 1f",
            "570f480400": f"01 00 00 02 03 {self.presets:02x}",
            "570f480404": f"01 {self.loop:02x}" + "".join(f" {i:02x}" for i in range(1, self.loop + 1)),
            "570f4802": "01 01",
            "570f4805": "01 0000000000 00000000 00 00 0000",
            "570f480601": "01 003c 0005 01a4 0023 0708 0096",
        }
        if cmd in replies:
            return bytes.fromhex(replies[cmd])
        if cmd.startswith("570f48040301"):
            index = int(cmd[12:], 16)
            assert index < self.presets
            return bytes([1, 0, index, 50, 2, 1, 4])  # fade in, breath
        raise AssertionError(f"unexpected {cmd}")


def test_color_bulb_is_plain_and_reads_nothing_after_a_command() -> None:
    async def run() -> None:
        bulb = ColorBulb(BLE)
        fake = FakeBulb()
        client = FakeClient(fake, False)
        with _connect([client]):
            await bulb.set_rgb(50, 255, 0, 0)
            await bulb.set_color_temp(40, 3000)
            await bulb.turn_off()
        assert fake.seen == ["570f47011232ff0000", "570f470113280bb8", "570f470102"]
        assert bulb.data["isOn"] is False and bulb.color_temp == 3000
        await bulb.disconnect()
    asyncio.run(run())


def test_color_bulb_reads_the_presets_with_the_settings_only() -> None:
    async def run() -> None:
        bulb = ColorBulb(BLE)
        fake = FakeBulb(presets=3, loop=2)
        client = FakeClient(fake, False)
        with _connect([client]):
            await bulb.read_settings()
            presets = [c for c in fake.seen if c.startswith("570f4804")]
            assert presets == ["570f480400", "570f4804030101", "570f4804030102", "570f480404"]
            assert bulb.get_effect_list == ["colorful", "flickering", "breathing", "loop"]
            fake.seen.clear()
            await bulb.refresh()  # a new advertisement sequence: the status only
            assert fake.seen == ["570f4801"] and bulb.get_effect() == "flickering"
            fake.seen.clear()
            await bulb.set_effect("loop")
            assert fake.seen == ["570f47010104"] and bulb.get_effect() == "loop"
        await bulb.disconnect()
    asyncio.run(run())


def test_color_bulb_sets_the_time_zone_before_the_usage_read() -> None:
    async def run() -> None:
        bulb = ColorBulb(BLE)
        fake = FakeBulb()
        client = FakeClient(fake, False)
        with _connect([client]):
            await bulb.read_settings()
        zone = next(i for i, c in enumerate(fake.seen) if c.startswith("57000502"))
        assert fake.seen[zone + 1] == "570f480601" and fake.seen[-1] == "570f480601"
        assert bulb.data["power_on_state"] == "on" and bulb.data["usage_day_time"] == 60
        assert not [c for c in fake.seen if c.startswith("570f4704")]
        await bulb.disconnect()
    asyncio.run(run())


def _vision_keypad(seen: list[str], records: list[bytes]):
    """A Keypad Vision on firmware 28: history newest first, the trigger read refused."""
    queue: list[bytes] = []

    def respond(plain: bytes) -> bytes:
        cmd = plain.hex()
        if cmd.startswith("57000501"):  # clock, first on every connection
            return b"\x01"
        seen.append(cmd)
        if cmd.startswith("57001401"):
            cursor = int(cmd[8:16], 16)
            queue[:] = [r for r in records if int.from_bytes(r[3:7], "big") <= cursor]
            return b"\x01"
        if cmd == "57001403":
            return queue.pop(0) if queue else b"\x01" + bytes(10)
        return {
            "570f530108": b"\x01\x02", "570f53010a": b"\x07", "570f53010b": b"\x01\x05",
            "570f53010c": b"\x01\x03\x02", "570f53010d": b"\x01\x04",
            "570f530107": b"\x07", "570f530703": bytes([1, 0, 0, 1, 2, 0, 3, 0, 5]),
        }[cmd]
    return respond


def test_keypad_vision_history_and_partial_settings_read() -> None:
    def rec(ts, src, act, value):
        return b"\x01\x00\x00" + ts.to_bytes(4, "big") + bytes([0, src, act, value])

    records = [rec(3000, 6, 0, 1), rec(2000, 3, 2, 255), rec(1000, 1, 0, 4)]

    async def go() -> None:
        seen: list[str] = []
        keypad = KeypadVision(BLE, key_id="ab", encryption_key=KEY)
        keypad.data = {"firmware": 2.8, "detection_trigger": "manual"}
        with _connect([FakeClient(_vision_keypad(seen, records), True)]):
            first = await keypad.get_log_records()
            assert [r["source"] for r in first] == ["face", "fingerprint", "passcode"]
            assert seen[0].startswith("57001401")  # cursor at "now"
            # a new record: the next read stops at the newest one already published
            records.insert(0, rec(3500, 8, 3, 2))
            seen.clear()
            newer = await keypad.get_log_records(after_key=record_key(first[0]))
            assert [(r["source"], r["type"]) for r in newer] == [("palm_vein", "expired_credential")]
            assert seen == ["57001401" + seen[0][8:], "57001403", "57001403"]
            try:
                await keypad.read_vision_settings()
            except OperationError as err:
                assert "0a" in str(err)
            else:
                raise AssertionError("the refused read was not reported")
            # the others were read, the refused one kept its value
            assert keypad.data["detection_trigger"] == "manual"
            assert keypad.data["voice_language"] == "german"
            assert keypad.data["signal_tone_volume"] == "low"
    asyncio.run(go())


# --- hubs: encrypted only when the advertisement says so (docs/hubs.md) -----------------

HUB2_REPLIES = {
    "570f5781": "01 25 95 2d 07 01",  # alert active
    "570f5701": "01 02 01 02 01 01",  # status light when controlled, auto brightness on
    "570f5702": "01 33 9e 46 52 8a 1e 02 00",
    "570f5703": "01 01",
    "570f570b06": "01 01 16 1e 07 00",
    "570f5709": "01 00 00",
    "570f570c": "05",  # older firmware: rounded values not supported
}


def _hub(frame: bytes) -> bytes:
    if frame.startswith(bytes.fromhex("570f56")):  # writes
        return b"\x01"
    return bytes.fromhex(HUB2_REPLIES[frame.hex()])


def test_hub2_plain_settings_read_and_write() -> None:
    async def run() -> None:
        hub = Hub2(BLE)  # an entry without a key
        hub.data = {"encrypted": False, "rounded_values": True}
        client = FakeClient(_hub, False)
        with _connect([client]):
            await hub.read_settings()
            await hub.set_status_light("always")
        assert hub.data["status_light"] == "always" and hub.data["alarm_active"] is True
        assert hub.data["dnd_start"] == "22:30" and hub.data["temperature_unit"] == "celsius"
        assert hub.data["rounded_values"] is True  # refused read: the known value stays
        assert "panel_brightness" not in hub.data  # not read while auto brightness is on
        assert client.written[-1] == bytes.fromhex("570f56020101")
        await hub.disconnect()
    asyncio.run(run())


def test_hub2_encrypts_when_the_advertisement_says_so() -> None:
    async def run() -> None:
        hub = Hub2(BLE, key_id="ab", encryption_key=KEY)
        hub.data = {"encrypted": True}
        client = FakeClient(_hub, True)
        with _connect([client]):
            await hub.set_status_light("always")
        assert client.written[0].startswith(bytes.fromhex("570000000f2103ab"))
        assert client.written[1][1] == 0xAB
        await hub.disconnect()
    asyncio.run(run())


def test_hub2_with_a_key_stays_plain_on_plain_firmware() -> None:
    async def run() -> None:
        hub = Hub2(BLE, key_id="ab", encryption_key=KEY)
        hub.data = {"encrypted": False}
        client = FakeClient(_hub, False)
        with _connect([client]):
            await hub.set_status_light("off")
        assert client.written == [bytes.fromhex("570f56020103")]
        await hub.disconnect()
    asyncio.run(run())


def test_hub2_without_a_key_refuses_on_encrypting_firmware() -> None:
    async def run() -> None:
        hub = Hub2(BLE)
        hub.data = {"encrypted": True, "status_light": "off"}
        client = FakeClient(_hub, False)
        with _connect([client]):
            try:
                await hub.set_status_light("always")
            except OperationError as err:
                assert err.key == "encryption_key_needed"
            else:
                raise AssertionError("no error")
            assert await hub.read_settings() == {}  # the refresh reads nothing
        assert client.written == [] and hub.data["status_light"] == "off"
        await hub.disconnect()
    asyncio.run(run())


def test_indoor_outdoor_meter_encrypts_when_the_advertisement_says_so() -> None:
    async def run() -> None:
        meter = IndoorOutdoorThermoHygrometer(BLE, key_id="ab", encryption_key=KEY)
        meter.data = {"encrypted": True}
        client = FakeClient(lambda _frame: bytes.fromhex("01808205"), True)
        with _connect([client]):
            assert (await meter.get_calibration()).temperature == 0.5
            await meter.verify_key()
        assert client.written[1][1] == 0xAB
        await meter.disconnect()
        meter = IndoorOutdoorThermoHygrometer(BLE)  # added without the key
        meter.data = {"encrypted": True}
        try:
            await meter.get_calibration()
        except OperationError as err:
            assert err.key == "encryption_key_needed"
        else:
            raise AssertionError("no error")
    asyncio.run(run())
