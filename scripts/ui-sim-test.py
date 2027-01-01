#!/usr/bin/env python3
"""Standard test: full browser SIMULATION of the main user flows.

    UI_URL=https://<host>:8990 UI_USER=localadmin UI_PASS=... \
    [GL_HOST=<import-target-ip> GL_USER=admin GL_PASS=...] \
    python3 scripts/ui-sim-test.py

Where this sits: `node --check` catches syntax, `js-undefined-check` catches
missing names, `ui-smoke` catches login/i18n breakage — this walks what a USER
does: every page, the import dialog end to end (autofill, custom-dropdown
painting, clear-section auto-load), settings (derived API URL, never
overwriting typed values), and the zh-TW/ja/en switch on every page. It asserts
the layer the user SEES — three shipped bugs each passed a check one layer
below (class vs route, <option> vs painted skin, syntax vs runtime).

With GL_* set, the clear-section check runs against the live target; without,
it only asserts the section's controls and collapsed state.
"""
import asyncio
import json
import os
import re
import sys

BASE = os.environ.get("UI_URL", "https://localhost:8990").rstrip("/")
USER = os.environ.get("UI_USER", "localadmin")
PW = os.environ.get("UI_PASS", "")
GL = {"host": os.environ.get("GL_HOST", ""), "user": os.environ.get("GL_USER", "admin"),
      "pw": os.environ.get("GL_PASS", "")}
PAGES = ["/", "/archives", "/offsite", "/jobs", "/schedules", "/notify-settings",
         "/logs", "/op-audit", "/reports", "/settings"]
FAIL = []


