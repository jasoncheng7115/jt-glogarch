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
PAGES = ["/", "/archives", "/jobs", "/schedules", "/notify-settings",
         "/logs", "/op-audit", "/reports", "/settings"]
FAIL = []


async def _until(pg, fn, timeout=15000):
    """Poll a page function: wait_for_function with a string needs eval, which the page's CSP refuses."""
    for _ in range(max(1, timeout // 250)):
        if await pg.evaluate(fn):
            return True
        await pg.wait_for_timeout(250)
    return False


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
            check(f"page {path}", len(errs) == n0 and len(body.strip()) > 50,
                  "; ".join(errs[n0:][:2]) or f"{len(body)} chars")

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
                timestamp: '2026-08-23T06:22:20.000Z', source: 'router-007',
                level: '6', message: 'x'.repeat(120) + ' n=' + n,
                archive_file: 'a_' + n + '.json.gz',
                doc: {source: 'router-007', port: 443, marker: 'ROW' + n},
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
            _appendHit({timestamp: '2026-08-23T06:22:20.000Z', source: 'router-007',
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
        sent = []

        async def _inc_list(route):
            await route.fulfill(json={"incidents": [inc], "total": 1})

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

        # what a user sees and clicks, on every page. A dropdown inside a <label> closed in the moment
        # it opened (earlier checks set the value from code and never clicked); bullets hung outside their card;
        # a button was shorter than the fields beside it.
        n11 = len(errs)
        for path in ("/", "/archives", "/jobs", "/schedules", "/notify-settings", "/logs", "/op-audit", "/reports",
                     "/alerting", "/security", "/cluster-ops", "/cluster-ops#perf", "/cluster-ops#arrival", "/cluster-ops#refused", "/cluster-ops#fields",
                     "/cluster-ops#setup", "/ai-chat", "/packs", "/settings"):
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
        await b.close()

    print(f"=== RESULT: {'ALL PASS' if not FAIL else 'FAILURES: ' + ', '.join(FAIL)} ===")
    return 0 if not FAIL else 1

sys.exit(asyncio.run(main()))
