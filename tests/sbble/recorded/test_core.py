"""Advertisement parsers, model detection, encryption, keypad and thermo-hygrometer parsers.

Results for generated inputs, pinned in data/ (record.py).
"""

from __future__ import annotations

import random

from bleak.backends.scanner import AdvertisementData
import pytest

from custom_components.ha_switchbot_ble.sbble import MODELS, Model, parse
from custom_components.ha_switchbot_ble.sbble.core.crypto import AesMode, Session
from custom_components.ha_switchbot_ble.sbble.devices.keypads import keypad_history
from custom_components.ha_switchbot_ble.sbble.devices.keypads.keypad_base import KeypadBase
from custom_components.ha_switchbot_ble.sbble.devices.sensors import (
    thermo_hygrometer_base as thermo,
)

from .common import BLE, KEY, run, samples
from .record import check, seed

# --- advertisements ------------------------------------------------------------------------


@pytest.mark.parametrize("model", sorted(MODELS, key=str))
def test_advertisement_parser(model: Model) -> None:
    for service, mfr in samples(seed(model.value)):
        check(run(MODELS[model].parser, service, mfr), model, service, mfr)


CODES = sorted({code for info in MODELS.values() for code in info.codes})


def test_codes() -> None:
    check(CODES)


@pytest.mark.parametrize("raw", CODES, ids=bytes.hex)
def test_model_detection(raw: bytes) -> None:
    service = (raw + b"\x00\x64\x0a\x95\x40" if len(raw) == 1
               else b"\x00" * 6 + raw)
    mfr = bytes.fromhex("aabbccddeeff") + bytes(range(1, 19))  # 24 bytes: long enough for all
    adv = AdvertisementData(None, {2409: mfr},
                            {"0000fd3d-0000-1000-8000-00805f9b34fb": service}, [], None, -60, ())
    result = parse(BLE, adv)
    assert result is not None
    assert result.active
    check({"model": result.model.value, "name": result.name, "data": result.data})


# --- encryption -------------------------------------------------------------------------------


@pytest.mark.parametrize("mode", [AesMode.CTR, AesMode.GCM])
def test_encryption(mode: AesMode) -> None:
    iv = bytes(range(16 if mode is AesMode.CTR else 12))
    session = Session(bytes.fromhex(KEY), mode, iv)
    for payload in ("0f4f8107", "0f4e0101000080", "0f4f0700", "02"):
        header, ciphertext = session.encrypt(bytes.fromhex(payload))
        assert session.decrypt(ciphertext).hex() == payload
        if mode is AesMode.GCM:
            session.advance()
        check([header, ciphertext, session.iv], payload)


@pytest.mark.parametrize("mode, reply", [
    (AesMode.CTR, "01000000" + "11" * 16),
    (AesMode.GCM, "01000100" + "22" * 12 + "33" * 4),
])
def test_session_from_reply(mode: AesMode, reply: str) -> None:
    session = Session.from_reply(b"k" * 16, bytes.fromhex(reply))
    assert session.mode is mode
    assert len(session.iv) == (16 if mode is AesMode.CTR else 12)


# --- keypad and sensor replies ----------------------------------------------------------------


def test_keypad_history() -> None:
    rnd = random.Random(4)
    for _ in range(2000):
        pkt = bytes([1]) + bytes(rnd.randrange(256) for _ in range(10))
        pkt = pkt[:8] + bytes([rnd.choice((1, 2, 4, 5, 7, 9))]) + pkt[9:]
        check(run(keypad_history.parse_keypad_record, pkt), pkt.hex())


def test_keypad_basic_info() -> None:
    rnd = random.Random(5)
    for _ in range(500):
        r = bytes(rnd.randrange(256) for _ in range(rnd.randrange(5, 17)))
        check(run(KeypadBase.parse_basic_info, r), r.hex())


def test_thermo_calibration() -> None:
    for t in (-20.0, -3.4, -0.1, 0.0, 0.1, 1.5, 19.9):
        for h in (-50, -1, 0, 7, 50):
            raw = thermo.encode_calibration(t, h)
            check([raw, thermo.decode_calibration(raw).as_dict()], t, h)