async def _until(pg, fn, timeout=15000):
    """Poll a page function: wait_for_function with a string needs eval, which the page's CSP refuses."""
    for _ in range(max(1, timeout // 250)):
        if await pg.evaluate(fn):
            return True
        await pg.wait_for_timeout(250)
    return False


def _totp(secret):
    """The code an authenticator app shows now (RFC 6238), without the product's own code."""
    import base64
    import hashlib
    import hmac
    import time
    d = hmac.new(base64.b32decode(secret), int(time.time() // 30).to_bytes(8, "big"), hashlib.sha1).digest()
    at = d[-1] & 15
    return f"{(int.from_bytes(d[at:at + 4], 'big') & 0x7fffffff) % 1_000_000:06d}"


async def _two_step(b):
    """Two-step sign-in, with real clicks: turn it on, sign in with it, turn it off. Last, in its own browser
    session; it leaves the account as it was (`glogarch two-step --off ACCOUNT` if it stops half way)."""
    pg = await (await b.new_context(ignore_https_errors=True)).new_page()
    errs = []
    pg.on("pageerror", lambda e: errs.append(str(e)))

    async def go(at):
        async with pg.expect_navigation(wait_until="load"):
            await pg.click(at)

    async def sign_in():
        await pg.goto(f"{BASE}/login", wait_until="load")
        await pg.fill("[name=username]", USER)
        await pg.fill("[name=password]", PW)
        await go("button[type=submit]")

    await sign_in()
    if pg.url.startswith(f"{BASE}/login/"):
        check("two-step sign-in: the account is free for the test", False, "it is already on, or required")
        return
    await go("a.sidebar-username")
    await pg.wait_for_selector("#ts-secret")
    secret = (await pg.inner_text("#ts-secret")).replace(" ", "")
    qr = await pg.evaluate("document.querySelector('.ts-qr svg').getBoundingClientRect().width")
    level = await pg.evaluate("(() => { const [a, c] = [...document.querySelectorAll('.ts-line input:not([type=hidden]), .ts-line button')].map(e => e.getBoundingClientRect()); return Math.abs(a.top - c.top) + Math.abs(a.bottom - c.bottom); })()")
    check("two-step sign-in: the name in the sidebar opens the set-up page with a QR code", qr > 100 and level < 1.5, f"{qr:.0f} px, {level}")
    await pg.fill("[name=code]", "000000")
    await go("button[type=submit]")
    check("two-step sign-in: a wrong code is refused and the key stays", await pg.is_visible(".login-error")
          and (await pg.inner_text("#ts-secret")).replace(" ", "") == secret)
    await pg.fill("[name=code]", _totp(secret))
    await go("button[type=submit]")
    codes = await pg.locator("#ts-codes code").all_inner_texts()
    check("two-step sign-in: on, with ten recovery codes", len(set(codes)) == 10)
    if not codes:
        return
    await go("#ts-next")
    await go(".ts-back")
    await go(".logout-btn")
    await sign_in()
    on_code = pg.url == f"{BASE}/login/code"
    shut = await pg.evaluate("fetch('/api/archives').then(r => r.status)")
    await pg.goto(f"{BASE}/settings", wait_until="load")
    check("two-step sign-in: the password alone opens nothing", on_code and shut == 401 and "/login" in pg.url, f"{shut} {pg.url}")
    await sign_in()
    await pg.fill("[name=code]", codes[0])
    await go("button[type=submit]")
    check("two-step sign-in: a recovery code signs in", pg.url == f"{BASE}/", pg.url)
    await pg.goto(f"{BASE}/settings", wait_until="load")
    await pg.wait_for_selector("#settings-two-step table")
    row = await pg.inner_text("#settings-two-step table tbody")
    check("two-step sign-in: Settings lists the account and the codes left", USER in row and "9" in row.split(), row)
    await go("#settings-two-step a[href='/two-step']")
    await pg.fill("[name=code]", codes[1])
    await pg.press("[name=code]", "Enter")
    await pg.wait_for_timeout(600)
    check("two-step sign-in: Enter does not choose between new codes and turning it off",
          await pg.input_value("[name=code]") == codes[1] and not await pg.is_visible(".login-error"), pg.url)
    await go("button[value=off]")
    check("two-step sign-in: off again", await pg.is_visible("#ts-secret"))
    check("no JS errors in two-step sign-in", not errs, "; ".join(errs)[:200])


async def _tab(pg, which, row="#sec-tabs"):
    """A real click on a tab, through the "More" menu when it is behind it (1.68)."""
    at = f"{row} .arch-tab[data-arg={which}]"
    if await pg.evaluate("s => document.querySelector(s).classList.contains('tab-over')", at):
        k = await pg.evaluate("s => [...document.querySelector(s).parentElement.querySelectorAll('.tab-over')].indexOf(document.querySelector(s))", at)
        await pg.click(f"{row} .tab-more")
        await pg.click(f"#tab-menu button >> nth={k}")
    else:
        await pg.click(at)


def check(name, ok, detail=""):
    print(f"  {'PASS' if ok else 'FAIL'}: {name}" + (f" — {detail}" if detail else ""))
    if not ok:
        FAIL.append(name)


async def main():
    if not PW:
        print("Set UI_PASS (and optionally UI_URL / UI_USER / GL_*)."); return 2
    from playwright.async_api import async_playwright
    async with async_playwright() as p:
        b = await p.chromium.launch(args=["--no-sandbox"])
        pg = await (await b.new_context(ignore_https_errors=True)).new_page()
        errs = []
        pg.on("pageerror", lambda e: errs.append(f"pageerror: {e}"))
        # "Failed to fetch" = a request aborted by OUR navigation between
        # pages (the language switch re-triggers page loaders) — harness noise,
        # not a product error. CSP inline-style is a known pre-existing item.
        pg.on("console", lambda m: errs.append(f"console: {m.text}")
              if m.type == "error" and "Content Security Policy" not in m.text
              and "Failed to fetch" not in m.text else None)

        # 0) the pause after too many failed sign-ins: shown with its seconds, in each language
        await pg.goto(f"{BASE}/login?error=too_many&wait=120", wait_until="networkidle")
        said = []
        for lang in ("zh-TW", "ja", "en"):
            await pg.evaluate(f"setLang('{lang}')")
            said.append(await pg.inner_text(".login-error"))
        check("login: a paused sign-in says how long, in 3 languages",
              len(set(said)) == 3 and all(s.rstrip().endswith("120") for s in said), " | ".join(said))

        await pg.goto(f"{BASE}/login", wait_until="networkidle")
        await pg.fill("#username, input[name=username]", USER)
        await pg.fill("#password, input[name=password]", PW)
        await pg.click("button[type=submit], #loginBtn")
        await pg.wait_for_load_state("networkidle")

        # 1) every page loads, renders visible content, survives a zh<->en switch
        for path in PAGES:
            n0 = len(errs)
            await pg.goto(f"{BASE}{path}", wait_until="networkidle")
            await pg.wait_for_timeout(1200)
            body = (await pg.evaluate("document.body.innerText")) or ""
            for lang in ("zh-TW", "ja", "en"):
                await pg.evaluate(f"setLang('{lang}')")
                await pg.wait_for_timeout(250)
            # leaving while an answer is still arriving cuts it off, and the error lands on the next page
            await pg.wait_for_load_state("networkidle")
            await pg.wait_for_timeout(600)
            check(f"page {path}", len(errs) == n0 and len(body.strip()) > 50,
                  "; ".join(errs[n0:][:2]) or f"{len(body)} chars")

        # 1a) the data cannot be read (every request answers 500): a page must say so. "No records"
        # and an endless "Loading" are both wrong, and a settings form that was never filled
        # must not be saved: its missing tick boxes would be stored as "off".
        posts, n0 = [], len(errs)

        async def _broken(route):
            if route.request.method != "GET":
                posts.append(route.request.url)
            await route.fulfill(status=500, content_type="application/json", body='{"error": "ZZ-TEST-ERR"}')

        await pg.route("**/api/**", _broken)
        for path in PAGES + ["/security", "/ai-chat", "/alerting", "/packs", "/cluster-ops"]:
            await pg.goto(f"{BASE}{path}")
            await pg.wait_for_timeout(1500)
            waiting = await pg.evaluate("""() => [...document.querySelectorAll('.spinner-text')]
                .filter(e => e.offsetParent).map(e => (e.closest('[id]') || {}).id)""")
            said = await pg.evaluate("document.body.innerText.includes('ZZ-TEST-ERR')")
            check(f"unreadable data: {path} says so and does not wait for ever", said and not waiting,
                  f"said={said} waiting={waiting}")
            if path == "/notify-settings":
                await pg.click("[data-act=saveNotifySettings]")
            if path == "/settings":
                for act in ("saveOpenSearchConfig", "saveImportDefaults", "saveIpamConfig", "saveMispConfig",
                            "saveWebSearchConfig", "saveCveLookupConfig", "savePrivacyConfig"):
                    await pg.evaluate("a => document.querySelector(`[data-act=${a}]`).click()", act)
            await pg.wait_for_timeout(200)
        saved = [u for u in posts if u.split("?")[0].rstrip("/").endswith(
            ("/notify/config", "/config/opensearch", "/config/import-defaults", "/ipam/config", "/misp/config",
             "/web-search/config", "/cve-lookup/config", "/privacy/config"))]
        check("unreadable data: a settings form that was not read is not saved", not saved, str(saved))
        hard = [e for e in errs[n0:] if "Failed to load resource" not in e and "500" not in e]
        check("unreadable data: no JS errors", not hard, "; ".join(hard[:3]))
        del errs[n0:]
        await pg.unroute("**/api/**", _broken)

        # 1b) notification channels: the Zulip card (v1.17.0). Read-only - nothing
        # is saved. Only the API key is masked; URL, bot email, stream and topic
        # are plain fields (only actual secrets are masked).
        await pg.goto(f"{BASE}/notify-settings", wait_until="networkidle")
        await pg.wait_for_selector("#nf-zulip-enabled", timeout=10000)
        was_on = await pg.is_checked("#nf-zulip-enabled")
        if not was_on:
            await pg.click("#nf-zulip-enabled")
        check("notify: Zulip fields show when enabled", await pg.is_visible("#nf-zulip-server")
              and await pg.is_visible("#nf-zulip-key"))
        types = await pg.evaluate("""() => ['server', 'email', 'key', 'stream', 'topic']
            .map(k => document.getElementById('nf-zulip-' + k).type)""")
        check("notify: only the Zulip API key is masked",
              types == ["text", "text", "password", "text", "text"], str(types))
        if not was_on:
            await pg.click("#nf-zulip-enabled")
            # A channel that STARTED disabled is the case that broke: its fields
            # are hidden by an attribute, and the toggle used to set style only.
            check("notify: unticking Enable hides the fields again",
                  not await pg.is_visible("#nf-zulip-server"))

        # 2) import dialog end to end (what the user actually sees)
        await pg.goto(f"{BASE}/archives", wait_until="networkidle")
        await pg.wait_for_timeout(1200)
        aid = await pg.evaluate(
            "fetch('/api/archives?limit=1').then(r=>r.json()).then(d=>(d.archives||d.items||d)[0]?.id)")
        if aid:
            n0 = len(errs)
            await pg.evaluate(f"importSingle({aid!r})")
            await pg.wait_for_timeout(2500)
            host = await pg.eval_on_selector("#modal-gelf-host", "e=>e.value")
            api = await pg.eval_on_selector("#modal-target-api-url", "e=>e.value")
            check("import dialog opens, API URL derived from host",
                  (not host) or api == f"http://{host}:9000", f"host={host!r} api={api!r}")
            collapsed = await pg.evaluate(
                "document.getElementById('import-clear-target')?.open !== true")
            check("danger section collapsed by default", bool(collapsed))
            if GL["host"] and GL["pw"]:
                await pg.fill("#modal-target-api-url", f"http://{GL['host']}:9000")
                await pg.fill("#modal-target-api-user", GL["user"])
                await pg.fill("#modal-target-api-pass", GL["pw"])
                await pg.evaluate("document.getElementById('import-clear-target').open = true")
                await pg.evaluate(
                    "document.getElementById('import-clear-target').dispatchEvent(new Event('toggle'))")
                await pg.wait_for_timeout(5000)
                shown = await pg.evaluate(
                    "(document.querySelector('#clear-idx-select')?.closest('.custom-select')"
                    "?.querySelector('.custom-select-trigger')?.textContent || '').trim()")
                check("clear dropdown auto-loads and PAINTS a selection",
                      bool(shown) and shown != "—", f"visible: {shown!r}")
            check("no JS errors during import-dialog flow", len(errs) == n0,
                  "; ".join(errs[n0:][:2]))

        # 2a2) capacity estimate is MODE-aware: GELF warns about mixing into
        # the live default set; bulk states isolation (it used to compute
        # against the default set for BOTH modes).
        if GL["host"] and GL["pw"]:
            await pg.wait_for_timeout(4000)
            cap = await pg.evaluate(
                "(document.getElementById('import-capacity-estimate')||{}).textContent||''")
            if cap.strip():
                check("GELF capacity estimate warns about live-set mixing",
                      ("正式" in cap) or ("LIVE" in cap), cap[:80])
                await pg.evaluate("() => { document.querySelector('input[name=\"import-mode\"][value=\"bulk\"]').checked = true; onImportModeChange('bulk'); }")
                await pg.wait_for_timeout(4000)
                cap2 = await pg.evaluate(
                    "(document.getElementById('import-capacity-estimate')||{}).textContent||''")
                check("bulk capacity estimate states isolation",
                      ("隔離" in cap2) or ("尚未存在" in cap2) or ("isolated" in cap2)
                      or ("does not exist" in cap2), cap2[:80])
                if "尚未存在" in cap2 or "does not exist" in cap2:
                    check("new-set estimate is sane (no '0 indices', no spurious red)",
                          ("0 個索引" not in cap2) and ("可能不足" not in cap2)
                          and ("MAY NOT FIT" not in cap2), cap2[:110])
                await pg.evaluate("() => { document.querySelector('input[name=\"import-mode\"][value=\"gelf\"]').checked = true; onImportModeChange('gelf'); }")

        # 2b) schedules: cron shown human-readable (raw only as small/tooltip)
        await pg.goto(f"{BASE}/schedules", wait_until="networkidle")
        await pg.wait_for_timeout(1500)
        rows = await pg.evaluate(
            "document.querySelectorAll('table tbody tr').length")
        if rows:
            human = await pg.evaluate(
                "!!document.querySelector('.cron-human') && "
                "(document.querySelector('.cron-human').textContent||'').trim().length > 0")
            check("schedules cron is human-readable", bool(human))

        # 3) settings: suggestion follows host, typed value never overwritten
        await pg.goto(f"{BASE}/settings", wait_until="networkidle")
        await pg.wait_for_timeout(2000)
        if await pg.query_selector("#settings-imp-host"):
            was_suggestion = await pg.eval_on_selector(
                "#settings-imp-api-url", "e=>e.dataset.suggested === '1' || !e.value")
            was_suggestion = await pg.eval_on_selector(
                "#settings-imp-api-url", "e=>e.dataset.suggested === '1' || !e.value")
            await pg.fill("#settings-imp-host", "203.0.113.9")
            await pg.wait_for_timeout(300)
            v1 = await pg.eval_on_selector("#settings-imp-api-url", "e=>e.value")
            await pg.fill("#settings-imp-api-url", "http://keep.me:9000")
            await pg.fill("#settings-imp-host", "203.0.113.10")
            await pg.wait_for_timeout(300)
            v2 = await pg.eval_on_selector("#settings-imp-api-url", "e=>e.value")
            if was_suggestion:
                check("settings API-URL suggestion tracks host",
                      v1 == "http://203.0.113.9:9000", repr(v1))
            else:
                # a STORED value must stay put — that is the contract
                check("stored settings API URL not clobbered by host edit",
                      v1 and "203.0.113.9" not in v1, repr(v1))
            check("typed API URL never overwritten", v2 == "http://keep.me:9000", repr(v2))

        # 4) record search: the tab, the plan line, and the LAYOUT on expand.
        # The layout half is the point. Expanding a hit used to shrink the
        # table: the detail row's colspan was hardcoded to 6 while the column
        # picker had hidden two columns, so the browser invented the missing
        # ones and table-layout:fixed handed them a share of the width. No
        # backend test can see that — it is pure rendered geometry — so the
        # rows here are injected through the SAME _appendHit() the real search
        # uses, which makes the check independent of what this box happens to
        # have archived.
        await pg.goto(f"{BASE}/archives", wait_until="networkidle")
        await pg.wait_for_timeout(1200)
        n0 = len(errs)
        await pg.evaluate("archTab('search')")
        await pg.wait_for_timeout(2500)
        plan = await pg.evaluate(
            "(document.getElementById('search-plan')||{}).textContent||''")
        check("record search tab opens and plans the range",
              bool(plan.strip()), plan.strip()[:80] or "empty")

        # Three hits, each carrying a marker unique to its own record. Two was
        # not enough: every hit occupies two rows, so an index computed from
        # the row count is right for hit 0 by coincidence (2×0 = 0) and wrong
        # for every hit after it — which is exactly the bug that shipped,
        # showing the reader a record they had not clicked.
        await pg.evaluate("""() => {
            document.getElementById('search-table').classList.remove('is-hidden');
            const tb = document.getElementById('search-tbody');
            tb.innerHTML = '';
            for (let n = 0; n < 3; n++) _appendHit({
                timestamp: '2026-08-23T06:22:20.000Z', source: 'fw-lab-1',
                level: '6', message: 'x'.repeat(120) + ' n=' + n,
                archive_file: 'a_' + n + '.json.gz',
                doc: {source: 'fw-lab-1', port: 443, marker: 'ROW' + n},
            });
        }""")
        await pg.wait_for_timeout(300)
        before = await pg.evaluate(
            "() => { const t = document.getElementById('search-table');"
            "  const r = t.querySelector('tbody .scol-record');"
            "  return [Math.round(t.getBoundingClientRect().width),"
            "          Math.round(r.getBoundingClientRect().width)]; }")
        # Expand the SECOND hit, not the first — see above.
        await pg.evaluate("() => document.querySelectorAll('#search-tbody "
                          "tr:not(.hit-detail) button')[1].click()")
        await pg.wait_for_timeout(400)
        opened = await pg.evaluate(
            "() => { const tb = document.getElementById('search-tbody');"
            "  const open = [...tb.children].filter(r => r.classList.contains('hit-detail')"
            "      && !r.classList.contains('is-hidden'));"
            "  return [open.length, open[0] ? [...tb.children].indexOf(open[0]) : -1,"
            "          open[0] ? open[0].textContent : '']; }")
        check("expanding a row opens THAT row's record",
              opened[0] == 1 and opened[1] == 3 and "ROW1" in opened[2],
              f"open={opened[0]} at row {opened[1]}, "
              f"marker={'ROW1' if 'ROW1' in opened[2] else opened[2][:40]!r}")
        after = await pg.evaluate(
            "() => { const t = document.getElementById('search-table');"
            "  const r = t.querySelector('tbody .scol-record');"
            "  const d = t.querySelector('tr.hit-detail:not(.is-hidden) > td');"
            "  const th = [...t.querySelectorAll('thead th')]"
            "      .filter(e => getComputedStyle(e).display !== 'none').length;"
            "  return [Math.round(t.getBoundingClientRect().width),"
            "          Math.round(r.getBoundingClientRect().width),"
            "          d ? d.colSpan : 0, th]; }")
        check("expanding a hit does not resize the table",
              abs(after[0] - before[0]) <= 1 and abs(after[1] - before[1]) <= 1,
              f"table {before[0]}->{after[0]}, record col {before[1]}->{after[1]}")
        check("detail row colspan matches the visible column count",
              after[2] == after[3], f"colspan={after[2]} visible th={after[3]}")

        # Header and body must agree on which columns exist. They did not:
        # hiding was applied per-cell, so it only reached rows that already
        # existed and every appended row kept all six — the body landed in the
        # wrong column slots and the record text was squeezed into 96px.
        align = await pg.evaluate(
            "() => { const t = document.getElementById('search-table');"
            "  const vis = e => getComputedStyle(e).display !== 'none';"
            "  const th = [...t.querySelectorAll('thead th')].filter(vis);"
            "  const td = [...t.querySelector('tbody tr').children].filter(vis);"
            "  const w = e => Math.round(e.getBoundingClientRect().width);"
            "  return [th.length, td.length,"
            "          w(t.querySelector('thead .scol-record')),"
            "          w(t.querySelector('tbody .scol-record')),"
            "          Math.round(t.getBoundingClientRect().width),"
            "          th.reduce((s, e) => s + w(e), 0)]; }")
        check("header and result rows have the same columns",
              align[0] == align[1], f"{align[0]} th vs {align[1]} td")
        check("record column is the same width in header and body",
              abs(align[2] - align[3]) <= 1, f"th={align[2]} td={align[3]}")
        check("visible columns fill the table width",
              abs(align[4] - align[5]) <= 2, f"table={align[4]} columns={align[5]}")

        # Every field, no second click: the "… N more fields" link is gone.
        shown_all = await pg.evaluate(
            "() => { const b = document.getElementById('hit-json-1');"
            "  return [(b.textContent.match(/\\\"[a-z_]+\\\":/g)||[]).length,"
            "          b.textContent.includes('more fields') ||"
            "          b.textContent.includes('個欄位（點選')]; }")
        check("expanded record shows every field with no second click",
              shown_all[0] >= 3 and not shown_all[1], repr(shown_all))
        # The two input boxes must SAY what they take, and every syntax
        # example must name the box it belongs in. Unlabelled, the pair was
        # unreadable even to us, and one example ("deny source=fw01, combine
        # both") described a syntax that silently matches nothing.
        helped = await pg.evaluate(
            "() => { const hints = [...document.querySelectorAll('.search-row .search-hint')]"
            "      .map(e => e.textContent.trim()).filter(Boolean);"
            "  const groups = [...document.querySelectorAll('.search-help-list .shelp-group')]"
            "      .map(e => e.textContent.trim()).filter(Boolean);"
            "  const both = (document.querySelector('.search-help-both')||{}).textContent||'';"
            "  return [hints.length, groups.length, both.trim().length]; }")
        check("both search boxes explain themselves, help is grouped by box",
              helped[0] == 2 and helped[1] == 2 and helped[2] > 20, repr(helped))

        # Highlighting says WHY a record is in the results — and it builds
        # HTML from a log line, so the escaping has to hold. A message
        # carrying markup must come back as text with the term marked, and
        # must not create an element.
        hl = await pg.evaluate("""() => {
            _searchTerms = ['proxy']; _searchFilters = {port: '443'};
            const tb = document.getElementById('search-tbody');
            tb.innerHTML = '';
            _appendHit({timestamp: '2026-08-23T06:22:20.000Z', source: 'fw-lab-1',
                        level: '6',
                        message: '<img src=x onerror=alert(1)> PROXY denied <b>x</b>',
                        archive_file: 'a.json.gz',
                        doc: {message: 'proxy denied', port: 443, other: 'x'}});
            document.querySelectorAll('#search-tbody tr:not(.hit-detail) button')[0].click();
            const cell = document.querySelector('#search-tbody .scol-record');
            const box = document.getElementById('hit-json-0');
            return {
                marks: cell.querySelectorAll('mark.hl').length,
                marked: [...cell.querySelectorAll('mark.hl')].map(m => m.textContent),
                injected: cell.querySelectorAll('img, b, script').length,
                text: cell.textContent,
                jsonMarks: box.querySelectorAll('mark.hl').length,
                filterKey: box.querySelectorAll('.j-key.hl-key').length,
            };
        }""")
        check("matched keyword is highlighted in the record, preserving case",
              hl["marks"] == 1 and hl["marked"] == ["PROXY"], repr(hl["marked"]))
        check("a log line containing markup is escaped, not rendered",
              hl["injected"] == 0 and "<img src=x" in hl["text"],
              f"elements={hl['injected']}")
        check("expanded record highlights the term and the matched field",
              hl["jsonMarks"] >= 2 and hl["filterKey"] == 1,
              f"marks={hl['jsonMarks']} filterKeys={hl['filterKey']}")
        check("source column is left unmarked",
              await pg.evaluate(
                  "document.querySelector('#search-tbody .scol-source')"
                  ".querySelectorAll('mark').length === 0"))

        # The download offer appears with results and carries its icons.
        dl = await pg.evaluate(
            "() => { const a = document.getElementById('search-actions');"
            "  const b = [...a.querySelectorAll('button[data-act=downloadSearch]')];"
            "  return [b.length, b.every(x => !!x.querySelector('svg')),"
            "          b.map(x => x.getAttribute('data-arg')).join(',')]; }")
        check("download controls render for CSV and JSON, with icons",
              dl[0] == 2 and dl[1] and dl[2] == "csv,jsonl", repr(dl))

        # 5) reports: manual "Generate" asks for an OPTIONAL one-off range first.
        # The dialog is built by the page's own JS — assert what the operator
        # sees (two inputs, the this-run-only hint, Cancel closes it), not that
        # a function exists.
        await pg.goto(f"{BASE}/reports", wait_until="networkidle")
        await pg.wait_for_timeout(800)
        n1 = len(errs)
        await pg.evaluate("generateReport('ui-sim-probe')")
        await pg.wait_for_timeout(300)
        dlg = await pg.evaluate(
            "() => { const m=document.getElementById('report-adhoc-modal');"
            "  if(!m) return null;"
            "  const cs=getComputedStyle(m);"
            "  return {visible: cs.display !== 'none',"
            "          inputs: m.querySelectorAll('input[type=datetime-local]').length,"
            "          hint: (document.getElementById('report-adhoc-hint')||{}).textContent||'',"
            "          run: !!m.querySelector('[data-act=doGenerateReportAdhoc]'),"
            "          cancel: !!m.querySelector('[data-act=closeReportAdhoc]')}; }")
        check("report Generate opens the one-off range dialog",
              bool(dlg) and dlg["visible"] and dlg["inputs"] == 2 and dlg["run"] and dlg["cancel"],
              str(dlg))
        check("the dialog says the range is for this run only",
              bool(dlg) and (("this run only" in dlg["hint"]) or ("這一次" in dlg["hint"])),
              (dlg or {}).get("hint", "")[:80])
        # an inverted range is refused in the dialog, before any request
        # the date inputs are hidden behind datepicker.js (1.38), which follows `.value =` and passes
        # change/input on: set them the way code does (a fill on the hidden input waits forever)
        await pg.evaluate(
            "() => { for (const [id, v] of [['report-adhoc-from', '2026-09-08T00:00'], ['report-adhoc-to', '2026-09-01T00:00']]) {"
            "  const el = document.getElementById(id); el.value = v;"
            "  el.dispatchEvent(new Event('input', {bubbles: true})); el.dispatchEvent(new Event('change', {bubbles: true})); } }")
        await pg.evaluate("doGenerateReportAdhoc()")
        await pg.wait_for_timeout(300)
        err_shown = await pg.evaluate(
            "() => { const e=document.getElementById('report-adhoc-err');"
            "  return !!e && !e.classList.contains('is-hidden') && e.textContent.length > 0; }")
        check("an inverted one-off range is refused in the dialog", err_shown)
        await pg.evaluate("closeReportAdhoc()")
        await pg.wait_for_timeout(200)
        closed = await pg.evaluate(
            "() => getComputedStyle(document.getElementById('report-adhoc-modal')).display === 'none'")
        check("Cancel closes the one-off range dialog", closed)
        check("no JS errors during report dialog flow", len(errs) == n1,
              "; ".join(errs[n1:])[:200])

        # 6) report form in Japanese: the language picker offers 日本語, a NEW
        # report starts in the UI language, and the title placeholder is no
        # longer hard-coded Chinese.
        n2 = len(errs)
        await pg.evaluate("setLang('ja')")
        tips = await pg.evaluate("() => [...document.querySelectorAll('[data-tooltip][data-i18n]')]"
                                 ".map(e => [e.dataset.tooltip, t(e.dataset.i18n)])")
        old = [a for a, b in tips if a != b]
        check("hover labels follow a change of language", bool(tips) and not old, f"{len(tips)} labels, old: {old[:3]}")
        await pg.evaluate("openReportModal()")
        await pg.wait_for_timeout(600)
        form = await pg.evaluate(
            "() => { const s=document.getElementById('rp-lang');"
            "  const ti=document.getElementById('rp-title');"
            "  return {opts: s ? [...s.options].map(o=>o.value) : [], value: s ? s.value : null,"
            "          ph: ti ? ti.placeholder : null}; }")
        check("report form offers 日本語 and a new report follows the UI language",
              "ja" in form["opts"] and form["value"] == "ja", str(form))
        check("report title placeholder follows the UI language",
              form["ph"] == "セキュリティ週報", str(form.get("ph")))
        # the ISO 27001 records: off for a new report, a click shows the days, and both are in what is saved
        ev0 = await pg.evaluate("() => [_gatherReport().config.include_evidence, !!document.getElementById('rp-evidence-days').offsetParent]")
        await pg.locator("#rp-evidence").scroll_into_view_if_needed()
        await pg.locator("label:has(#rp-evidence)").click()
        shown = await pg.evaluate("() => !!document.getElementById('rp-evidence-days').offsetParent")
        await pg.fill("#rp-evidence-days", "500")
        ev1 = await pg.evaluate("() => { const c = _gatherReport().config; return [c.include_evidence, c.evidence_days]; }")
        check("report form: the ISO 27001 records are off until chosen, and the days stay within 7 to 366",
              ev0 == [False, False] and shown and ev1 == [True, 366], f"{ev0} {shown} {ev1}")
        check("no JS errors while opening the report form in Japanese", len(errs) == n2,
              "; ".join(errs[n2:])[:200])
        # fields side by side stay level in every state of the form (one, two or three of them shown)
        level = """() => { const bad = [];
            document.querySelectorAll('.rp-row, .rp-grid3, .u037').forEach(r => {
                const c = [...r.querySelectorAll(':scope > .form-group')].filter(g => g.offsetParent)
                    .map(g => g.querySelector('.custom-select-trigger, input, select')).filter(e => e && e.offsetParent).map(e => e.getBoundingClientRect());
                if (!c.length) return;
                window.__rows = (window.__rows || 0) + 1;
                if (c.some(x => Math.abs(x.top - c[0].top) > 1.5 || Math.abs(x.bottom - c[0].bottom) > 1.5)) bad.push(r.innerText.slice(0, 40)); });
            return bad; }"""
        off = []
        for lang in ("en", "zh-TW", "ja"):
            await pg.evaluate("l => { closeReportModal(); setLang(l); return openReportModal(); }", lang)
            await _until(pg, "() => { const e = document.getElementById('rp-searchwait'); return !!(e && e.offsetParent); }")
            for mode, own in (("rebuild", True), ("rebuild", False), ("screenshot", False)):
                await pg.evaluate("""([m, o]) => { const s = document.getElementById('rp-mode'); s.value = m;
                    s.dispatchEvent(new Event('change', {bubbles: true}));
                    const c = document.getElementById('rp-usedbtime'); if (c.checked !== o) { c.checked = o; c.dispatchEvent(new Event('change', {bubbles: true})); } }""", [mode, own])
                await pg.wait_for_timeout(150)
                bad = await pg.evaluate(level)
                off += [f"{lang}/{mode}/{own}: {x}" for x in bad]
        rows = await pg.evaluate("() => window.__rows || 0")
        check("report form: fields side by side are level in every mode and language", rows >= 9 and not off,
              f"{rows} rows; " + "; ".join(off)[:300])
        await pg.evaluate("setLang('en')")

        # 6b) security incidents: Acknowledge, Close and Reopen by a real click. The list and the status
        # request are answered here, so no incident of the site under test is changed.
        inc = {"id": 987654, "server": "s1", "detector": "web_attack", "detector_title": "", "entity": "203.0.113.9",
               "entity_field": "src_ip", "severity": "high", "status": "open", "status_by": "", "external": 1, "is_new": 0,
               "first_seen": "2026-12-23T05:39:17", "last_seen": "2026-12-23T07:39:17", "runs": 2, "peak_count": 3,
               "last_count": 3, "metrics": {"count": 3}, "query": "", "threat_intel": [], "asset": None, "ai": None,
               "cases": [], "ai_running": False, "graylog_url": "", "attack": []}
        sent, listed = [], [inc]

        async def _inc_list(route):
            await route.fulfill(json={"incidents": listed, "total": len(listed)})

        async def _inc_status(route):
            sent.append(json.loads(route.request.post_data or "{}").get("status"))
            inc["status"], inc["status_by"] = sent[-1], "tester"
            await route.fulfill(json={"ok": True})
        await pg.route(re.compile(r"/api/security/incidents\?"), _inc_list)
        await pg.route(re.compile(r"/api/security/incidents/987654/status$"), _inc_status)
        n2b = len(errs)
        await pg.goto(f"{BASE}/security", wait_until="networkidle")
        if not await _until(pg, "() => { const e = document.getElementById('sec-tbody'); return !!(e && e.offsetParent); }", 3000):
            await pg.evaluate("secTab('incidents')")
        for want in ("acknowledged", "closed", "open"):
            btn = pg.locator(f'#sec-tbody [data-act=secSetStatus][data-args*="{want}"]')
            try:
                await btn.click(timeout=8000)
                done = await _until(pg, "() => !!document.querySelector('#sec-tbody .sec-st-%s')" % want, 8000)
            except Exception as e:  # noqa: BLE001 - reported as the failure
                done = False
                print("   ", str(e)[:200])
            check(f"security incident: a click sets it to {want}", done and sent[-1:] == [want], str(sent))
        # an incident about logins says what the counts are, who it was and what it may mean
        login_inc = {**inc, "id": 987655, "detector": "auth_success_after_fail", "entity": "192.168.7.20", "external": 0, "severity": "medium",
                     "metrics": {"count": 12, "success": 43, "card:user_name": 1, "login_kind": "other", "login_account": "",
                                 "login_failed": [["svc-<b>x</b>", 12]], "login_ok": [["alice", 43]],
                                 "context": {"source": [["srv1", 12]], "user_name": [["svc-<b>x</b>", 12]]}}}
        listed[:] = [login_inc]
        await pg.evaluate("secLoad(0)")
        shown = await _until(pg, "() => !!document.querySelector('#sec-tbody .sec-login-note')", 8000)
        txt = await pg.evaluate("() => document.getElementById('sec-tbody').innerText")
        check("login incident: failed and succeeded accounts and an explanation",
              shown and "failed logins" in txt and "alice" in txt and "svc-<b>x</b>" in txt, txt[:300])
        check("login incident: an account name from a log is shown as text",
              await pg.evaluate("() => !document.querySelector('#sec-tbody b b') && ![...document.querySelectorAll('#sec-tbody b')].some(e => e.textContent === 'x')"))
        # an IDS alert from the site's own public address: who inside contacted the same target (1.64)
        listed[:] = [{**inc, "id": 987656, "detector": "ids_alert_passed", "entity": "sig uisim", "external": None, "severity": "high",
                      "context_fields": {"destination_ip": "destination_ip"},
                      "metrics": {"count": 1, "context": {"destination_ip": [["198.51.100.9", 1]], "inside_host": [["10.0.0.7", 4]],
                                                          "inside_program_other": [["<b>tool</b>.exe (pc-7)", 9]],
                                                          "outside_name": [["mq.example.net", 5]]}}}]
        await pg.evaluate("secLoad(0)")
        shown = await _until(pg, "() => (document.getElementById('sec-tbody') || {innerText: ''}).innerText.includes('sig uisim')", 8000)
        txt = await pg.evaluate("() => document.getElementById('sec-tbody').innerText")
        check("IDS incident: inside host, program and name of the target are shown, as text",
              shown and all(x in txt for x in ("10.0.0.7", "<b>tool</b>.exe (pc-7)", "mq.example.net", "on another port"))
              and "sec_c_" not in txt, txt[:400])
        await pg.unroute(re.compile(r"/api/security/incidents\?"))
        await pg.unroute(re.compile(r"/api/security/incidents/987654/status$"))
        check("no JS errors while changing an incident's status", len(errs) == n2b, "; ".join(errs[n2b:])[:200])

        # 7) job lists refresh by themselves, and Cancel confirms against the LIVE
        # state. Admins saw different states for the same job because
        # each Task Log was a snapshot of when it was opened, and cancelled work
        # in progress. /api/jobs is ROUTED to fake answers here, so another
        # admin's change can be simulated without touching a real job.
        n3 = len(errs)
        state = {"status": "running", "pct": 10}
        posted = []

        def _item():
            return {"id": "uisim-job-0001", "job_type": "export", "status": state["status"],
                    "progress_pct": state["pct"], "messages_done": 100, "messages_total": 1000,
                    "error_message": None, "source": "manual:opensearch",
                    "started_at": "2026-09-14T01:00:00", "completed_at": None,
                    "phase": "", "current_detail": ""}

        async def _route_list(route):
            await route.fulfill(status=200, content_type="application/json",
                                body=json.dumps({"items": [_item()]}))

        async def _route_one(route):
            if route.request.method == "POST":
                posted.append(route.request.url)
                await route.fulfill(status=409, content_type="application/json",
                                    body=json.dumps({"error": "Job is not running",
                                                     "status": state["status"]}))
            else:
                await route.fulfill(status=200, content_type="application/json",
                                    body=json.dumps(_item()))

        await pg.route("**/api/jobs?*", _route_list)
        await pg.route("**/api/jobs/uisim-job-0001**", _route_one)
        await pg.goto(f"{BASE}/jobs", wait_until="networkidle")
        await pg.wait_for_timeout(1000)
        was_running = await pg.evaluate("() => !!document.querySelector('#jobs-table .status-running')")
        state.update(status="completed", pct=100)      # "another admin's job ended"
        await pg.wait_for_timeout(6500)
        now_done = await pg.evaluate(
            "() => !!document.querySelector('#jobs-table .status-completed')"
            " && !document.querySelector('#jobs-table .status-running')")
        check("Task Log refreshes by itself when the job's state changes",
              was_running and now_done, f"was_running={was_running} now_done={now_done}")

        # stale row: the screen still says running, the server says it ended
        state.update(status="running", pct=10)
        # click right after the row is drawn: the page refreshes itself every few seconds, and a
        # fixed wait could end just before a refresh that removes the button
        await _until(pg, "() => !!document.querySelector('#jobs-table [data-act=cancelJob]')")
        state.update(status="completed", pct=100)
        await pg.click("#jobs-table [data-act=cancelJob]")
        await pg.wait_for_timeout(800)
        dialog = await pg.evaluate(
            "() => { const m=document.getElementById('global-confirm-modal');"
            "  return m && m.style.display === 'flex' ? document.getElementById('confirm-title').textContent : ''; }")
        check("Cancel on a stale row explains the job already ended and sends nothing",
              "already ended" in dialog and not posted, f"dialog={dialog!r} posted={len(posted)}")
        await pg.evaluate("closeConfirm()")
        await pg.unroute("**/api/jobs?*")
        await pg.unroute("**/api/jobs/uisim-job-0001**")
        check("no JS errors in the job-list refresh / stale-cancel flow", len(errs) == n3,
              "; ".join(errs[n3:])[:200])

        # 7b) backend messages are shown in the UI language. A customer saw
        # "錯誤：Preflight aborted: ... No GELF input found ..." in the Chinese UI:
        # the server writes job notes in English and the page printed them as-is.
        n7 = len(errs)
        note = ("Preflight aborted: Target health check failed: No GELF input found on "
                "target Graylog port 32202. Create a GELF TCP/UDP input on this port or "
                "change the GELF Port in the import dialog.")

        async def _route_note(route):
            item = {"id": "uisim-job-0002", "job_type": "import", "status": "failed",
                    "progress_pct": 0, "messages_done": 0, "messages_total": 1119089,
                    "error_message": note, "source": "manual:gelf",
                    "started_at": "2026-10-02T01:00:00", "completed_at": "2026-10-02T01:00:05",
                    "phase": "", "current_detail": ""}
            await route.fulfill(status=200, content_type="application/json",
                                body=json.dumps({"items": [item]}))

        await pg.route("**/api/jobs?*", _route_note)
        shown = {}
        for lang in ("zh-TW", "ja", "en"):
            await pg.evaluate(f"setLang('{lang}')")
            await pg.goto(f"{BASE}/jobs", wait_until="networkidle")
            await pg.wait_for_timeout(800)
            shown[lang] = await pg.evaluate("() => (document.querySelector('#jobs-table tbody') || {}).innerText || ''")
        await pg.unroute("**/api/jobs?*")
        check("a job note written in English shows in Chinese in the Chinese UI",
              "匯入前檢查中止" in shown["zh-TW"] and "找不到 GELF input" in shown["zh-TW"]
              and "Preflight aborted" not in shown["zh-TW"], shown["zh-TW"][:160])
        check("... in Japanese in the Japanese UI",
              "インポート前チェックを中止しました" in shown["ja"] and "Preflight aborted" not in shown["ja"],
              shown["ja"][:160])
        check("... and stays English in the English UI", "Preflight aborted" in shown["en"],
              shown["en"][:160])
        check("no JS errors while translating job notes", len(errs) == n7, "; ".join(errs[n7:])[:200])
        await pg.evaluate("setLang('en')")

        # 7c) Retry on a failed import, clicked the way the customer did: Job
        # History -> Retry -> Confirm. The import dialog only exists on the
        # Archives page, so Confirm threw on Job History and did nothing
        # (v1.13.35-1.16.3). The mode must follow what reached the target: only
        # Bulk dedups, and a GELF job was switched to Bulk with a false "no
        # duplicates" promise.
        n8 = len(errs)
        rjob = {"id": "uisim-job-0003", "job_type": "import", "status": "failed",
                "progress_pct": 0, "messages_done": 0, "messages_total": 211,
                "error_message": note, "source": "manual:gelf",
                "started_at": "2026-10-08T03:33:15", "completed_at": "2026-10-08T03:33:15",
                "phase": "", "current_detail": "",
                "retry_config": {"archive_ids": [987654], "mode": "gelf",
                                 "target_api_url": "http://192.0.2.7:9000", "gelf_host": "192.0.2.7",
                                 "gelf_port": 32299, "gelf_protocol": "tcp"}}

        async def _route_rlist(route):
            await route.fulfill(status=200, content_type="application/json",
                                body=json.dumps({"items": [rjob]}))

        async def _route_rone(route):
            await route.fulfill(status=200, content_type="application/json", body=json.dumps(rjob))

        async def _route_cap(route):      # never let the backend dial the fake target
            await route.fulfill(status=200, content_type="application/json",
                                body=json.dumps({"error": "uisim"}))

        await pg.route("**/api/jobs?*", _route_rlist)
        await pg.route("**/api/jobs/uisim-job-0003**", _route_rone)
        await pg.route("**/api/import/capacity-estimate", _route_cap)
        try:
            await pg.evaluate("setLang('zh-TW')")
            await pg.goto(f"{BASE}/jobs", wait_until="networkidle")
            await pg.wait_for_timeout(800)
            await pg.click("#jobs-table [data-act=retryImport]")
            # the dialog opens after the job was read from the server
            await _until(pg, "() => !!document.getElementById('confirm-message')")
            msg = await pg.evaluate("document.getElementById('confirm-message').textContent")
            check("Retry on an import that sent nothing keeps its mode and says it cannot duplicate",
                  "GELF" in msg and "不會重複" in msg and "Bulk" not in msg, msg[:120])
            await pg.click("#confirm-buttons [data-act=doConfirm]")      # the real Confirm button
            nav_err = ""
            try:
                await pg.wait_for_url("**/archives**", timeout=10000)
            except Exception as e:     # recorded by the check below, never fatal
                nav_err = f" no navigation: {type(e).__name__}"
            await pg.wait_for_timeout(2500)
            got = await pg.evaluate("""() => ({
                path: location.pathname + location.search,
                shown: (document.getElementById('import-modal') || {style: {}}).style.display,
                mode: (document.querySelector('input[name=import-mode]:checked') || {}).value,
                url: (document.getElementById('modal-target-api-url') || {}).value,
                host: (document.getElementById('modal-gelf-host') || {}).value,
                port: (document.getElementById('modal-gelf-port') || {}).value,
                ids: JSON.stringify(window._batchImportIds)})""")
            check("Confirm opens the import dialog on Archives with the job's archives, target and mode",
                  got["path"] == "/archives" and got["shown"] == "flex" and got["mode"] == "gelf"
                  and got["url"] == "http://192.0.2.7:9000" and got["host"] == "192.0.2.7"
                  and got["port"] == "32299" and got["ids"] == "[987654]", str(got) + nav_err)
            await pg.evaluate("document.getElementById('import-modal') && closeImportModal()")
            # a GELF job that DID send messages: GELF again, and say it duplicates
            rjob.update(messages_done=150, error_message="Import completed with 3 indexer failures")
            await pg.goto(f"{BASE}/jobs", wait_until="networkidle")
            await pg.wait_for_timeout(800)
            await pg.click("#jobs-table [data-act=retryImport]")
            # the dialog opens after the job was read from the server
            await _until(pg, "() => !!document.getElementById('confirm-message')")
            msg = await pg.evaluate("document.getElementById('confirm-message').textContent")
            check("Retry on a GELF job that sent messages warns about duplicates instead of promising none",
                  "150" in msg and "重複" in msg and "不會重複" not in msg, msg[:120])
            await pg.evaluate("closeConfirm()")
            # a Bulk job: Bulk again (it dedups by id)
            rjob.update(source="manual:bulk", retry_config={**rjob["retry_config"], "mode": "bulk"})
            await pg.goto(f"{BASE}/jobs", wait_until="networkidle")
            await pg.wait_for_timeout(800)
            await pg.click("#jobs-table [data-act=retryImport]")
            # the dialog opens after the job was read from the server
            await _until(pg, "() => !!document.getElementById('confirm-message')")
            msg = await pg.evaluate("document.getElementById('confirm-message').textContent")
            dn = await pg.evaluate("window._hasDataNode === true")
            check("Retry on a Bulk job stays Bulk (dedups by message id)",
                  ("Bulk" in msg and "不會重複" in msg) if not dn else ("Data Node" in msg), msg[:120])
            await pg.evaluate("closeConfirm()")
        finally:
            await pg.unroute("**/api/jobs?*")
            await pg.unroute("**/api/jobs/uisim-job-0003**")
            await pg.unroute("**/api/import/capacity-estimate")
            await pg.evaluate("setLang('en')")
        check("no JS errors in the import retry flow", len(errs) == n8, "; ".join(errs[n8:])[:200])

        # 8) editing a schedule through the real dialog keeps it DISABLED and keeps
        # its server. The edit form has no enabled switch; saving used to switch
        # a schedule another admin had disabled back on, and dropped the server.
        # Uses a throwaway schedule only; deleted afterwards.
        n4 = len(errs)
        tmp = "uisim-sched-tmp"
        servers = await pg.evaluate("fetch('/api/servers').then(r=>r.json()).then(d=>(d.items||[]).map(s=>s.name))")
        srv = (servers or [""])[-1]
        await pg.evaluate(
            "(a) => fetch('/api/schedules', {method:'POST', headers:{'Content-Type':'application/json'},"
            " body: JSON.stringify({name:a.n, job_type:'export', cron_expr:'0 3 1 1 *', mode:'api',"
            " days:7, server:a.s, enabled:false})})", {"n": tmp, "s": srv})
        try:
            await pg.goto(f"{BASE}/schedules", wait_until="networkidle")
            await pg.wait_for_timeout(1500)
            await pg.evaluate(f"editSchedule('{tmp}')")
            await pg.wait_for_timeout(2500)
            await pg.fill("#sched-days", "9")
            await pg.click("#sched-submit-btn")        # the real Save button, a real click
            await pg.wait_for_timeout(1500)
            saved = await pg.evaluate(
                "(n) => fetch('/api/schedules').then(r=>r.json()).then(d=>(d.items||[]).find(s=>s.name===n))", tmp)
            cfg = (saved or {}).get("config") or {}
            check("editing a disabled schedule keeps it disabled and keeps its server",
                  bool(saved) and saved.get("enabled") is False and cfg.get("server") == srv
                  and int(cfg.get("days") or 0) == 9,
                  f"enabled={(saved or {}).get('enabled')} server={cfg.get('server')!r} days={cfg.get('days')}")
        finally:
            await pg.evaluate("(n) => fetch('/api/schedules/' + n, {method:'DELETE'})", tmp)
        check("no JS errors in the schedule edit flow", len(errs) == n4, "; ".join(errs[n4:])[:200])

        # 9) the 1.39 AI chat actions on the newest conversation: the buttons are there and each dialog opens
        # and renders (looked at only: nothing is created, saved or suppressed)
        n9 = len(errs)
        convs = await pg.evaluate("fetch('/api/ai/conversations').then(r=>r.ok?r.json():{}).then(d=>d.conversations||d.items||[]).catch(()=>[])")
        if not convs:
            print("  [skip] AI chat actions: no conversation (or AI chat off) on this site")
        else:
            await pg.goto(f"{BASE}/ai-chat", wait_until="networkidle")
            await pg.wait_for_timeout(1500)
            await pg.evaluate(f"aiOpenConv({int(convs[0]['id'])})")
            await pg.wait_for_timeout(2500)
            check("AI chat: the scheduled-question button is above the conversation",
                  await pg.locator("[data-act=aiScheduleDialog]").count() > 0)
            await pg.locator("[data-act=aiScheduleDialog]").first.click()
            await pg.wait_for_selector("#aix-sc-name", state="attached", timeout=15000)
            check("AI chat: the scheduled-question dialog shows its form with the conversation's question",
                  bool(await pg.input_value("#aix-sc-q")) and await pg.locator("#aix-sc-cron").count() == 1)
            await pg.evaluate("aiExportClose()")
            fp = pg.locator("[data-act=aiFalsePositiveDialog]")
            check("AI chat: every answer has the false-positive button", await fp.count() > 0)
            if await fp.count():
                await fp.last.click()
                await _until(pg, "() => !document.querySelector('#ai-export-content .spinner-text')", timeout=15000)
                txt = await pg.inner_text("#ai-export-content")
                check("AI chat: the false-positive dialog lists what to suppress or says there is nothing",
                      bool(txt.strip()) and await pg.locator("#ai-export-content .pk-err").count() == 0, txt[:120])
                await pg.evaluate("aiExportClose()")
            al = pg.locator("[data-act=aiAlertDialog]")
            if await al.count():
                await al.last.click()
                await _until(pg, "() => !document.querySelector('#ai-export-content .spinner-text')", timeout=20000)
                ok_form = await pg.locator("#aix-al-q").count() == 1 or await pg.locator("#ai-export-content .aix-help").count() > 0
                check("AI chat: the alert dialog shows the answer's searches (or asks for a Graylog sign-in)", ok_form,
                      (await pg.inner_text("#ai-export-content"))[:120])
                await pg.evaluate("aiExportClose()")
            else:
                print("  [skip] AI chat alert: the newest answer ran no message search")
            # "More actions" (1.45): each dialog is opened and read; nothing is saved, sent or created
            more = pg.locator(".ai-more-btn")
            check("AI chat: every answer has More actions", await more.count() > 0)
            if await more.count():
                for act, form in (("aiBlocklistDialog", "#aif-bl-fmt"), ("aiSavedSearchDialog", "#aif-ss-q"),
                                  ("aiCompareDialog", "#aif-cmp-s"), ("aiShareDialog", "#aif-sh-note")):
                    if not await pg.locator(".ai-more-acts").count():
                        await more.last.click()
                    await pg.locator(f".ai-more-acts [data-act={act}]").last.click()
                    await _until(pg, "() => { const b = document.querySelector('#ai-export-content'); return b && "
                                     "b.innerText.trim() && !b.querySelector('.spinner-text'); }", timeout=30000)
                    said = (await pg.inner_text("#ai-export-content")).strip()
                    check(f"AI chat: {act} shows its form, or says why there is nothing to do",
                          await pg.locator(form).count() == 1
                          or (len(said) > 10 and await pg.locator("#ai-export-content .pk-err").count() == 0), said[:120])
                    await pg.evaluate("aiExportClose()")
            await pg.evaluate("aiHandoverDialog()")
            check("AI chat: the shift handover dialog offers a period",
                  await _until(pg, "() => !!document.querySelector('#aif-ho-h')", timeout=15000))
            await pg.evaluate("aiExportClose()")
        check("no JS errors in the AI chat action dialogs", len(errs) == n9, "; ".join(errs[n9:])[:200])

        # Layout on every page, both themes: controls side by side have one height, no tab row has a
        # scrollbar, no table reaches past its card, and every button stays readable under the pointer
        # (a <button> used as a tile gets the page's accent hover unless it states its own).
        LAYOUT = """() => { const bad = [], vis = e => e && e.offsetParent;
            document.querySelectorAll('.arch-tabs').forEach(e => { if (vis(e) && getComputedStyle(e).overflowY !== 'visible' && getComputedStyle(e).overflowY !== 'hidden') bad.push('tab scrollbar ' + e.id); });
            document.querySelectorAll('.card table').forEach(t => { if (!vis(t)) return; let clip = t.closest('.card').getBoundingClientRect().right;
                for (let x = t; x && !x.classList.contains('card'); x = x.parentElement) if (getComputedStyle(x).overflowX !== 'visible') return;
                if (t.getBoundingClientRect().right > clip + 1) bad.push('table past its card ' + (t.className || t.id)); });
            document.querySelectorAll('.filter-row, .ops-set-grid, .form-row').forEach(r => { const by = {};
                r.querySelectorAll('input:not([type=checkbox]):not([type=radio]):not([type=hidden]), .custom-select-trigger, .dp-trigger').forEach(e => { if (!vis(e)) return;
                    const b = e.getBoundingClientRect(); (by[Math.round(b.top / 8)] = by[Math.round(b.top / 8)] || []).push(b.height); });
                Object.values(by).forEach(h => { if (Math.max(...h) - Math.min(...h) > 1) bad.push('uneven heights ' + h.join('/')); }); });
            return bad; }"""
        CONTRAST = """el => { const P = c => { const m = c.match(/[\\d.]+/g).map(Number), k = /^color/.test(c) ? 255 : 1; return [m[0]*k, m[1]*k, m[2]*k, m[3] === undefined ? 1 : m[3]]; };
            const bg = e => { const st = []; for (let x = e; x; x = x.parentElement) { const c = P(getComputedStyle(x).backgroundColor); if (c[3] > 0) { st.push(c); if (c[3] >= 1) break; } }
                let r = [255, 255, 255]; st.reverse().forEach(c => { r = r.map((v, i) => v * (1 - c[3]) + c[i] * c[3]); }); return r; };
            const L = c => { const f = c.map(v => { v /= 255; return v <= .03928 ? v / 12.92 : ((v + .055) / 1.055) ** 2.4; }); return .2126 * f[0] + .7152 * f[1] + .0722 * f[2]; };
            let w = 99; const tw = document.createTreeWalker(el, 4);
            while (tw.nextNode()) { const n = tw.currentNode; if (!n.data.trim()) continue; const e = n.parentElement, b = bg(e), c = P(getComputedStyle(e).color);
                const a = L([0, 1, 2].map(i => c[i] * c[3] + b[i] * (1 - c[3]))), d = L(b); w = Math.min(w, (Math.max(a, d) + .05) / (Math.min(a, d) + .05)); }
            return w; }"""
        off, faint, seen = [], [], set()
        await pg.set_viewport_size({"width": 1240, "height": 950})
        theme0 = await pg.evaluate("document.documentElement.getAttribute('data-theme')")
        for path in ("/", "/archives", "/jobs", "/schedules", "/notify-settings", "/op-audit", "/reports", "/settings", "/alerting", "/packs", "/security",
                     "/cluster-ops", "/cluster-ops#perf", "/cluster-ops#arrival", "/cluster-ops#refused", "/cluster-ops#fields", "/cluster-ops#setup"):
            await pg.goto("about:blank")
            await pg.goto(f"{BASE}{path}", wait_until="networkidle")
            await pg.wait_for_timeout(500)
            off += [f"{path}: {x}" for x in await pg.evaluate(LAYOUT)]
            for theme in ("light", "dark"):
                await pg.evaluate("t => document.documentElement.setAttribute('data-theme', t)", theme)
                for h in (await pg.query_selector_all("button:visible"))[:80]:
                    try:
                        key = await h.evaluate("e => e.disabled ? '' : e.className + '|' + (e.dataset.act || e.id)")
                        if not key or (theme, key) in seen:
                            continue
                        await h.hover(timeout=1500)
                        await pg.wait_for_timeout(260)
                        seen.add((theme, key))
                        c = await h.evaluate(CONTRAST)
                        if c < 3:
                            faint.append(f"{theme} {path} {key} {c:.1f}")
                    except Exception as e:      # redrawn or covered while waiting: not measured, so not counted
                        print(f"    not hovered: {theme} {path}: {str(e).splitlines()[0][:80]}")
        await pg.evaluate("t => document.documentElement.setAttribute('data-theme', t)", theme0)
        check("every page: level controls, no stray scrollbar, tables inside their card", not off, "; ".join(off)[:400])
        check("every button is readable under the pointer, both themes", len(seen) > 60 and not faint, f"{len(seen)} buttons; " + "; ".join(faint)[:400])

        # Graylog Ops: "a log you sent does not show in Search". Watching only reads counters; the
        # test port opens on the jt-glogarch host for a minute and is closed again.
        n10 = len(errs)
        await pg.goto(f"{BASE}/cluster-ops", wait_until="networkidle")
        # one task per tab; the page opens on the list of what needs attention
        PANES = "[...document.querySelectorAll('[id^=ops-pane-]')].filter(e => e.offsetParent).map(e => e.id.slice(9)).join()"
        check("Graylog Ops: opens on the overview, with its list",
              await _until(pg, "() => document.querySelectorAll('#ops-pane-overview .ops-todo li').length > 0", timeout=20000)
              and await pg.evaluate(PANES) == "overview")
        shown = []
        for tab in ("perf", "arrival", "refused", "fields", "setup", "overview"):
            await pg.click(f"#ops-tabs [data-arg={tab}]")
            if await pg.evaluate(PANES) != tab or await pg.evaluate("location.hash") != ("" if tab == "overview" else f"#{tab}"):
                shown.append(tab)
        check("Graylog Ops: each tab shows its own part only", not shown, ", ".join(shown))
        await pg.click("#ops-pane-overview .ops-todo li:last-child button")
        check("Graylog Ops: an overview button opens its tab", await pg.evaluate(PANES) == "arrival")
        await pg.wait_for_selector("#ops-arrival [data-act=arrStart]", timeout=15000)
        check("Graylog Ops: the panel lists the server's inputs",
              await _until(pg, "() => document.querySelectorAll('#arr-input option').length > 1"))
        await pg.click("#ops-arrival [data-act=arrStart]")
        check("Graylog Ops: watching all inputs shows one row per input",
              await _until(pg, "() => document.querySelectorAll('#ops-arrival .ops-table tbody tr').length > 0", timeout=30000))
        await pg.click("#ops-arrival [data-act=arrStop]")
        await pg.click('#ops-arrival [data-act=arrTab][data-args*=port]')
        await pg.fill("#arr-port", "25997")
        await pg.click("#ops-arrival [data-act=arrPortOpen]")
        opened = await _until(pg, "() => !!document.querySelector('#ops-arrival [data-act=arrPortClose]')")
        check("Graylog Ops: the test port opens", opened)
        if opened:
            await pg.click("#ops-arrival [data-act=arrPortClose]")
            check("Graylog Ops: the test port closes",
                  await _until(pg, "() => !!document.querySelector('#ops-arrival [data-act=arrPortOpen]')"))
        # Graylog Ops (1.44): the capture panel makes an install command (a one-time code, used by nobody
        # here: it ends by itself) and shows no action on Graylog without a click.
        await pg.click("#ops-tabs [data-arg=setup]")
        await pg.wait_for_selector("#ops-capture-setup [data-act=capToggle]", timeout=15000)
        await pg.click('#ops-capture-setup [data-act=capToggle][data-args*=install]')
        await pg.click("#ops-capture-setup [data-act=capCommand]")
        check("Graylog Ops: the agent's install command is shown, with the pinned key and a code",
              await _until(pg, "() => /--pinnedpubkey .*X-Code: /s.test((document.querySelector('#ops-capture-setup .cap-cmd') || {}).textContent || '')"))
        await pg.click('#ops-capture-setup [data-act=capToggle][data-args*=install]')
        check("Graylog Ops: the install box closes",
              await _until(pg, "() => !document.querySelector('#ops-capture-setup .cap-cmd')"))
        # Performance analysis: one real measurement (read-only), then what a user clicks on the page
        await pg.click("#ops-tabs [data-arg=perf]")
        await pg.wait_for_selector("#perf-check", timeout=20000)
        await pg.click("#perf-check")
        check("Graylog Ops: a measurement fills the six stages of the flow",
              await _until(pg, "() => document.querySelectorAll('#ops-pane-perf [data-act=perfPickStage]').length >= 6"
                               " && !document.querySelector('#perf-check:disabled')", timeout=60000))
        said = await pg.evaluate("() => (document.querySelector('#ops-pane-perf') || {}).innerText || ''")
        title = await pg.evaluate("() => t('perf_tops')")
        check("Graylog Ops: single extractors and lookup tables have their own part, without empty values",
              title in said and not re.search(r"undefined|NaN|null", said), said[-120:])
        dead = []
        for i in range(6):
            box = pg.locator("#ops-pane-perf [data-act=perfPickStage]").nth(i)
            if await box.get_attribute("aria-expanded") != "true":
                await box.click()
            if await pg.locator("#ops-pane-perf [data-act=perfPickStage]").nth(i).get_attribute("aria-expanded") != "true":
                dead.append(str(i + 1))
        check("Graylog Ops: every stage opens its details", not dead, ", ".join(dead))
        check("Graylog Ops: the trend charts are drawn",
              await _until(pg, "() => document.querySelectorAll('#perf-charts svg').length >= 3", timeout=20000))
        plot = pg.locator("#perf-charts .perf-plot").first
        await plot.scroll_into_view_if_needed()
        await plot.hover()
        check("Graylog Ops: pointing at a chart shows its figures",
              await _until(pg, "() => !!document.querySelector('.perf-tip:not(.is-hidden) b')", timeout=5000))
        try:
            async with pg.expect_download(timeout=120000) as dl:
                await pg.click("#perf-pdf")
            f = await (await dl.value).path()
            check("Graylog Ops: the performance report is a PDF", open(f, "rb").read(5) == b"%PDF-")
        except Exception as e:  # noqa: BLE001 - a missing download is the failure reported here
            check("Graylog Ops: the performance report is a PDF", False, str(e)[:150])
        check("no JS errors in the Graylog Ops panel", len(errs) == n10, "; ".join(errs[n10:])[:200])

        # correlation rules, versions, backtest and observe mode (1.49). The query matches nothing: this may
        # run against a site's own Graylog. The rule is deleted at the end.
        n11 = len(errs)
        await pg.goto(f"{BASE}/security", wait_until="networkidle")
        await _tab(pg, 'corr')
        await pg.click('[data-act=corrDescribe]')          # 1.54: no draft is asked for, the site may have no LLM
        check("correlation: the description panel opens", await _until(pg, "() => !!document.getElementById('cd-go')"))
        await pg.click('.cd-ex .al-chip >> nth=1')
        check("correlation: an example fills the description",
              await pg.evaluate("() => document.getElementById('cd-text').value === t('cd_ex2')"))
        await pg.click('#cd-panel [data-act=corrClose]')
        await pg.click('[data-act=corrExamples]')
        check("correlation: the examples are listed",
              await _until(pg, "() => document.querySelectorAll('.corr-tp [data-act=corrUseExample]').length >= 3"))
        await pg.click('.corr-tp [data-act=corrUseExample] >> nth=0')
        title = "ui-sim correlation rule"
        await pg.fill('#corr-title', title)
        for i in range(await pg.locator('.corr-card [data-k=query]').count()):
            await pg.fill(f'.corr-card [data-k=query] >> nth={i}', f"source:ui-sim-nothing-{i}")
        await pg.click('[data-act=corrView][data-arg=yaml]')
        check("correlation: the form and the YAML are the same rule",
              await _until(pg, "() => (document.getElementById('corr-yaml') || {value: ''}).value.includes('ui-sim-nothing-1')"))
        await pg.click('[data-act=corrView][data-arg=form]')
        await _until(pg, "() => !!document.getElementById('corr-title')")
        row = f"[...document.querySelectorAll('#sec-k-tbody .corr-name')].find(b => b.textContent === '{title}')"
        rid = ""
        try:
            await pg.click('[data-act=corrSave]')
            check("correlation: a saved rule is in the list", await _until(pg, f"() => !!{row}"))
            det = await pg.evaluate(f"() => {row}.closest('tr').querySelector('[data-act=btOpen]').dataset.args")
            rid = json.loads(det)[0].split(":")[1]
            check("correlation: a new rule is disabled and in observe mode",
                  await pg.evaluate(f"() => {{ const r = {row}.closest('tr'); return !r.querySelector('.tgl-switch input').checked"
                                    " && !!r.querySelector('.rule-mode-obs'); }"))
            small = await pg.evaluate(f"() => [...{row}.closest('tr').querySelectorAll('.sec-ic')].map(b => b.getBoundingClientRect())"
                                      ".filter((r, i, a) => r.width < 24 || (i && r.left < a[i - 1].right)).length")
            check("correlation: the row's buttons are wide enough and do not overlap", small == 0)
            await pg.get_by_role("button", name=title, exact=True).click()
            await _until(pg, "() => (document.getElementById('corr-title') || {value: ''}).value === '" + title + "'")
            await pg.fill('#corr-window', '95')
            await pg.click('[data-act=corrSave]')
            await _until(pg, "() => document.getElementById('corr-form').classList.contains('hidden')")
            await pg.get_by_role("button", name=title, exact=True).click()
            check("correlation: a change makes version 2",
                  await _until(pg, "() => document.querySelectorAll('.corr-ver').length === 2"))
            await pg.click('[data-act=corrDiff]')
            check("correlation: the difference between two versions is shown",
                  await _until(pg, "() => !!document.querySelector('.corr-diff:not(.hidden) .df-add')", timeout=5000))
            await pg.click('#corr-form [data-act=corrClose]')
            await pg.click(f"[data-act=btOpen][data-args='[\"corr:{rid}\",\"bt\"]']")
            await pg.wait_for_selector('[data-act=btStart]:not([disabled])', timeout=15000)
            await pg.click('[data-act=btStart] >> nth=0')
            done = await _until(pg, "() => !!document.querySelector('.bt-chart')", timeout=180000)
            said = await pg.evaluate("() => (document.querySelector('.bt-box') || {}).innerText || ''")
            check("correlation: a backtest of 7 days draws its chart",
                  done and not re.search(r"undefined|NaN|null", said), said[-160:])
            await pg.click(f"[data-act=btOpen][data-args='[\"corr:{rid}\",\"obs\"]']")
            check("correlation: the observe panel offers to go live",
                  await _until(pg, "() => !!document.querySelector('.bt-box [data-act=ruleSetMode]')"))
            await pg.click(f"[data-act=corrDelete][data-args='[{rid}]']")
            await pg.click('#confirm-buttons [data-act=doConfirm]')
            gone = await _until(pg, f"() => !{row}")
            check("correlation: a deleted rule leaves the list", gone)
            if gone:
                rid = ""
        finally:
            if rid:                 # a failed step must not leave the rule behind
                await pg.evaluate("id => fetchJSON(`${API}/security/corr/${id}`, {method: 'DELETE'})", rid)
        check("no JS errors on the correlation tab", len(errs) == n11, "; ".join(errs[n11:])[:200])

        # one source / subject and the daily briefing (1.50); reads only
        n12 = len(errs)
        await pg.goto(f"{BASE}/security?entity=ui-sim-nobody", wait_until="networkidle")
        check("entity view: the link opens it, and a name nothing is known about says so",
              await _until(pg, "() => (document.querySelector('#sec-entity-content .ent-head code') || {}).textContent === 'ui-sim-nobody'"
                               " && document.querySelector('#sec-entity-content').innerText.includes(t('ent_nothing').replace('{n}', 90))"))
        await pg.click('#sec-entity-content [data-act=entClose]')
        await _tab(pg, 'risk')
        await _until(pg, "() => !!document.querySelector('#sec-r-tbody tr')")
        if await pg.locator('#sec-r-tbody [data-act=entOpen]').count():
            await pg.click('#sec-r-tbody [data-act=entOpen] >> nth=0')
            ok = await _until(pg, "() => document.querySelectorAll('#sec-entity-content .ent-tiles .ov-tile').length === 3"
                                  " && document.querySelectorAll('#sec-entity-content .ent-ev').length > 0")
            said = await pg.evaluate("() => document.getElementById('sec-entity-content').innerText")
            check("entity view: a name in the risk ranking opens it, with a timeline",
                  ok and not re.search(r"undefined|NaN|null", said), said[-160:])
            await pg.click('#sec-entity-content [data-act=entClose]')
        await pg.click('[data-act=secToggleSettings] >> nth=0')
        await pg.wait_for_selector('[data-act=secDigestPreview][data-arg=br]')
        await pg.click('[data-act=secDigestPreview][data-arg=br]')
        check("daily briefing: the preview shows the text",
              await _until(pg, "() => (document.querySelector('#sec-br-preview:not(.hidden)') || {textContent: ''}).textContent.length > 60"))
        # own public addresses: a pasted column, counted while typing, thousands of rows; nothing is saved
        own_sent, svc_sent, vul_sent, fast_sent, dk_sent, dk_asked, dk_ai_sent = [], [], [], [], [], [], []

        async def _own(route):
            if route.request.method == "POST":
                own_sent.append(route.request.post_data_json["own_addresses"])
                svc_sent.append(route.request.post_data_json["service_accounts"])
                dk_sent.append(route.request.post_data_json["decoys"])
                vul_sent.append(route.request.post_data_json["use_wazuh_vulns"])
                fast_sent.append((route.request.post_data_json["fast_enabled"], route.request.post_data_json["fast_minutes"]))
                await route.fulfill(json={"status": "saved", "registered": False})
            else:
                await route.continue_()
        await pg.route("**/api/security/settings", _own)
        many = [f"203.0.{i // 128}.{(i % 128) * 2}" for i in range(10_000)]
        await pg.context.grant_permissions(["clipboard-read", "clipboard-write"], origin=BASE)
        await pg.fill('#sec-s-own', "203.0.113.10\r\n198.51.100.0/24, 203.0.113.10\t2001:db8::1，192.0.2.1\n")
        few = await pg.inner_text('#sec-s-own-n')
        await pg.fill('#sec-s-own', '')
        await pg.evaluate("x => navigator.clipboard.writeText(x)", "\n".join(many))
        await pg.click('#sec-s-own')
        await pg.keyboard.press("Control+v")        # a real paste: fill() types it line by line and takes minutes
        lots = await pg.inner_text('#sec-s-own-n')
        await pg.fill('#sec-s-svc', "svc_*\n\nBackup User, sqlagent ")
        new_rows = await pg.evaluate("""() => ['service_interactive', 'account_first_admin', 'mass_file_access', 'dns_volume',
            'outbound_volume', 'beaconing', 'wazuh_alert', 'multi_attack', 'ai_service_probe', 'log_prompt_injection',
            'decoy_path', 'decoy_used'].filter(d => { const c = document.querySelector(`#sec-set-body [data-det="${d}"]`) ||
            document.querySelector(`[data-det="${d}"]`); return c && !/sec_(det|hint)_/.test(c.closest('tr').textContent); }).length""")
        vul_was = await pg.is_checked('#sec-s-vulns')
        await pg.click('#sec-s-vulns')
        fast_was = await pg.is_checked('#sec-s-fast')
        await pg.click('label:has(> #sec-s-fast) .tgl-track')
        await pg.fill('#sec-s-fast-min', '7')
        # decoys (1.71): the names are checked before they are saved; the answer is made up
        async def _dk(route):
            dk_asked.append(route.request.post_data_json["decoys"])
            await route.fulfill(json={"days": 30, "kinds": [
                {"kind": "account", "records": 9, "error": "", "decoys": [{"name": "<b>adm_old</b>", "count": 0}, {"name": "backup", "count": 12345}]},
                {"kind": "file", "records": 0, "error": "", "decoys": [{"name": "payroll.xlsx", "count": 0}]}]})
        await pg.route("**/api/security/decoys/check", _dk)
        for k in ("account", "address", "path", "file", "text"):
            await pg.fill(f"#sec-s-dk-{k}", "")
        await pg.fill("#sec-s-dk-account", "<b>adm_old</b>\r\n\n backup \n")
        await pg.fill("#sec-s-dk-file", "payroll.xlsx")
        await pg.click("#sec-dk-check")
        await _until(pg, "() => document.querySelectorAll('#sec-dk-out tbody tr').length > 2")
        said = await pg.inner_text("#sec-dk-out")
        dk_want = {"account": ["<b>adm_old</b>", "backup"], "file": ["payroll.xlsx"]}
        check("decoys: the check sends the names typed and says which one is in use",
              dk_asked == [dk_want] and "<b>adm_old</b>" in said and "12,345" in said and not re.search(r"undefined|NaN|sec_dk_", said), f"{dk_asked} {said[:200]}")
        await pg.unroute("**/api/security/decoys/check")
        # names proposed by the LLM (1.71): made up here, no model is asked
        dk_job = {"state": "none", "unavailable": ""}
        async def _dkai(route):
            if route.request.url.endswith("/cancel"):
                dk_job.update(state="none")
            elif route.request.method == "POST":
                dk_ai_sent.append(route.request.post_data_json)
                dk_job.update(state="running", step="ask", seconds=1234)
            await route.fulfill(json=dict(dk_job))
        await pg.route("**/api/security/decoys/draft**", _dkai)
        await pg.evaluate("() => secPollDecoyDraft()")
        await pg.click("#sec-dk-ai")
        dk_run = await _until(pg, "() => document.querySelector('#sec-dk-prop [data-act=secStopDecoyDraft]') && document.getElementById('sec-dk-ai').disabled")
        await pg.click("#sec-dk-prop [data-act=secStopDecoyDraft]")
        dk_stop = await _until(pg, "() => !document.getElementById('sec-dk-prop').textContent.trim() && !document.getElementById('sec-dk-ai').disabled")
        check("decoys: a proposal can be asked for and stopped", dk_run and dk_stop and [x.get("decoys") for x in dk_ai_sent] == [dk_want], f"{dk_run} {dk_stop} {dk_ai_sent}")
        dk_job.update(state="done", result={"model": "<i>m</i>", "kinds": [
            {"kind": "account", "arrives": True, "names": [{"name": "backup", "place": "x"}]},
            {"kind": "file", "arrives": False, "names": []},
            {"kind": "text", "arrives": True, "names": [{"name": "JT-<b>1</b>", "place": ""}, {"name": "JT-2", "place": "<img src=x onerror=window.__dk=1>"}]}]})
        await pg.evaluate("() => secPollDecoyDraft()")
        await _until(pg, "() => document.querySelectorAll('#sec-dk-prop tbody tr').length === 4")
        await pg.click("#sec-dk-prop tbody tr:nth-child(3) [data-act=secAddDecoy]")
        said = await pg.inner_text("#sec-dk-prop")
        dk_left = await pg.evaluate("() => document.querySelectorAll('#sec-dk-prop [data-act=secAddDecoy]').length")
        dk_html = await pg.evaluate("() => document.querySelectorAll('#sec-dk-prop img, #sec-dk-prop b, #sec-dk-prop i').length + (window.__dk || 0)")
        dk_want["text"] = ["JT-<b>1</b>"]
        check("decoys: a proposed name goes into the list with a click, one already there is marked, markup stays text",
              dk_left == 1 and dk_html == 0 and "JT-<b>1</b>" in said and await pg.input_value("#sec-s-dk-text") == "JT-<b>1</b>"
              and not re.search(r"undefined|NaN|sec_dk_", said), f"{dk_left} {dk_html} {said[:200]}")
        await pg.unroute("**/api/security/decoys/draft**")
        await pg.click('#sec-set-save-btn')
        check("own addresses: a pasted list is counted once each and sent whole",
              await _until(pg, "() => !document.getElementById('sec-set-save-btn') || !document.getElementById('sec-set-save-btn').disabled")
              and few.endswith("4") and lots.endswith("10,000") and own_sent == [many], f"{few} / {lots} / {[len(x) for x in own_sent]}")
        check("service accounts: one name per line or comma, a space inside a name is kept",
              svc_sent == [["svc_*", "Backup User", "sqlagent"]], str(svc_sent))
        check("decoys: what was typed is sent when saving, an emptied kind is gone", dk_sent == [dk_want], str(dk_sent))
        check("settings: the usage, Wazuh, 1.66 and 1.71 detections are listed with a name and a hint", new_rows == 12, str(new_rows))
        check("settings: the quick check is sent", [(a, int(b)) for a, b in fast_sent] == [(not fast_was, 7)], str(fast_sent))
        check("settings: the vulnerability switch is sent", vul_sent == [not vul_was], str(vul_sent))
        await pg.unroute("**/api/security/settings")
        check("no JS errors in the entity view", len(errs) == n12, "; ".join(errs[n12:])[:200])

        # devices of jt-ipam beside the asset list (1.59): answers are made up, nothing is saved
        n12b, added, loads = len(errs), [], []
        kinds = ["server"] * 230 + ["firewall", "router"]
        sugg = [{"kind": "ip", "value": f"10.9.{n // 250}.{n % 250 + 1}", "name": f"<b>{k}-{n}</b>", "type": k, "customer": "",
                 "criticality": "critical" if k == "firewall" else "medium", "agent": "none" if n % 2 else "active"} for n, k in enumerate(kinds)]

        async def _assets(route):
            if "suggestions" in route.request.url:
                await route.fulfill(json={"items": sugg})
            elif route.request.url.endswith("/import"):
                added.append(route.request.post_data_json)
                await route.fulfill(json={"saved": len(added[-1]["items"]), "errors": []})
            else:
                loads.append("sent")
                r = await route.fetch()
                d = await r.json()
                d["assets"] = [{"id": 1, "kind": "ip", "value": "10.9.9.9", "name": "ui-sim", "criticality": "high", "owner": "", "notes": "",
                                "known": {"device": "server", "agent": "disconnected", "agent_name": "ui-sim", "agent_last": "2026-12-01T00:00:00Z"}}]
                d["ipam"], d["suggested"] = True, len(sugg)
                await route.fulfill(json=d)
                loads.append("answered")
        await pg.route("**/api/security/assets**", _assets)
        try:
            await pg.goto(f"{BASE}/security", wait_until="networkidle")
            await _tab(pg, 'risk')
            await _until(pg, "() => !!document.querySelector('#sec-a-suggest:not(.hidden):not([hidden])')")
            said = await pg.evaluate("() => (document.querySelector('#sec-a-tbody') || {innerText: ''}).innerText")
            check("assets: a row says the device type and its agent",
                  await pg.evaluate("() => { const c = document.querySelector('#sec-a-tbody .agent-bad'); return !!c && c.textContent === t('agent_disconnected'); }")
                  and not re.search(r"undefined|null|dev_|agent_", said), said[:160])
            await pg.click('#sec-a-suggest')
            await pg.wait_for_selector('#asset-sg-list table')
            check("asset suggestions: 200 rows at a time, names escaped, nothing ticked",
                  await pg.locator('#asset-sg-list tbody tr').count() == 200 and await pg.locator('#asset-sg-list b').count() == 0
                  and await pg.is_disabled('#asset-sg-add') and await pg.locator('#asset-sg-list .asset-sugg-more').count() == 1)
            await pg.click('#sec-a-form .asset-sugg-bar .custom-select >> nth=0')       # by hand, not select_option()
            await pg.click('#sec-a-form .custom-select.open .custom-select-option >> text=/firewall|防火牆|ファイアウォール/i')
            ok = await _until(pg, "() => document.querySelectorAll('#asset-sg-list tbody tr').length === 1")
            await pg.click('#asset-sg-all')
            await pg.click('#asset-sg-add')
            check("asset suggestions: the type list narrows, and what is ticked is sent",
                  ok and await _until(pg, "() => document.getElementById('sec-a-form').classList.contains('hidden')")
                  and [[(i["value"], i["criticality"]) for i in a["items"]] for a in added] == [[(sugg[230]["value"], "critical")]], str(added)[:200])
        finally:
            for _ in range(50):         # the list is read again after the import: taking the route away under it fails the click after
                await pg.wait_for_timeout(100)
                if loads.count("sent") == loads.count("answered"):
                    break
            await pg.unroute("**/api/security/assets**")
        check("no JS errors in the asset suggestions", len(errs) == n12b, "; ".join(errs[n12b:])[:200])

        # MISP connection card (1.61): the server's answers are made up, nothing is saved and no MISP is asked
        n12c, posted, asked = len(errs), [], []
        fp = ":".join(["AB"] * 32)
        cfg = {"enabled": False, "url": "", "api_key": "", "verify_ssl": True, "cert_sha256": "", "days": 90, "to_ids_only": True,
               "published_only": True, "skip_events": ["- level 1 -"], "refresh_hours": 24, "timeout_seconds": 120}
        done = {"running": False, "progress": {}, "refreshed_at": "2026-12-01 03:00:00", "count": 23002, "events": 3, "error": ""}

        async def _misp(route):
            url, body = route.request.url, (route.request.post_data_json if route.request.method == "POST" else None)
            if body is not None:
                posted.append((url.rsplit("/", 1)[1], body))
            if url.endswith("/status"):
                asked.append(1)
                await route.fulfill(json={**done, "running": True, "progress": {"rows": 5000}} if len(asked) < 2 else done)
            elif url.endswith("/test"):
                await route.fulfill(status=400, json={"error": "This host does not trust the MISP certificate. Compare its SHA-256 fingerprint "
                                                      f"with the one on the MISP host, then enter it: {fp}"})
            elif url.endswith("/config"):
                cfg.update({k: v for k, v in body.items() if k in cfg}, api_key="abcd***wxyz")
                await route.fulfill(json={"ok": True, "config": cfg, "status": {"running": False}, "reading": True})
            else:
                await route.fulfill(json={"config": cfg, "status": {"running": False}})
        await pg.route("**/api/misp**", _misp)
        try:
            await pg.goto(f"{BASE}/settings", wait_until="networkidle")
            await pg.wait_for_selector("#misp-url")
            off = await pg.is_disabled('[data-act="refreshMisp"]')
            await pg.click("#misp-enabled")
            await pg.fill("#misp-url", "https://misp.invalid")
            await pg.fill("#misp-key", "R" * 40)
            await pg.fill("#misp-skip", " - level 1 - , test ,")
            await pg.click('[data-act="testMispConfig"]')
            said = await _until(pg, "() => document.getElementById('settings-misp-result').innerText.includes('AB:AB:AB')")
            whole = await pg.evaluate("() => [...document.querySelectorAll('.card-actions button')].filter(b => b.offsetParent && b.scrollHeight > 40).length")
            check("MISP: off by default, a certificate that is not trusted shows its fingerprint, button labels stay on one line",
                  off and said and whole == 0, f"{off} {said} {whole}")
            await pg.click('[data-act="saveMispConfig"]')
            ran = await _until(pg, "() => document.getElementById('misp-status').innerText.includes('5,000')")
            ended = await _until(pg, "() => document.getElementById('misp-status').innerText.includes('23,002')")
            kept = next((b for k, b in posted if k == "config"), {})
            check("MISP: what was entered is sent, and the sync is followed to its end",
                  ran and ended and kept.get("enabled") is True and kept.get("skip_events") == ["- level 1 -", "test"] and kept.get("days") == 90
                  and await pg.input_value("#misp-key") == "abcd***wxyz" and not await pg.is_disabled('[data-act="refreshMisp"]'), str((ran, ended)))
        finally:
            await pg.unroute("**/api/misp**")
        # the refused test above answers 400 on purpose and the browser logs that once: nothing else is let off
        own = [e for e in errs[n12c:] if "status of 400" in e][:1]
        errs[n12c:] = [e for e in errs[n12c:] if e not in own]
        check("no JS errors in the MISP card", len(errs) == n12c, "; ".join(errs[n12c:])[:200])

        # AI verdicts and the notes about the site (1.51); the note is removed again
        n13 = len(errs)
        await pg.goto(f"{BASE}/security", wait_until="networkidle")
        await _tab(pg, 'ai')
        check("AI verdicts: the tab shows its numbers",
              await _until(pg, "() => document.querySelectorAll('#sai-quality .sai-kpi').length === 4"
                               " && !/undefined|NaN|null/.test(document.getElementById('sai-quality').innerText)"))
        # the names real sites have: a long model name without spaces must not push the table out of its card
        long_q = {"days": 90, "total": 82, "failed": 4, "auto_runs": 81, "avg_ms": 95000, "tokens": 458297, "right": 0, "wrong": 0,
                  "unverified": 0, "analysis_enabled": True, "auto": True, "investigate": False, "corrections": [],
                  "verdicts": {"malicious": {"n": 8, "right": 0, "wrong": 0}, "suspicious": {"n": 69, "right": 0, "wrong": 0}},
                  "models": [{"model": "vendor-qwen3.8-flash-next-abliterated-distilled-iq3_s", "n": 123456, "failed": 3, "ms": 96000, "tokens": 458297123}]}
        await pg.route("**/api/security/ai-quality*", lambda r: r.fulfill(json=long_q))
        wide, was, was_lang = [], pg.viewport_size, await pg.evaluate("getLang()")
        for w in (1440, 1100):
            await pg.set_viewport_size({"width": w, "height": 1000})
            for lang in ("en", "zh-TW", "ja"):
                await pg.evaluate("l => { setLang(l); return saiQuality(); }", lang)
                await pg.wait_for_timeout(250)
                wide += [f"{w} {lang} {x}" for x in await pg.evaluate("""() => { const o = [];
                    if (document.documentElement.scrollWidth > innerWidth + 1) o.push('page ' + document.documentElement.scrollWidth);
                    document.querySelectorAll('#sai-quality .table-wrap').forEach(e => { if (innerWidth > 1300 && e.scrollWidth > e.clientWidth + 1) o.push('table ' + e.scrollWidth + '/' + e.clientWidth); });
                    return o; }""")]
        await pg.unroute("**/api/security/ai-quality*")
        await pg.set_viewport_size(was)
        await pg.evaluate("l => { setLang(l); return saiQuality(); }", was_lang)
        check("AI verdicts: long model names stay inside the card", not wide, "; ".join(wide)[:300])
        note, row = "ui-sim note", "[...document.querySelectorAll('#kn-list tr')].some(r => r.innerText.includes('ui-sim note'))"
        try:
            await pg.click('[data-act=knAdd]')
            await pg.wait_for_selector('#kn-modal #kn-text')
            await pg.click('[data-act=knSave]')
            check("site notes: an empty note is refused with a reason",
                  await _until(pg, "() => document.getElementById('kn-err').innerText.length > 5"))
            errs[n13:] = [e for e in errs[n13:] if "400" not in e]      # the refusal itself
            await pg.fill('#kn-subject', '203.0.113.77')
            await pg.fill('#kn-text', note + ' <b>x</b>')
            await pg.click('[data-act=knSave]')
            check("site notes: a new note is listed, its text escaped",
                  await _until(pg, f"() => {row} && document.getElementById('kn-list').innerText.includes('<b>x</b>')"))
            await pg.click(f'#kn-list tr:has-text("{note}") [data-act=knEdit]')
            check("site notes: edit opens with the text",
                  await _until(pg, "() => (document.getElementById('kn-text') || {value: ''}).value.startsWith('ui-sim note')"))
            await pg.click('#kn-modal .sec-ai-close')
            await pg.click(f'#kn-list tr:has-text("{note}") [data-act=knDelete]')
            await pg.click('#confirm-buttons [data-act=doConfirm]')
            check("site notes: a deleted note leaves the list", await _until(pg, f"() => !({row})"))
        finally:                    # a failed step must not leave the note behind
            await pg.evaluate("async () => { const d = await fetchJSON(`${API}/security/knowledge`);"
                              " for (const n of (d.items || d.notes || [])) if ((n.text || '').startsWith('ui-sim note'))"
                              " await fetchJSON(`${API}/security/knowledge/${n.id}`, {method: 'DELETE'}); }")
        check("no JS errors on the AI verdicts tab", len(errs) == n13, "; ".join(errs[n13:])[:200])

        # AI threat hunt (1.55): the answers are made here, so neither Graylog nor the LLM is asked
        n13b = len(errs)
        hrow = {"id": 7, "server": "s", "ran_by": "x", "ran_at": "2026-12-27T01:00:00", "trigger": "manual", "status": "ok",
                "model": "m", "tokens": 1200, "error": "", "elapsed_ms": 61000, "leads": 2, "findings": 1}
        hmark: dict = {}

        def _hunt_full() -> dict:
            f = {"title": "<b>title</b>", "subject": "bob", "level": "today", "why": "why [E1]", "next": "next", "unknown_subject": True,
                 "unverified": ["192.0.2.77"], "bad_citations": [], "no_citation": False, "url": "https://g/search?q=1",
                 "answer": hmark or None}
            lead = {"look": "accounts", "value": "bob", "count": 3, "last_seen": "2026-12-27T00:00:00Z", "url": "https://g/search?q=2"}
            return {**hrow, "result": {"leads": [lead, {**lead, "look": "spread", "value": "192.0.2.9", "accounts": 4, "last_seen": ""}],
                                       "left_out": 1, "more": {"accounts": 2}, "notes": {}, "errors": {}, "steps": [], "summary": "sum",
                                       "findings": [f], "searches": 20, "rounds": 1, "ended": "enough"}}

        async def _hunts(route):
            u, post = route.request.url, route.request.method == "POST"
            if "/findings/" in u:
                hmark.clear()
                got = route.request.post_data_json
                if got["mark"]:
                    hmark.update(mark=got["mark"], note=got["note"], by="x", at="2026-12-27T02:00:00")
                await route.fulfill(json={"ok": True})
            elif u.endswith("/hunts/7"):
                await route.fulfill(json=_hunt_full())
            elif post:
                await route.fulfill(json={"error": "A hunt is already running"}, status=409)
            else:
                await route.fulfill(json={"hunts": [hrow, {**hrow, "id": 6, "status": "error", "findings": 0}], "running": None,
                                          "unavailable": "", "enabled": False, "cron": "30 6 * * *"})
        await pg.route("**/api/security/hunts**", _hunts)
        await pg.goto(f"{BASE}/security", wait_until="networkidle")
        await _tab(pg, 'ai')
        check("threat hunt: what to check is shown, its text escaped, unproven parts marked",
              await _until(pg, "() => (document.querySelector('.hunt-f') || {innerText: ''}).innerText.includes('<b>title</b>')"
                               " && document.querySelectorAll('.hunt-f .hunt-warn').length === 2"
                               " && document.querySelector('.hunt-f a').href.startsWith('https://g/search')"))
        await pg.click('#hunt-body details >> nth=0')
        await pg.click('#hunt-body details:last-of-type summary')
        check("threat hunt: leads and earlier hunts open",
              await _until(pg, "() => document.querySelectorAll('.hunt-leads tbody tr').length === 2"
                               " && document.querySelectorAll('.hunt-hist tbody tr').length === 2"
                               " && !/undefined|NaN|null/.test(document.getElementById('hunt-card').innerText)"))
        await pg.click('.hunt-f [data-act=huntNote] >> nth=1')
        await pg.fill('#hunt-n-0', 'known <i>x</i>')
        await pg.click('.hunt-f .btn-primary[data-act=huntSend]')
        check("threat hunt: the answer and its reason are shown",
              await _until(pg, "() => document.querySelector('.hunt-f').innerText.includes('known <i>x</i>')"))
        await pg.click('.hunt-f [data-act=huntSend]')
        check("threat hunt: the answer can be taken back",
              await _until(pg, "() => document.querySelectorAll('.hunt-f [data-act=huntNote]').length === 2"))
        await pg.click('#hunt-run')
        check("threat hunt: a refusal says why", await _until(pg, "() => document.body.innerText.includes(t('srv_hunt_busy'))"))
        errs[n13b:] = [e for e in errs[n13b:] if "409" not in e]
        await pg.unroute("**/api/security/hunts**")
        check("no JS errors in the threat hunt", len(errs) == n13b, "; ".join(errs[n13b:])[:200])

        # suppressions (1.57): one is added with no incident; the answers are made here, nothing is stored
        n13s = len(errs)
        sup = {"sent": [], "refuse": True}

        async def _supp(route):
            if route.request.method == "POST":
                sup["sent"].append(route.request.post_data_json)
                if sup["refuse"]:
                    sup["refuse"] = False
                    await route.fulfill(status=400, json={"error": "This detection does not count events; it cannot take a condition"})
                    return
                await route.fulfill(json={"id": 1, "created": True, "entity": "192.0.2.0/24", "expires_at": None, "closed_incident": None})
            else:
                await route.fulfill(json={"suppressions": [], "days": [7, 30, 0],
                                          "rules": [{"detector": "corr:5", "title": "<b>rule</b>"}]})
        await pg.route("**/api/security/suppressions**", _supp)
        await _tab(pg, 'incidents')
        await pg.evaluate("supLoad()")
        await _until(pg, "() => (_sup.rules || []).length === 1")
        await pg.click('.sec-supp > summary')
        await pg.click('.sec-supp [data-act=supNew]')
        check("suppressions: the add button opens an empty dialog with its own title",
              await _until(pg, "() => document.getElementById('sec-suppress-modal').style.display === 'flex'"
                               " && document.getElementById('sec-suppress-title').innerText.includes(t('sup_new_title'))"
                               " && document.getElementById('sup-entity').value === '' && !document.getElementById('sup-close')"))
        said = []
        await pg.click('#sup-go')
        said.append(await pg.inner_text('#sup-err'))
        await pg.click('#sec-suppress-content .custom-select-trigger >> nth=0')
        await pg.click('#sec-suppress-content .custom-select [data-value="corr:5"]')
        await pg.click('#sup-go')
        said.append(await pg.inner_text('#sup-err'))
        await pg.fill('#sup-entity', '192.0.2.7/24')
        await pg.click('#sup-go')
        said.append(await pg.inner_text('#sup-err'))
        check("suppressions: the dialog says what is missing, one thing at a time",
              said == await pg.evaluate("[t('sup_pick_required'), t('srv_sup_empty'), t('sup_reason_required')]") and not sup["sent"], str(said))
        await pg.fill('#sup-reason', 'scanner')
        await pg.fill('#sup-cond', 'a:1')
        await pg.click('#sup-go')
        check("suppressions: a refusal is shown inside the dialog",
              await _until(pg, "() => document.getElementById('sup-err').innerText === t('srv_sup_cond_det')"))
        await pg.fill('#sup-cond', '')
        await pg.click('#sup-go')
        check("suppressions: saved without an incident",
              await _until(pg, "() => document.getElementById('sec-suppress-modal').style.display === 'none'")
              and sup["sent"][-1] == {"server": "", "detector": "corr:5", "entity": "192.0.2.7/24", "reason": "scanner",
                                      "condition": "", "days": 30}, str(sup["sent"][-1:]))
        await pg.unroute("**/api/security/suppressions**")
        errs[n13s:] = [e for e in errs[n13s:] if "400" not in e]
        check("no JS errors in the suppressions", len(errs) == n13s, "; ".join(errs[n13s:])[:200])

        # block list (1.56): the answers are made here, so nothing is ever put on a list a firewall may read
        n13c = len(errs)
        brow = {"id": 1, "value": "198.51.100.7", "status": "proposed", "state": "proposed", "origin": "ai", "reason": "<b>why</b>",
                "incident_id": 9, "created_at": "2026-12-27T01:00:00", "created_by": "m", "approved_at": None, "approved_by": "",
                "expires_at": None, "closed_at": None, "closed_by": ""}
        bstate = {"proposed": [brow], "active": [], "sent": [], "auto": "off"}

        async def _blocks(route):
            u, post = route.request.url, route.request.method == "POST"
            if "/check" in u:
                await route.fulfill(json={"ok": True, "value": brow["value"], "addresses": 1, "until": None, "facts": {
                    "incidents": 3, "open": 1, "verdicts": ["malicious"], "threat_intel": ["l"], "accepted": [],
                    "logins": [{"account": "<i>bob</i>"}], "logins_total": 1}})
            elif post:
                bstate["sent"].append((u.rsplit("/", 1)[1], route.request.post_data_json))
                if u.endswith("/approve"):
                    bstate["active"] = [{**brow, "state": "active", "approved_by": "x", "approved_at": "2026-12-27T02:00:00",
                                         "expires_at": "2026-12-30T02:00:00", "held_back": ""}]
                    bstate["proposed"] = []
                elif u.endswith("/close"):
                    bstate["active"] = []
                elif u.endswith("/settings"):
                    bstate["auto"] = route.request.post_data_json["auto"]
                await route.fulfill(json={"status": "saved", "value": brow["value"]})
            else:
                await route.fulfill(json={
                    "enabled": True, "hours": 24, "hours_choices": [1, 24, 72, 168], "ai_propose": True, "protected": [],
                    "readers": [], "has_url": True, "ai_ready": True, "active": bstate["active"], "proposed": bstate["proposed"],
                    "auto": bstate["auto"], "auto_hours": 4, "auto_max_per_hour": 5, "ai_auto": False, "observed_total": 1,
                    "observed": [{**brow, "id": 7, "value": "198.51.100.9", "status": "observed", "state": "observed", "origin": "auto"}],
                    "proposal_days": 7, "ended": [{**brow, "id": 5, "state": "expired"}], "ended_total": 1,
                    "reads": [{"ip": "192.0.2.1", "first_at": "2026-12-27T00:00:00", "last_at": "2026-12-27T01:00:00",
                               "entries": 0, "reads": 12}]})
        await pg.route("**/api/security/blocks**", _blocks)
        await _tab(pg, 'blocks')
        check("block list: a proposal waits, its reason escaped, and the tab says how many",
              await _until(pg, "() => (document.querySelector('#blk-body [data-act=blkApprove]') !== null)"
                               " && document.getElementById('blk-body').innerText.includes('<b>why</b>')"
                               " && document.querySelector('#sec-tabs .blk-n').textContent === '1'"
                               " && !/undefined|NaN|null/.test(document.getElementById('blk-body').innerText)"))
        await pg.click('#blk-body [data-act=blkApprove]')
        check("block list: the dialog says who signs in from there before anyone may approve",
              await _until(pg, "() => document.querySelectorAll('#blk-facts .blk-warn').length === 1"
                               " && document.getElementById('blk-facts').innerText.includes('<i>bob</i>')"
                               " && !document.getElementById('blk-go').disabled"))
        await pg.click('#sec-block-content .custom-select-trigger')
        await pg.click('#sec-block-content .custom-select [data-value="72"]')       # a real click: fails when the list is cut off
        check("block list: a dropdown inside a dialog can be used", await pg.evaluate("document.getElementById('blk-hours').value === '72'"))
        await pg.click('#blk-go')
        check("block list: approving sends the chosen time and moves the address to the list",
              await _until(pg, "() => document.querySelector('#blk-body [data-act=blkRelease]') !== null"
                               " && document.querySelector('#sec-tabs .blk-n') === null")
              and bstate["sent"] == [("approve", {"hours": 72})], str(bstate["sent"]))
        await pg.click('#blk-body [data-act=blkRelease]')
        await pg.click('#global-confirm-modal button >> nth=0')
        check("block list: an address can be taken off",
              await _until(pg, "() => document.querySelector('#blk-body [data-act=blkRelease]') === null")
              and bstate["sent"][-1][0] == "close")
        # blocking without a person (1.67)
        check("block list: with automatic blocking off the page says nothing about it", await pg.locator('#blk-auto-note').count() == 0)
        await pg.click('#blk-observed summary')
        check("block list: what would have been blocked is listed apart, and says it was not",
              await pg.evaluate("() => document.getElementById('blk-observed').innerText.includes('198.51.100.9')"
                                " && !document.getElementById('blk-observed').innerText.includes(t('blk_by_auto'))"
                                " && document.querySelectorAll('#blk-observed [data-act=blkRelease]').length === 0"))
        await pg.click('[data-act=blkSettings] >> nth=0')
        await pg.wait_for_selector('#blk-settings .blk-auto .custom-select-trigger')
        await pg.click('#blk-settings .blk-auto .custom-select-trigger')
        await pg.click('#blk-settings .blk-auto .custom-select [data-value="observe"]')
        await pg.fill('#blk-s-auto-h', '2')
        await pg.click('#blk-settings [data-act=blkSave]')
        check("block list: observing is chosen with a click, sent, and said on the page",
              await _until(pg, "() => document.getElementById('blk-auto-note') !== null")
              and bstate["sent"][-1][0] == "settings" and (bstate["sent"][-1][1]["auto"], bstate["sent"][-1][1]["auto_hours"]) == ("observe", 2),
              str(bstate["sent"][-1]))
        await pg.unroute("**/api/security/blocks**")
        check("no JS errors in the block list", len(errs) == n13c, "; ".join(errs[n13c:])[:200])

        # attackers (1.66): the answers are made here, nothing is closed and Graylog is not asked
        n14c = len(errs)

        def _atk(addr, result, basis, iid, **kw):
            inc = {"id": iid, "detector": "waf_scanner", "title": "", "entity": addr, "severity": "medium", "status": "open",
                   "first_seen": "2026-12-30T01:00:00Z", "last_seen": "2026-12-31T01:00:00Z", "result": result, "verdict": "suspicious",
                   "reply": False, "ai_outcome": kw.pop("ai", "")}
            return {"server": "s1", "address": addr, "shared": "", "incidents": [inc], "kinds": ["web"], "tactics": ["TA0043"],
                    "targets": ["<i>www</i>"], "outcome": {"result": result, "basis": basis, **kw.pop("out", {})} if result else None,
                    "severity": "medium", "first_seen": inc["first_seen"], "last_seen": inc["last_seen"], "events": 40,
                    "result": result, "blocked_until": "", "more": 0, **kw}
        astate = {"closed": None, "checked": 0}

        async def _attacks(route):
            u = route.request.url
            if u.endswith("/close"):
                astate["closed"] = route.request.post_data_json
                await route.fulfill(json={"closed": 1, "kept": 1})
            elif u.endswith("/check"):
                astate["checked"] += 1
                await route.fulfill(status=202, json={"status": "running", "total": 1})
            else:
                rows = [_atk("198.51.100.7", "look", ["login", "answered"], 11, kinds=["web", "login"], out={
                            "logins": [["<b>bob</b>", 2]], "ok_paths": [["/<u>x</u>", 3]]}),
                        _atk("198.51.100.8", "", [], 12)]
                if not astate["closed"]:
                    rows.append(_atk("198.51.100.9", "no_sign", ["refused", "no_login"], 13, blocked_until="2027-01-02T00:00:00"))
                await route.fulfill(json={"attackers": rows, "total": len(rows), "open": len(rows) + 2, "read": len(rows) + 2, "other": 2,
                                          "look": 1, "unchecked": 0 if astate["checked"] else 1, "closable": [] if astate["closed"] else [13],
                                          "lookback_hours": 24, "checking": False, "progress": {}})
        await pg.route(re.compile(r"/api/security/attacks"), _attacks)
        await _tab(pg, 'attacks')
        abody = "document.getElementById('atkr-body')"
        check("attackers: one row for each address, texts from logs escaped, nothing undefined",
              await _until(pg, f"() => {abody}.querySelectorAll('tr.sec-row').length === 3 && {abody}.innerText.includes('<i>www</i>')"
                               f" && !/undefined|NaN|null|sec_|camp_/.test({abody}.innerText)"))
        await pg.click('#atkr-body [data-act=atkrToggle] >> nth=0')
        check("attackers: opening a row shows who signed in, what was answered and the incidents",
              await _until(pg, f"() => {{ const e = {abody}.querySelector('.atkr-detail'); return e && e.innerText.includes('<b>bob</b>')"
                               " && e.innerText.includes('/<u>x</u>') && e.innerText.includes('#11'); }"))
        await pg.click('#sec-attacks-panel .custom-select-trigger')
        await pg.click('#sec-attacks-panel .custom-select [data-value="look"]')
        check("attackers: the filter leaves the ones to look at",
              await _until(pg, f"() => {abody}.querySelectorAll('tr.sec-row').length === 1"))
        await pg.click('#sec-attacks-panel .custom-select-trigger')
        await pg.click('#sec-attacks-panel .custom-select [data-value=""]')
        await pg.fill('#atkr-q', '100.9')
        check("attackers: the search finds an address",
              await _until(pg, f"() => {abody}.querySelectorAll('tr.sec-row').length === 1 && {abody}.innerText.includes('198.51.100.9')"))
        await pg.fill('#atkr-q', '')
        await pg.click('#atkr-check')
        check("attackers: looking up the results asks the server once and the button goes away",
              await _until(pg, "() => document.getElementById('atkr-check').classList.contains('hidden')") and astate["checked"] == 1)
        await pg.click('#atkr-close')
        await pg.click('#global-confirm-modal button >> nth=0')
        check("attackers: closing sends exactly the incidents that were shown, after a question",
              await _until(pg, f"() => {abody}.querySelectorAll('tr.sec-row').length === 2") and astate["closed"] == {"ids": [13]},
              str(astate["closed"]))
        await pg.unroute(re.compile(r"/api/security/attacks"))
        check("no JS errors in attackers", len(errs) == n14c, "; ".join(errs[n14c:])[:200])

        # closing what is over (1.68): the answers are made here, no incident of this site is touched
        n15c = len(errs)
        sstate = {"closed": None, "undone": None, "filter": ""}

        async def _settle(route):
            u, body = route.request.url, route.request.method == "POST" and route.request.post_data_json
            if u.endswith("/undo"):
                sstate["undone"] = body
                await route.fulfill(json={"opened": 2})
            elif body:
                sstate["closed"] = body
                await route.fulfill(json={"closed": 2, "kept": 0})
            else:
                def _one(iid, det, ent, **kw):
                    return {"id": iid, "detector": det, "title": "", "entity": ent, "severity": "medium", "last_seen": "2026-12-20T01:00:00Z", **kw}
                gs = [("no_success", [_one(21, "waf_scanner", "<i>198.51.100.7</i>"), _one(22, "waf_scanner", "198.51.100.8")]),
                      ("superseded", [_one(23, "auth_bruteforce", "198.51.100.9", newer=40)]),
                      ("usual_network", [_one(24, "account_new_source", "alice")]),
                      ("back_to_normal", [_one(25, "volume_anomaly", "fw01")])]
                await route.fulfill(json={"open": 30, "days": 7, "auto": False, "lookup": 3, "keep": {"recent": 20, "look": 2, "person": 1},
                                          "groups": [{"reason": r, "count": len(i), "ids": [x["id"] for x in i], "items": i} for r, i in gs],
                                          "batches": [{"at": "2026-12-31T01:00:00Z", "by": "auto", "count": 2}]})
        await pg.route(re.compile(r"/api/security/settle"), _settle)
        await _tab(pg, 'incidents')
        sbox = "document.getElementById('sec-settle-content')"
        for lang in ("zh-TW", "ja", "en"):
            await pg.evaluate("l => setLang(l)", lang)
            await pg.click('#sec-settle-btn')
            check(f"settle: the dialog names every reason and what stays ({lang})",
                  await _until(pg, f"() => {sbox}.querySelectorAll('.stl-g').length === 4 && {sbox}.querySelectorAll('.stl-keep').length === 2"
                                   f" && !/undefined|NaN|null|stl_|camp_|\\{{\\w\\}}/.test({sbox}.innerText)"),
                  (await pg.evaluate(f"() => {sbox}.innerText"))[:200])
            await pg.click('#sec-settle-modal .stl-foot .btn-secondary')
        await pg.click('#sec-settle-btn')
        await pg.click('#sec-settle-content .stl-h .link-btn >> nth=0')
        check("settle: a reason opens to its incidents, texts from logs escaped",
              await _until(pg, f"() => {{ const l = {sbox}.querySelector('.stl-list'); return l && l.children.length === 2"
                               " && l.innerText.includes('<i>198.51.100.7</i>'); }"))
        await pg.click('#sec-settle-content .stl-pick >> nth=2')
        await pg.click('#sec-settle-content .stl-pick >> nth=3')
        check("settle: the button says how many are left after unticking",
              "3" in await pg.inner_text('#stl-go'), await pg.inner_text('#stl-go'))
        await pg.click('#sec-settle-content [data-act=stlUndo]')
        await pg.click('#global-confirm-modal button >> nth=0')         # a real click: the question must lie above the dialog
        check("settle: taking back sends the time of that closing",
              await _until(pg, "() => !document.querySelector('#global-confirm-modal') || document.querySelector('#global-confirm-modal').style.display === 'none'"
                               " || !document.querySelector('#global-confirm-modal').offsetParent")
              and sstate["undone"] == {"at": "2026-12-31T01:00:00Z"}, str(sstate["undone"]))
        await pg.click('#stl-go')
        check("settle: closing sends exactly the ticked reasons, and the dialog goes away",
              await _until(pg, "() => document.getElementById('sec-settle-modal').style.display === 'none'")
              and sstate["closed"] == {"ids": [21, 22, 23]}, str(sstate["closed"]))
        await pg.unroute(re.compile(r"/api/security/settle"))
        check("no JS errors in settle", len(errs) == n15c, "; ".join(errs[n15c:])[:200])

        # one row of tabs (1.68)
        n16c = len(errs)
        was = pg.viewport_size
        for w in (1920, 1440, 1280, 1024, 800):
            await pg.set_viewport_size({"width": w, "height": 900})
            for lang in ("zh-TW", "ja", "en"):
                await pg.evaluate("l => setLang(l)", lang)
                await pg.wait_for_timeout(150)
                got = await pg.evaluate("""() => { const r = document.querySelector('#sec-tabs'), v = [...r.children].filter(e => e.offsetWidth);
                    return [new Set(v.map(e => Math.round(e.getBoundingClientRect().top))).size, r.scrollWidth <= r.clientWidth,
                            !!r.querySelector('.active').offsetWidth]; }""")
                check(f"tabs: one row, the open one in it ({w} px, {lang})", got == [1, True, True], str(got))
        await pg.click('#sec-tabs .tab-more')
        names = await pg.evaluate("() => [[...document.querySelectorAll('#tab-menu button')].map(b => b.innerText.trim()),"
                                  " [...document.querySelectorAll('#sec-tabs .tab-over')].map(b => b.textContent.trim())]")
        check("tabs: the menu lists exactly the ones that did not fit", names[0] == names[1] and len(names[0]) > 1, str(names))
        await pg.keyboard.press("Escape")
        check("tabs: Escape closes the menu", await pg.evaluate("() => !document.getElementById('tab-menu')"))
        await _tab(pg, 'sigma')
        check("tabs: one from the menu opens and moves into the row",
              await pg.evaluate("() => { const b = document.querySelector('#sec-tabs .active'); return b.dataset.arg === 'sigma' && b.offsetWidth > 0"
                                " && !document.getElementById('sec-sigma-panel').classList.contains('hidden'); }"))
        await pg.set_viewport_size(was)
        check("no JS errors in the tabs", len(errs) == n16c, "; ".join(errs[n16c:])[:200])

        # refused fields (1.62): the answers are made here, so no field type is ever changed on a real server
        n13d = len(errs)
        pins = []

        def _ref(field, ftype, pin, **kw):
            return {"kind": "field_type", "field": field, "ftype": ftype, "total": 5, "today": 1, "per_day": [], "last_at": "2026-12-28T01:00:00",
                    "last_index": "g_1", "samples": ["2023-5"], "index_set": "g", "index_set_id": "s1", "index_set_title": "Set one",
                    "pin_type": pin, "can_pin": True, "pinned": "", "inference": None, **kw}
        ref = [_ref("f_date", "date", "string", samples=["<b>x</b>"], inference={
                   "confidence": "likely", "senders": 2, "at": "2026-12-28T01:00:00", "sources": [
                       {"input": "i1", "input_title": "In", "source": "h1", "count": 9, "sample": "2023/5/1", "why": "one_of_few"}]}),
               _ref("f_num", "float / long", "double", kind="type_change", samples=[]),
               _ref("f_done", "date", "string", pinned="string", can_pin=False), _ref("f_other", "long", "string", index_set_id="s2", index_set_title="Set two")]

        async def _opsref(route):
            if route.request.method == "POST":
                body = route.request.post_data_json
                pins.append(body)
                for r in ref:
                    if r["index_set_id"] == body["index_set_id"] and r["field"] in [x["field"] for x in body["fields"]]:
                        r.update(pinned=r["pin_type"], can_pin=False)
                await route.fulfill(json={"ok": True, "fields": {x["field"]: x["type"] for x in body["fields"]}, "index_set": "Set"})
                return
            d = await (await route.fetch()).json()
            d.update(fields=ref, other=[{**_ref("", "", "string", kind="other"), "samples": ["some_exception: <i>why</i>"]},
                                        {**_ref("", "", "string", kind="other"), "samples": []}])
            await route.fulfill(json=d)
        await pg.route("**/api/ops?server=*", _opsref)
        await pg.route("**/api/ops/pin-string", _opsref)
        await pg.goto(BASE + "/cluster-ops#refused")
        check("refused fields: one tick box per field that can be pinned, and each reason is shown",
              await _until(pg, "() => document.querySelectorAll('#ops-failures .ops-pick').length === 3"
                               " && document.getElementById('ops-failures').innerText.includes('some_exception: <i>why</i>')"
                               " && document.getElementById('ops-failures').innerText.includes(t('ops_reason_none'))"
                               " && document.getElementById('ops-failures').innerText.includes(t('ops_why_one_of_few'))"
                               " && document.getElementById('ops-failures').innerText.includes('<b>x</b>')"
                               " && !/undefined|NaN|ops_[a-z]+_/.test(document.getElementById('ops-failures').innerText)"))
        await pg.click('#ops-failures .ops-pick >> nth=0')
        check("refused fields: the button counts the ticked ones", await _until(
            pg, "() => document.querySelector('#ops-failures [data-act=opsPinPicked]').innerText.trim() === t('ops_pin_picked').replace('{n}', '1')"))
        await pg.click('#ops-failures [data-act-change=opsPickAll]')
        await pg.click('#ops-failures [data-act=opsPinPicked]')
        check("refused fields: the question names each field and its new type", await _until(
            pg, "() => { const x = document.getElementById('global-confirm-modal'); return x && x.innerText.includes('f_date')"
                " && x.innerText.includes('f_num') && !x.innerText.includes('f_other') && x.innerText.includes(t('ops_pin_as_num')); }"))
        await pg.click('#global-confirm-modal button >> nth=0')
        check("refused fields: the second index set is asked about on its own", await _until(
            pg, "() => { const x = document.getElementById('global-confirm-modal'); return x && x.innerText.includes('f_other') && !x.innerText.includes('f_date'); }"))
        await pg.click('#global-confirm-modal button >> nth=0')
        check("refused fields: every ticked field is pinned to its own type and no longer offered", await _until(
            pg, "() => document.querySelectorAll('#ops-failures .ops-pinned').length === 4 && !document.querySelector('#ops-failures .ops-pick')")
            and [[(x["field"], x["type"]) for x in p["fields"]] for p in pins]
            == [[("f_date", "string"), ("f_num", "double")], [("f_other", "string")]], str(pins))
        await pg.click('#global-confirm-modal button >> nth=0')
        await pg.unroute("**/api/ops?server=*")
        await pg.unroute("**/api/ops/pin-string")
        check("no JS errors in the refused fields", len(errs) == n13d, "; ".join(errs[n13d:])[:200])
        await pg.goto(BASE + "/security")
        await pg.wait_for_selector('#sec-tabs')

        # blind spots (1.52): the answer is made here, so nothing is asked of Graylog
        n14 = len(errs)
        blind = {"last": {"server": "s", "ran_by": "x", "ran_at": "2026-12-27 01:00:00", "result": {
            "hours": 24, "source_count": 2, "truncated": False, "uses_category": True, "errors": [], "feeds": {},
            "sources": [{"source": "<b>raw</b>", "events": 12345, "categorised": 0, "cats": [], "reads": [], "verdict": "unparsed"},
                        {"source": "fw", "events": 5, "categorised": 5, "cats": ["network"], "reads": [], "verdict": "basic"}],
            "counts": {"unparsed": 1, "off": 0, "basic": 1, "detected": 0}, "assets_total": 1,
            "assets_silent": [{"value": "10.0.0.9", "name": "", "criticality": "critical", "owner": ""}],
            "ahead": [{"source": "sw1", "events": 3}], "rules": [], "rules_total": 0}}, "current": None}

        async def _blind(route):
            await route.fulfill(status=200, content_type="application/json", body=json.dumps(blind))
        await pg.route("**/api/security/blindspots", _blind)
        await pg.goto(f"{BASE}/security", wait_until="networkidle")
        await pg.click('[data-act=secToggleBlind]')
        rows = "document.querySelector('#sec-blind .blind-table').querySelectorAll('tbody tr').length"
        check("blind spots: the panel shows its result, a source name escaped",
              await _until(pg, f"() => {rows} === 2 && document.getElementById('sec-blind').innerText.includes('<b>raw</b>')"
                               " && !/undefined|NaN/.test(document.getElementById('sec-blind').innerText)"))
        await pg.click('#sec-blind .blind-tile-unparsed')
        check("blind spots: a box filters the list", await _until(pg, f"() => {rows} === 1"))
        await pg.click('#sec-blind .blind-sec [data-act=secToggleAttack]')
        check("blind spots: the ATT&CK button opens that panel",
              await _until(pg, "() => !document.getElementById('sec-attack').classList.contains('hidden')"
                               " && document.getElementById('sec-blind').classList.contains('hidden')"))
        await pg.unroute("**/api/security/blindspots", _blind)
        check("no JS errors in the blind-spot panel", len(errs) == n14, "; ".join(errs[n14:])[:200])

        # rule upkeep (1.60): the answer is made here, so the site's own rules do not matter
        n14b = len(errs)
        base = {"kind": "builtin", "title": "", "level": "", "enabled": True, "mode": "active", "ms": 120, "shared": 2, "error": "",
                "observed": 0, "incidents": 0, "open": 0, "judged": 0, "harmless": 0, "ignored": 0, "last_hit": "", "advice": []}
        upk = {"rows": [{**base, "detector": "sigma:9", "kind": "sigma", "title": "<b>rule</b>", "error": "HTTP 400", "advice": ["error"]},
                        {**base, "detector": "waf_scanner", "incidents": 120, "ms": 6400, "advice": ["many", "slow"],
                         "last_hit": "2026-12-28 01:00:00"},
                        {**base, "detector": "auth_spray", "ms": None}],
               "counts": {"error": 1, "harmless": 0, "many": 1, "slow": 1, "decide": 0, "quiet": 0}, "days": 30, "ran": "",
               "enabled": 3, "total": 3, "ms": 6640, "limits": {"many": 100, "harmless": 80, "judged": 5, "slow": 5, "observe": 14}}

        async def _upkeep(route):
            await route.fulfill(status=200, content_type="application/json", body=json.dumps(upk))
        await pg.route("**/api/security/upkeep", _upkeep)
        await pg.goto(f"{BASE}/security", wait_until="networkidle")
        await pg.click('[data-act=secToggleUpkeep]')
        urows = "document.querySelectorAll('#sec-upkeep tbody tr').length"
        check("rule upkeep: the rules that deserve a look are shown, a title escaped",
              await _until(pg, f"() => {urows} === 2 && document.getElementById('sec-upkeep').innerText.includes('<b>rule</b>')"
                               " && !/undefined|NaN|\\{[a-z]\\}/.test(document.getElementById('sec-upkeep').innerText)"))
        await pg.click('#sec-upkeep [data-act=upkOnly][data-arg=slow]')
        check("rule upkeep: a filter keeps its own rules", await _until(pg, f"() => {urows} === 1"))
        await pg.click('#sec-upkeep .blind-bar [data-act=upkOnly]')
        check("rule upkeep: every rule can be shown", await _until(pg, f"() => {urows} === 3"))
        await pg.click('#sec-upkeep [data-act=upkIncidents]')
        check("rule upkeep: the number opens the incidents of that rule",
              await _until(pg, "() => document.querySelector('#sec-tabs .active').dataset.arg === 'incidents'"
                               " && document.getElementById('sec-f-detector').value === 'waf_scanner'"
                               " && document.getElementById('sec-f-days').value === '30'"))
        await pg.click('#sec-upkeep [data-act=upkOpen][data-arg=sigma]')
        check("rule upkeep: a Sigma rule opens the Sigma list",
              await _until(pg, "() => document.querySelector('#sec-tabs .active').dataset.arg === 'sigma'"))
        await pg.unroute("**/api/security/upkeep", _upkeep)
        check("no JS errors in the rule upkeep panel", len(errs) == n14b, "; ".join(errs[n14b:])[:200])

        # look back in the archives (1.53): the answers are made here, so no setting of the site changes
        n15 = len(errs)
        back = {"index": {"enabled": True, "archives": 10, "indexed": 8, "failed": 1, "bytes": 5000, "running": False,
                          "waiting": "export", "error": ""}, "auto": False, "ti_enabled": False, "current": None,
                "history": [{"id": 7, "mode": "values", "ran_by": "x", "ran_at": "2026-12-27 01:00:00", "asked": "203.0.113.5", "found": 2}]}
        val = {"value": "203.0.113.5", "kind": "ip", "feeds": [], "archives": 3, "read": 3, "count": 15, "complete": True,
               "ends_read": True, "first": "2026-09-01 01:00:00", "last": "2026-09-05 01:00:00", "source_count": 15,
               "sources": [[f"10.0.0.{i}", 1, 1, "2026-09-05 01:00:00"] for i in range(15)], "accounts": [["<b>ann</b>", 15]],
               "hosts": [["fw", 15]], "allowed": 15, "blocked": 0, "samples": ["<img src=x onerror=alert(1)>"]}
        one = {"id": 7, "mode": "values", "ran_by": "x", "ran_at": "2026-12-27 01:00:00", "asked": "203.0.113.5", "found": 2,
               "result": {"values": [val, dict(val, value="bad.example.com", count=0, complete=False, ends_read=False, source_count=0,
                                               sources=[], accounts=[], hosts=[], samples=[])], "absent": ["10.9.9.9"],
                          "archives": 10, "covered": 8, "incomplete": 0, "to_read": 4, "read": 3, "failed": 0,
                          "from": "2026-09-01 00:00:00", "to": "2026-09-08 00:00:00", "cancelled": False}}
        asked = []

        async def _retro(route):
            if route.request.method == "POST":
                asked.append(route.request.post_data_json)
                await route.fulfill(status=200, content_type="application/json", body="{}")
            else:
                await route.fulfill(status=200, content_type="application/json",
                                    body=json.dumps(one if route.request.url.endswith("/7") else back))
        await pg.route("**/api/security/retro**", _retro)
        await pg.goto(f"{BASE}/security", wait_until="networkidle")
        await _tab(pg, 'retro')
        txt = "document.getElementById('sec-retro-panel').innerText"
        check("look back: the newest result is shown, what was not searched is said",
              await _until(pg, f"() => document.querySelectorAll('#sec-retro-panel .retro-val').length === 2 && {txt}.includes('10.9.9.9')"
                               f" && document.querySelectorAll('#sec-retro-panel .sec-cov-bad').length >= 2 && !/undefined|NaN/.test({txt})"))
        await pg.click('#sec-retro-panel .retro-val >> nth=0')
        srcs = "document.querySelectorAll('#sec-retro-panel .retro-src tbody tr').length"
        check("look back: a value opens its sources, log text escaped",
              await _until(pg, f"() => {srcs} === 10 && {txt}.includes('<b>ann</b>') && !document.querySelector('#sec-retro-panel .retro-smp img')"))
        await pg.click('#sec-retro-panel [data-act=retroAll]')
        check("look back: every source can be shown", await _until(pg, f"() => {srcs} === 15"))
        await pg.fill('#retro-values', '203.0.113.9')
        await pg.click('#sec-retro-panel [data-act=retroAsk][data-arg=values]')
        await _until(pg, "() => document.getElementById('retro-values').value === '203.0.113.9'")
        check("look back: the typed values are sent and stay in the box",
              asked == [{"mode": "values", "values": "203.0.113.9"}] and await pg.input_value('#retro-values') == '203.0.113.9', str(asked)[:200])
        await pg.click('#sec-retro-panel label:has(#retro-auto)')
        await pg.wait_for_timeout(300)
        check("look back: a switch sends only its own setting", asked[1:] == [{"auto": True}], str(asked[1:])[:200])
        await pg.unroute("**/api/security/retro**", _retro)
        check("no JS errors in the look-back panel", len(errs) == n15, "; ".join(errs[n15:])[:200])

        # off-site copies, restore drill, masking (1.65): the answers are made here, so nothing of the site is changed or run
        n16 = len(errs)
        ocfg = {"enabled": True, "kind": "path", "path": "/mnt/nas/x", "s3_endpoint": "", "s3_bucket": "", "s3_prefix": "", "s3_region": "us-east-1",
                "s3_access_key": "", "s3_path_style": True, "verify_ssl": True, "check_hours": 1, "max_mb_per_second": 0, "timeout_seconds": 60,
                "s3_secret_key": ""}  # nosec B105 - no key set, a made-up answer
        ostat = {"running": False, "where": "/mnt/nas/x", "archives": 60, "copied": 59, "bytes": 2000, "copied_bytes": 1900,
                 "last_copied_at": "2026-12-30T01:00:00Z", "oldest_pending": "2026-12-20T01:00:00Z", "last": {"ran_at": "2026-12-30T01:00:00Z", "problem": None},
                 "problems": [{"name": "<b>a</b>.json.gz", "file_path": "/x/a", "error": "The archive file is missing", "attempts": 2,
                               "tried_at": "2026-12-30T01:00:00Z"}]}
        dcfg = {"enabled": True, "interval_days": 30, "hour": 5, "max_messages": 200000, "source": "local", "target_url": "",
                "target_username": "", "verify_ssl": False,
                "target_password": ""}  # nosec B105 - no password set, a made-up answer
        one16 = {"id": 1, "started_at": "2026-12-30T01:00:00Z", "started_by": "scheduled", "source": "local", "status": "passed", "expected": 1500,
                 "indexed": 1500, "sampled": 20, "seconds": 3, "error": None, "file_path": "/x/a", "name": "a.json.gz", "server_name": "g", "stream_name": None}
        dstat = {"running": False, "job_id": "", "next_after": "2027-01-29T01:00:00Z",
                 "drills": [dict(one16, id=2, status="failed", error="The file no longer matches its SHA-256", indexed=0, sampled=0), one16]}
        sent16 = []

        async def _ofs(route):
            u, post = route.request.url.split("?")[0], route.request.method == "POST"
            if post:
                sent16.append((u.split("/api/")[1], route.request.post_data_json))
            drill = "/restore-drill" in u
            if post and u.endswith("/offsite/test"):
                code, out = 400, {"error": "The folder /mnt/nas/x does not exist"}
            elif post:
                code, out = 200, {"ok": True, "config": dcfg if drill else ocfg}
            else:
                code, out = 200, (dstat if drill else ostat) if u.endswith("/status") else {"config": dcfg if drill else ocfg, "status": dstat if drill else ostat}
            await route.fulfill(status=code, content_type="application/json", body=json.dumps(out))
        for pat in ("**/api/offsite**", "**/api/restore-drill**"):
            await pg.route(pat, _ofs)
        await pg.goto(f"{BASE}/offsite", wait_until="networkidle")
        otxt = "document.getElementById('ofs-copy-status').innerText"
        check("off-site: the state, what is missing and why, file name escaped",
              await _until(pg, f"() => {otxt}.includes('59 / 60') && {otxt}.includes('<b>a</b>') && {otxt}.includes(t('srv_ofs_file_gone'))"
                               f" && !/undefined|NaN/.test({otxt})"))
        await pg.click('#ofs-pane-copies .custom-select-trigger')
        await pg.click('#ofs-pane-copies .custom-select.open .custom-select-option >> nth=1')
        check("off-site: choosing S3 shows its fields and hides the folder",
              await pg.is_visible('#ofs-s3-bucket') and not await pg.is_visible('#ofs-path'))
        await pg.click('#ofs-pane-copies .custom-select-trigger')
        await pg.click('#ofs-pane-copies .custom-select.open .custom-select-option >> nth=0')
        await pg.click('[data-act=ofsTest]')
        check("off-site: a refused test says why", await _until(
            pg, "() => document.getElementById('ofs-result').innerText.includes(trSrv('The folder /mnt/nas/x does not exist'))"))
        await pg.click('#ofs-tabs [data-arg=drill]')
        dtxt = "document.getElementById('drl-status').innerText"
        check("restore drill: both results with their counts, the failed one with its reason",
              await _until(pg, f"() => {dtxt}.includes('1,500 / 1,500') && {dtxt}.includes(trSrv('The file no longer matches its SHA-256'))"
                               f" && !/undefined|NaN/.test({dtxt})"))
        await pg.click('[data-act=drlRun]')
        await _until(pg, "() => document.querySelectorAll('#confirm-buttons button').length === 2")
        check("restore drill: nothing starts before the question is answered", not [u for u, _ in sent16 if u.endswith("/run")])
        await pg.click('#confirm-buttons button.btn-primary, #confirm-buttons button.btn-danger')
        await pg.wait_for_timeout(500)
        check("restore drill: agreed = started once", [u for u, _ in sent16 if u.endswith("/run")] == ["restore-drill/run"], str(sent16)[:200])
        for pat in ("**/api/offsite**", "**/api/restore-drill**"):
            await pg.unroute(pat, _ofs)
        priv = []

        async def _priv(route):
            if route.request.method == "POST":
                priv.append(route.request.post_data_json)
            await route.fulfill(status=200, content_type="application/json",
                                body=json.dumps({"ok": True, "config": {"mask_tw_id_notify": bool(priv), "mask_tw_id_ai": False}}))
        await pg.route("**/api/privacy**", _priv)
        await pg.goto(f"{BASE}/settings", wait_until="networkidle")
        await _until(pg, "() => !!document.getElementById('priv-id-notify')")
        await pg.click('label:has(#priv-id-notify)')
        await pg.click('[data-act=savePrivacyConfig]')
        check("masking: a switch is saved as shown", await _until(
            pg, "() => document.getElementById('settings-priv-result').innerText.includes(t('settings_saved'))")
            and priv == [{"mask_tw_id_notify": True, "mask_tw_id_ai": False}], str(priv))
        await pg.unroute("**/api/privacy**", _priv)
        check("no JS errors in off-site copies and masking", len([e for e in errs[n16:] if "400" not in e]) == 0, "; ".join(errs[n16:])[:200])
        del errs[n16:]                                  # the refused test above is a 400 the browser reports

        # what a user sees and clicks, on every page. A dropdown inside a <label> closed in the moment
        # it opened (earlier checks set the value from code and never clicked); bullets hung outside their card;
        # a button was shorter than the fields beside it.
        n11 = len(errs)
        for path in ("/", "/archives", "/jobs", "/schedules", "/notify-settings", "/logs", "/op-audit", "/reports",
                     "/alerting", "/security", "/cluster-ops", "/cluster-ops#perf", "/cluster-ops#arrival", "/cluster-ops#refused", "/cluster-ops#fields",
                     "/cluster-ops#setup", "/offsite", "/ai-chat", "/packs", "/settings"):
            if "#" in path:
                await pg.goto("about:blank")            # a changed hash alone does not load the page again
            await pg.goto(f"{BASE}{path}", wait_until="networkidle")
            await pg.wait_for_timeout(1200)
            if "#" in path:
                check(f"{path}: the link opens its tab", await pg.evaluate(PANES) == path.split("#")[1])
            dead, n = [], await pg.locator(".custom-select-trigger:visible").count()
            for i in range(n):
                tr = pg.locator(".custom-select-trigger:visible").nth(i)
                if await tr.evaluate("e => e.parentElement.classList.contains('is-disabled')"):
                    continue
                await tr.click(timeout=5000)
                if not await tr.evaluate("e => e.parentElement.classList.contains('open')"):
                    dead.append(await tr.evaluate("e => e.parentElement.dataset.for || e.textContent"))
                await pg.evaluate("document.querySelectorAll('.custom-select.open').forEach(c => c.classList.remove('open'))")
            check(f"{path}: every dropdown opens on a click ({n})", not dead, ", ".join(dead))
            await pg.evaluate("document.querySelectorAll('details').forEach(d => { d.open = true; })")
            bad = await pg.evaluate("""() => {
                const out = [];
                document.querySelectorAll('.content ul, .content ol').forEach(u => {
                    if (!u.offsetParent || !u.querySelector(':scope > li')) return;
                    const li = getComputedStyle(u.querySelector(':scope > li')), s = getComputedStyle(u);
                    if (li.listStyleType === 'none' || li.display !== 'list-item' || li.listStylePosition === 'inside') return;
                    if (parseFloat(s.paddingLeft) + parseFloat(s.marginLeft) < 14) out.push('list: ' + u.textContent.trim().slice(0, 30));
                });
                document.querySelectorAll('.arr-form').forEach(f => {
                    if (!f.offsetParent) return;
                    const b = [...f.querySelectorAll('input:not([type=checkbox]), .custom-select-trigger, :scope > button')]
                        .filter(e => e.offsetParent).map(e => e.getBoundingClientRect());
                    b.forEach(r => b.forEach(q => { if (r.top < q.bottom && q.top < r.bottom && Math.abs(r.top - q.top) + Math.abs(r.bottom - q.bottom) > 1.5) out.push('form row not level'); }));
                });
                document.querySelectorAll('table th.num, table td.num').forEach(c => {
                    if (c.offsetParent && getComputedStyle(c).textAlign !== 'right') out.push('number not right-aligned: ' + c.textContent.trim().slice(0, 30));
                });
                return [...new Set(out)];
            }""")
            check(f"{path}: bullets inside their box, form rows level, numbers right-aligned", not bad, "; ".join(bad))
        await pg.goto("about:blank")
        await pg.goto(f"{BASE}/cluster-ops#arrival", wait_until="networkidle")
        await pg.click('#ops-arrival [data-act=arrTab][data-args*=port]')
        hs = await pg.evaluate("[...document.querySelectorAll('.arr-form input, .arr-form > button')].filter(e => e.offsetParent).map(e => Math.round(e.getBoundingClientRect().height))")
        check("Graylog Ops: the test port's button is as tall as its fields", len(hs) >= 4 and len(set(hs)) == 1, str(hs))
        check("no JS errors while opening every dropdown", len(errs) == n11, "; ".join(errs[n11:])[:200])

        check("no JS errors during record-search flow", len(errs) == n0,
              "; ".join(errs[n0:][:2]))
        await _two_step(b)
        await b.close()

    print(f"=== RESULT: {'ALL PASS' if not FAIL else 'FAILURES: ' + ', '.join(FAIL)} ===")
    return 0 if not FAIL else 1

sys.exit(asyncio.run(main()))
