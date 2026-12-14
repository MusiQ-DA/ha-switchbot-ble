"""Bot, plugs and relays, vacuums: one main entity each (lights: lights.py)."""

from __future__ import annotations

from homeassistant.components.switch import SwitchDeviceClass
from homeassistant.const import Platform

from ..entity import SwitchDesc
from ..sbble import Model as M
from ..sbble.devices.plugs.plug_mini_eu import POWER_ON_STATES, PlugMiniEU
from ..switch import BotSwitch, ChannelSwitch
from ..vacuum import SwitchbotVacuumEntity
from .base import ModelSpec, main, setting_select, setting_switch


def _one(type_: str, model: M, platform: Platform, entity, **kw) -> ModelSpec:
    return ModelSpec(type_, model, (main(platform, entity),), **kw)


async def _read_plug_settings(device: PlugMiniEU, _first: bool) -> None:
    await device.get_plug_settings()


BOT = main(Platform.SWITCH, BotSwitch)

POWER = (
    *(
        _one(type_, model, Platform.SWITCH, BotSwitch)
        for type_, model in (
            ("bot", M.BOT),
            ("relay_switch_1", M.RELAY_SWITCH_1),
            ("relay_switch_1pm", M.RELAY_SWITCH_1PM),
        )
    ),
    *(
        _one(type_, model, Platform.SWITCH, BotSwitch, panel_kind="plug")
        for type_, model in (("plug_mini_us", M.PLUG_MINI_US), ("plug_mini_jp", M.PLUG_MINI_JP))
    ),
    ModelSpec(
        "plug_mini_eu",
        M.PLUG_MINI_EU,
        (
            BOT,
            setting_switch("led_enabled", lambda d, v: d.set_led(v)),
            setting_select("power_on_state", POWER_ON_STATES.values(),
                           lambda d, v: d.set_power_on_state(v)),
        ),
        refresh=_read_plug_settings,
        panel_kind="plug",
    ),
    ModelSpec(
        "relay_switch_2pm",
        M.RELAY_SWITCH_2PM,
        (SwitchDesc(key="channel", name=None, uid="-{channel}", add="always",
                    device_class=SwitchDeviceClass.SWITCH, cls=ChannelSwitch),),
        channels=2,
    ),
)

VACUUMS = tuple(
    _one(type_, model, Platform.VACUUM, SwitchbotVacuumEntity)
    for type_, model in (
        ("s10_vacuum", M.S10_VACUUM),
        ("s20_vacuum", M.S20_VACUUM),
        ("k10_vacuum", M.K10_VACUUM),
        ("k10_pro_vacuum", M.K10_PRO_VACUUM),
        ("k10_pro_combo_vacumm", M.K10_PRO_COMBO_VACUUM),  # sic, the stored type
        ("k11+_vacuum", M.K11_VACUUM),
        ("k20_vacuum", M.K20_VACUUM),
    )
)

SPECS = (*POWER, *VACUUMS)
