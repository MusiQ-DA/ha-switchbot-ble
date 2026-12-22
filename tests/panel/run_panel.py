"""Drive the SwitchBot panel bundle against harness.html and save screenshots.

Usage: python3 run_panel.py OUT_DIR [--only FAMILY ... | --changed [BASE]]

Without options every family runs. --only runs just the given device families:
panel (device lists, layout, Polish), sensors, locks, keypads, plugs, buttons,
covers, lights, air, climate, hubs (the names of the "device: ..." labels). --changed
picks them from what changed since BASE (default: the merge base with origin/main),
see affected.py: a change to one family runs that family, a change to shared panel
code runs everything.

Needs Playwright with Chromium. Build the bundle first: ``cd frontend-src && npm run build``.
"""

import asyncio
import json
from pathlib import Path
import sys

from playwright.async_api import async_playwright

HERE = Path(__file__).parent
COMPONENT = HERE.parents[1] / "custom_components/ha_switchbot_ble"


def check(cond: bool, what: str, failures: list[str]) -> None:
    print(("ok   " if cond else "FAIL ") + what)
    if not cond:
        failures.append(what)


async def main(out: Path, only: list[str] | None = None) -> int:
    out.mkdir(parents=True, exist_ok=True)
    errors: list[str] = []
    failures: list[str] = []
    async with async_playwright() as pw:
        browser = await pw.chromium.launch()

        async def page_for(lang: str = "en", dark: bool = False, width: int = 900):
            page = await browser.new_page(viewport={"width": width, "height": 1000})
            page.on("pageerror", lambda e: errors.append(f"pageerror: {e}"))
            page.on("console", lambda m: m.type == "error" and errors.append(m.text))
            page.on("dialog", lambda d: asyncio.ensure_future(d.accept()))

            async def serve(route):
                rel = route.request.url.split("?")[0].removeprefix("http://panel.test/")
                if rel == "harness":
                    await route.fulfill(body=(HERE / "harness.html").read_text(), content_type="text/html")
                else:
                    await route.fulfill(body=(COMPONENT / rel).read_text(), content_type="text/javascript")

            await page.route("http://panel.test/**", serve)
            await page.goto(f"http://panel.test/harness?lang={lang}")
            if dark:
                await page.evaluate("document.documentElement.classList.add('dark')")
            await page.wait_for_function("!!customElements.get('switchbot-panel')")
            await page.evaluate("document.getElementById('p').hass = window.mockHass")
            await page.wait_for_timeout(300)
            return page

        async def shot(page, name):
            await page.screenshot(path=str(out / f"{name}.png"), full_page=True)

        async def ws(page, type_):
            return [m for m in await page.evaluate("window.wsLog") if m["type"] == type_]

        async def open_device(page, entry):
            await page.locator(f'#p a.item[data-entry="{entry}"]').click()
            await page.wait_for_timeout(250)

        async def tab(page, section):
            await page.locator(f'#p a.tab[data-section="{section}"]').click()
            await page.wait_for_timeout(300)

        async def back(page):
            await page.locator("#p .toolbar .icon-btn").click()
            await page.wait_for_timeout(200)

        def entity_row(page, name):
            return page.locator("#p sb-entity-row", has_text=name)


        # ------------------------------------------------- cover calibration wizards
        W = "#p sb-cover-calibration"

        async def cstep(page):
            return await page.eval_on_selector(W, "e => e._step || ''")

        async def wait_step(page, want, timeout=40):
            for _ in range(int(timeout * 5)):
                if await cstep(page) == want:
                    await page.wait_for_timeout(150)
                    return True
                await page.wait_for_timeout(200)
            check(False, f"wizard reaches {want} (at {await cstep(page)!r})", failures)
            return False

        async def wait_enabled(page, sel, timeout=30):
            loc = page.locator(f"{W} {sel}").first
            for _ in range(int(timeout * 5)):
                if await loc.count() and await loc.is_enabled():
                    return True
                await page.wait_for_timeout(200)
            check(False, f"{sel} becomes enabled at {await cstep(page)!r}", failures)
            return False

        async def c(page, sel):
            await page.locator(f"{W} {sel}").first.click()
            await page.wait_for_timeout(150)

        async def demo(page, ev):  # demo bar scenario switch
            await page.locator(f'#p .demo-bar [data-demo="{ev}"]').click()
            await page.wait_for_timeout(150)

        async def has_error(page):
            return await page.locator(f"{W} .alert.error").count() > 0

        async def open_wizard(page, entry, mode, theme):
            await open_device(page, entry)
            await tab(page, "calibration")
            await page.wait_for_timeout(400)
            await shot(page, f"30_{entry}_calibration_{theme}")
            await c(page, f"[data-mode={mode}]")
            await page.wait_for_timeout(400)

        async def finish_home(page, entry, name, theme):
            ok = await wait_step(page, "done")
            await shot(page, f"31_{entry}_{name}_done_{theme}")
            await c(page, "[data-act=home]")
            return ok

        # ------------------------------------------------- demo lights
        LIGHTS = ["demo_lightstrip", "demo_striplight3", "demo_floorlamp", "demo_neonlamp", "demo_rgbicwwstrip",
                  "demo_lightbars", "demo_outdoor", "demo_neonrope", "demo_candle",
                  "demo_ceiling", "demo_ceilingpro", "demo_ceilingrgbic", "demo_bulb"]

        async def call(page, domain, service, data):
            await page.evaluate(f"document.getElementById('p')._h.callService('{domain}', '{service}', {json.dumps(data)})")
            await page.wait_for_timeout(400)

        async def light_state(page, entity_id):
            return await page.evaluate(f"document.getElementById('p')._h.states['{entity_id}']")

        async def light_demos(page, theme):
            for entry in LIGHTS:
                await open_device(page, entry)
                await page.wait_for_timeout(300)
                check(await page.locator("#p sb-light-card svg.lightart").count() == 1, f"{entry} has its drawing", failures)
                await shot(page, f"40_{entry}_overview_{theme}")
                if entry == "demo_candle":
                    # brightness only, power-loss select, timer flag (docs/candle-warmer-lamp.md)
                    st = await light_state(page, "light.candle_demo")
                    check(st["attributes"]["supported_color_modes"] == ["brightness"]
                          and "effect_list" not in st["attributes"], "candle: brightness only", failures)
                    for eid in ("select.candle_demo_power_on_state", "binary_sensor.candle_demo_timer_running"):
                        check(await light_state(page, eid) is not None, f"candle has {eid}", failures)
                    check(await light_state(page, "switch.candle_demo_music") is None, "candle: no music", failures)
                if (theme == "light" and entry in ("demo_striplight3", "demo_rgbicwwstrip")) \
                        or entry in ("demo_candle", "demo_ceiling", "demo_ceilingrgbic", "demo_bulb"):
                    await tab(page, "settings")
                    await shot(page, f"41_{entry}_settings_{theme}")
                    await tab(page, "overview")
                await back(page)
            await bulb_demos(page, theme)  # both themes
            if theme != "light":
                return
            # RGBIC effect from the list, brightness, music mode
            await open_device(page, "demo_neonrope")
            card = "#p sb-light-card"
            opts = await page.locator(f"{card} select option").evaluate_all("els => els.map(e => e.value)")
            check(opts[1:4] == ["romance", "energy", "heartbeat"] and len(opts) == 27,
                  f"RGBIC effects in app order ({opts[:4]}, {len(opts)})", failures)
            await page.locator(f"{card} select").select_option("rainbow")
            await page.wait_for_timeout(500)
            st = await light_state(page, "light.neonrope_demo")
            check(st["state"] == "on" and st["attributes"]["effect"] == "rainbow"
                  and len(set(st["attributes"]["color_preview"])) > 1, f"effect starts the rope ({st['attributes']})", failures)
            await page.locator(f"{card} input[type=range]").evaluate(
                "e => { e.value = 30; e.dispatchEvent(new Event('change')); }")
            await page.wait_for_timeout(500)
            st = await light_state(page, "light.neonrope_demo")
            check(st["attributes"]["brightness"] == 77, f"brightness 30 % ({st['attributes']['brightness']})", failures)
            await shot(page, f"42_demo_neonrope_rainbow_{theme}")
            await page.locator('#p sb-entity-row sb-switch').nth(1).click()
            await page.wait_for_timeout(500)
            music = await light_state(page, "switch.neonrope_demo_music")
            st = await light_state(page, "light.neonrope_demo")
            check(music["state"] == "on" and st["attributes"]["effect"] is None, f"music mode on ({music['state']})", failures)
            await shot(page, f"42_demo_neonrope_music_{theme}")
            await back(page)
            # scenes: Strip Light 3 list and names
            await open_device(page, "demo_striplight3")
            labels = await page.locator(f"{card} select option").evaluate_all("els => els.map(e => e.textContent)")
            check(labels[1] == "Christmas" and len(labels) == 17, f"scenes labelled ({labels[:3]})", failures)
            await back(page)
            await ceiling_demos(page, theme)

        async def bulb_demos(page, theme):
            """Color Bulb (docs/color-bulb.md): presets from the bulb as effects, with their
            modes; white / colour / effect change the state; settings and usage sensors."""
            card = "#p sb-light-card"
            await open_device(page, "demo_bulb")
            labels = await page.locator(f"{card} select option").evaluate_all("els => els.map(e => e.textContent)")
            check(labels[1:] == ["Rainbow · Fade in", "Preset 1 · Breath, Flash",
                                 "Preset 2 · Fade in, Fade out", "Loop"],
                  f"bulb presets with their modes ({labels})", failures)
            check(await page.locator(f"{card} input.kelvin").count() == 1, "bulb: colour temperature slider", failures)
            for eid in ("select.bulb_demo_power_on_state", "number.bulb_demo_off_timer",
                        "sensor.bulb_demo_usage_day_time", "sensor.bulb_demo_usage_day_energy"):
                check(await light_state(page, eid) is not None, f"bulb has {eid}", failures)
            await shot(page, f"44_demo_bulb_rainbow_{theme}")
            await page.locator(f"{card} select").select_option("flickering")
            await page.wait_for_timeout(400)
            st = await light_state(page, "light.bulb_demo")
            check(st["attributes"]["effect"] == "flickering", f"bulb: preset 1 plays ({st['attributes']})", failures)
            await call(page, "light", "turn_on", {"entity_id": "light.bulb_demo", "color_temp_kelvin": 3000})
            st = await light_state(page, "light.bulb_demo")
            check(st["attributes"]["effect"] is None and st["attributes"]["color_mode"] == "color_temp",
                  f"bulb: white ends the effect ({st['attributes']})", failures)
            await shot(page, f"44_demo_bulb_white_{theme}")
            await call(page, "light", "turn_on", {"entity_id": "light.bulb_demo", "rgb_color": [0, 120, 255]})
            st = await light_state(page, "light.bulb_demo")
            check(st["attributes"]["color_mode"] == "rgb" and st["attributes"]["effect"] is None,
                  "bulb: colour mode", failures)
            await shot(page, f"44_demo_bulb_colour_{theme}")
            await call(page, "light", "turn_on", {"entity_id": "light.bulb_demo", "effect": "loop"})
            st = await light_state(page, "light.bulb_demo")
            check(st["attributes"]["effect"] == "loop", "bulb: loop plays", failures)
            await call(page, "select", "select_option", {"entity_id": "select.bulb_demo_power_on_state", "option": "off"})
            check((await light_state(page, "select.bulb_demo_power_on_state"))["state"] == "off",
                  "bulb: power-on state off", failures)
            await back(page)

        async def ceiling_demos(page, theme):
            """Ceiling Light: scenes, night light, key sound; RGBICWW Ceiling: two lights."""
            card = "#p sb-light-card"
            await open_device(page, "demo_ceiling")
            labels = await page.locator(f"{card} select option").evaluate_all("els => els.map(e => e.textContent)")
            check(labels[1:] == ["Full light", "Midnight", "Sleeping", "Reading", "Leisure", "Dining"],
                  f"ceiling scenes in app order ({labels})", failures)
            check(await page.locator(f"{card} input.kelvin").count() == 1, "ceiling: colour temperature slider", failures)
            await page.locator(f"{card} select").select_option("leisure")
            await page.wait_for_timeout(400)
            st = await light_state(page, "light.ceiling_demo")
            check((st["attributes"]["brightness"], st["attributes"]["color_temp_kelvin"], st["attributes"]["effect"])
                  == (127, 2700, "leisure"), f"scene Leisure: 50 %, 2700 K ({st['attributes']})", failures)
            await page.locator(f"{card} select").select_option("reading")
            await page.wait_for_timeout(400)
            st = await light_state(page, "light.ceiling_demo")
            check(st["attributes"]["effect"] == "full_light", "Reading shows as Full light (first match)", failures)
            await call(page, "light", "turn_on", {"entity_id": "light.ceiling_demo", "brightness_pct": 40})
            st = await light_state(page, "light.ceiling_demo")
            check(st["attributes"]["effect"] is None, "no scene after a brightness change", failures)
            await call(page, "switch", "turn_on", {"entity_id": "switch.ceiling_demo_night_light"})
            st = await light_state(page, "light.ceiling_demo")
            check(st["attributes"]["brightness"] == 51 and st["attributes"]["effect"] is None,
                  f"night light on ({st['attributes']['brightness']})", failures)
            await shot(page, f"43_demo_ceiling_night_{theme}")
            await call(page, "switch", "turn_off", {"entity_id": "switch.ceiling_demo_night_light"})
            st = await light_state(page, "light.ceiling_demo")
            check((st["attributes"]["brightness"], st["attributes"]["color_temp_kelvin"]) == (102, 6200),
                  f"night light off: last daylight back ({st['attributes']})", failures)
            await call(page, "switch", "turn_off", {"entity_id": "switch.ceiling_demo_sound"})
            check((await light_state(page, "switch.ceiling_demo_sound"))["state"] == "off", "key sound off", failures)
            await back(page)
            await open_device(page, "demo_ceilingrgbic")
            check(await page.locator(f"{card} .part").count() == 2, "RGBICWW ceiling: two parts on the card", failures)
            await call(page, "light", "turn_off", {"entity_id": "light.ceilingrgbic_demo_main_light"})
            main = await light_state(page, "light.ceilingrgbic_demo_main_light")
            ring = await light_state(page, "light.ceilingrgbic_demo_ring")
            check(main["state"] == "off" and ring["state"] == "on", "main light off, ring stays on", failures)
            await shot(page, f"43_demo_ceilingrgbic_ring_only_{theme}")
            await call(page, "light", "turn_on", {"entity_id": "light.ceilingrgbic_demo_main_light", "color_temp_kelvin": 6000})
            await call(page, "light", "turn_off", {"entity_id": "light.ceilingrgbic_demo_ring"})
            main = await light_state(page, "light.ceilingrgbic_demo_main_light")
            ring = await light_state(page, "light.ceilingrgbic_demo_ring")
            check(main["state"] == "on" and ring["state"] == "off", "ring off, main light on", failures)
            await shot(page, f"43_demo_ceilingrgbic_white_only_{theme}")
            await call(page, "light", "turn_on", {"entity_id": "light.ceilingrgbic_demo_ring", "effect": "christmas"})
            await back(page)

        async def cover_wizards(page, theme):
            # Curtain 3, U rail: Smart (firmware 2.2: pull to start), then Smart Correction
            await open_wizard(page, "demo_c3u", "smart", theme)
            await wait_step(page, "logo")
            await shot(page, f"31_demo_c3u_logo_{theme}")
            check(not await page.locator(f"{W} [data-act=next]").is_enabled(), "logo step needs the tick", failures)
            await c(page, ".check input")
            await c(page, "[data-act=next]")
            await wait_step(page, "magnet")
            await c(page, "[data-choice='0']")
            await wait_step(page, "pull")
            await shot(page, f"31_demo_c3u_pull_{theme}")
            await c(page, "[data-demo-step=pull]")
            await wait_step(page, "calibrating")
            await page.wait_for_timeout(1200)
            await shot(page, f"31_demo_c3u_calibrating_{theme}")
            await finish_home(page, "demo_c3u", "smart", theme)
            await page.wait_for_timeout(400)
            modes = await page.locator(f"{W} [data-mode]").evaluate_all("els => els.map(e => e.dataset.mode)")
            check(modes == ["smart", "custom", "correction"], f"Curtain 3 modes after an auto run {modes}", failures)
            await c(page, "[data-mode=correction]")
            await wait_step(page, "corrPull")
            await c(page, "[data-demo-step=pull]")
            await wait_step(page, "fixing")
            await shot(page, f"31_demo_c3u_fixing_{theme}")
            await finish_home(page, "demo_c3u", "correction", theme)
            await back(page)
            if theme != "light":
                await shot(page, "32_dark_narrow_cover_list")
                return
            # Curtain 3, I rail: Custom with jogs
            await open_wizard(page, "demo_c3i", "custom", theme)
            await wait_step(page, "logo")
            await c(page, ".check input")
            await c(page, "[data-act=next]")
            await wait_step(page, "close")
            await shot(page, "31_demo_c3i_close_light")
            await c(page, ".check input")
            await c(page, "[data-act=next]")
            await wait_step(page, "magnet")
            await c(page, "[data-choice='1']")
            await wait_step(page, "manualOpen")
            await wait_enabled(page, "[data-jog=right]")
            await c(page, "[data-jog=right]")
            await page.wait_for_timeout(700)
            await shot(page, "31_demo_c3i_jogging_light")
            check(not await page.locator(f"{W} [data-act=next]").is_enabled(), "no Next while jogging", failures)
            await c(page, "[data-jog=right]")
            await wait_enabled(page, "[data-act=next]")
            await c(page, "[data-act=next]")
            await wait_step(page, "manualClose")
            await wait_enabled(page, "[data-act=next]")
            await shot(page, "31_demo_c3i_manualClose_light")
            await c(page, "[data-act=next]")
            await finish_home(page, "demo_c3i", "custom", theme)
            await back(page)
            # Curtain 3 rod, firmware 2.1: older Smart, magnet missing then found, open side; timeout
            await open_wizard(page, "demo_c3rod", "smart", theme)
            await wait_step(page, "logo")
            await shot(page, "31_demo_c3rod_profile_light")
            await c(page, ".check input")
            await c(page, "[data-act=next]")
            await wait_step(page, "close")
            await c(page, ".check input")
            await c(page, "[data-act=next]")
            await wait_step(page, "magnet")
            await demo(page, "nomagnet")
            await c(page, "[data-choice='0']")
            await page.wait_for_timeout(1500)
            check(await has_error(page) and await cstep(page) == "magnet", "no magnet: error, step stays", failures)
            await shot(page, "31_demo_c3rod_nomagnet_light")
            await demo(page, "nomagnet")
            await c(page, "[data-choice='0']")
            await wait_step(page, "openSide")
            await shot(page, "31_demo_c3rod_openSide_light")
            await c(page, "[data-choice='1']")
            await finish_home(page, "demo_c3rod", "smart", theme)
            await demo(page, "timeout")
            await c(page, "[data-mode=smart]")
            await wait_step(page, "logo")
            await c(page, ".check input")
            await c(page, "[data-act=next]")
            await wait_step(page, "close")
            await c(page, ".check input")
            await c(page, "[data-act=next]")
            await wait_step(page, "magnet")
            await c(page, "[data-choice='1']")
            await wait_step(page, "openSide")
            await c(page, "[data-choice='0']")
            await page.wait_for_timeout(16000)
            check(await has_error(page), "motor never stops: timeout error", failures)
            await shot(page, "31_demo_c3rod_timeout_light")
            await c(page, "[data-act=home]")
            await demo(page, "timeout")
            await back(page)
            # Track 4 with solar panel: Smart, logo outside
            await open_wizard(page, "demo_t4solar", "smart", theme)
            await wait_step(page, "mount")
            await shot(page, "31_demo_t4solar_mount_light")
            await c(page, "[data-choice='1']")
            await wait_step(page, "calibrating")
            await page.wait_for_timeout(1000)
            await shot(page, "31_demo_t4solar_calibrating_light")
            await finish_home(page, "demo_t4solar", "smart", theme)
            await back(page)
            # Track 4 Extended Battery: route too short -> recalibrate -> finish anyway
            await open_device(page, "demo_t4bat")
            await tab(page, "calibration")
            await demo(page, "short")
            await c(page, "[data-mode=smart]")
            await wait_step(page, "mount")
            await c(page, "[data-choice='0']")
            await wait_step(page, "short")
            await shot(page, "31_demo_t4bat_short_light")
            await c(page, "[data-choice='0']")
            await wait_step(page, "mount")
            await c(page, "[data-choice='0']")
            await wait_step(page, "short")
            await c(page, "[data-choice='1']")
            await finish_home(page, "demo_t4bat", "short", theme)
            await demo(page, "short")
            await back(page)
            # Track 4 pair: Custom, cancelled half-way (exit frames)
            await open_wizard(page, "demo_t4pair", "custom", theme)
            await wait_step(page, "mount")
            await shot(page, "31_demo_t4pair_mount_light")
            await c(page, "[data-choice='0']")
            await wait_step(page, "manualOpen")
            await c(page, "[data-act=cancel]")
            await page.wait_for_timeout(600)
            check(await page.locator(f"{W} [data-mode]").count() > 0, "cancel returns to the mode list", failures)
            await back(page)
            # Roller Shade: full (stuck branch), route correction, open<=closed, obstacle, low battery
            await open_wizard(page, "demo_roller", "full", theme)
            await wait_step(page, "direction")
            await shot(page, "31_demo_roller_direction_light")
            await c(page, "[data-choice='0']")
            await wait_step(page, "rollUp")
            await wait_step(page, "stuckSel")
            await shot(page, "31_demo_roller_stuckSel_light")
            await c(page, "[data-choice='1']")
            await wait_step(page, "stuckHelp")
            await c(page, "[data-act=next]")
            await wait_step(page, "stuckSel")
            await c(page, "[data-choice='0']")
            await wait_step(page, "setOpen")
            await c(page, "[data-jog=down]")
            await page.wait_for_timeout(1200)
            await c(page, "[data-jog=down]")
            await wait_enabled(page, "[data-act=next]")
            await c(page, "[data-act=next]")
            await wait_step(page, "setClosed")
            check(not await page.locator(f"{W} [data-act=next]").is_enabled(), "Finish needs a jog first", failures)
            await c(page, "[data-jog=down]")
            await page.wait_for_timeout(1500)
            await c(page, "[data-jog=down]")
            await wait_enabled(page, "[data-act=next]")
            await shot(page, "31_demo_roller_setClosed_light")
            await c(page, "[data-act=next]")
            await finish_home(page, "demo_roller", "full", theme)
            await page.wait_for_timeout(300)
            await c(page, "[data-mode=route]")
            await wait_step(page, "stuckSel")
            await c(page, "[data-choice='0']")
            await finish_home(page, "demo_roller", "route", theme)
            await demo(page, "short")
            await c(page, "[data-mode=full]")
            await wait_step(page, "direction")
            await c(page, "[data-choice='0']")
            await wait_step(page, "stuckSel")
            await c(page, "[data-choice='0']")
            await wait_step(page, "setOpen")
            await c(page, "[data-act=next]")
            await wait_step(page, "setClosed")
            await c(page, "[data-jog=down]")
            await page.wait_for_timeout(800)
            await c(page, "[data-jog=down]")
            await wait_enabled(page, "[data-act=next]")
            await c(page, "[data-act=next]")
            await page.wait_for_timeout(1500)
            check(await has_error(page), "rolled-up below closed: error", failures)
            await shot(page, "31_demo_roller_open_below_closed_light")
            await c(page, "[data-act=home]")
            await demo(page, "short")
            await demo(page, "block")
            # the shade is low after the last run: rolling up meets the obstacle half-way
            await c(page, "[data-mode=full]")
            await wait_step(page, "direction")
            await c(page, "[data-choice='0']")
            await page.wait_for_timeout(9000)
            check(await has_error(page), "obstacle while rolling up: stuck error", failures)
            await shot(page, "31_demo_roller_stuck_light")
            await c(page, "[data-act=home]")
            await demo(page, "block")
            await demo(page, "lowbatt")
            await page.wait_for_timeout(300)
            check(not await page.locator(f"{W} [data-mode=full]").is_enabled(), "low battery: no calibration", failures)
            await shot(page, "31_demo_roller_lowbatt_light")
            await demo(page, "lowbatt")
            await back(page)
            # Blind Tilt horizontal: four points; vertical: wrong way
            await open_wizard(page, "demo_blindh", "tilt", theme)
            await wait_step(page, "b1")
            await shot(page, "31_demo_blindh_b1_light")
            await c(page, "[data-demo-step=turn]")
            await page.wait_for_timeout(2500)
            await c(page, "[data-act=next]")
            await wait_step(page, "b2")
            check(not await page.locator(f"{W} [data-act=next]").is_enabled(), "point 2 waits for the device", failures)
            for this, nxt in (("b2", "b3"), ("b3", "b4"), ("b4", "done")):
                await c(page, "[data-demo-step=turn]")
                await wait_enabled(page, "[data-act=next]")
                await shot(page, f"31_demo_blindh_{this}_light")
                await c(page, "[data-act=next]")
                await wait_step(page, nxt)
            await finish_home(page, "demo_blindh", "tilt", theme)
            await back(page)
            await open_wizard(page, "demo_blindv", "tilt", theme)
            await wait_step(page, "b1")
            await c(page, "[data-demo-step=turn]")
            await page.wait_for_timeout(2500)
            await c(page, "[data-act=next]")
            await wait_step(page, "b2")
            await c(page, "[data-demo-step=wrong_way]")
            await page.wait_for_timeout(1500)
            check(await has_error(page), "wrong-way turn: error", failures)
            await shot(page, "31_demo_blindv_wrong_way_light")
            await c(page, "[data-act=home]")
            await back(page)


        # ------------------------------------------------- lock calibration wizards
        L = "#p sb-lock-calibration"

        async def keypad_vision_demo(page, theme):
            """Demo Keypad Vision: a keypad with codes, cards and history (Vision art, fields)."""
            await open_device(page, "demo_keypad_vision")
            await page.wait_for_timeout(300)
            check(await page.locator("#p sb-keypad-status svg.keypadart.keypad_vision").count() == 1,
                  f"{theme}: Keypad Vision art in the overview", failures)
            check(await page.locator("#p sb-keypad-status .key").count() == 12,
                  f"{theme}: Vision art has the 4 x 3 keys", failures)
            text = await page.locator("#p sb-keypad-status .list").inner_text()
            check("recognition" in text.lower(),
                  f"{theme}: frequent wake-ups row ({text!r})", failures)
            await shot(page, f"50_{theme}_vision_overview")
            await tab(page, "passcodes")
            gate = page.locator('#p sb-keypad-view section.gate[data-manager="none"]')
            check(await gate.count() == 1 and await page.locator("#p sb-keypad-credentials").count() == 0,
                  f"{theme}: passcodes ask where credentials are managed first", failures)
            await shot(page, f"50b_{theme}_vision_manager_choice")
            await gate.locator('[data-act="manager-app"]').click()
            await page.locator('#p section.gate[data-manager="app"]').wait_for(timeout=5000)
            await tab(page, "biometrics")
            check(await page.locator('#p section.gate[data-manager="app"]').count() == 1
                  and await page.locator("#p sb-keypad-biometrics").count() == 0,
                  f"{theme}: managed in the app hides biometrics too", failures)
            await page.locator('#p section.gate [data-act="manager-ha"]').click()
            await page.locator("#p sb-keypad-biometrics").wait_for(timeout=5000)
            await tab(page, "passcodes")
            C = "#p sb-keypad-credentials"
            before = await page.locator(f"{C} .item").count()
            await page.locator(f'{C} [data-act="scan"]').click()
            await page.locator("#p sb-keypad-view .alert.success").wait_for(timeout=5000)
            found = page.locator(f'{C} .item[data-index="4"] .supporting')
            text = (await found.inner_text()).lower() if await found.count() else ""
            check(await page.locator(f"{C} .item").count() == before + 1
                  and "always" not in text and text,
                  f"{theme}: check keypad lists the app's passcode, validity unknown ({text!r})", failures)
            await page.locator('#p [data-act="new"]').click()
            options = await page.locator('#p [data-f="type"] option').evaluate_all("o => o.map(x => x.value)")
            check("periodic" not in options and "time_limited" in options,
                  f"{theme}: Vision fw 2.8 offers no periodic codes ({options})", failures)
            await shot(page, f"51_{theme}_vision_passcodes")
            await tab(page, "cards")
            await shot(page, f"52_{theme}_vision_cards")
            await tab(page, "schedule")
            await page.wait_for_timeout(300)
            S = "#p sb-keypad-schedule"
            periods = await page.locator(f"{S} .period").count()
            check(periods >= 2, f"{theme}: schedule read from the demo keypad ({periods} periods)", failures)
            await page.locator(f'{S} [data-act="period-add"]').click()
            new = page.locator(f"{S} .period").nth(periods)
            await new.locator('[data-day="6"]').click()  # Sunday off
            pressed = await new.locator(".chip.on").count()
            check(pressed == 6, f"{theme}: new period starts every day, a chip toggles ({pressed})", failures)
            await page.locator(f'{S} [data-act="schedule-use"]').click()
            await page.locator("#p sb-keypad-view .alert.success").wait_for(timeout=5000)
            head = (await page.locator(f"{S} .intro .headline").inner_text()).lower()
            check("follows" in head, f"{theme}: schedule in use after save ({head!r})", failures)
            check(await page.locator(f"{S} .period").count() == 3, f"{theme}: three periods saved", failures)
            await shot(page, f"54_{theme}_vision_schedule")
            await tab(page, "biometrics")
            await page.wait_for_timeout(200)
            B = "#p sb-keypad-biometrics"
            kinds = await page.locator(f"{B} section.card").evaluate_all("s => s.map(x => x.dataset.kind)")
            check(kinds == ["fingerprint", "face"], f"{theme}: Vision biometric kinds ({kinds})", failures)
            fp = page.locator(f'{B} section[data-kind="fingerprint"]')
            scans = await page.locator(f'{B} [data-act="bio-scan"]').count()
            check(scans == 0, f"{theme}: no Check keypad for biometrics ({scans})", failures)
            await shot(page, f"55_{theme}_vision_biometrics")
            await fp.locator('[data-act="bio-new"]').click()
            types = await fp.locator('[data-f="type"] option').evaluate_all("o => o.map(x => x.value)")
            check(types == ["permanent", "time_limited", "emergency"], f"{theme}: fingerprint types ({types})", failures)
            await fp.locator('[data-act="bio-start"]').click()
            await fp.locator('.wizard[data-phase="enroll"]').wait_for(timeout=5000)
            await page.wait_for_timeout(2300)
            await shot(page, f"56_{theme}_vision_fingerprint_enroll")
            await fp.locator('.wizard[data-phase="name"]').wait_for(timeout=10000)
            await fp.locator('[data-f="name"]').fill("Guest finger")
            await fp.locator('[data-act="bio-save"]').click()
            await page.locator("#p sb-keypad-view .alert.success").wait_for(timeout=5000)
            names = await fp.locator(".item .headline").all_inner_texts()
            check("Guest finger" in names, f"{theme}: enrolled fingerprint listed ({names})", failures)
            face = page.locator(f'{B} section[data-kind="face"]')
            await face.locator('[data-act="bio-new"]').click()
            types = await face.locator('[data-f="type"] option').evaluate_all("o => o.map(x => x.value)")
            check(types == ["permanent", "time_limited"], f"{theme}: no duress faces ({types})", failures)
            await face.locator('[data-act="bio-start"]').click()
            await face.locator('.wizard[data-phase="enroll"]').wait_for(timeout=5000)
            await page.wait_for_timeout(1600)
            hint = await face.locator('[data-f="enroll-text"]').inner_text()
            check(bool(hint.strip()), f"{theme}: face enrollment shows a hint ({hint!r})", failures)
            await shot(page, f"57_{theme}_vision_face_enroll")
            await face.locator('[data-act="bio-cancel"]').click()
            await tab(page, "history")
            await page.wait_for_timeout(300)
            rows = await page.locator("#p sb-history .item").count()
            check(rows == 7, f"{theme}: Vision demo history rows ({rows})", failures)
            sources = await page.locator("#p sb-history .supporting").all_inner_texts()
            check(any("face" in t for t in sources) and any("doorbell" in t for t in sources),
                  f"{theme}: face and doorbell sources ({sources})", failures)
            await shot(page, f"53_{theme}_vision_history")
            await back(page)

        async def keypad_vision_pro_demo(page, theme):
            """Demo Keypad Vision Pro: Pro art, periodic codes, schedule in use, palm veins."""
            await open_device(page, "demo_keypad_vision_pro")
            await page.wait_for_timeout(300)
            check(await page.locator("#p sb-keypad-status svg.keypadart.keypad_vision_pro").count() == 1,
                  f"{theme}: Keypad Vision Pro art in the overview", failures)
            await shot(page, f"58_{theme}_vision_pro_overview")
            await tab(page, "passcodes")
            await page.locator('#p [data-act="new"]').click()
            options = await page.locator('#p [data-f="type"] option').evaluate_all("o => o.map(x => x.value)")
            check("periodic" in options, f"{theme}: Pro fw 3.2 offers periodic codes ({options})", failures)
            await tab(page, "schedule")
            await page.wait_for_timeout(300)
            S = "#p sb-keypad-schedule"
            head = (await page.locator(f"{S} .intro .headline").inner_text()).lower()
            check("follows" in head and await page.locator(f"{S} .period").count() == 1,
                  f"{theme}: Pro schedule in use with one period ({head!r})", failures)
            await tab(page, "biometrics")
            await page.wait_for_timeout(200)
            B = "#p sb-keypad-biometrics"
            kinds = await page.locator(f"{B} section.card").evaluate_all("s => s.map(x => x.dataset.kind)")
            check(kinds == ["fingerprint", "face", "palm_vein"], f"{theme}: Pro biometric kinds ({kinds})", failures)
            palm = page.locator(f'{B} section[data-kind="palm_vein"]')
            rows = await palm.locator(".item").count()
            check(rows == 2, f"{theme}: Pro demo palm veins ({rows})", failures)
            await shot(page, f"59_{theme}_vision_pro_biometrics")
            await palm.locator('[data-act="bio-new"]').click()
            types = await palm.locator('[data-f="type"] option').evaluate_all("o => o.map(x => x.value)")
            check(types == ["permanent", "time_limited"], f"{theme}: no duress palms ({types})", failures)
            await palm.locator('[data-act="bio-start"]').click()
            await palm.locator('.wizard[data-phase="enroll"]').wait_for(timeout=5000)
            await page.wait_for_timeout(1600)
            hint = await palm.locator('[data-f="enroll-text"]').inner_text()
            check("palm" in hint.lower(), f"{theme}: palm enrollment hint ({hint!r})", failures)
            await shot(page, f"60_{theme}_vision_pro_palm_enroll")
            await palm.locator('.wizard[data-phase="name"]').wait_for(timeout=10000)
            await palm.locator('[data-f="name"]').fill("Guest palm")
            await palm.locator('[data-act="bio-save"]').click()
            await page.locator("#p sb-keypad-view .alert.success").wait_for(timeout=5000)
            check(await palm.locator(".item").count() == 3, f"{theme}: enrolled palm listed", failures)
            await tab(page, "history")
            await page.wait_for_timeout(300)
            sources = await page.locator("#p sb-history .supporting").all_inner_texts()
            check(any("palm" in t for t in sources), f"{theme}: palm vein history source ({sources})", failures)
            await shot(page, f"61_{theme}_vision_pro_history")
            await back(page)

        async def lstep(page):
            return await page.eval_on_selector(L, "e => e._mode ? (e._blocked ? 'jam' : (e._step || '')) : 'home'")

        async def lwait(page, want, timeout=40):
            for _ in range(int(timeout * 5)):
                if await lstep(page) == want:
                    await page.wait_for_timeout(250)
                    return True
                await page.wait_for_timeout(200)
            check(False, f"lock wizard reaches {want} (at {await lstep(page)!r})", failures)
            return False

        async def lenabled(page, sel="[data-act=next]", timeout=15):
            loc = page.locator(f"{L} {sel}").first
            for _ in range(int(timeout * 5)):
                if await loc.count() and await loc.is_enabled():
                    return True
                await page.wait_for_timeout(200)
            check(False, f"{sel} becomes enabled at {await lstep(page)!r}", failures)
            return False

        async def ldisabled(page, sel="[data-act=next]"):
            loc = page.locator(f"{L} {sel}").first
            return await loc.count() > 0 and not await loc.is_enabled()

        async def lc(page, sel):
            await page.locator(f"{L} {sel}").first.click()
            await page.wait_for_timeout(200)

        async def hand(page, action):  # demo: what the user does at the door
            await lc(page, f"[data-demo-step={action}]")
            await page.wait_for_timeout(1700)

        async def lshot(page, entry, name, theme):
            # a scrolled page puts the sticky toolbar in the middle of a full-page shot
            await page.evaluate("window.scrollTo(0, 0)")
            await page.wait_for_timeout(100)
            await shot(page, f"40_{entry}_{name}_{theme}")

        async def lock_log(page):  # demo mode: the demo lock simulator logs every action
            return await page.evaluate("window.sbDemoLockActions")

        async def actions_since(page, start):
            return [m["action"] for m in (await lock_log(page))[start:]]

        async def lopen(page, entry, theme, shot_home=True):
            await open_device(page, entry)
            await tab(page, "calibration")
            await page.wait_for_timeout(500)
            if shot_home:
                await lshot(page, entry, "home", theme)
            return await page.locator(f"{L} [data-mode]").evaluate_all("els => els.map(e => e.dataset.mode)")

        async def lmode(page, mode):
            start = len(await lock_log(page))
            await lc(page, f"[data-mode={mode}]")
            await page.wait_for_timeout(500)
            return start

        async def lock_wizards(page, theme):
            # demo_lock: Lock Ultra EU, Night Latch setting unknown, magnet not calibrated
            modes = await lopen(page, "demo_lock", theme)
            check(modes == ["auto", "manual", "half", "door"], f"Lock Ultra EU modes {modes}", failures)
            # auto, Night Latch: latch question, has_latch=True, auto steps, then the magnet
            t0 = await lmode(page, "auto")
            await lwait(page, "latch")
            await lshot(page, "demo_lock", "auto_latch", theme)
            await lc(page, "[data-act=latch-night]")
            await lwait(page, "auto1")
            await lshot(page, "demo_lock", "auto_auto1_nl", theme)
            await hand(page, "release_latch")
            await lc(page, "[data-act=next]")
            await lwait(page, "auto2")
            await lshot(page, "demo_lock", "auto_auto2_nl", theme)
            await lc(page, "[data-choice='0']")
            await lwait(page, "auto3")
            await lshot(page, "demo_lock", "auto_auto3_nl", theme)
            await lc(page, "[data-choice='0']")
            await lwait(page, "done")
            await lshot(page, "demo_lock", "auto_done_magnet", theme)
            await lc(page, "[data-choice='0']")  # Calibrate Magnet
            await lwait(page, "door1")
            await lshot(page, "demo_lock", "auto_door1", theme)
            await hand(page, "door_ajar")
            await lc(page, "[data-act=next]")
            await lwait(page, "door2")
            await lshot(page, "demo_lock", "auto_door2", theme)
            await hand(page, "door_close")
            await lc(page, "[data-act=next]")
            await lwait(page, "door_done", 30)
            await lshot(page, "demo_lock", "auto_door_done", theme)
            await lc(page, "[data-choice='0']")
            await lwait(page, "home")
            acts = await actions_since(page, t0)
            check(acts == ["start", "set_latch", "auto_record_unlocked", "auto_record_locked", "complete",
                           "start", "set_door_open", "set_door_closed", "test_lock", "complete"],
                  f"auto Night Latch + magnet actions {acts}", failures)
            latch = [m for m in (await lock_log(page))[t0:] if m.get("action") == "set_latch"]
            check(latch and latch[0]["has_latch"] is True, f"has_latch(01) for a night latch ({latch})", failures)
            # manual, One-Piece: unlocked position, Test Locking / Unlocking, then close and lock
            t0 = await lmode(page, "manual")
            await lwait(page, "latch")
            await lc(page, "[data-act=latch-onepiece]")
            await lwait(page, "m1")
            await lshot(page, "demo_lock", "manual_m1", theme)
            await hand(page, "turn_locked")
            await lc(page, "[data-act=next]")
            await lwait(page, "m2")
            check(await ldisabled(page), "m2: Next waits for >=10 deg", failures)
            await lshot(page, "demo_lock", "manual_m2_wait", theme)
            await hand(page, "turn_unlocked")
            await lenabled(page)
            await lshot(page, "demo_lock", "manual_m2", theme)
            await lc(page, "[data-act=next]")
            await lwait(page, "g3")
            await lshot(page, "demo_lock", "manual_g3", theme)
            await lc(page, "[data-act=next]")
            await lwait(page, "done")
            await lshot(page, "demo_lock", "manual_done", theme)
            await lc(page, "[data-choice='0']")
            await lwait(page, "close")
            await lshot(page, "demo_lock", "manual_close", theme)
            await lc(page, "[data-act=next]")
            await lwait(page, "home")
            acts = await actions_since(page, t0)
            check(acts == ["start", "set_lock_position", "set_unlock_position", "test_lock", "test_unlock",
                           "complete", "lock"], f"manual One-Piece actions {acts}", failures)
            # half-lock (Lock Ultra: no half_lock_start / half_lock_complete), retried once, then Partially-Lock on
            t0 = await lmode(page, "half")
            await lwait(page, "half1")
            check(await ldisabled(page), "half1: Next waits for >=10 deg", failures)
            await lshot(page, "demo_lock", "half_half1", theme)
            await hand(page, "turn_half")
            await lc(page, "[data-act=next]")
            await lwait(page, "half2")
            await lshot(page, "demo_lock", "half_half2", theme)
            await lc(page, "[data-choice='1']")
            await lwait(page, "half1")
            await hand(page, "turn_half")
            await lc(page, "[data-act=next]")
            await lwait(page, "half2")
            await lc(page, "[data-choice='0']")
            await lwait(page, "half_done")
            await lshot(page, "demo_lock", "half_done", theme)
            await lc(page, "[data-choice='0']")
            acts = await actions_since(page, t0)
            check(acts == ["notify", "half_lock_set_and_test", "half_lock_set_and_test", "half_lock_enable"],
                  f"Lock Ultra half-lock actions {acts}", failures)
            # auto: the motor stalls at each end (blocked state) before the flag -> no jam (app ignores lockState)
            await lmode(page, "auto")
            await lwait(page, "latch")
            await lc(page, "[data-act=latch-onepiece]")
            await hand(page, "turn_unlocked")
            await lc(page, "[data-act=next]")
            await lwait(page, "auto2")
            check(True, "auto: end-of-travel stall is not a jam", failures)
            await lc(page, "[data-act=cancel]")
            await lwait(page, "home")
            # jam while the motor drives: jam dialog, no step retry, "Check the installation"
            await demo(page, "block")
            await lmode(page, "manual")
            await lwait(page, "latch")
            await lc(page, "[data-act=latch-onepiece]")
            await lwait(page, "m1")
            await hand(page, "turn_locked")
            await lc(page, "[data-act=next]")
            await lwait(page, "m2")
            await hand(page, "turn_unlocked")
            await lenabled(page)
            await lc(page, "[data-act=next]")  # set_unlock_position drives the motor -> blocked
            await lwait(page, "jam")
            check(await page.locator(f"{L} [data-act=next]").count() == 0, "jam: no Next (no step retry)", failures)
            await lshot(page, "demo_lock", "jam", theme)
            await lc(page, "[data-act=install]")
            await lwait(page, "home")
            await lshot(page, "demo_lock", "jam_install", theme)
            await demo(page, "block")
            # low battery: no calibration
            await demo(page, "lowbatt")
            await page.wait_for_timeout(300)
            check(await ldisabled(page, "[data-mode=auto]"), "low battery: calibration unavailable", failures)
            await lshot(page, "demo_lock", "lowbatt", theme)
            await demo(page, "lowbatt")
            await back(page)

            # demo_lock_nl: Night Latch known -> no question; Next waits for the latch
            await lopen(page, "demo_lock_nl", theme)
            t0 = await lmode(page, "manual")
            await lwait(page, "m1")
            await hand(page, "turn_locked")
            await lc(page, "[data-act=next]")
            await lwait(page, "m2")
            await hand(page, "turn_unlocked")
            check(await ldisabled(page), "night latch: Next waits for the latch", failures)
            await lshot(page, "demo_lock_nl", "manual_m2_nl_nolatch", theme)
            await hand(page, "release_latch")
            await lenabled(page)
            await lshot(page, "demo_lock_nl", "manual_m2_nl", theme)
            await lc(page, "[data-act=next]")
            await lwait(page, "g3")
            await lshot(page, "demo_lock_nl", "manual_g3_nl", theme)
            await lc(page, "[data-act=next]")
            await lwait(page, "done")
            await lc(page, "[data-choice='0']")
            await lwait(page, "close")
            await lc(page, "[data-act=next]")
            await lwait(page, "home")
            acts = await actions_since(page, t0)
            check(acts[:3] == ["start", "set_lock_position", "set_latch_position"], f"night latch: set_latch_position ({acts})", failures)
            await back(page)

            # demo_lock_op: One-Piece known; auto "No" branch -> guided steps with the Done tick
            await lopen(page, "demo_lock_op", theme)
            t0 = await lmode(page, "auto")
            await lwait(page, "auto1")
            await lshot(page, "demo_lock_op", "auto_auto1", theme)
            await hand(page, "turn_unlocked")
            await lc(page, "[data-act=next]")
            await lwait(page, "auto2")
            await lshot(page, "demo_lock_op", "auto_auto2", theme)
            await lc(page, "[data-choice='1']")
            await lwait(page, "g1")
            check(await ldisabled(page), "g1: Next needs the Done tick", failures)
            await lshot(page, "demo_lock_op", "auto_g1", theme)
            await hand(page, "turn_locked")
            await lc(page, "[data-act=check]")
            await lc(page, "[data-act=next]")
            await lwait(page, "g2")
            await hand(page, "turn_unlocked")
            await lc(page, "[data-act=check]")
            await lshot(page, "demo_lock_op", "auto_g2", theme)
            await lc(page, "[data-act=next]")
            await lwait(page, "g3")
            await lshot(page, "demo_lock_op", "auto_g3", theme)
            await lc(page, "[data-act=next]")
            await lwait(page, "done")
            await lc(page, "[data-choice='0']")
            await lwait(page, "close")
            await lc(page, "[data-act=next]")
            await lwait(page, "home")
            acts = await actions_since(page, t0)
            check(acts == ["start", "set_latch", "auto_record_unlocked", "set_lock_position", "set_unlock_position",
                           "test_lock", "test_unlock", "complete", "lock"], f"auto guided actions {acts}", failures)
            latch = [m for m in (await lock_log(page))[t0:] if m.get("action") == "set_latch"]
            check(latch and latch[0]["has_latch"] is False, f"has_latch(00) for a one-piece lock ({latch})", failures)
            await back(page)

            # demo_lock_us: non-EU, no half-lock, no latch question; no answer -> timeout
            modes = await lopen(page, "demo_lock_us", theme)
            check(modes == ["auto", "manual", "door"], f"non-EU Lock Ultra modes {modes}", failures)
            await demo(page, "timeout")
            t0 = await lmode(page, "auto")
            await lwait(page, "auto1")
            await hand(page, "turn_unlocked")
            await lc(page, "[data-act=next]")
            await page.wait_for_timeout(31500)
            check(await lstep(page) == "auto1" and await page.locator(f"{L} .alert.error").count() == 1,
                  "no flag in 30 s: timeout error, step stays", failures)
            await lshot(page, "demo_lock_us", "timeout", theme)
            await lc(page, "[data-act=cancel]")
            await lwait(page, "home")
            acts = await actions_since(page, t0)
            check(acts == ["start", "auto_record_unlocked", "leave"], f"non-EU auto: no has_latch; cancel leaves ({acts})",
                  failures)
            await demo(page, "timeout")
            await back(page)

            # demo_lockpro: Lock Pro EU, latch question after p1, door ajar, two tests
            await lopen(page, "demo_lockpro", theme)
            t0 = await lmode(page, "pro")
            await lwait(page, "p1")
            await lshot(page, "demo_lockpro", "pro_p1", theme)
            await hand(page, "turn_locked")
            await lc(page, "[data-act=next]")
            await lwait(page, "latch")
            await lshot(page, "demo_lockpro", "pro_latch", theme)
            await lc(page, "[data-act=latch-night]")
            await lwait(page, "p2")
            await hand(page, "release_latch")
            await lenabled(page)
            await lshot(page, "demo_lockpro", "pro_p2_nl", theme)
            await lc(page, "[data-act=next]")
            await lwait(page, "p3")
            await hand(page, "door_ajar")
            check(await ldisabled(page), "p3: Next waits for the lock turned by hand", failures)
            await lshot(page, "demo_lockpro", "pro_p3_wait", theme)
            await hand(page, "lock_manual")
            await lenabled(page)
            await lshot(page, "demo_lockpro", "pro_p3", theme)
            await lc(page, "[data-act=next]")
            await lwait(page, "p4")
            await lshot(page, "demo_lockpro", "pro_p4", theme)
            await lc(page, "[data-act=next]")
            await lwait(page, "p5")
            await hand(page, "door_close")
            await lshot(page, "demo_lockpro", "pro_p5", theme)
            await lc(page, "[data-act=next]")
            await lwait(page, "pro_done")
            await lshot(page, "demo_lockpro", "pro_done", theme)
            await lc(page, "[data-choice='0']")
            acts = await actions_since(page, t0)
            check(acts == ["start", "set_lock_position_door_closed", "set_latch_position", "set_door_open",
                           "test_unlock", "test_lock", "complete"], f"Lock Pro actions {acts}", failures)
            # no magnet: Try Again stays, Skip still records the open door
            await demo(page, "nomagnet")
            t0 = await lmode(page, "pro")
            await lwait(page, "p1")
            await hand(page, "turn_locked")
            await lc(page, "[data-act=next]")
            await lwait(page, "latch")
            await lc(page, "[data-act=latch-onepiece]")
            await hand(page, "turn_unlocked")
            await lc(page, "[data-act=next]")
            await lwait(page, "p3")
            await hand(page, "lock_manual")
            await lc(page, "[data-act=next]")
            await lwait(page, "p3_nomagnet")
            await lshot(page, "demo_lockpro", "pro_nomagnet", theme)
            await lc(page, "[data-choice='0']")
            await lwait(page, "p3")
            await lc(page, "[data-act=next]")
            await lwait(page, "p3_nomagnet")
            await lc(page, "[data-choice='1']")
            await lwait(page, "p4")
            await demo(page, "nomagnet")
            # jam in the unlock test
            await demo(page, "block")
            await lc(page, "[data-act=next]")
            await lwait(page, "jam")
            await lshot(page, "demo_lockpro", "jam", theme)
            await demo(page, "block")
            await lc(page, "[data-act=recalibrate]")
            await lwait(page, "p1")
            await lc(page, "[data-act=cancel]")
            await lwait(page, "home")
            acts = await actions_since(page, t0)
            check(acts == ["start", "set_lock_position_door_closed", "set_unlock_position", "set_door_open",
                           "test_unlock", "leave", "start", "leave"], f"Lock Pro no magnet / jam actions {acts}", failures)
            await back(page)

            # demo_lock1: Lock (gen 1), normal lock type: one wizard, door against the frame, two tests
            modes = await lopen(page, "demo_lock1", theme)
            check(modes == ["lock1"], f"Lock (gen 1) modes {modes}", failures)
            t0 = await lmode(page, "lock1")
            await lwait(page, "l1")
            await lshot(page, "demo_lock1", "l1", theme)
            await lc(page, "[data-act=next]")  # always enabled, like the app
            await lwait(page, "l2")
            check(await ldisabled(page), "Lock l2: Next waits for the knob", failures)
            await lshot(page, "demo_lock1", "l2_wait", theme)
            await hand(page, "turn_unlocked")
            await lenabled(page)
            await lc(page, "[data-act=next]")
            await lwait(page, "l3")
            await hand(page, "door_against")
            check(await ldisabled(page), "Lock l3: Next waits for the lock turned by hand", failures)
            await hand(page, "lock_manual")
            await lenabled(page)
            await lshot(page, "demo_lock1", "l3", theme)
            await lc(page, "[data-act=next]")
            await lwait(page, "l4")
            await lshot(page, "demo_lock1", "l4", theme)
            await lc(page, "[data-act=next]")
            await lwait(page, "l5")
            await hand(page, "door_close")
            await lshot(page, "demo_lock1", "l5", theme)
            await lc(page, "[data-act=next]")
            await lwait(page, "classic_done")
            await lshot(page, "demo_lock1", "done", theme)
            await lc(page, "[data-choice='0']")
            acts = await actions_since(page, t0)
            check(acts == ["start", "set_lock_position_door_closed", "set_unlock_position_door_open", "notify_off",
                           "set_door_open", "notify", "test_unlock", "test_lock", "notify_off", "complete"],
                  f"Lock (gen 1) actions {acts}", failures)
            await back(page)

            # demo_lock1_nl: the lock reports a latch: the app's question; "need a key" -> set_latch_type, no unlock frame
            await lopen(page, "demo_lock1_nl", theme, shot_home=False)
            t0 = await lmode(page, "lock1")
            await lwait(page, "l1")
            await lc(page, "[data-act=next]")
            await lwait(page, "l2")
            await hand(page, "turn_unlocked")
            await lenabled(page)
            await lc(page, "[data-act=next]")
            await lwait(page, "latch1")
            await lshot(page, "demo_lock1_nl", "latch1", theme)
            await lc(page, "[data-choice='0']")
            await lwait(page, "l3")
            await hand(page, "door_against")
            await hand(page, "lock_manual")
            await lenabled(page)
            await lshot(page, "demo_lock1_nl", "l3_nl", theme)
            await lc(page, "[data-act=next]")
            await lwait(page, "l4")
            await lshot(page, "demo_lock1_nl", "l4_nl", theme)
            await lc(page, "[data-act=cancel]")
            await lwait(page, "home")
            acts = await actions_since(page, t0)
            check(acts == ["start", "set_lock_position_door_closed", "set_latch_type", "notify_off", "set_door_open",
                           "notify", "leave"], f"Lock night latch: latch type frame, no unlock frame; cancel leaves {acts}", failures)
            # "Yes, no key": the unlock frame as usual, no set_latch_type
            t0 = await lmode(page, "lock1")
            await lwait(page, "l1")
            await lc(page, "[data-act=next]")
            await lwait(page, "l2")
            await hand(page, "turn_unlocked")
            await lenabled(page)
            await lc(page, "[data-act=next]")
            await lwait(page, "latch1")
            await lc(page, "[data-choice='1']")
            await lwait(page, "l3")
            await lc(page, "[data-act=cancel]")
            await lwait(page, "home")
            acts = await actions_since(page, t0)
            check(acts == ["start", "set_lock_position_door_closed", "set_unlock_position_door_open", "leave"],
                  f"Lock latch 'no key': unlock frame, no latch type frame {acts}", failures)
            await back(page)

            # demo_lite: Lock Lite: test locking from the unlock step, close door, jam -> recalibrate commits (complete)
            modes = await lopen(page, "demo_lite", theme)
            check(modes == ["lite"], f"Lock Lite modes {modes}", failures)
            t0 = await lmode(page, "lite")
            await lwait(page, "t1")
            await lshot(page, "demo_lite", "t1", theme)
            await lc(page, "[data-act=next]")
            await lwait(page, "t2")
            check(await ldisabled(page), "Lite t2: Test Locking waits for the knob", failures)
            await hand(page, "turn_unlocked")
            await lenabled(page)
            await lshot(page, "demo_lite", "t2", theme)
            await lc(page, "[data-act=next]")
            await lwait(page, "t3")
            await lshot(page, "demo_lite", "t3", theme)
            await lc(page, "[data-act=next]")
            await lwait(page, "t4")
            await lshot(page, "demo_lite", "t4", theme)
            await lc(page, "[data-act=next]")
            await lwait(page, "classic_done")
            await lc(page, "[data-choice='0']")
            acts = await actions_since(page, t0)
            check(acts == ["start", "set_lock_position_door_closed", "set_unlock_position_door_open", "test_lock",
                           "test_unlock", "test_lock", "notify_off", "complete"], f"Lock Lite actions {acts}", failures)
            t0 = await lmode(page, "lite")
            await lwait(page, "t1")
            await lc(page, "[data-act=next]")
            await lwait(page, "t2")
            await hand(page, "turn_unlocked")
            await demo(page, "block")
            await lc(page, "[data-act=next]")
            await lwait(page, "jam")
            await lshot(page, "demo_lite", "jam", theme)
            await demo(page, "block")
            await lc(page, "[data-act=recalibrate]")
            await lwait(page, "t1")
            await lc(page, "[data-act=cancel]")
            await lwait(page, "home")
            acts = await actions_since(page, t0)
            check(acts == ["start", "set_lock_position_door_closed", "set_unlock_position_door_open", "test_lock",
                           "notify_off", "complete", "start", "leave"], f"Lock Lite jam: recalibrate commits {acts}",
                  failures)
            await back(page)

            # demo_ultramax: half_lock_start once, half_lock_complete on OK and on Cancel; door without magnet; jam
            await lopen(page, "demo_ultramax", theme)
            t0 = await lmode(page, "half")
            await lwait(page, "half1")
            await lshot(page, "demo_ultramax", "half_half1", theme)
            await hand(page, "turn_half")
            await lc(page, "[data-act=next]")
            await lwait(page, "half2")
            await lc(page, "[data-choice='1']")
            await lwait(page, "half1")
            await hand(page, "turn_half")
            await lc(page, "[data-act=next]")
            await lwait(page, "half2")
            await lshot(page, "demo_ultramax", "half_half2", theme)
            await lc(page, "[data-choice='0']")
            await lwait(page, "half_done")
            await lc(page, "[data-choice='0']")
            acts = await actions_since(page, t0)
            check(acts == ["notify", "half_lock_start", "half_lock_set_and_test", "half_lock_set_and_test",
                           "half_lock_complete", "half_lock_enable"], f"Ultra Max half-lock actions {acts}", failures)
            t0 = await lmode(page, "half")
            await lwait(page, "half1")
            await lc(page, "[data-act=cancel]")
            await lwait(page, "home")
            acts = await actions_since(page, t0)
            check(acts == ["notify", "half_lock_start", "leave"], f"Ultra Max half-lock cancel sends leave (half-lock exit) {acts}",
                  failures)
            await demo(page, "nomagnet")
            await lmode(page, "door")
            await lwait(page, "door1")
            await lshot(page, "demo_ultramax", "door_door1", theme)
            await lc(page, "[data-act=next]")
            await lwait(page, "door2")
            await lc(page, "[data-act=next]")
            await lwait(page, "door_nomagnet")
            await lshot(page, "demo_ultramax", "door_nomagnet", theme)
            await lc(page, "[data-choice='0']")
            await lwait(page, "door1")
            await lc(page, "[data-act=cancel]")
            await lwait(page, "home")
            await demo(page, "nomagnet")
            await demo(page, "block")
            await lmode(page, "manual")
            await lwait(page, "latch")
            await lc(page, "[data-act=latch-onepiece]")
            await lwait(page, "m1")
            await hand(page, "turn_locked")
            await lc(page, "[data-act=next]")
            await lwait(page, "m2")
            await hand(page, "turn_unlocked")
            await lenabled(page)
            await lc(page, "[data-act=next]")  # Test Locking on m2 drives the motor -> blocked
            await lwait(page, "jam")
            await lshot(page, "demo_ultramax", "jam", theme)
            await lc(page, "[data-act=cancel]")
            await lwait(page, "home")
            await demo(page, "block")
            await back(page)

        async def keypad_vision_demos(page, theme):
            await keypad_vision_demo(page, theme)
            await keypad_vision_pro_demo(page, theme)

        async def purifier_demo(page, theme):
            await open_device(page, "demo_purifier")
            await tab(page, "purifier_schedule")
            view = page.locator("#p sb-purifier-schedule")
            rows = view.locator("[data-schedule]")
            await rows.first.wait_for()
            check(await rows.count() == 2, f"{theme}: purifier reads two actions", failures)
            await view.locator('[data-act="purifier-read"]').click()
            await page.wait_for_timeout(600)
            check(await rows.count() == 2, f"{theme}: purifier reloads actions", failures)
            await view.locator('[data-act="purifier-edit"]').first.click()
            await view.locator('input[type="time"]').fill("09:15")
            await view.locator('[data-day="6"]').click()
            await view.locator('[data-act="purifier-action"]').select_option("on")
            await view.locator('[data-act="purifier-mode"]').select_option("1")
            await view.locator('[data-act="purifier-speed"]').fill("25")
            await view.locator('[data-act="purifier-speed"]').blur()
            await view.locator('[data-act="purifier-save"]').click()
            await view.locator('[data-schedule="0"] [data-act="purifier-edit"]').wait_for()
            check("09:15" in await rows.first.inner_text() and "25%" in await rows.first.inner_text(),
                  f"{theme}: purifier saves time and speed", failures)
            await view.locator('[data-act="purifier-edit"]').last.click()
            check(await view.locator('[data-act="purifier-save"]').is_disabled(),
                  f"{theme}: unknown repeat requires weekdays", failures)
            await view.locator('[data-day="0"]').click()
            check(await view.locator('[data-act="purifier-save"]').is_enabled(),
                  f"{theme}: selected weekday permits replacement", failures)
            await view.locator('[data-act="purifier-cancel"]').click()
            check(await rows.count() == 2, f"{theme}: purifier cancels edit", failures)
            await view.locator('[data-act="purifier-add"]').click()
            await view.locator('input[type="time"]').fill("12:34")
            await view.locator('[data-act="purifier-action"]').select_option("off")
            await view.locator('[data-act="purifier-save"]').click()
            await view.locator('[data-schedule="2"] [data-act="purifier-edit"]').wait_for()
            check(await rows.count() == 3 and "12:34" in await rows.last.inner_text(),
                  f"{theme}: purifier creates action", failures)
            await view.locator('[data-act="purifier-read"]').click()
            await page.wait_for_timeout(600)
            check(await rows.count() == 3, f"{theme}: purifier reloads created action", failures)
            await view.locator('[data-act="purifier-delete"]').nth(1).click()
            await view.locator('[data-schedule="2"]').wait_for(state="detached")
            check(await rows.count() == 2 and "12:34" in await rows.last.inner_text(),
                  f"{theme}: purifier deletes middle action", failures)
            await view.locator('[data-act="purifier-delete"]').last.click()
            await view.locator('[data-schedule="1"]').wait_for(state="detached")
            check(await rows.count() == 1, f"{theme}: purifier deletes final removable action", failures)
            check(await view.locator('[data-act="purifier-delete"]').is_disabled(),
                  f"{theme}: purifier protects final action", failures)
            await shot(page, f"55_{theme}_purifier_schedule")
            await back(page)

        # ------------------------------------------- harness devices (real-HA mode)
        async def panel_list(p):
            await shot(p, "01_devices")
            groups = await p.locator("#p h2.card-header").all_inner_texts()
            check(groups == ["Locks", "Keypads", "Plugs", "Sensors"], f"device groups {groups}", failures)
            check(await p.locator("#p a.item").count() == 5, "five devices listed", failures)

        async def sensor_corrections(p):
            # sensor that stores the correction itself
            await open_device(p, "e1")
            title = await p.locator("#p .main-title").inner_text()
            check(title == "Thermo Salon", f"title is the device name ({title})", failures)
            await shot(p, "02_sensor_overview")
            await tab(p, "correction")
            await p.wait_for_timeout(300)
            reads = [m for m in await ws(p, "ha_switchbot_ble/sensors/device_calibration") if m["action"] == "read"]
            check(len(reads) == 1, "stored correction read automatically once", failures)
            row = p.locator('#p .corr-row[data-key="temperature"]')
            raw = await row.locator('[data-f="raw"]').inner_text()
            check(raw == "21.1", f"measured = advertised - stored ({raw})", failures)
            await row.locator('[data-f="ref"]').fill("21.5")
            await row.locator('[data-act="ref"]').click()
            await row.locator('[data-act="save"]').click()
            await p.wait_for_timeout(400)
            sets = [m for m in await ws(p, "ha_switchbot_ble/sensors/device_calibration") if m["action"] == "set"]
            check(sets and sets[-1].get("temperature") == 0.4, f"saved correction 0.4 to the sensor ({sets})", failures)
            await shot(p, "03_sensor_devcal_saved")
            # an offset set in Home Assistant before stays editable until it is reset
            hrow = p.locator('#p .corr-row[data-key="humidity"]')
            check(await hrow.locator(".tag").count() == 0
                  and await hrow.locator('[data-f="offset"]').input_value() == "1.0",
                  "the earlier HA offset is shown", failures)
            await hrow.locator('[data-act="reset"]').click()
            await hrow.locator(".tag").wait_for()
            offs = await ws(p, "ha_switchbot_ble/sensors/set_offset")
            check(offs and offs[-1]["offset"] == 0, f"HA offset reset ({offs})", failures)
            await back(p)
            # sensor with an offset in Home Assistant
            await open_device(p, "e2")
            await tab(p, "correction")
            hrow = p.locator('#p .corr-row[data-key="humidity"]')
            for _ in range(3):
                await hrow.locator('[data-step="1"]').click()
            await p.evaluate("pushRaw('e2', 'humidity', 50)")
            await p.wait_for_timeout(100)
            await shot(p, "04_sensor_offset_draft")
            await hrow.locator('[data-act="save"]').click()
            await p.wait_for_timeout(200)
            offs = await ws(p, "ha_switchbot_ble/sensors/set_offset")
            check(offs and offs[-1]["offset"] == 2.3 and offs[-1]["key"] == "humidity", f"HA offset saved ({offs})", failures)
            await back(p)

        async def harness_lock(p):
            await open_device(p, "l1")
            tabs = await p.locator("#p a.tab").evaluate_all("els => els.map(e => e.dataset.section)")
            check(tabs == ["overview", "calibration", "settings", "history"], f"lock tabs {tabs}", failures)
            await shot(p, "05_lock_overview")
            await tab(p, "settings")
            await shot(p, "06_lock_settings")
            before_svc = len(await ws(p, "call_service"))
            await p.locator("#p sb-switch").first.click()
            await p.locator("#p select").first.select_option("fast")
            await p.wait_for_timeout(100)
            svc = (await ws(p, "call_service"))[before_svc:]
            check(
                [(m["domain"], m["service"]) for m in svc] == [("switch", "turn_off"), ("select", "select_option")],
                f"settings call services ({svc})",
                failures,
            )
            await tab(p, "history")
            await p.wait_for_timeout(200)
            await shot(p, "07_lock_history")
            first = await p.locator("#p sb-history .item .headline").first.inner_text()
            check(first == "Locked", f"newest history record first ({first})", failures)
            rows = await p.locator("#p sb-history .item").count()
            check(rows == 3, f"lock history without the restored duplicate ({rows})", failures)
            await tab(p, "calibration")
            await p.wait_for_timeout(200)
            await shot(p, "08_lock_calibration_home")
            modes = await p.locator("#p [data-mode]").evaluate_all("els => els.map(e => e.dataset.mode)")
            # the harness lock reports a non-EU lock type: no half-lock (EU only, as in the app)
            check(modes == ["auto", "manual", "door"], f"Lock Ultra modes {modes}", failures)
            # manual calibration end to end
            await p.locator('#p [data-mode="manual"]').click()
            await p.wait_for_timeout(300)
            await p.locator('#p [data-act="next"]').click()  # g1: locked position
            await p.wait_for_timeout(300)
            disabled = await p.locator('#p [data-act="next"]').is_disabled()
            check(disabled, "g2 waits for the knob to turn", failures)
            await shot(p, "09_lock_manual_g2")
            await p.evaluate("setLock({ knob_angle: 30, lock_state: 1 })")
            await p.wait_for_timeout(100)
            await p.locator('#p [data-act="next"]').click()  # g2 -> test lock
            await p.wait_for_timeout(600)
            await p.locator('#p [data-act="next"]').click()  # g3 -> test unlock + complete
            await p.wait_for_timeout(600)
            await shot(p, "10_lock_manual_done")
            actions = [m["action"] for m in await ws(p, "ha_switchbot_ble/calibration/action")]
            check(
                actions == ["start", "set_lock_position", "set_unlock_position", "test_lock", "test_unlock", "complete"],
                f"manual calibration actions {actions}",
                failures,
            )
            await back(p)

        async def harness_keypad(p):
            await open_device(p, "k1")
            await shot(p, "11_keypad_overview")
            await p.locator('#p [data-action="cancel_passcode_lockout"]').click()
            await p.wait_for_timeout(200)
            check(await p.locator('#p [data-action="cancel_passcode_lockout"]').count() == 0, "lockout lifted", failures)
            await tab(p, "passcodes")
            await p.locator('#p [data-act="new"]').click()
            await p.locator('#p [data-f="name"]').fill("Guest")
            await p.locator('#p [data-f="type"]').select_option("time_limited")
            await shot(p, "12_keypad_passcode_form")
            await p.locator('#p [data-act="passcode-save"]').click()
            await p.wait_for_timeout(200)
            added = [m for m in await ws(p, "ha_switchbot_ble/keypad/op") if m["op"] == "add_passcode"]
            check(added and added[-1]["data"]["type"] == "time_limited" and added[-1]["data"]["end"], f"passcode added ({added})", failures)
            msg = await p.locator("#p .alert.success").inner_text()
            check("Passcode #7" in msg, f"saved code shown once ({msg})", failures)
            await shot(p, "13_keypad_passcodes")
            await tab(p, "settings")
            before_svc = len(await ws(p, "call_service"))
            await p.locator("#p sb-switch").first.click()
            await p.wait_for_timeout(100)
            svc = (await ws(p, "call_service"))[before_svc:]
            check([(m["domain"], m["service"], m["entity_id"]) for m in svc]
                  == [("switch", "turn_on", "switch.keypad_wejscie_dzwiek")], f"keypad setting entity ({svc})", failures)
            await shot(p, "14_keypad_settings")
            await tab(p, "history")
            await p.wait_for_timeout(200)
            rows = await p.locator("#p sb-history .item").count()
            check(rows > 0, f"keypad history from the event entity ({rows})", failures)
            await shot(p, "15_keypad_history")
            await back(p)

        async def harness_plug(p):  # unavailable plug
            await open_device(p, "p1")
            await tab(p, "settings")
            await shot(p, "16_plug_settings_unavailable")
            await back(p)

        async def dark_list(p):
            await shot(p, "20_dark_narrow_devices")

        async def dark_lock_auto(p):
            await open_device(p, "l1")
            await tab(p, "calibration")
            await p.locator('#p [data-mode="auto"]').click()
            await p.wait_for_timeout(400)
            await shot(p, "21_dark_narrow_auto")
            await back(p)

        # ------------------------------------------------------------ demo devices
        async def demo_list(p):
            await shot(p, "17_demo_devices")
            names = await p.locator("#p a.item .headline").all_inner_texts()
            # no fixed count: each family's parts open their own demo devices
            check(names and all(n.endswith("(demo)") for n in names) and len(set(names)) == len(names),
                  f"demo shows only demo devices, each once ({len(names)})", failures)
            groups = await p.locator("#p h2.card-header").all_inner_texts()
            check(groups == ["Locks", "Keypads", "Curtains and blinds", "Lights", "Switches", "Plugs",
                             "Appliances", "Sensors"], f"demo groups {groups}", failures)

        async def demo_layout(p):
            await open_device(p, "demo_plug")
            geo = await p.evaluate("""() => {
                const r = document.getElementById('p').shadowRoot;
                const bar = r.querySelector('.toolbar').getBoundingClientRect();
                const tabs = r.querySelector('.tabs').getBoundingClientRect();
                const demo = r.querySelector('.demo-toggle').getBoundingClientRect();
                return { gap: tabs.top - bar.bottom, overflow: document.documentElement.scrollWidth - innerWidth,
                         demoRight: innerWidth - demo.right };
            }""")
            check(geo["gap"] == 0 and geo["overflow"] <= 0 and geo["demoRight"] >= 8,
                  f"tabs sit under the toolbar, nothing overflows ({geo})", failures)
            await back(p)

        async def relay_shade_wizard(page, theme):  # a shade motor on a Relay Switch 2PM
            await open_wizard(page, "demo_r2pm", "relay_auto", theme)
            await wait_step(page, "autoReady")
            check(not await page.locator(f"{W} [data-act=next]").is_enabled(), "motor starts after the tick only", failures)
            await shot(page, f"33_demo_r2pm_ready_{theme}")
            await c(page, ".check input")
            await c(page, "[data-act=next]")
            await wait_step(page, "autoRun")
            await page.wait_for_timeout(700)
            await shot(page, f"33_demo_r2pm_running_{theme}")
            await wait_step(page, "autoEnd")
            await c(page, "[data-choice='0']")
            await finish_home(page, "demo_r2pm", "relay_auto", theme)
            if theme != "light":
                await back(page)
                return
            # the run takes too long: allow more time, then it works
            await demo(page, "timeout")
            await c(page, "[data-mode=relay_auto]")
            await c(page, ".check input")
            await c(page, "[data-act=next]")
            await wait_step(page, "autoTimeout")
            await shot(page, "33_demo_r2pm_timeout_light")
            await c(page, "[data-choice='0']")
            await wait_step(page, "autoReady")
            await c(page, ".check input")
            await c(page, "[data-act=next]")
            await wait_step(page, "autoEnd")
            await c(page, "[data-choice='0']")
            await finish_home(page, "demo_r2pm", "after more time", theme)
            # manual: direction, both ends by hand, wall switch
            await c(page, "[data-mode=relay_manual]")
            await wait_step(page, "manualDirection")
            await c(page, "[data-jog=down]")
            await page.wait_for_timeout(900)
            await shot(page, "33_demo_r2pm_direction_light")
            await c(page, "[data-choice='0']")
            await page.wait_for_timeout(300)
            check(await cstep(page) == "manualDirection", "swapping the direction keeps the step", failures)
            await c(page, "[data-choice='1']")
            await wait_step(page, "manualOpen")
            check(not await page.locator(f"{W} [data-act=next]").is_enabled(), "open position needs a jog first", failures)
            await c(page, "[data-jog=up]")
            await page.wait_for_timeout(700)
            await c(page, "[data-jog=up]")
            await wait_enabled(page, "[data-act=next]")
            await c(page, "[data-act=next]")
            await wait_step(page, "manualClose")
            await c(page, "[data-act=next]")
            await wait_step(page, "manualClosing")
            await page.wait_for_timeout(1500)
            await c(page, "[data-act=pause]")
            await wait_step(page, "manualClosed")
            await shot(page, "33_demo_r2pm_closed_light")
            await c(page, "[data-choice='0']")  # not there yet: again
            await wait_step(page, "manualOpen")
            await c(page, "[data-jog=up]")
            await page.wait_for_timeout(500)
            await c(page, "[data-jog=up]")
            await wait_enabled(page, "[data-act=next]")
            await c(page, "[data-act=next]")
            await wait_step(page, "manualClose")
            await c(page, "[data-act=next]")
            await wait_step(page, "manualClosed")
            await c(page, "[data-choice='1']")
            await wait_step(page, "manualConfirm")
            await c(page, "[data-choice='1']")
            await wait_step(page, "manualButtons")
            await shot(page, "33_demo_r2pm_buttons_light")
            await c(page, "[data-choice='0']")
            await c(page, "[data-choice='1']")
            await finish_home(page, "demo_r2pm", "relay_manual", theme)
            await back(page)

        async def demo_covers(p):  # every cover model / variant: overview (moving), settings
            for entry in ("demo_c3u", "demo_c3i", "demo_c3rod", "demo_t4solar", "demo_t4bat", "demo_t4pair",
                          "demo_roller", "demo_blindh", "demo_blindv", "demo_r2pm"):
                await open_device(p, entry)
                await p.locator('#p sb-entity-row button[aria-label="Close"]').first.click()
                await p.wait_for_timeout(700)
                state = await p.locator("#p sb-entity-row .state").first.inner_text()
                check("closing" in state.lower(), f"{entry} closes ({state})", failures)
                await shot(p, f"17a_{entry}_overview")
                await p.locator('#p sb-entity-row button[aria-label="Stop"]').first.click()
                await tab(p, "settings")
                await shot(p, f"17b_{entry}_settings")
                await back(p)

        async def demo_sensors(p):
            before = len(await p.evaluate("window.wsLog"))
            await open_device(p, "demo_thermo")
            await tab(p, "correction")
            await p.wait_for_timeout(1200)
            drow = p.locator('#p .corr-row[data-key="temperature"]')
            await drow.locator('[data-step="1"]').click()
            await drow.locator('[data-act="save"]').click()
            await p.wait_for_timeout(1200)
            await shot(p, "17b_demo_thermo_saved")
            flash = await drow.locator(".ok-text").count()
            check(flash == 1, "demo sensor correction saved", failures)
            await back(p)
            await open_device(p, "demo_co2")
            await shot(p, "17c_demo_co2_overview")
            await back(p)
            leaked = [m for m in (await p.evaluate("window.wsLog"))[before:] if str(m.get("type", "")).startswith("ha_switchbot_ble/")]
            check(not leaked, f"nothing of the demo reaches the real HA ({leaked})", failures)
            # water leak detector: alarm mode and mute are controls; volume, duration, interval and refresh are settings (#21)
            await open_device(p, "demo_leak")
            check(await p.locator('#p select[aria-label="Alarm mode"]').count() == 1
                  and await entity_row(p, "Mute alarm").locator("button.btn").count() == 1,
                  "leak overview: alarm mode select and mute button", failures)
            await shot(p, "18h_demo_leak_overview")
            await tab(p, "settings")
            volume = p.locator('#p select[aria-label="Alarm volume"]')
            check(await volume.count() == 1 and await p.locator('#p input[type="range"]').count() == 2
                  and await entity_row(p, "Refresh settings").locator("button.btn").count() == 1,
                  "leak settings: volume, duration and interval sliders, refresh", failures)
            await volume.select_option("high")
            await p.wait_for_timeout(500)
            check(await volume.input_value() == "high", "demo leak volume kept its value", failures)
            await shot(p, "18h2_demo_leak_settings")
            await back(p)
            await open_device(p, "demo_presence")
            await shot(p, "18i_demo_presence_overview")
            await back(p)

        async def hub_demos(page, theme):
            """Hub 2, Hub 3, Hub Mini Matter (docs/hubs.md): overview, settings, correction."""
            for entry in ("demo_hub2", "demo_hub3", "demo_hubmini"):
                await open_device(page, entry)
                await page.wait_for_timeout(300)
                await shot(page, f"50_{entry}_overview_{theme}")
                await tab(page, "settings")
                await shot(page, f"51_{entry}_settings_{theme}")
                await tab(page, "correction")
                await page.wait_for_timeout(1200)
                check(await page.locator('#p [data-act="devcal-read"]').count() == 1,
                      f"{entry}: correction stored in the hub", failures)
                await shot(page, f"52_{entry}_correction_{theme}")
                if theme == "light" and entry == "demo_hub2":
                    await tab(page, "overview")
                    check(await entity_row(page, "Mute alarm").locator("button.btn").count() == 1
                          and (await light_state(page, "binary_sensor.hub2_demo_alarm"))["state"] == "on",
                          "hub 2: alert active, mute button", failures)
                    await tab(page, "settings")
                    light = page.locator('#p select[aria-label="Status light"]')
                    check(await light.count() == 1 and await page.locator('#p input[type="range"]').count() == 1,
                          "hub 2 settings: status light select, panel brightness slider", failures)
                    await light.select_option("off")
                    await page.wait_for_timeout(500)
                    check(await light.input_value() == "off", "demo hub 2 status light kept its value", failures)
                if theme == "light" and entry == "demo_hubmini":
                    temp = await light_state(page, "sensor.hubmini_demo_temperature")
                    fault = await light_state(page, "binary_sensor.hubmini_demo_climate_sensor_fault")
                    check(temp["state"] == "unknown" and fault["state"] == "on",
                          "hub mini matter: no reading while its sensor cable is missing", failures)
                if theme == "light" and entry == "demo_hub3":
                    await tab(page, "settings")
                    check(await page.locator('#p select[aria-label="Language"]').count() == 1
                          and await page.locator('#p input[type="range"]').count() == 2
                          and await page.locator('#p select[aria-label="Detection sensitivity"]').count() == 1,
                          "hub 3 settings: language, screen and button brightness, sensitivity", failures)
                await back(page)

        async def demo_plug(p):
            await open_device(p, "demo_plug")
            await tab(p, "settings")
            await p.locator("#p select").first.select_option("off")
            await p.wait_for_timeout(500)
            val = await p.locator("#p select").first.input_value()
            check(val == "off", f"demo plug select kept its value ({val})", failures)
            await shot(p, "18_demo_plug_settings")
            await back(p)

        async def demo_bot(p):
            await open_device(p, "demo_bot")
            check(await entity_row(p, "Press").locator("button.btn").count() == 1, "bot overview: press button", failures)
            await tab(p, "settings")
            mode = p.locator('#p select[aria-label="Operating mode"]')
            hold = p.locator('#p input[type="number"]')
            check(await mode.count() == 1 and await hold.count() == 1
                  and await entity_row(p, "Reverse direction").locator("sb-switch").count() == 1,
                  "bot settings: operating mode, hold duration, reverse direction (#16)", failures)
            await mode.select_option("switch")
            await hold.fill("5")
            await hold.dispatch_event("change")
            await p.wait_for_timeout(500)
            check(await mode.input_value() == "switch" and await hold.input_value() == "5",
                  "demo bot settings kept their values", failures)
            await shot(p, "18h3_demo_bot_settings")
            await back(p)

        async def remote_demos(p, theme):  # both remotes: drawing, battery, no settings or controls
            for entry, art, battery in (("demo_remote", "remote", "80%"),
                                        ("demo_universal_remote", "universal_remote", "12%")):
                await open_device(p, entry)
                card = p.locator("#p sb-remote-card")
                check(await card.locator(f"svg.remoteart.{art}").count() == 1
                      and await card.locator(".meta").first.inner_text() == battery,
                      f"{entry}: own drawing and battery {battery}", failures)
                low = await card.locator("svg .led.alarm").count()
                check(low == (1 if battery == "12%" else 0), f"{entry}: low-battery light ({low})", failures)
                check(await p.locator('#p a.tab[data-section="settings"]').count() == 0
                      or await p.locator("#p sb-entity-settings sb-entity-row").count() == 0,
                      f"{entry}: no settings", failures)
                await shot(p, f"18h4_{entry}_{theme}")
                await back(p)

        async def demo_appliances(p):  # humidifier DND time, purifier off-timer, Fan 2 Pro
            await open_device(p, "demo_humidifier")
            await shot(p, "18a_demo_humidifier_overview")
            await tab(p, "settings")
            times = p.locator('#p input[type="time"]')
            check(await times.count() == 2, f"humidifier DND start/end time inputs ({await times.count()})", failures)
            await times.first.fill("21:30")
            await times.first.dispatch_event("change")
            await p.wait_for_timeout(500)
            check(await times.first.input_value() == "21:30", "demo DND start kept its value", failures)
            await shot(p, "18b_demo_humidifier_settings")
            await back(p)
            await open_device(p, "demo_purifier")
            await shot(p, "18c_demo_purifier_overview")
            box = p.locator('#p input[type="number"]').first
            await box.fill("90")
            await box.dispatch_event("change")
            await p.wait_for_timeout(500)
            check(await box.input_value() == "90", "demo purifier off-timer set", failures)
            await tab(p, "settings")
            await shot(p, "18d_demo_purifier_settings")
            await back(p)
            await open_device(p, "demo_fanpro")
            await tab(p, "settings")
            await shot(p, "18e_demo_fanpro_settings")
            await back(p)

        async def demo_trv(p):
            await open_device(p, "demo_trv")
            await p.locator('#p button[aria-label="+"]').first.click()
            await p.wait_for_timeout(500)
            txt = await p.locator("#p sb-entity-row .temp").first.inner_text()
            check("22.5" in txt, f"demo TRV target raised to 22.5 ({txt!r})", failures)
            await shot(p, "18f_demo_trv_overview")
            await tab(p, "settings")
            await shot(p, "18g_demo_trv_settings")
            await back(p)

        async def demo_lockpro(p):
            await open_device(p, "demo_lockpro")
            await tab(p, "calibration")
            modes = await p.locator("#p [data-mode]").evaluate_all("els => els.map(e => e.dataset.mode)")
            check(modes == ["pro"], f"Lock Pro has only the Pro wizard ({modes})", failures)
            await p.locator('#p [data-mode="pro"]').click()
            await p.wait_for_timeout(600)
            await shot(p, "19_demo_lockpro_p1")
            await p.locator('#p sb-lock-calibration [data-act="cancel"]').click()
            await p.wait_for_timeout(400)
            await back(p)

        async def polish(_p):  # the panel's second language, on a page of its own
            p = await page_for(lang="pl")
            groups = await p.locator("#p h2.card-header").all_inner_texts()
            check(groups == ["Zamki", "Klawiatury", "Gniazdka", "Czujniki"], f"Polish device groups {groups}", failures)
            await open_device(p, "e2")
            await tab(p, "correction")
            await shot(p, "22_pl_correction")

        # ------------------------------------------------------------------ families
        # Each part starts and ends on the device list. Per family:
        #   harness: real-HA mode, light theme   demo: demo mode, light theme
        #   themed:  demo mode, light then dark (narrow)   dark: real-HA mode, dark (narrow)
        #   last:    after everything else
        families = {
            "panel": {"harness": [panel_list], "demo": [demo_list, demo_layout], "dark": [dark_list],
                      "last": [polish]},
            "sensors": {"harness": [sensor_corrections], "demo": [demo_sensors]},
            "locks": {"harness": [harness_lock], "demo": [demo_lockpro], "themed": [lock_wizards],
                      "dark": [dark_lock_auto]},
            "keypads": {"harness": [harness_keypad], "themed": [keypad_vision_demos]},
            "plugs": {"harness": [harness_plug], "demo": [demo_plug], "themed": [relay_shade_wizard]},
            "buttons": {"demo": [demo_bot], "themed": [remote_demos]},
            "covers": {"demo": [demo_covers], "themed": [cover_wizards]},
            "lights": {"themed": [light_demos]},
            "air": {"demo": [demo_appliances], "themed": [purifier_demo]},
            "climate": {"demo": [demo_trv]},
            "hubs": {"themed": [hub_demos]},
        }
        unknown = set(only or ()) - set(families)
        if unknown:
            print(f"unknown families {sorted(unknown)}; choose from {sorted(families)}")
            return 2
        chosen = [families[name] for name in (only or families)]

        def parts(stage):
            return [part for family in chosen for part in family.get(stage, [])]

        async def demo_mode(p):
            await p.locator("#p .demo-toggle").click()
            await p.wait_for_timeout(300)

        p = await page_for()
        for part in parts("harness"):
            await part(p)
        await demo_mode(p)
        for part in parts("demo"):
            await part(p)
        for part in parts("themed"):
            await part(p, "light")
        p = await page_for(dark=True, width=390)
        for part in parts("dark"):
            await part(p)
        if parts("themed"):
            await demo_mode(p)
            for part in parts("themed"):
                await part(p, "dark")
        for part in parts("last"):
            await part(p)
        await browser.close()

    print("errors:", json.dumps(errors, indent=1))
    return 1 if failures or errors else 0


if __name__ == "__main__":
    args = sys.argv[1:]
    only = args[args.index("--only") + 1:] if "--only" in args else None
    if "--changed" in args:
        from affected import ALL, default_base, families_for

        rest = args[args.index("--changed") + 1:]
        found = families_for(rest[0] if rest else default_base())
        if not found:
            print("no panel change: nothing to run")
            sys.exit(0)
        only = None if ALL in found else sorted(found)
        print("families:", "all" if only is None else " ".join(only))
    sys.exit(asyncio.run(main(Path(args[0]), only)))
