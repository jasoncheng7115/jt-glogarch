"""Security settings in a real browser: the schedule switch locks only the interval, the AI and digest
switches lock their own fields, a locked select does not open, Save shows its result next to the button and
an edit clears it. UI_URL / UI_USER / UI_PASS (a Graylog account the page accepts), OUT for screenshots,
argument light|dark. It turns the schedule switch OFF and saves the form: run it against a test instance
only, never a site whose scheduled analysis is on."""
import asyncio, sys
from playwright.async_api import async_playwright
import os
import tempfile
U = os.environ.get("OUT", tempfile.gettempdir())
USER, PASS = os.environ["UI_USER"], os.environ["UI_PASS"]
BASE = os.environ.get("UI_URL", "https://localhost:8990").rstrip("/")

async def main(theme):
    async with async_playwright() as p:
        b = await p.chromium.launch()
        ctx = await b.new_context(viewport={"width": 1436, "height": 900}, ignore_https_errors=True)
        page = await ctx.new_page()
        errs = []
        page.on("pageerror", lambda e: errs.append(str(e)))
        page.on("console", lambda m: errs.append("console " + m.type + ": " + m.text) if m.type in ("error", "warning") else None)
        page.on("requestfinished", lambda r: print("  req", r.method, r.url.split("18995")[1][:60]) if "security/settings" in r.url else None)
        page.on("requestfailed", lambda r: print("  FAILED", r.method, r.url.split("18995")[1][:60], r.failure))
        await page.goto(BASE + "/login")
        await page.evaluate(f"localStorage.setItem('jt-glogarch-lang','zh-TW'); localStorage.setItem('jt-glogarch-theme','{theme}')")
        await page.fill("input[name=username]", USER); await page.fill("input[name=password]", PASS)
        await page.click("button[type=submit]"); await page.wait_for_load_state("networkidle")
        await page.goto(BASE + "/security"); await page.wait_for_timeout(2500)
        await page.click("[data-act=secToggleSettings]"); await page.wait_for_timeout(1500)
        st = lambda: page.evaluate("""() => ({en: document.getElementById('sec-s-enabled').checked,
            interval: document.getElementById('sec-s-interval').disabled, server: document.getElementById('sec-s-server').disabled,
            window: document.getElementById('sec-s-window').disabled, aimin: document.getElementById('sec-s-ai-min').disabled,
            aiminSkin: document.querySelector('.custom-select[data-for=sec-s-ai-min]').classList.contains('is-disabled'),
            dgcron: document.getElementById('sec-s-dg-cron').disabled})""")
        print("initial", await st())
        # schedule switch on -> off
        if not (await st())["en"]:
            await page.click("label:has(#sec-s-enabled) .tgl-track"); await page.wait_for_timeout(300)
            print("after on ", await st())
        await page.click("label:has(#sec-s-enabled) .tgl-track"); await page.wait_for_timeout(300)
        print("after off", await st())
        # a locked select must not open
        await page.click(".custom-select[data-for=sec-s-ai-min] .custom-select-trigger", force=True)
        print("locked select opened:", await page.evaluate("!!document.querySelector('.custom-select[data-for=sec-s-ai-min].open')"))
        btn = page.locator("#sec-set-save-btn"); await btn.scroll_into_view_if_needed()
        await btn.click()
        for i in range(30):
            await page.wait_for_timeout(500)
            if "…" not in await page.evaluate("document.getElementById('sec-set-status').textContent"):
                break
        print("waited", (i + 1) * 0.5, "s")
        print("status:", await page.evaluate("document.getElementById('sec-set-status').textContent"),
              "| visible:", await page.locator("#sec-set-status").is_visible())
        await page.screenshot(path=f"{U}/save_{theme}.png")
        await page.locator(".sec-set-g").first.scroll_into_view_if_needed()
        await page.screenshot(path=f"{U}/sched_{theme}.png")
        await page.locator("#sec-s-ai-auto").scroll_into_view_if_needed()
        await page.evaluate("window.scrollBy(0, 120)")
        await page.screenshot(path=f"{U}/ai_{theme}.png")
        await page.fill("#sec-s-window", "151"); await page.wait_for_timeout(200)
        print("status after edit:", repr(await page.evaluate("document.getElementById('sec-set-status').textContent")))
        print("page errors:", errs)
        await b.close()
asyncio.run(main(sys.argv[1]))
