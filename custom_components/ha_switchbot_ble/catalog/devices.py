"""Bot, plugs and relays, vacuums: one main entity each (lights: lights.py)."""

from __future__ import annotations

from homeassistant.components.switch import SwitchDeviceClass
from homeassistant.const import Platform

from ..button import BotPressButton
from ..entity import ButtonDesc, SwitchDesc
from ..sbble import Model as M
from ..sbble.devices.buttons.bot import Bot
from ..sbble.devices.plugs.plug_mini_eu import POWER_ON_STATES, PlugMiniEU
from ..switch import BotModeSwitch, BotSwitch, ChannelSwitch
from ..vacuum import SwitchbotVacuumEntity
from .base import (
    ModelSpec,
    diag,
    dynamic,
    main,
    setting_number,
    setting_select,
    setting_switch,
)


def _one(type_: str, model: M, platform: Platform, entity, **kw) -> ModelSpec:
    return ModelSpec(type_, model, (main(platform, entity),), **kw)


async def _read_bot_settings(device: Bot, _first: bool) -> None:
    await device.update()


async def _read_plug_settings(device: PlugMiniEU, _first: bool) -> None:
    await device.get_plug_settings()


BOT = main(Platform.SWITCH, BotSwitch)

POWER = (
    ModelSpec(
        "bot",
        M.BOT,
        (
            main(Platform.SWITCH, BotModeSwitch),
            ButtonDesc(key="press", translation_key="press", add="always", cls=BotPressButton,
                       press_fn=lambda d: d.press()),
            setting_select("operating_mode", ("press", "switch"),
                           lambda d, v: d.set_operating_mode(v),
                           data_key="switchMode", value_fn=lambda _d, v: "switch" if v else "press"),
            setting_number("hold_duration", 0, 60, lambda d, v: d.set_hold_duration(v)),
            setting_switch("reverse_direction", lambda d, v: d.set_reverse_direction(v)),
            *dynamic(diag("motor_strength", on=False)),
        ),
        refresh=_read_bot_settings,
    ),
    *(
        _one(type_, model, Platform.SWITCH, BotSwitch)
        for type_, model in (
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
