#!/usr/bin/env python3
"""Every tab of the Security Incidents page, at several window widths and in every language: nothing may
reach past its card and the page may not become wider than the window.

Run it against a site with REAL data (names there are longer than test data); it only opens tabs.
    UI_URL=https://<host>:8990 UI_USER=... UI_PASS=... python3 scripts/ui-tab-width-check.py
"""
import os
import sys

from playwright.sync_api import sync_playwright

BASE = os.environ.get("UI_URL", "https://localhost:8990").rstrip("/")
WIDTHS = (1440, 1100, 390)
PAST = """() => { const bad = [], vis = e => e && e.offsetParent;
  document.querySelectorAll('.card table, .card .table-wrap, .card pre, .card code').forEach(e => { if (!vis(e)) return;
    const c = e.closest('.card').getBoundingClientRect().right, r = e.getBoundingClientRect().right;
    for (let x = e.parentElement; x && !x.classList.contains('card'); x = x.parentElement) if (getComputedStyle(x).overflowX !== 'visible') return;
    if (r > c + 1) bad.push(`${e.tagName}.${e.className || e.id} +${Math.round(r - c)}`); });
  if (document.documentElement.scrollWidth > innerWidth + 1) bad.push('page ' + document.documentElement.scrollWidth);
  return bad.slice(0, 4); }"""


def main() -> int:
    bad = 0
    with sync_playwright() as pw:
        b = pw.chromium.launch()
        try:
            pg = b.new_context(ignore_https_errors=True, viewport={"width": 1440, "height": 1000}).new_page()
            pg.goto(BASE + "/login")
            pg.fill("input[name=username]", os.environ.get("UI_USER", "admin"))
            pg.fill("input[name=password]", os.environ["UI_PASS"])
            pg.click("button[type=submit]")
            pg.wait_for_load_state("networkidle")
            if "/login" in pg.url:
                print("FAIL sign-in refused")
                return 1
            for w in WIDTHS:
                pg.set_viewport_size({"width": w, "height": 1000})
                for lang in ("zh-TW", "en", "ja"):
                    pg.evaluate("l => setLang(l)", lang)
                    pg.goto(BASE + "/security")
                    pg.wait_for_timeout(1500)
                    for tab in pg.evaluate("() => [...document.querySelectorAll('#sec-tabs [data-arg]')].map(e => e.dataset.arg)"):
                        pg.evaluate("t => document.querySelector(`#sec-tabs [data-arg=${t}]`).click()", tab)
                        pg.wait_for_timeout(1200)
                        got = pg.evaluate(PAST)
                        bad += bool(got)
                        if got:
                            print(f"FAIL {w} px {lang} {tab}: {'; '.join(got)}")
        finally:
            b.close()
    print("RESULT:", "ALL PASS" if not bad else f"{bad} FAILED")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
