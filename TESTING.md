# jt-glogarch Testing Checklist

**Language**: **English** | [繁體中文](TESTING-zh_TW.md)

This checklist must pass before every release. Run `pytest` from the project root.

> **JS syntax gate (mandatory):** the Python suite never loads the browser JS, so a
> syntax error in `web/static/js/*.js` (e.g. an apostrophe inside a single-quoted
> i18n string) ships undetected and breaks the whole UI (falls back to English,
> Settings renders blank). `scripts/run-tests.sh` runs `node --check` on every JS
> file and HARD-FAILS the release on error. Always `node --check` after editing JS.
>
> **Headless UI smoke (mandatory):** `node --check` catches *syntax* errors only.
> A real headless Chromium must also load the running UI and confirm it renders —
> `scripts/ui-smoke.py` loads the login page, asserts `typeof t === 'function'`,
> switches to zh-TW, and fails on ANY uncaught `pageerror`/console error. Point it
> at your live deploy target (credential-free pre-auth checks catch the i18n class;
> pass `localadmin` creds for the post-login Settings-renders check):
> ```bash
> python3 scripts/ui-smoke.py https://192.0.2.36:8990            # pre-auth
> python3 scripts/ui-smoke.py https://192.0.2.36:8990 localadmin '<pw>'  # +Settings
> ```
> `run-tests.sh` runs this automatically against `UI_SMOKE_URL` (default
> `https://localhost:8990`) and HARD-FAILS on a broken UI. **Every release must show
> both `JS syntax check: OK` and `UI smoke (...): OK` before push.**

```bash
# run against a live instance so the UI smoke has a target
UI_SMOKE_URL=https://192.0.2.36:8990 ./scripts/run-tests.sh
```

---

## Rule 0 — the checklist grows with the product (MANDATORY)

**Every new feature or behaviour change MUST update this checklist in the same
release**: add the item that would catch its breakage, extend the matching
script (`ui-sim-test.py` for UI flows, `e2e-archive-test.sh` for data paths,
`test_static_sweeps.py` for a new failure class), and note WHY (which bug
class it guards). A feature without a checklist entry is effectively
untested — that is exactly how the bulk-import OOM survived many releases.
Reviewers: reject any feature change that does not touch this file.

## One-command release check

```bash
UI_URL=https://<staging>:8990 UI_USER=localadmin UI_PASS=... \
GL_HOST=<graylog-ip> GL_USER=admin GL_PASS=... \
GL_SSH=root@<graylog-ip> REPO=<git-clone> \
bash scripts/release-check.sh        # ALL PASS = ok to ship
```

Layers it runs, and the shipped bug class each one exists for:

| # | Layer | Command | Guards against |
|---|-------|---------|----------------|
| 1 | Static + unit gates | `./scripts/run-tests.sh` | JS syntax (broken i18n.js shipped 2 releases); undefined identifiers (dead Cancel button); pytest incl. static sweeps (unimported names, import shadowing, i18n gaps, XSS-unescaped errors, silent-except ratchet) and perf regressions (45 s/run dedup, 7%-of-a-core polling) |
| 2 | Browser simulation | `scripts/ui-sim-test.py` | every page + zh/en switch renders with zero JS errors; import dialog autofill; custom dropdown PAINTS (options existed while the user saw blank); danger section collapsed; settings suggestion contracts |
| 3 | Real-click actions | `scripts/ui-cancel-test.py` | the layer below lied three times: class vs route, `<option>` vs painted skin, syntax vs runtime. Asserts modal opens, job stops, status = `cancelled` |
| 4 | Live report machinery | `scripts/report-bigrange-test.py` | live-schema mismatches units cannot see (coarsening and slicing silently never fired while every unit test was green) |
| 5 | Archive round-trip | `scripts/e2e-archive-test.sh` ON the Graylog host | the 7 data-path steps incl. bulk (whole-file OOM survived many releases untested), dedup/gap refill, self-heal, clear-then-import |
| 6 | Upgrade compatibility | `REPO=... scripts/upgrade-compat-test.sh` | the three upgrade principles; MANDATORY for any schema / config-default / scheduler change |

Manual items that cannot be scripted are in the sections below (ZAP scan for
larger releases, eyeballing UI changes, reading the actual notification text,
customer-facing docs). `RESULT/RELEASE CHECK: ALL PASS` on all six layers plus
the manual sections below = ship.

## Automated Tests (~485 tests)

### Unit Tests

| # | Test File | Tests | Covers |
|---|---|---|---|
| 1 | `test_audit.py` | 28 | Audit parser (username decode, classify, sensitive, noise filter, syslog/JSON parse, process_raw_entry), config defaults/custom/YAML/missing/no-section, DB insert/list/stats, token resolve, cleanup with audit-specific retention, cleanup fallback, notify event |
| 2 | `test_sanitize.py` | 10 | Password/token/URL/JSON/Basic Auth/Bearer redaction, truncation, no false positives |
| 3 | `test_local_admin.py` | 9 | Hash of an earlier version (SHA256) still accepted, `localadmin` username required, Graylog-rejects-no-fallback, Graylog-down-with/without-hash, backward compat |
| 4 | `test_upgrade_script.py` | 9 | upgrade.sh exists + 5 steps, root check, version display, README refs, systemd default=Yes, git clone sudo, retention_days migration, op_audit retention_days default |
| 5 | `test_repo_structure.py` | 8 | pyproject.toml at root, no src/ dir, deploy files, README/CHANGELOG/CONFIG exist, version sync, github/glogarch matches source |
| 6 | `test_bulk_import.py` | 7 | Reserved field stripping, deflector alias, stream rewrite, marker field, dedup id/none |
| 7 | `test_notify_format.py` | 23 | Status emoji (✅/⚠️/❌), per-line format, URL shortening, en/zh-TW key parity, column alignment by display width, full-width colons, Telegram HTML escaping, overflow local-time |
| 8 | `test_notify_test_endpoint.py` | 8 | Discord/Slack/Teams/Telegram/Nextcloud Talk/Zulip/Email send function params, the one shared channel list calls each correctly |
| 9 | `test_field_schema.py` | 6 | Plain JSON passthrough, zlib round-trip, None/corrupted handling, DB store+read |
| 10 | `test_multi_server.py` | 6 | Multi-server config, get-server-by-name, scheduler reads server, UI server selector, JS save/load server |
| 11 | `test_database_datetime.py` | 5 | Naive/UTC/+08:00 round-trip, None passthrough, offset string parsing |
| 12 | `test_import_lock.py` | 5 | Claim/conflict/release/wrong-owner/reclaim |
| 13 | `test_db_rebuild.py` | 19 | Dry-run, actual rebuild, skip existing, backup, prune; counts and sizes of archives written as a stream, cut-off files, copied-back files, orphans |
| 14 | `test_preflight_conflicts.py` | 4 | Intra-archive conflict, cross-conflict with actual mapping, string-only not pinned, mixed scenario |
| 15 | `test_config.py` | 4 | Default settings, search paths `/etc/jt-glogarch/`, file loading, WebConfig localadmin |
| 16 | `test_upgrade.py` | 4 | Old DB auto-migration, old config backward compat, archives survive upgrade, DB backup validity |
| 17 | `test_api_error_handling.py` | 4 | Graylog API 401/502/unreachable error handling for /api/index-sets and /api/streams |
| 18 | `test_cli_commands.py` | 4 | All 16 commands registered, hash-password help, root warning logic |
| 19 | `test_cleanup_race.py` | 3 | Grace constant = 600s, recent file skipped, old file not skipped |
| 20 | `test_storage_ownership.py` | 3 | Root chown fix, non-root error, scoped to base_path only |
| 21 | `test_health_endpoint.py` | 2 | Response structure (status/version/checks/issues), public path (no auth) |
| 22 | `test_recent_fixes.py` | 11 | Notification timestamp local tz, test endpoint tz, retention default 3yr, Data Node detection/warning i18n/import modal/export mode, schedule OpenSearch display, config example retention, Discord/test endpoint correct args |
| 23 | `test_opensearch_client.py` | 1 | `_doc` sort tiebreaker (not `_id` — circuit breaker fix) |
| 25 | `test_config_writer.py` | 5 | Atomic config write (temp+`os.replace`), preserves untouched top-level keys, missing-file bootstrap, failure leaves original intact + no temp left, `reconcile_secret` keeps stored value when masked/empty |
| 26 | `test_settings_api.py` | 10 | Fresh-install → `/setup` redirect, config endpoints require auth (401), setup password min-length, setup flow + gate closes (403 once configured), server secret masking + reconcile, delete reassigns default, OpenSearch save/mask, login with empty servers never 500, **upgrade** existing-servers skip wizard, **upgrade** partial edit preserves untouched fields + top-level keys |

### Integration Tests

| # | Test File | Tests | Covers |
|---|---|---|---|
| 24 | `test_integration.py` | 6 | Preflight reads the target's real OpenSearch mapping (canned answers, no live cluster), zlib schema in full preflight pipeline, timezone dedup/retention/coverage-ratio correctness, archive write-SHA256-read integrity |

---

## Pre-Release Manual Checklist

Run these after all automated tests pass:

### Version Consistency

- [ ] `glogarch/__init__.py` has the new version
- [ ] `scripts/check-version.sh` passes
- [ ] README titles: `# jt-glogarch vX.Y.Z` (both EN + zh_TW)
- [ ] README badges: `version-X.Y.Z-green` (both)
- [ ] CHANGELOG has new version entry (both EN + zh_TW)
- [ ] `CLAUDE.md` version updated

### GitHub Repo Structure

- [ ] `github/pyproject.toml` exists at root (not in `src/`)
- [ ] `github/glogarch/` exists at root (not in `src/`)
- [ ] `github/glogarch/__init__.py` matches source version
- [ ] No `github/src/` directory

### Documentation

- [ ] New features documented in README (both EN + zh_TW)
- [ ] CONFIG.md / CONFIG-zh_TW.md updated if config fields changed
- [ ] AUDIT-OPERATIONS.md / AUDIT-OPERATIONS-zh_TW.md updated if operations changed
- [ ] No half-width commas in zh_TW CJK context
- [ ] No half-width colons/semicolons in zh_TW CJK context
- [ ] zh_TW uses Taiwan Traditional Chinese terminology
- [ ] Upgrade instructions in README are current
- [ ] **License references are consistent** — `LICENSE` is the verbatim GNU AGPL
      v3 text (title + Section 13 "Remote Network Interaction" + copyright
      notice), and every reference agrees: `pyproject.toml`
      (`license = "AGPL-3.0-or-later"`), both README badges/headers/footers, and
      both docs pages (en / zh-TW). Third-party dependency licenses in
      `THIRD-PARTY-LICENSES.md` keep their own terms (v1.13.84)

### Deployment Verification

- [ ] `pip install --force-reinstall --no-deps /opt/jt-glogarch` succeeds
- [ ] `systemctl restart jt-glogarch` — service starts
- [ ] `curl -sk https://localhost:8990/api/health` returns new version + healthy
- [ ] Login page shows correct version
- [ ] `/openapi.json` shows correct version
- [ ] Deploy to .36 staging — health returns new version

### Archive Round-Trip — MANDATORY every release

This is a **hard release gate**: a green `pytest` run does NOT prove the export /
import pipeline works — the unit suite is mocked. A release is not "done" until this
prints `RESULT: ALL PASS`.

> First install the **current build** on the test host
> (`pip install --force-reinstall --no-deps ...`) and confirm
> `python3 -c "import glogarch; print(glogarch.__version__)"` shows the release
> version — otherwise you are testing stale code.

Run the real end-to-end archive pipeline against a live Graylog + OpenSearch
(needs a GELF TCP input on `GELF_PORT`; uses throwaway `/tmp` configs/DBs):

```bash
GL_PASS='<graylog-admin-pw>' bash scripts/e2e-archive-test.sh
```

- [ ] **[1] Graylog log archiving (API mode)** — export produces an archive
- [ ] **[2] OpenSearch archiving (OpenSearch-direct mode)** — export produces an
      archive (the script cycles the deflector first so the seeded index seals;
      OS-direct export always skips the active write index)
- [ ] **[3] GELF import back into the Graylog TCP input** — importer reports
      `Messages sent: N` (N>0) and **0 indexer failures** (compliance pass)
- [ ] **[4] OpenSearch Bulk import** — docs actually land in OpenSearch. Bulk
      bypasses Graylog entirely, so [3] does not cover it. The script must NOT
      pre-create the index: provisioning it is the product's job and the bug
      hid there
- [ ] **[5] Re-export dedup** — a re-export over archived time adds **0** records,
      yet a punched gap comes back **exactly once**
- [ ] **[6] Deleted archive file** — `verify` reports it missing and the next
      export re-archives exactly that range
- [ ] **[7] Clear target index set, then import into it** — the clear leaves
      exactly **one empty** index, internal `gl-*` sets are never listed, and a
      following import still succeeds (a clear that wedges ingestion is worse
      than no clear at all)
- [ ] Script prints `RESULT: ALL PASS`

> **Run it ON the Graylog host.** `GL_URL`/`OS_URL` default to `localhost`, and
> the GELF seed connects to `127.0.0.1` — running it from a different machine
> fails immediately with `ConnectionRefusedError` / `FAIL: seed not indexed`.
> Override `GL_URL`/`OS_URL` only if you also have a route to the GELF port.

> Note: re-imported messages land ~8h earlier than the run time on Asia/Taipei
> systems (naive-Taipei-vs-UTC timestamp offset — see CLAUDE.md "Restore /
> Re-import"); the script counts over a 24h window and trusts the importer's own
> 0-indexer-failures reconciliation, not a last-1h count.

### Operation Audit

- [ ] `op_audit.enabled: true` — listener starts on port 8991, audit page shows "Listening"
- [ ] `op_audit.enabled: false` — listener does not start, audit page shows disabled
- [ ] Config without `op_audit` section — uses all defaults (enabled, port 8991, retention 180)
- [ ] Config with `op_audit` but missing `retention_days` — falls back to default 180
- [ ] `op_audit.retention_days` controls audit cleanup independently from archive retention
- [ ] Cleanup runs audit cleanup even when no archive files to clean
- [ ] `upgrade.sh` adds full `op_audit` block when missing from config.yaml
- [ ] `upgrade.sh` adds `retention_days: 180` to existing `op_audit` block when missing
- [ ] nginx syslog received → audit records appear in Web UI
- [ ] Syslog from non-allowed IP → rejected with warning log
- [ ] Username resolved correctly (Basic Auth, Token, Session, Cookie)
- [ ] Target name shows human-readable resource names (not raw IDs)
- [ ] Sensitive operations trigger notification alerts
- [ ] **A nested URI is named for the nested resource, not its parent**
      (`tests/test_audit_operation_labels.py`) — creating an API token is
      `user.token_create`, not `user.modify`; deleting a stream rule is
      `stream_rule.delete`, not `stream.delete`. The whitelist is ordered
      most-specific-first and it, not the broad sensitive list, names the
      operation
- [ ] **Every sensitive pattern has a sample request that reaches the database**
      — a pattern the whitelist does not keep would alert and store nothing
- [ ] Token targets name the token (`local:admin / token 'backup-tool'`) and a
      delete-by-value never shows any part of the secret
- [ ] Heartbeat alert when no syslog received for 10+ minutes while Graylog is up
- [ ] Filter dropdowns show correct language labels (Method/Status vs 方法/狀態碼)

### Customer Install / Upgrade Simulation

- [ ] Copy `github/` to temp dir → `pip install` succeeds
- [ ] `deploy/install.sh` references correct paths, systemd default = Yes
- [ ] `deploy/install.sh` writes a minimal `config.yaml` with `servers: []` (triggers setup wizard)
- [ ] `deploy/upgrade.sh` runs successfully (db-backup → git pull → install → restart → verify)
- [ ] **A rewritten upstream history does not block the upgrade** — if the
      published history is ever force-pushed, every existing clone diverges and
      `git pull --ff-only` fails. `upgrade.sh` must detect ahead-AND-behind and
      reset the install to `origin`, saying so; a pull failure that is not a
      divergence must still stop the upgrade
      (`tests/test_upgrade_divergence.py` runs the shipped recovery block
      against a genuinely diverged pair of repositories)
- [ ] **The DB backup actually produced a file** — `/var/backups/jt-glogarch/` gains a
      fresh `jt-glogarch-*.db` snapshot. The presence probe once ran from root's cwd,
      hit `PermissionError` on `./config.yaml`, and SILENTLY skipped the backup while
      printing a benign "not available" line (v1.13.82). `test_upgrade_script.py`
      pins the probe running inside `$INSTALL_DIR`.
- [ ] `deploy/upgrade.sh` never overwrites an existing `servers:` / `opensearch:` block

**Air-gapped install / upgrade (v1.14.5)** — static gates live in
`test_static_sweeps.py::test_offline_bundle_can_do_a_first_install` and
`::test_report_engine_install_is_verified_not_assumed`; the manual pass needs a
VM with the network genuinely blackholed (not just "we did not use it").

- [ ] **A bundle can install onto a host that has never been online** —
      `bash scripts/build-offline-bundle.sh`, carry the tarball to a host with
      NO jt-glogarch and no route to PyPI, `sudo bash install-offline.sh`, then
      `systemctl enable --now jt-glogarch` and reach `/setup`. *Before v1.14.5
      this was impossible: the bundle could only upgrade a host that had once
      been online.*
- [ ] **Neither offline script can do the other's job** — `upgrade-offline.sh`
      on a fresh host names `install-offline.sh` instead of dead-ending;
      `install-offline.sh` over an existing install refuses and points at the
      upgrade (which is the only one that backs up the database first).
- [ ] **pip really never reaches the network** — run the install with the
      default route removed. `--no-index` is explicit; a fallback to PyPI hangs
      for minutes and then fails.
- [ ] **A Python minor-version mismatch is caught BEFORE anything is written** —
      a `cp310` bundle on a 3.12 host aborts with the version named, not with a
      compiled-wheel ImportError halfway through.
- [ ] **The render engine is verified, not assumed** — every installer runs
      `verify_report_engine`, which LAUNCHES Chromium as `jt-glogarch` and
      renders a PDF. On a host missing the OS libraries it must print the
      missing `lib*.so` names (from `ldd`) and the final summary must say PDF
      Reports do not work — while stating that archiving and restore are
      unaffected. *A tarball cannot carry those libraries and offline mode
      skips `playwright install-deps`, so "installed" and "works" are different
      facts; the upgrade used to report success and the first scheduled report
      failed hours later.*
- [ ] **Log what you swallow** — after any change that adds an `except`, run
      `test_silent_except_count_only_goes_down` (budget 15, only goes DOWN) and
      `test_remaining_silent_excepts_are_narrow` (no broad `except` that does
      nothing, anywhere). *A degradation nobody can see in the log is a
      degradation nobody can diagnose.*

### WebUI Connection Settings + Setup Wizard (v1.8.0) — Feature ↔ Test

| Feature | Automated test | Manual check |
|---|---|---|
| Fresh install → guided setup | `test_settings_api::test_fresh_install_redirects_to_setup` | Open `https://host:8990/` on a `servers: []` config → lands on `/setup` |
| Step 1 sets admin password + opens session | `test_setup_flow_then_gate_closes` | Wizard step 1 accepts ≥8-char password, then continues authenticated |
| Setup is the only pre-auth write path, self-closing | `test_setup_flow_then_gate_closes` (403 after configured) | After finishing, `POST /api/setup/admin-password` → 403; `/setup` → `/login` |
| Config endpoints require auth | `test_config_endpoints_require_auth` | Logged out, `/api/config/*` → 401 |
| Add/edit/delete Graylog servers | `test_server_delete_reassigns_default` | Settings page: add, edit, delete, set default; test-connection button |
| Secrets masked on GET, reconciled on save | `test_server_masking_and_secret_reconcile`, `test_opensearch_save_and_mask` | Save without changing a secret → `config.yaml` keeps the real value (no `***`) |
| Global OpenSearch editable | `test_opensearch_save_and_mask` | Settings page: edit hosts/user/pass, test connection |
| Live apply, no restart | (in-memory update asserted via subsequent GET) | Change a server → next export/import uses it without `systemctl restart` |
| Login robust when unconfigured | `test_login_with_empty_servers_does_not_500` | `POST /login` on empty config never 500s |
| **Upgrade**: existing servers skip wizard | `test_upgrade_existing_servers_skip_wizard` | Existing customer config → `/` → `/login` (not `/setup`) |
| **Upgrade**: partial edit preserves fields | `test_upgrade_partial_edit_preserves_untouched_fields` | Edit only a server URL → token/user/pass/per-server OS + other top-level keys intact |

### Security — Bandit SAST (every release, automated)

Run by `run-tests.sh`; ZAP is dynamic and structurally cannot see any of this.

- [ ] `bash scripts/bandit-scan.sh` prints `Bandit: OK` — **HIGH and MEDIUM must
      be ZERO**. Fix, or annotate the line `# nosec <IDs> - <why it is safe>`;
      never disable a whole rule, or the next real one is invisible
- [ ] The LOW ratchet (budget 8) did not grow. It EXCLUDES B110/B112 on purpose:
      `try/except/pass` is owned by `tests/test_static_sweeps.py` and its own
      budget — two rules for one decision is how gates start contradicting
- [ ] **No call hardcodes `verify=False`** (`tests/test_tls_verify.py`, AST).
      *Seven sites did, so an operator who turned `verify_ssl` ON got it on most
      paths and silently not on those — several carrying credentials (v1.13.91).*
- [ ] **The CA bundle httpx trusts is current** (`tests/test_tls_trust.py`):
      `certifi >= 2026.10.19` stays in BOTH `pyproject.toml` copies, and the
      installed bundle does not contain *emSign ECC Root CA - G3*
      (GHSA-6q48-6c7w-9gw2). httpx reads certifi, not the OS store — an OS
      `ca-certificates` update alone leaves the notification channels exposed.
      Upgrade path: from a host holding an older certifi, `upgrade.sh` must leave
      2026.10.19+ (its `[report]` deps step resolves the floor)
- [ ] A raised budget or a new `# nosec` is justified in the commit message

### Security — OWASP ZAP DAST (must be 0 High / 0 Medium)

- [ ] `scripts/zap-scan.sh` run against a live instance — **0 High, 0 Medium** alerts
- [ ] Response carries `Content-Security-Policy`, `X-Content-Type-Options`, `X-Frame-Options: DENY`, `Referrer-Policy`, `Permissions-Policy`
- [ ] Session cookie is `Secure` + `HttpOnly` + `SameSite=Strict`
- [ ] Non-static responses carry `Cache-Control: no-store`
- [ ] `Server` response header is absent (uvicorn banner stripped)
- [ ] The report belongs to this run: `zap-scan.sh` deletes the earlier report first and fails when ZAP
      wrote none or when it is about another site
- [ ] Memory: ZAP takes a quarter of the host's memory by default; `scripts/zap-scan.sh` limits it to 4 GB.
      On a host that also runs Graylog or OpenSearch, run the scan, the full test suite and the browser
      tests one after the other, and never copy the whole project to `/dev/shm` (that is memory)
- [ ] Any accepted ZAP rule in `.zap/rules.tsv` has a written justification

### Destructive operations — clear target index set (v1.13.66)

Any feature that DELETES customer data must be re-verified every release; a
regression here is not recoverable by the customer.

- [ ] Import dialog → "Clear target indices before import" is **collapsed** by default
- [ ] "Load index sets" lists the target's sets with a **non-zero** index count and
      size (a zero here means the response shape changed; a clear
      would then look like a harmless no-op)
- [ ] The target's **default** index set is pre-selected
- [ ] Graylog-internal sets (`gl-events`, `gl-system-events`) are **not listed**,
      and are refused by the API even when their ID is posted directly
- [ ] Typing the wrong prefix is rejected client-side AND server-side (`confirm`)
- [ ] After a clear: the set holds exactly **one** index, and it is the **new, empty
      write index** — the target can still ingest
- [ ] An import into the cleared set succeeds afterwards (this is the whole point:
      a bad field mapping from older data is gone)
- [ ] The action appears in Operation Audit as `graylog_index_set_cleared` with
      prefix, count and bytes freed
- [ ] jt-glogarch's own archives are untouched (archive list unchanged)

- [ ] **Captions never understate the request** — a widget whose data spans
      less than the requested window shows BOTH (e.g. "Last 6d (…) ⚠ requested
      Last 90d; data exists only for the range shown"). A 90-day report whose
      caption read "Last 6d" made the request itself vanish from the page
      (v1.13.86)
- [ ] **Every table states its total row count** — untruncated "12 rows",
      truncated "showing first 40 of 128 rows". A reader must never have to
      count rows by hand, and a truncated table must say what it is a subset OF
- [ ] **A long report shows progress while it runs** — generate a 90-day
      report and watch Job History / the sidebar: the bar must advance per
      finished slice (`3 / 13`), not sit at 0% until the PDF appears. It must
      NOT reach 100% before the file exists (the render happens after the last
      slice). A dozen sliced queries take minutes; a frozen 0% reads as a hang
      and customers cancel a run that was working (v1.13.88).
      Unit cover: `tests/test_report_progress.py`

### Wide-Window Reports — MANDATORY for report-affecting changes

`GL_PASS=<pw> python3 scripts/report-bigrange-test.py [GL_URL]` against a live
Graylog — must print `RESULT: ALL PASS`. Creates (and deletes) a throwaway
dashboard with exactly the two widget shapes the machinery must handle.

Why a unit suite is NOT enough here: both bugs this script would have caught
were LIVE-SCHEMA mismatches invisible to tests built on assumed JSON — the
search definition writes intervals as `{"timeunit":"5m"}` and series as
`{"type":"count"}` (not the widget-config `{"value":5,"unit":"minutes"}` /
`{"function":"count()"}`), so coarsening and slicing each silently never fired
while every unit test stayed green, and a naive "sliced == unsliced" comparison
passed because BOTH runs were unsliced.

- [ ] Coarsening fired — the fixed-5m timeline's caption announces
      "interval adjusted 5m -> 6h"
- [ ] The avg widget carries the "cannot be merged from slices" caption
      (avg / cardinality / percentiles are NEVER stitched)
- [ ] The sliced 90-day count total exactly equals an unsliced control run
- [ ] The sections render to a real PDF (needs the render engine)
- [ ] Log shows BOTH `coarsened wide-range intervals` and
      `wide-window slicing done` — equal numbers alone prove nothing if
      neither mechanism engaged

### UI Actions — real-click verification (MANDATORY for changed UI actions)

Three consecutive bugs in ONE feature each passed a check one layer below what
the user experiences: the endpoint 500'd while unit tests called the class
directly; the dropdown rendered empty while `<option>` elements existed; the
Cancel button was dead (`customConfirm` undefined — valid syntax, defined
nowhere) while the API, the flag and every unit test were fine. The rule:
**verify the user's actual action at the layer the user sees.**

- [ ] Every UI action CHANGED in this release is clicked in a real browser
      against a live instance — not asserted via markup/`<option>`/route alone
- [ ] `UI_URL=... UI_USER=... UI_PASS=... GL_HOST=... GL_PASS=...
      python3 scripts/ui-cancel-test.py` — must print `RESULT: ALL PASS`
      (confirm modal opens, job stops, status records `cancelled` not
      `completed`). Mandatory whenever import/cancel/job-status paths change
- [ ] Any notification path touched: read the ACTUAL message produced — a
      user-initiated cancel must notify as cancelled, never as
      "completed with errors"

- [ ] **A scheduled export can be cancelled, and cancelling frees the lock** —
      `tests/test_export_cancel_registry.py` passes. Cancellation used to work
      only through `progress_callback` raising, which the scheduler never
      supplies: the run kept going, kept the per-server lock, and every nightly
      run afterwards was skipped with "Previous export still holds lock" —
      archiving stopped for ~4 weeks with only info lines (v1.13.87)
- [ ] **A manual export on a busy server is REFUSED, visibly** — `POST
      /api/export` answers 409 with `export_already_running`, not 200
      "started". *The job row is written inside the exporter, after the lock,
      so a refused run left no row at all and the failure lived only in an
      in-memory list Job History never reads — a customer pressed Run now, was
      told it started, and found nothing anywhere (v1.13.92).*
- [ ] **Any export failure before the exporter's own row still appears in Job
      History** — failed row, sanitized reason, correct `source`. Covers lock
      held, disk full, unreachable server.
      Unit cover: `tests/test_export_busy_visibility.py`
### Audit coverage (every release)

- [ ] **Every state-changing route leaves an audit record** —
      `tests/test_audit_coverage.py` walks all routes; a POST/DELETE that
      changes nothing must be listed in READ_ONLY_POSTS **with a reason**.
      *An inventory found 18 of 43 unaudited, including `POST /cleanup`, which
      DELETES ARCHIVE FILES — deleting one archive was audited, deleting
      hundreds by retention was not (v1.14.0).*
- [ ] **The destructive ones specifically**: cleanup, archive delete, clear
      index set, delete server / schedule / report
- [ ] **jt-glogarch's own log is readable in the UI** — Operation Audit →
      "jt-glogarch operations", filterable and paged. *The records were written
      from day one with no interface at all; the only way to read them was to
      open the SQLite file.*
- [ ] The Graylog stat cards are hidden on that tab — they count Graylog
      operations and would read as counts of this tool's

### Search security

- [ ] **XSS: archived log content is attacker-controlled.** Anyone who can send
      a log line to the customer's Graylog gets that text into our archives and
      onto this page. Render `<script>`, `<img onerror>`, `<svg onload>`,
      `</td></tr>` breakout and a payload as a FIELD NAME and as the archive
      filename: all must appear as text, nothing may execute.
- [ ] Field/server/stream values are bound SQL parameters; no user-supplied
      path ever reaches the filesystem (archive paths come from the DB row)
- [ ] All `/api/search*` endpoints answer 401 without a session
- [ ] Page size clamped, retained hits capped, live searches pruned

### mcp_graylog tools offered by default

- [ ] **Every mcp_graylog tool in `MCPG_DEFAULT` answers a 24-hour question without reading messages page by
      page** (measure on a throwaway Graylog with ~400,000 messages: time, number of requests, totals vs
      `/api/search/aggregate`). A tool that pages messages stays in `MCPG_OPTIONAL`
      (`tests/test_ai.py::test_the_aggregating_mcp_graylog_statistics_tools_are_on_by_default`).
- [ ] **One mcp_graylog call stops at `MCPG_CALL_SEC`** and frees the shared lock
      (`tests/test_ai.py::test_one_mcp_graylog_call_is_stopped_at_its_time_limit`).
- [ ] A new mcp_graylog version: re-measure the opt-in tools before moving any of them.

### Charts at the sizes a site really has

- [ ] **Every chart the pages draw is fed the edges of real data**
      (`tests/test_chart_extremes.py`, runs the real drawing code of `app.js`, `overview.js`,
      `ai_export.js` in node): one point, all zero, values up to 10^15, the same instant on every
      row, the longest span a site can have (the archive timeline up to 20,500 days, i.e. an archive
      dated 1970), the most points a chart takes. Each drawing: no NaN / Infinity / undefined in an
      attribute, no negative width / height / radius, one mark per data point, every mark inside the
      drawing, nothing throws. Covered: dashboard sparklines (line and bars), archive timeline,
      System Logs operations per day, security overview, AI answer timelines (span / events / series).
      *The archive timeline was empty at a site with 3,091 days of archives (fixed 1.41.4): a fixed
      0.3 gap made every bar width negative past 2,667 days. The bar sparkline had the same shape:
      a 1-unit floor pushed the newest bars out of the box past about 100 of them.*
- [ ] **The AI answer graphs (network behaviour, process trees) at their edges**
      (`tests/test_graph_extremes.py`, the real `ai_graph.js` drawing against a stand-in SVG DOM):
      one node, one node with 149 children and 149 parents, a chain longer than the page's column
      limit, cycles, a self-loop, an edge naming a node that is not in the list, counts of 0 and
      10^15. Each graph: nothing throws, no NaN / Infinity / undefined, no negative size, one card
      per node and no two cards overlapping, a starting view with a size.
- [ ] **A new chart = a new entry in that test**, with its own extreme cases, in the same release.
- [ ] After a chart change, look at it in a browser at the largest size the test draws (a page
      with mocked data is enough), not only at the size the change was written with.

### Record search (Archives page)

- [ ] **No time range = no search, enforced twice** — the button is genuinely
      `disabled` (not merely labelled so) AND `POST /api/search` answers 400
      for a rangeless, half-range or unparseable-range request. *The range is
      the only index; without it the scan is the entire corpus — 173 GB and
      1.06 billion records on one real box.* The hint names the control to use
      ("drag on the Archive timeline above").
- [ ] **The cost is stated before the search runs** — `/api/search/plan` shows
      archives, records and an estimate, and opens no archive to do it
- [ ] **The prefilter never under-selects** — a term containing a JSON-escaped
      character (`"` `\`) bypasses the byte scan, and an unreadable archive is
      treated as a candidate. *A skipped archive is a silently missing result,
      indistinguishable from "nothing was there".*
- [ ] **"Load more" resumes, it does not re-run** — every hit appears exactly
      once across pages, no gaps, and archives already scanned are not
      reopened. `has_more: false` means the range really is exhausted.
- [ ] **Per-page 50/100/200/500/1000 is honoured** — picking 50 returns 50
- [ ] **Long records are truncated visibly, not clipped** — a 4,000-character
      syslog line shows ~320 characters plus "…", never a line with a chunk
      silently missing from the middle
- [ ] **An OpenSearch-direct scan that reads fewer documents than the index
      holds FAILS the index** — it does not report success. `iter_index_docs`
      reconciles `fetched` against the pre-scan `_count` and raises
      `IncompleteIndexScan`. *The cursor is `(timestamp, _doc)` and `_doc` is
      shard-local, so on a multi-shard index a page boundary can exclude a
      record that was never returned — and the chunks already written are
      recorded as covering their time range, so dedup hides the gap on every
      later run. Production indices have 4 shards; the e2e cluster has 1, which
      is why no data-path test could ever have caught this.*
- [ ] **Cancelling an export never records a partial hour** —
      `test_export_cancel_paths.py` (runtime, both real exporters, faked
      backends): a flag-only cancel mid-index records ONLY the whole hours
      (`..._never_records_a_partial_hour`), and the next run brings the
      discarded hour back whole (`..._resumes_from_the_discarded_hour`).
      *A `break` fell through to "close the last writer" and stamped a
      half-scanned hour as complete; dedup then hid its tail forever. Scheduled
      runs always took that path.*
- [ ] **Every cancel path ends CANCELLED, never COMPLETED or FAILED** — same
      file: flag path (scheduled), callback path (Web UI), Phase A dedup loop,
      API mid-chunk, and the backpressure pause
      (`test_backpressure_pause_honours_cancel`). No error notification on any
      of them. Manually: press Cancel while the job shows "Paused — source
      under load" and confirm it stops within one pause tick, not 30 minutes.
- [ ] **The cancelled row is honest** — `messages_done` = what is on disk,
      `messages_total` keeps the plan's denominator, `progress_pct` stays where
      the work stopped (not 100), no "Covered all N index set(s)" and no green
      coverage chip, the note says the hour in progress was discarded. Live
      export page shows "Cancelled by user (N records)", not "Completed!".
      Release script: `scripts/ui-cancel-test.py` now cancels a real
      OpenSearch-direct EXPORT (not only an import) and asserts all of this.
- [ ] **Cancel and backpressure are never reported as data loss** — breaking
      out of the scan closes the generator, so the reconciliation must not run.
      A user pressing Cancel must not be told the archive lost records.
- [ ] **On a BUSY cluster, bound the window** — `E2E_WINDOW_HOURS=2 bash
      scripts/e2e-archive-test.sh` replaces the `--days 1/3` exports with a
      fixed window. *A production Graylog ingesting ~9.5M messages/hour turns
      `--days 3` into tens of millions of documents and hours of load.*
- [ ] **Do NOT run step [3] (GELF re-import) against a production Graylog** —
      it imports the archive back into the LIVE index set, which on a busy
      cluster means hundreds of thousands of duplicated production messages.
      The full round-trip belongs on a test cluster; production runs the
      read-only and isolated-index steps.
- [ ] **A 4-SHARD index is scanned completely** — e2e step [8] builds one on
      purpose, with 30 documents per timestamp so sort keys collide across
      shards, and demands every document back in timestamp order.
      *`tests/test_os_shard_scan.py` reproduces the loss deterministically; the
      e2e step exists because production has 4 shards and this cluster has 1,
      which is how a real record-dropping bug hid for its whole life. Any new
      scan/cursor work must keep BOTH.*
- [ ] **An index that is merged while it is read comes back complete and once** —
      e2e step [12] builds 15 segments sharing three milliseconds, force-merges
      them after the first page, and compares the distinct records (1 and 4
      shards); `live` in its output is the old way of reading, which loses 666 of
      30,000 there while the count agrees to within one. No point in time may be
      left open. `tests/test_scan_during_merge.py`: lost or unsupported point in
      time, a short hour read again, a cancelled second read keeps the old file,
      and the same for Graylog API paging. *A matching COUNT is not proof: compare
      distinct records.*
- [ ] **An error never removes a finished archive** — `tests/test_scan_during_merge.py`:
      with two hours in the index and a disk that is full at the second one, the
      archive of the first stays; a checksum file that cannot be written does not
      cost the archive (and no older checksum file stays beside new data); an hour
      whose last write fails is named in the job result and read by the next run.
      *Clean-up after an error may only touch what is unfinished: ask what the
      variables still point to when the statement BETWEEN two files fails.*
- [ ] **A rebuilt database says the same as the lost one** — e2e step [13] rebuilds
      into an empty database and compares files, record counts and checksums, then
      moves one archive away, verifies, moves it back and rebuilds again: it must be
      available. `tests/test_db_rebuild.py`. *Test data must come from the real
      writer: a hand-made archive had the count in its header, real ones say 0.*
- [ ] **A Bulk import does not read the archives twice** — the total comes from the
      database (`tests/test_bulk_streaming.py`).
- [ ] **Every shard request pins the primary copy** (`_shards:N|_primary`) —
      `_shards:N` alone may alternate between primary and replica, whose `_doc`
      order differs, which reintroduces exactly the bug being fixed.
- [ ] **The merged scan still yields ascending timestamps** — the exporter
      closes and RECORDS a chunk archive when the hour boundary is crossed, so a
      scan that restarted at t0 per shard would reopen chunks already written.
- [ ] **Peak memory did not grow** — each shard holds a page and has one in
      flight, so the byte budget is divided by 2N. Measure with wide (~9 KB)
      documents: `test_bytes_in_flight_stay_within_the_single_page_budget`.
      *The 500-document page floor was written for ONE cursor; applied per shard
      it silently became a 36 MB memory floor on the box that gets OOM-killed.*
- [ ] **A single-shard index is scanned exactly as before** — no per-shard
      requests, no new behaviour, for small deployments and this test cluster.
- [ ] **The results table keeps its geometry** (`ui-sim-test.py`) — expanding a
      hit changes neither the table width nor the record column's; the detail
      row's `colspan` equals the number of VISIBLE columns; header and body
      agree on which columns exist and the visible ones fill the table.
      *Hiding a column is a property of the table, not of each cell: a
      hardcoded colspan invents phantom columns, and per-cell hiding misses
      every row appended later. Both squeeze the record text into 96 px, and
      no backend test can see either.*
- [ ] **Expanding shows every field at once** — no "… N more fields" second
      click; a wide-schema record (1,100+ fields) scrolls inside its own box
      rather than burying the results below it
- [ ] **Download covers every page, not the screen** — CSV and JSON Lines both
      return the whole matching set for the range, and the two agree on the
      record count. *`limit` bounds the screen; an export that honoured it
      would hand over a quarter of the evidence and look complete doing it.*
- [ ] **The download streams and reads each archive once** — the first row is
      available before the last is found (no materialising), and a full export
      opens each archive exactly once. *The screen's "load more" resumes by
      re-parsing the archive it stopped inside — correct for a few clicks,
      quadratic for a download: three 1,000-row pages examined 220K, 531K then
      464K messages. Streaming cut a real 4,041-row export from 62 s to 35 s
      with byte-identical output.*
- [ ] **The row cap is marked IN the file** — hitting it writes a TRUNCATED
      row (CSV) / `_jt_note` object (JSONL), never a silent stop
- [ ] **CSV opens correctly in Excel** — UTF-8 BOM present, so Chinese fields
      are not mojibake; embedded newlines stay inside quoted fields
- [ ] **The export is audited** (`search_exported`) — records leaving the
      archive is egress, and egress leaves a record
- [ ] **`/search/export` is declared before `/search/{search_id}`** — FastAPI
      matches in declaration order, and the parameterised route silently
      swallowed the literal one, answering the download with a 404 JSON body
- [ ] **Matched terms are highlighted, and the highlight is safe** — the
      keyword is marked in the Record column and in the expanded record (never
      in Source), a field filter marks its key as well as its value, and a
      message containing `<img src=x onerror=...>` renders as TEXT with the
      term still marked. *The highlight builds HTML from a log line: escape
      each span first, insert the marks second — the other order is an XSS.*
- [ ] **Search yields to archiving** — it pauses per archive while an export or
      import holds a lock, and says so on screen
- [ ] **The scope is stated in the UI** — that this is a scan, not a query
      engine, and that full analysis means importing back into Graylog
      Unit cover: `tests/test_search_engine.py`, `tests/test_search_api.py`

- [ ] **Dashboard stat values are never clipped** — the UI smoke measures the
      rendered text against the card at magnitudes from thousands to 10^18.
      *`.stat-card` sets overflow:hidden for the sparkline, so 1,060,702,960
      records rendered as `1,060,702,96` (v1.13.93). No Python test can measure
      type — this needs the browser.*
- [ ] **Days Archived counts days that hold an archive, not the span** — one
      stray old archive must not stretch it, deleted archives do not count, an
      hour ending at local midnight belongs to the day it starts, and the gaps
      are listed. Unit: `tests/test_archive_day_coverage.py`. By eye on .36:
      the card's value, range and "N day(s) in between have no archive" with
      the dates on hover, in both themes. *.36 had one archive on 01-01 and
      nothing again until 02-11: the span said 307 days, the archive held 266.*
- [ ] **Only Graylog accounts with an allowed role sign in** — a Reader account
      (password or token) is refused with `role_not_allowed` and gets no API access;
      Admin, the `*` permission and a role added to `web.allowed_graylog_roles` sign
      in; roles that cannot be read refuse the login; a session from before 1.18.2
      counts as signed out. Unit: `tests/test_login_roles.py`. Live: a throwaway
      Graylog 6.3 and 7.x with a Reader user and tokens (the 1.18.2 run used both).
- [ ] **A cleanup retention saved in the Schedules page survives a restart** —
      save a value shorter than `retention.retention_days`, restart, the page
      still shows it. Unit: `tests/test_cleanup_schedule_retention.py`
      (`test_retention_saved_through_the_api_survives_the_startup_reconciliation`).
      *The 1.13.57 safety net ran on every startup and reset .36's 150 days to
      1095 at a deploy (2026-11-03).*
- [ ] **No template carries an inline `style="…"`** — the app's own
      `style-src 'self'` CSP refuses them (`style-src-attr`), so they look
      applied and do nothing. Two elements meant to start hidden rendered
      visible. Sweep: `tests/test_static_sweeps.py`
- [ ] **Run the UI smoke WITH credentials** — without them the post-login
      checks (Settings renders, stat clipping, main-page console errors) do not
      run at all. It now prints `post-login checks NOT run`; a gate line that
      says OK while a layer was skipped is how the CSP error above survived.
- [ ] **The audit heartbeat alert names its cause** — the body carries the
      per-server reason, and two consecutive failed probes are required before
      alerting. *It was logged at DEBUG (dropped at INFO) and fired on a single
      blip: alert / restored / alert in 11 minutes while both servers answered
      in 50 ms (v1.13.92).* Unit cover: `tests/test_audit_heartbeat.py`
- [ ] **A helper that reads a config field is tested against the REAL model** —
      never a hand-rolled stub. *`verify_for_url` read `graylog_servers`
      (the field is `servers`); the stub used the same invented name, so the
      test agreed with the bug and the feature shipped inert (v1.13.92).*
- [ ] **A lock-skip escalates only when work has actually stopped** — the streak
      alone is NOT the signal. Check what the lock protects: no running export
      at all → stale lock, alert and say restart clears it; running and
      ADVANCING → healthy, log the progress and never alert; running but not
      advancing across several runs → its own message saying that, warning that
      a throttled export is paused on purpose and resumes by itself.
      *A first full backlog can be billions of records over weeks and displaces
      every daily run while archiving perfectly. Alerting on the streak told
      such a site "no data is being archived" and invited them to cancel a job
      that was 58 hours in — false, and destructive if believed (v1.13.90).*
      Unit cover: `tests/test_schedule_lock_skip.py`
- [ ] **A running job says how much longer it has** — Job History and the
      sidebar show a remaining estimate from the job's own averaged rate
      (`~53d left`), suppressed until there is signal, never on a finished job.
      *"4% · 58h26m" on 11.58 billion records could not be told apart from a
      hang; it had 53 days left.* Unit cover: `tests/test_job_eta.py`

### Performance & liveness at scale (for export/import/DB/polling changes)

Costs that grow with TOTAL data (not with the work) surface only at customer
scale: `covered_ranges` cost 45 s/run at 200K archives; Job History polling
cost 7% of a core forever at 50K job rows. Both were invisible at test-size.

- [ ] `tests/test_perf_covered_ranges.py` passes (scale-pattern regression
      bounds; seeds 30K synthetic archives)
- [ ] For new hot-path queries: benchmark against a synthetic 200K-archive DB
      before shipping, and state the measured number in the changelog
- [ ] No config value used as a loop step/divisor without a clamp
      (`chunk_duration_minutes <= 0` used to hang the export forever)
- [ ] Static sweeps pass (`tests/test_static_sweeps.py`): undefined names,
      import shadowing, i18n both-languages + zh punctuation/terminology,
      data-act handlers, innerHTML error-escaping, silent-except ratchet

> Staging note: .36 has REAL notification channels configured — import/export
> tests there deliver actual mails. Announce test noise, or disable channels
> first.

### API export — single-millisecond overflow (v1.13.83 / 85)

Whole-second syslog bursts (`12:23:03.000`, no sub-second precision) can put
more than 10,000 messages at one timestamp — past Graylog's REST offset limit.
This must degrade precisely, never lose the chunk, and never be mislabelled a
failure.

- [ ] `tests/test_export_pagination.py` passes, incl.
      `test_overflow_ms_does_not_lose_messages_after_it` (everything AFTER the
      over-full ms is still exported — the old code deleted the whole chunk)
- [ ] A single-ms overflow is recorded in `search.truncated_windows` and lands
      in `result.truncations`, NOT `result.errors`
- [ ] `tests/test_notify_format.py` passes: an overflow-only run is titled
      `export_overflow` (not `export_err`), routed `EXPORT_COMPLETE` (not
      `ERROR`), and its body says "archived; NOT retried" — a real chunk
      failure still outranks it and reports as an error
- [ ] **The notice carries the numbers** (`test_overflow_notice_states_how_many_were_not_read`,
      `tests/test_overflow_holes.py::test_truncation_record_carries_the_count`):
      each timestamp line says "N in that millisecond: 10,000 kept, M unread".
      Graylog's `to` is EXCLUSIVE — the count must ask `[ms, ms + 1)`; `from == to`
      counts 0 and the numbers silently vanished. A fake Graylog in a test must be
      end-exclusive too (the inclusive one let this pass). Live: on an overflow
      notice, the unread number matches an OpenSearch count of that millisecond
      minus 10,000. The title never says "a few".
- [ ] Testing any `notify_*` path: bypass conftest's autouse mute — capture the
      REAL function at import (`_REAL = S.notify_export_complete`) then patch
      `send_notification`; asserting against the stub passes vacuously
- [ ] **The overflow notice explains itself** — it must state the CAUSE (one
      millisecond held >10,000 messages; 10,000 is the API's per-query ceiling),
      the BLAST RADIUS (everything else was archived, the run did not fail, no
      retry), and the ACTION (re-run just these windows in OpenSearch Direct).
      A customer read the old jargon-led wording and had to ask what it meant.
- [ ] **Overflow timestamps show local time AND UTC** — Graylog returns UTC and
      the operator re-runs in their own zone; on Asia/Taipei a bare `...Z` sends
      them to the wrong eight hours, defeating the notice's only purpose
- [ ] **Notification stats line up in one column** — labels padded to a common
      DISPLAY width (CJK counts as two columns), export/import/cleanup/verify,
      both languages; and zh bodies use full-width colons
- [ ] **Telegram bodies are HTML-escaped** — `parse_mode=HTML` turns a literal
      `<url>` (produced by URL shortening in error text) into an unsupported
      tag, so Telegram 400s and the notification is silently never delivered
- [ ] Live (optional): seed >10,000 messages at one second + a few after, run
      the API export, confirm the "after" messages are archived and the overflow
      is reported (not a chunk failure). Clean up the seed afterwards.

### Overflow holes (v1.14.8)

- [ ] **An OpenSearch Direct run over an overflowed hour fetches exactly the
      missing millisecond** — e2e step [9]: 10,500 messages seeded into one
      millisecond, API export records the overflow, OS Direct re-run adds
      exactly 500. `tests/test_overflow_holes.py` pins the hole in
      `covered_ranges()` and that BOTH dedup rules see it. *The notification's
      remedy used to be de-duplicated away by the hour's own API archive.*
- [ ] **The e2e waits for the write index to move, not for a number of seconds.** Graylog answers
      204 when it accepts a cycle; until the alias has moved the data is still in the write index,
      which OpenSearch Direct skips by design, and step [9] reads that as "+0". The step also waits
      until all 10,500 messages are indexed, and prints the export's own output when it fails.
- [ ] **A script that runs a gate returns the gate's exit code.** `cmd; echo "exit=$?"` returns 0
      whatever `cmd` did: end with `rc=$?; echo "exit=$rc"; exit $rc`.
- [ ] **The overflow notification names the unread count** — "(N in that
      millisecond: 10,000 kept, K unread)". `test_truncation_record_carries_the_count`.
- [ ] **Upgrade adds `archives.overflow_ms`** — `upgrade-compat-test.sh`
      (auto-migration; nullable, additive).

### Reports — records for an ISO 27001 audit (v1.70.0)

- [ ] `tests/test_report_evidence.py`: every language has every key with the same placeholders and no
      key is written twice; the wording never claims conformity; each counted audit action is one the
      product writes; an empty site, a site in use and a part that cannot be read all produce a report
      (the last one marked as unread, not dropped); section numbers in the overview match the contents;
      figures, period limits (7 to 366 days, one-off dates), cut lists with the count left out, escaped
      free text, and the daily chart at 7, 90 and 366 days (no day's label twice).
- [ ] `ui-sim-test.py`: the box is off for a new report, a click shows the days field, and 500 is saved as 366.
- [ ] By hand, for a change to these sections: generate the report in the three languages on a host with
      the PDF engine and read every page (nothing cut off, no table wider than the page, the overview's
      section numbers lead to the right section).

### Reports — enable switch (v1.36.0)

- [ ] `tests/test_reports_enabled.py` (4): the switch turns a
      report off (its job removed from the scheduler) and on (registered again), unknown report 404,
      a non-boolean refused, a save without `enabled` keeps the stored state. By hand: the switch in
      the list, its label follows, Generate still works on a disabled report; no BETA tag.

### Reports — one-off time range (v1.14.9)

- [ ] **"Generate" opens the one-off range dialog** (`ui-sim-test.py`): two
      datetime-local inputs, a hint that says the values are for this run only,
      Cancel closes it. Left empty, the saved range applies.
- [ ] **The range is used for this run and never saved**
      (`tests/test_report_adhoc_range.py`): `effective_window()` overrides
      per-widget ranges and snap-to-midnight, feeds the SAME bounds to both
      dashboard modes; the API rejects a single bound / inverted / unparseable
      / >400-day range with 400 before anything runs; the stored `config_json`
      is byte-identical afterwards; the job note records the range.
- [ ] Manually: generate a report with a past week as the range and check the
      cover's period line shows that week, then confirm the report's settings
      page still shows the original range.

### Japanese UI + notifications (v1.15.0)

- [ ] **Japanese translation is complete and intact** (`tests/test_i18n_ja.py`):
      same keys as English, every `{placeholder}` and HTML tag kept, no
      Traditional-Chinese-only glyphs, no half-width `,;!?` against Japanese,
      every page's `#lang-select` offers every language defined in `i18n.js`,
      cron labels verified by executing `cronHuman()`.
- [ ] **zh-TW rules stay scoped to the zh-TW block** (`test_static_sweeps.py`
      `_i18n_spans`): adding a language after zh-TW must not feed it to the
      Taiwan-terminology / full-width checks.
- [ ] **Switching really renders Japanese** (`ui-smoke.py`, `ui-sim-test.py`):
      kana on the login page and in the sidebar; zh-TW / ja / en cycle on every
      page with no console errors.
- [ ] **Japanese notifications** (`tests/test_notify_ja.py`): template keys and
      placeholders match English; a real import-complete notification renders
      in Japanese. Manually: set 通知語言 to 日本語 and send a test notification.
- [ ] Manually: open setup wizard, login and Settings in Japanese on staging —
      no English left in the chrome, nothing overflows the sidebar.
- [ ] **Japanese PDF reports** (`tests/test_report_ja.py`): every report string
      table has Japanese for every English key; the helpers (time spans, row
      counts, incomplete warning, interval-coarsening note) really return
      Japanese; the header/footer stamping embeds a SUBSET font in every language (a
      Japanese PDF must not carry the whole 13.7 MB Noto Sans CJK face again: < 1 MB for two pages); **any function in `glogarch/report/` that branches on
      `== "zh-TW"` must also handle `"ja"`** (the gate that stops a new string
      from silently falling back to English); a Japanese report is set in a JP
      font face; the report form offers 日本語 and a new report follows the UI
      language.
- [ ] Manually: generate a Japanese report (archive summary + one rebuilt
      dashboard) on log4, render pages to PNG and read cover, TOC, table notes,
      header/footer and watermark — no Chinese fallback, no tofu.

### Job lists stay current; Cancel uses live state (v1.15.1)

- [ ] **Ended jobs cannot be cancelled** (`tests/test_job_cancel_stale_view.py`):
      completed / failed / cancelled → 409 with the real status, status unchanged,
      no cancel flag; running job still cancels; unknown id → 404, no flag.
- [ ] **Lists refresh themselves** (`ui-sim-test.py` step 7, routed `/api/jobs`):
      the Task Log changes on its own when a job's state changes.
- [ ] **Stale Cancel is explained, not sent** (same step): clicking Cancel on a
      row that still says running while the server says ended shows "already
      ended" and makes no cancel request.
- [ ] Manually: open the Task Log as two different accounts in two browsers,
      cancel a throwaway export in one — the other shows it cancelled within ~5 s
      without reloading.
- [ ] **Multi-admin guards** (`tests/test_multi_admin_guards.py`): schedule edit
      keeps `enabled` and `server`; Run now (export) 409 while that server
      exports, no row, no last-run move; Run now (cleanup/verify) returns at once
      on a long-lived loop, uses the SCHEDULE's retention, second run 409; stale
      audit toggle 409 and unchanged; server used by a schedule/report cannot be
      deleted; archive being imported cannot be deleted; index set being imported
      into cannot be cleared; scheduled exports publish live progress.
- [ ] **Schedule edit through the real dialog** (`ui-sim-test.py` step 8):
      a disabled throwaway schedule stays disabled and keeps its server.

### Export heap guard on Graylog 7 — GC metrics, pacing, cached search results (v1.16.0)

- [ ] **GC signal** (`tests/test_health_guard_gc.py`): a healthy 80–94 % used %
      sawtooth with no full GC never pauses on GC metrics (and does pause with
      `health_heap_signal: used`); a full GC, heap still `>=` the hard limit right
      after GC, or GC time `>=` `health_gc_overhead_pct` on two readings in a row
      pauses; a Graylog restart (counters reset) does not; missing GC metrics fall
      back to used %; journal and buffers are still watched.
- [ ] **Pacing** (same file): delay per page is 0 at or below
      `health_pace_start_pct` and rises linearly to `health_pace_max_delay_sec` at
      `jvm_memory_hard_pct`; never for OpenSearch-direct or without GC metrics; the
      API exporter calls `guard.pace()` for every page.
- [ ] **A heap-bound pause releases Graylog's expired search results** after
      `health_search_cache_flush_sec`, at most once a minute, and resumes once the
      heap falls; a journal/buffer pause never sends those searches.
- [ ] **Against a real Graylog — .83, never a production one**: an API export with
      lowered thresholds logs `export pacing adjusted` with the delay rising as
      Graylog's heap after GC rises, and a forced heap-bound pause logs
      `asked Graylog to release expired search results searches=8`.
- [ ] **One nightly run on staging** with a read-only GC sampler on the source
      Graylog: total time vs the previous nights, pauses by reason, no
      "did not drain" stop, full GCs during the run.

### Hot-path speed-ups, GELF reconnects, backpressure stop (v1.16.1)

- [ ] **Fast paths are exact** (`tests/test_fast_paths_equivalence.py`): the
      fixed-shape timestamp parser never disagrees with the strptime loop it
      fronts (edge cases + 4,000 fuzzed strings, both format sets), the GELF and
      OS-direct parsers return what the old functions returned (a literal `Z`
      still read as local time, the same exceptions), field-type tracking equals
      the isinstance chain (incl. subclasses and 2^63), the reused encoder writes
      the same bytes as `json.dumps`. Archive JSON spacing is unchanged on purpose:
      the record-search prefilter matches raw bytes.
- [ ] **GELF send keeps every message accounted for**: all messages arrive with no
      fault; a reset by a receiver on its own thread is noticed, counted
      (`reconnects`) and loses only bytes in transit; a closed connection raises
      instead of silently dropping writes. Against a real Graylog (.83): 30,000
      sent, 30,000 indexed, old and new.
- [ ] **A GELF import that reconnected is never "verified"**: 0 indexer failures
      plus a reconnect gives the NOT-verified warning in the result and the job
      row; no reconnect still gives "Verified at target".
- [ ] **Backpressure stop ends the run once** (`tests/test_backpressure_stop.py`):
      the guard raises `BackpressureStop` and sends nothing; the API export stops
      inside a chunk without "Chunk N failed" and keeps only whole hours; the
      OS-direct export stops without "Index X failed" and never touches the next
      index; manual runs notify once, scheduled runs leave it to the scheduler;
      the scheduler retries once after `health_stop_retry_min` (not three quick
      retries), notifies once, adds no empty failed row, and keeps the quick
      retries for other errors. Against a real Graylog (.83): a forced stop ends
      after one pause with the "stay archived" summary.

### Server messages in the UI language (v1.16.2)

- [ ] **Translated, not printed raw** (`tests/test_srv_messages.py`): every `srv_*`
      English template exists in the backend source; zh-TW / ja keep every
      placeholder; every template translates in both languages through the real
      `i18n.js`; real composite job notes translate; unknown text and the English UI
      are unchanged; `fetchJSON()`, job notes and the setup wizard go through it.
- [ ] **In a browser** (`ui-sim-test.py` step 7b): an English job note shows in
      Chinese / Japanese / English with the UI language.
- [ ] A NEW user-facing backend message gets its `srv_*` key in all three blocks in
      the same change (otherwise it shows in English).
- [ ] **Upgrades install the Chromium build the installed Playwright needs**
      (`tests/test_report_deps_browser_build.py`); after an upgrade that changed the
      Playwright version, `verify_report_engine` passes on the staging box.

### OS release upgrade under jt-glogarch (v1.16.3) — MANDATORY for upgrade-flow changes

- [ ] `bash scripts/os-upgrade-sim.sh` prints `RESULT: ALL PASS` (docker, ubuntu:24.04,
      the real `upgrade.sh` after a simulated 22.04 → 24.04: Python-change notice,
      database backed up, reinstalled for 3.12, healthy, every schedule registered).
- [ ] `tests/test_os_upgrade_paths.py` passes; the test suite also passes on the newest
      supported Ubuntu's Python (run it in that container).
- [ ] Any new step in `upgrade.sh` that runs BEFORE the reinstall works when the
      installed package cannot be imported (a different Python).

### Retry a failed import from Job History (v1.16.4)

- [ ] **Clicked, not called** (`ui-sim-test.py` step 7c): Job History → Retry → the
      real Confirm button opens the import dialog on the Archives page with the job's
      archives, target and mode. The dialog lives only in the Archives page's block,
      so Confirm threw on Job History and did nothing from v1.13.35 to v1.16.3.
- [ ] **The mode follows what reached the target**: nothing imported → same mode,
      "cannot duplicate"; a Bulk job → Bulk (dedups by message id); a GELF job that
      sent messages → GELF with a duplicate warning (GELF never forwards
      `gl2_message_id`, so no mode can skip what it already indexed).
- [ ] Any button that opens a dialog from ANOTHER page's template block navigates
      there instead (`tests/test_retry_import_ui.py`).

### OS-direct coverage note and Graylog-internal index sets (v1.16.5)

- [ ] A schedule that selects only the log index sets: the job note has no ⚠ and
      says "Graylog internal event index sets not included: …"; the Job History
      chip is green (`tests/test_index_set_coverage.py`).
- [ ] A log index set left out still gets "⚠ … NOT covered" and an amber chip.

### Password auto-completion (v1.16.5)

- [ ] Every `type="password"` input in `login.html` / `index.html` has
      `autocomplete="off"`, and so does the login form (`tests/test_password_autocomplete.py`).
      `curl -sk https://<host>:8990/login | grep -E '<form|type="password"'` shows it.

### Look and feel (v1.18.0)

`glogarch/web/static/css/refine.css` holds the site-wide scale; colours are tokens at the top of `style.css`. `test_no_select_uses_the_browsers_own_dropdown` keeps native dropdowns out.

- [ ] `tests/test_notify_links.py` (16, v1.34.0): the jt-glogarch address is a bare http(s) origin (no path,
      query, credentials, spaces; ≤ 200 chars); with it set every incident / AI verdict notification links to
      `/security?incident=<id>`, without it no link; e-mail makes only our own links clickable, never a URL from a
      log line; the settings API stores the notification language (sent and dropped before 1.34) and the address,
      400 for a bad one; the runner passes the incident id; `/security?incident=` opens the incident.
- [ ] `tests/test_reports_poll.py` (1, v1.34.0): the Reports page polls its two lists through `startJobsPoll` and
      never redraws under the open report editor.
- [ ] `tests/test_form_fields.py` (7, v1.34.0): the setup wizard's archive path is accepted (`path` / `base_path`);
      `auth_type: password` drops a server's old token (an API call without it keeps partial-update behaviour);
      a schedule goes back to the default server only with `server_default`, an empty server alone keeps it;
      typed import credentials win over the saved token and ONE helper (`target_credentials`) serves every target
      endpoint; the security-notification switch is on the form; manual OS export sends "recent N" only when
      lowered. `tests/test_ai.py`: a masked LLM key with a new URL is dropped.
- [ ] `tests/test_sigma_library.py` (v1.34.0 additions): `version.txt` read bounded (20 MB of zeros in the zip);
      YAML aliases refused from the event stream before anything expands (a nine-level alias bomb in under 2 s);
      tags that are not a list and a 3,000-deep condition do not stop the package; unbalanced `|re` refused,
      `[(]` / `[]x]` / `[^]x]` accepted; redirects only to port 443; the download's overall deadline.
- [ ] Review fixes (v1.34.0): `tests/test_datanode.py` (two Connects at once do not freeze, colliding names
      refused, replaced CA re-issues but hostname mismatch does not, delete refused while connected, vanished
      block uses the API); `tests/test_threat_intel.py` (junk/huge/private networks skipped, shrink keeps the old
      list, streamed download with deadline, indexed matching under 1 s for 2,000 lookups on 1,500 networks,
      refresh scheduled from the last one); `tests/test_security_suppress.py` (canonical / mapped-IPv6
      entities, mapped networks refused, "/" literal entities, close only a covered incident);
      `tests/test_security_digest.py` (one fixed-time cron that runs, a bad stored cron does not stop the
      analysis job, healthy needs analysis on and a good run in the last day).
- [ ] MCP and Alerting review fixes (v1.34.0): `tests/test_ai.py` (rotating fake tokens stopped before Graylog, batch / body caps,
      per-message errors, unknown server 400, numbers clamped to the schema); `tests/test_alerting.py` (a flipped
      state put back once, unknown state skipped before writing, failed rows undoable, duplicate ids dropped).
      `scripts/e2e-alerting-test.py` ran against the throwaway Graylog 7.2.2 of `datanode-stack/up.sh` (.83 down):
      ALL PASS 2026-11-21.
- [ ] **Phone width (1.34)**: `UI_URL=https://<host>:8990 UI_USER=... UI_PASS=... python3 scripts/ui-phone-width-check.py`
      opens every page at 390 px and must print ALL PASS (no page wider than the screen; wide tables scroll
      inside their box). `tests/test_phone_layout.py` keeps the phone block last in `refine.css`. From 1.18.0
      to 1.33 the phone layout was broken (menu labels as vertical text, pages 600–990 px wide).
- [ ] **Every page, tab and dialog (1.46.3)**: `UI_URL=... UI_USER=... UI_PASS=... UI_OUT=<dir> python3 scripts/ui-sweep.py
      LANG THEME WIDTH 1` for en / zh-TW / ja, light and dark, 1440 and 390 px. It draws the source tree's css/js over a
      live site, stops every write, lists cut text, text past its card, touching blocks and weak contrast, and saves
      a screenshot of each view. Open the screenshots: the list alone misses misaligned rows and wrong wording. One
      sweep at a time on a production site. A new page, tab or dialog = a new entry in its `V` list.

**By hand, after any style change**
- [ ] Every page in light and dark at about 1440 px and 1180 px: nothing crosses the page's right padding, and no number is clipped.
- [ ] Open a dropdown on a form, in a dialog and in the sidebar: the list is not cut off.
- [ ] A dropdown whose value code sets (Settings export mode) shows that value.

### Content Packs page (v1.18.0)

**Automated**: `tests/test_packs.py` (the four real packs, install checks, the library, routes against a fake Graylog that copies measured behaviour, and the publishing boundary).

**Live, in a real browser**: `tests/live_packs_check.py` uploads, edits, installs, starts, uninstalls and deletes a throwaway `ZZTEST` pack on a real Graylog, then checks nothing is left. Its stream matches a hostname that does not exist and its rule is `when false`. Ask before pointing it at production.

**Download bundle**: `tests/test_pack_guide.py` covers the SOP's text in all three languages, the facts it reads from the pack, that every SOP has the new-install, upgrade and uninstall parts, that the upgrade and uninstall checklists name what this pack leaves behind, escaping and the ZIP. `tests/live_packs_check.py` downloads through a real browser and checks that the ZIP holds the pack and its SOP.

- [ ] Download a library pack in each language: the ZIP holds the `.json` and one `.md`; the `.md` reads cleanly in a plain text editor and has the three parts, and its upgrade checklist names this pack's pipelines, rules prefix and dashboards.

**Sensitive values and versions**: `tests/test_packs.py` covers the scan, the removal and the refusal at each way out. `tests/live_packs_check.py` uploads a pack with an address in its notification and checks that what reaches Graylog holds none, and that a 6.3 download really is converted.

**By hand**
- [ ] On a site with no local packs, the Jason Tools tab lists exactly the published packs (Windows Active Directory, Linux 登入與 SSH, Apache HTTP Server, QNAP NAS), each marked published, and each download carries a translated guide. `tests/test_packs.py` fails on any pack in `glogarch/jt_library/` that was not approved for publication.
- [ ] Open a pack with several dashboards and check each tab's layout against Graylog.
- [ ] Dashboard preview: hovering a widget shows no browser tooltip; clicking it opens the app's box with the widget query, tab query and fields; the query text can be selected and Copy puts it on the clipboard; Esc, a click elsewhere, scrolling, switching tab and closing the viewer all close it. Check both themes at about 1436 px.
- [ ] Install a published pack with a stream on a fresh Graylog 7 (default Message Processors order) and on one with the Stream Rule Processor first: its pipeline parses in both, and a message from another source gets none of its fields.
- [ ] Dashboard preview: the tab picker is readable when hovered and when active in both themes, and a pie or donut widget has its legend under the chart.
- [ ] Sign in as a user with fewer permissions: the install preview lists what it could not read as not checked.
- [ ] A library pack whose rule titles exist on the target cannot be installed, and the reason names them.
- [ ] **Privacy gate (every release that ships `glogarch/jt_library/`, mandatory)**: `tests/test_pack_privacy_gate.py` runs `contrib/graylog-parsing/src/pack_privacy_gate.py` over every library pack and fails when the gate or its private denylist is missing; it also feeds the gate a probe pack to prove it still catches each kind of finding. Every string counts (titles, widget titles, queries, rule source, stream rules, alerts, descriptions, owner fields): no address outside the documentation ranges, no MAC, e-mail, site domain or URL, no credential, no site, host, account or customer name. (1.41.2: it found a person's account name in the owner field of two published dashboards.)
- [ ] **Account fields by rule, not by list (mandatory)**: owner / creator_user_id / created_by / last_updated_by /
      updated_by may hold only `admin` or nothing, in the pack gate, in every published JSON
      (`tests/test_published_privacy.py`) and in the push gate (refused even with consent). A name list only knows
      names someone already wrote down; `tests/test_pack_privacy_gate.py::test_an_account_name_nobody_listed_is_caught_too`
      proves names that are on no list are caught.
- [ ] **Every published file, not only packs (mandatory)**: `tests/test_published_privacy.py` reads everything under
      `github/`: no customer or site name from the denylist's customer section, no e-mail except documentation domains
      and our own addresses, owner fields as above. `contentpack-guard.py preflight` repeats the customer-name check at
      every push. The push gate refuses such a name itself, with or without
      consent: in every new version of a file, in file names and in commit and tag messages, also when a later commit
      removes it again (`tests/test_contentpack_guard.py`). (1.41.7: a customer name was a search example on the Alerting page and in the CHANGELOG, and a staff
      member's e-mail was an example in a code comment and a test id in TEST-RESULTS.md.)
- [ ] **Every query a published pack carries names its field (mandatory)**: `tests/test_pack_queries_field_scoped.py`.
      A bare word or phrase is searched in every field; past 2,048 fields OpenSearch refuses it and the widget or
      alert silently does nothing (Graylog shows no notification). Fix the query (`message:"..."`, the parsed
      field), never OpenSearch's settings. (1.41.7: 84 queries in Proxmox VE and Windows AD; on the log3/log4
      cluster an alert failed every run for eight days.)
- [ ] **Re-enabling or fixing a Graylog event definition that has not run for a while**: Graylog catches up every
      missed window at once and notifies for each. Create a new definition (starts now) or disable notifications
      first; never just fix the query of a long-failing alert. (2026-12-16: 785 catch-up events in minutes.)
- [ ] Screenshots and videos cannot be read by these checks: look at every new image for names, addresses and
      customer data before it is added.
- [ ] **Library refresh (every release)**: published packs that have a newer revision in contrib are brought up to it in the same release; new packs only with the owner's consent for that pack. For a rebuilt pack: its cases in `contrib/graylog-parsing/src/cases_<slug>.py` pass through `test_new_packs.py` on a throwaway Graylog 7.1 and 7.2 (installed from the JSON, all packs together), every alert fires once its threshold is crossed, `check_dashboard.py` shows 0 errors, and the all-packs isolation test passes in all four modes.

### Graylog Ops — write failures and their senders (v1.42.0)

Reads only, except Pin as string (a test Graylog for that, never production).

- [ ] `tests/test_cluster_ops.py` — failure text parsing (field, type, value preview; field limit,
      node unavailable, other), value shapes and type fit, inference (same value = certain, same shape or
      only sender = likely, else unknown; `(Empty Value)` rows ignored), index set by longest prefix,
      `compound(a,b)` fields, field-count levels, reserved fields refused; the collector against a fake
      Graylog (first run reads one day back, a run with nothing new sends ONE count request, no failure is
      counted twice across runs, a busy server is not checked twice, a sender and "unknown" are notified
      once); routes (7-day summary, settings clamp + config.yaml + audit, pin needs a Graylog sign-in,
      refuses Graylog's own index sets and fields, sends one `PUT /system/indices/mappings` with
      `rotate: false`); the schedule registers only when on, and it is on by default every 60 minutes
      (a saved setting is kept); notifications in en / zh-TW / ja.
- [ ] Live, read-only: a forced check against a real Graylog fills the page (failures with senders,
      conflicts, field counts) and takes seconds, not minutes.
- [ ] Look at the page: a failure row's last time is a date line and a time line; each sender is its
      confidence, source and input on one line with the sample under it; the Pin button sits at the right;
      field counts read "1,971 / <limit>" with a percentage next to the bar, and the card says where the
      limit came from (OpenSearch, a refusal, or a default).
- [ ] The field limit is the cluster's own (`tests/test_clause_limit.py`, v1.42.1): read from
      `_cluster/settings?include_defaults=true` (transient > persistent > node), else the "limit: N" of a
      refusal, else 1,024 (32,768 on a Data Node) stated as a default; a check stored without a limit is
      judged again on the page; AI chat scopes bare words by the same limit and learns it from a refusal.
      Live: against log3/log4 it reads 2,048 (their opensearch.yml); a plain OpenSearch reads 1,024.
- [ ] Page at ~1436 px and 390 px in both themes and three languages: no overflow, no page errors.

### Graylog Ops — a sent log does not show in Search (v1.43.0)

Watching reads counters and searches only. The test port opens on the jt-glogarch host.

- [ ] `tests/test_arrival.py` — every place a log stops has its own answer (input failed / stopped /
      starting, undecodable, refused by OpenSearch, TCP without an end of line, empty, waiting, paused,
      dropped by a rule, backlog, another sender, not found); a wrong time is named as a time zone or a
      clock; a stored log on a busy input does not hide another one that was lost; the search reaches into
      the future and names its fields; formats (syslog 3164/5424, GELF, CEF, JSON, NetFlow, IPFIX, Beats,
      TLS, HTTP, Big5 text); the test port receives UDP and TCP, refuses ports under 1024 and a second
      port, keeps 50 packets of 4,096 bytes, and clears them after it closed; every code has its text in
      en / zh-TW / ja.
- [ ] Live, on a TEST Graylog only (it creates and deletes three inputs):
      `GL_URL=… GL_PASS=… python3 scripts/e2e-arrival-test.py` prints `RESULT: ALL PASS`. Run it on every
      supported Graylog version when the counters or this tool change.
- [ ] `ui-sim-test.py`: the panel lists the inputs, watches all of them, opens and closes the test port.
- [ ] Look at the page in both themes, three languages and at 390 px: the five steps, the answer box, the
      recent records, the packets.

### Graylog Ops — the text and the sender of refused messages (v1.44.0)

The agent reads packets on a Graylog host and changes nothing there. Setting up `jt_failures` writes to
Graylog, so the live test runs against a TEST Graylog only.

- [ ] `tests/test_ops_capture.py` — the kernel filter (run in a small interpreter) lets only the input ports
      through and never SSH, the Graylog API, OpenSearch or MongoDB; UDP, TCP streams, IPv4 fragments, IPv6,
      compressed and chunked GELF are put together; a match says field and value, or value only; the memory
      limit holds; the install code works once and ends by itself; tokens are stored as hashes; the certificate
      pin equals the one openssl computes; the install script passes `bash -n`; 1,000 messages or 10 MB per
      24 hours; a copy carries only `jt_failure_*` fields, is confirmed by its own id and is not sent twice;
      AI-only accounts are refused; every text exists in en / zh-TW / ja.
- [ ] Same file, `test_the_agent_stays_within_its_memory` (v1.48.1): the real capture loop reads 200,000
      packets, 16,500 fragments that are never completed, and one busy TCP connection followed by a question;
      memory stays within the setting. Any change to how the agent reads, holds or searches packets needs it.
- [ ] After installing the agent on a busy host: a day later `systemctl show jt-ops-agent -p NRestarts` is 0
      and its memory has stopped growing.
- [ ] Live, as root on a TEST Graylog host:
      `sudo JT_URL=… JT_USER=… JT_PASS=… JT_SERVER=… GL_URL=… GL_PASS=… python3 scripts/e2e-capture-test.py`
      prints `RESULT: ALL PASS` (one refused message each over UDP, TCP, fragmented, gzip and chunked GELF:
      found, sent again, searchable).
- [ ] Run the install command from the page on a TEST host with systemd: the service runs under its own account
      with `CAP_NET_RAW` only, a second use of the command is refused, and `uninstall.sh` leaves no file, unit
      or account behind.
- [ ] An input with TLS or Beats is listed as not readable; a value made by a pipeline rule is listed under
      "Refused values no agent found".
- [ ] `ui-sim-test.py`: the install command is shown and the box closes again.
- [ ] A site without an agent: the panel shows the install button only, no request to Graylog is added.

### Alerting — Graylog event definitions + notifications in bulk (v1.17.0)

Writes go to a REAL Graylog, so the two live layers run against a TEST Graylog
(.83), never production. The jt-glogarch for the UI test must point at that test
Graylog too (a scratch config on any box; `.36` points at production log4).

**Automated**

- [ ] `tests/test_alerting.py` (32) — planning (add / remove / replace keep the
      other entries and their `notification_parameters`), the `schedule` value is
      the definition's current state, a definition edited after the preview is
      skipped, other fields edited meanwhile are kept, one failure does not stop
      the rest, an expired sign-in stops the batch, cancel, Graylog storing a
      different state counts as a failure, undo (and undo of a change that was
      sent but never confirmed), the real HTTP client (query param, whole body,
      `X-Requested-By`, 401/403 mapping, paging past 200), the identity store
      (secret never in the cookie, expiry, logout), login keeps a Graylog session
      and not the password, the API (403 + `need_signin` never 401, a plan runs
      once and only for the browser session that made it, unknown notification
      refused, undo), and node running the real `alerting.js` filters (AND, `-`,
      phrases, `notif:` / `notif:none` / `tag:` / `prio:` / `state:`, presets,
      shift-click range, quick-filter counts == health counts).
- [ ] `GL_URL=http://<test-graylog>:9000 GL_PASS=... python3 scripts/e2e-alerting-test.py`
      prints `RESULT: ALL PASS` — 30 real definitions (12 disabled): add to all
      (no state change, every other field byte-identical), edit-between-preview-
      and-apply skipped, replace, undo restores exactly, the Graylog system
      definition is never written, a Reader-role user changes nothing, cleanup.
- [ ] `UI_URL=https://<jt-glogarch-on-test-graylog>:8990 GL_URL=... GL_PASS=...
      RESTART_CMD='...' python3 scripts/ui-alerting-test.py` prints
      `RESULT: ALL PASS` — real clicks: log in with a Graylog account, tag chip,
      search, shift-click, select all matching, Add → Preview → Apply, the result
      checked IN GRAYLOG (all 15 have it, the other tag untouched, no state
      changed), the loading state (data request held: spinner in the toolbar and
      table, every spinner actually turning, its arc at contrast >= 2 against the
      track, action buttons disabled), the layout (toolbar items on one centre
      line, filter labels in one column, every tab pane opens with a card, title
      and description styled differently), clicking a title opens the live
      definition with a link into Graylog, Job History row, Undo from Change history, health cards, zh-TW,
      and after a service restart the page asks to sign in again and the dialog
      works. No JS errors.

**By hand (each release that touches Alerting)**

- [ ] Light + dark theme, en / zh-TW / ja, and a 400 px wide window: the page
      looks like the other pages (toolbar card, tabs, table, pagination).
- [ ] Log in as `localadmin`: the page asks to sign in to Graylog; changes then
      run as that Graylog user, and the audit line names both.
- [ ] A Graylog user without edit permission: the preview loads, Apply stops at
      the first definition with "Graylog refused this for your account".
- [ ] Logout closes the Graylog session (`DELETE /api/system/sessions/{id}`).

### Zulip notification channel (v1.17.1)

**Automated**

- [ ] `tests/test_notify_zulip.py` (8): what goes on the wire, against a real httpx
      client on a MockTransport — `POST {server}/api/v1/messages`, Basic auth with
      the bot email + API key, form `type=stream`, `to`, `topic` (default
      `jt-glogarch`), the body in a code fence; Zulip's own error text on 4xx
      ("HTTP 401: Invalid API key"); missing settings fail without sending; a
      message containing ``` cannot close the fence; real notifications AND "Send
      test" go through the ONE channel list (`deliver_to_channels`); the settings API
      masks the key, keeps it when the form posts the masked value, and refuses a
      link-local server URL.
- [ ] `tests/test_notify_test_endpoint.py`: `_send_zulip` signature, and the shared
      channel list calls every channel with the right arguments.
- [ ] `ui-sim-test.py` step 1b: the Zulip card is on Notify Settings, ticking
      Enable shows its fields and unticking hides them (a channel that started
      disabled — the case that was broken for every channel), only the API key is a
      masked field (read-only, nothing is saved).

**Manual (every release that touches notifications)**

- [ ] Fill in a real Zulip bot (server URL, bot email, API key, stream), save, press
      **Send test notification**: the message arrives in that stream/topic with the
      title in bold and the body aligned; reload the page — the key is masked and
      still works.
- [ ] A wrong API key: the test result says "HTTP 401: Invalid API key".

### Graylog Data Node access, beta (v1.19.0)

**Automated**

- [ ] `tests/test_datanode.py` (22): hosts from `transport_address` (nodes not
      serving skipped; 6.3's `data_node_status` read too); a 6.3 `roles` refusal
      retries with one `role`; the Test button and capacity probes keep the
      certificate; the listing endpoint is `/api/system/cluster/datanodes`
      (the dashboard probe tries it first); principal unique per server; a plain
      OpenSearch block keeps `verify=bool` + Basic auth, a certificate block sends
      NO Basic auth and pins the CA (hostname only with `verify_ssl`); a missing
      file is a clear error; expiry read with the stdlib; PEM files 0600 in a 0700
      dir, no temp files left; renewal timing (a third of the lifetime, at least
      7 days, never more than half); a failed renewal keeps the working
      certificate; only 401/403/bad-certificate re-issues; an import target picks
      up ONLY certificate blocks; bulk + preflight route through the config; a
      scheduled OS run with an unusable certificate archives via the API and
      notifies once; editing a server keeps the block and never returns the key
      path; connect refuses `http://`; disconnect asks when OS schedules use it.
- [ ] **`scripts/e2e-datanode-test.py` against a REAL Data Node** (MANDATORY for
      any change to the Data Node / certificate / OpenSearch client path):
      `bash scripts/datanode-stack/up.sh` (Graylog + Data Node + MongoDB in
      docker, loopback, memory-capped; prints the env), then run it; must print
      `RESULT: ALL PASS`: connect, seed + rotate, OS-direct export of every seeded
      message, Bulk import of all of them, forced renewal, recovery after the role
      mapping is removed behind our back, scheduled fallback to the API,
      disconnect. `bash scripts/datanode-stack/down.sh` removes it. Run it on
      more than one Graylog line (`GL_VERSION=6.3.15 / 7.0.15 / 7.1.11 / 7.2.2`):
      6.3 differs in the certificate request (one `role`) and the status field.
      Step [6b] (2026-11-27): the Data Node container is stopped -> 4 tries then reported, no new
      certificate; started again during the wait -> used directly. `tests/test_datanode.py`: an unreachable
      node is tried after 1, 2 and 5 minutes, the first success ends the wait, a refused certificate is not
      waited for, manual runs do not wait, the fallback notification says how many tries and minutes.
- [ ] Dashboard Hardware Sizing card (2026-11-27): one row per resource (this host / recommended /
      Enough or Not enough), archive disk with a bar of months held vs retention, then only the actions;
      check an archive-only host and a co-located one, both themes and 390 px.

**By hand (each release that touches it)**

- [ ] Settings → Graylog servers → Edit a Data Node server: the box lists the
      nodes, Connect with the default host (or an IP) shows "Connected: … green";
      the per-server OpenSearch fields hide; Test / Renew / Disconnect work; en /
      zh-TW / ja and both themes read correctly at ~1436 px.
- [ ] Export page: the Data Node server is not locked to Graylog API once
      connected, and the hint says beta; the import dialog allows Bulk.

### Security incidents list, silent-source links, Save buttons (v1.42.0)

- [ ] `tests/test_incident_event_span.py` — a "log source went silent" incident's Graylog link covers the
      messages it sent before going quiet and runs to the last run (the real 2026-12-17 case: 70 messages
      before the first run, the old link searched only after it); every other detection keeps its span;
      the AI evidence of a silent source is the baseline window, also for an incident open for days;
      `silent_baseline` is the window the detection itself read.
- [ ] Security incidents page: clicking a detection name selects it in the detection filter, clicking a
      source/target puts it in the search box; the list reloads, the filter bar shows the condition and it
      can be cleared there. Both are keyboard-focusable and underline on hover.
- [ ] Any Save button whose handler is asynchronous (Graylog Ops settings, security settings, AI chat
      settings …): on click it greys out at once, cannot be clicked again, shows a spinner and "Saving…"
      in the page language for at least 0.4 s, then comes back. Check on a primary (accent) button in both
      themes: the spinner must be visible on the accent background.

### Security incidents (v1.20.0)

**Automated**

- [ ] `tests/test_security_incidents.py` (30): thresholds and severity per detection
      (external sources rank higher; Suricata severity 1 is high, 2 only in volume, 3
      never); the "(Empty Value)" bucket is coverage, never an incident; every peer
      field is tried (`client_ip` for the WAF); detections sharing a search share one
      aggregation; one failing search is recorded and the rest still run; per-site
      thresholds and exclusions, the machine-account regex; an entity is quoted in the
      Graylog query; incident lifecycle (new, ongoing, escalated, never lowered except once for logins (1.63.1), new
      after `reopen_hours`, closed then new, NEW badge and learning period); notify
      decision (held while ongoing, again after `renotify_hours`); notification text
      neutralised (control characters, markdown, backticks) and e-mail/Slack bodies
      escaped; OFF by default, saving the settings registers / removes the scheduler
      job; API validation, status changes audited, Graylog link; an unreachable
      Graylog is a failed run and alerts once at three; two real runner passes notify
      once (DB timestamps end in `Z`).
- [ ] **`scripts/e2e-security-test.py` against a REAL Graylog** (MANDATORY for any
      change to `glogarch/security/`): `bash scripts/datanode-stack/up.sh`, then run
      it with the printed `GL_URL` / `GL_PASS` / `GELF_PORT`; seeds authentication
      events over GELF and must print `RESULT: ALL PASS` (four login detections,
      distinct accounts/hosts counted by Graylog, the second search, an event without
      a peer field counted as coverage). Never against production: it writes events.
      2026-11-19: ALL PASS on 6.3.15 and 7.2.2. 2026-11-21 (1.34.0): ALL PASS on 7.2.2 (29 checks).

**By hand (each release that touches it)**

- [ ] Security Incidents page on a test instance pointed at real data: Run now
      finishes with a count of searches; incidents list with severity, NEW, the
      Graylog link opens the matching search; Acknowledge / Close / Reopen; Coverage
      marks a field empty in every event in red and an unused alternate in grey;
      Settings save and the next-run time appears. en / zh-TW / ja, both themes,
      ~1436 px. Do not enable it on a site whose notification channels reach people
      unless they expect it.

### AI chat and MCP endpoint (v1.21.0)

**Automated**

- [ ] `tests/test_ai.py` (33): the vendored mcp_graylog matches its manifest and loads on this
      Python (1.10.2: 3.10 too); when it cannot load, its status says why and the built-in tools
      still work; its import leaves the root logger and `~/.mcp_graylog.log` alone;
      `find_silent_sources`' look-back is capped; a `*` / `*:*` query becomes empty and another leading
      wildcard is refused; the three message-pulling tools are opt-in; the SDK stand-in is used only without the real
      SDK; time ranges parsed or refused, the pull cap and the 31-day cap; unknown tools/arguments
      refused; exact `top_values` through the aggregation API; results over the budget kept and paged (1.36); LLM
      replies (native tool calls, `<tool_call>` text, `<think>` stripped); private-first URL check,
      metadata addresses always refused; token budgets; the chat loop (tool round, forced answer
      after the last round, empty answer asked again, a `</data>` inside a tool result cannot close
      the data block, every tool call audited with user and IP); MCP methods, version negotiation,
      notifications, batches, Bearer/Basic token, rate limit; `/mcp` off by default, 401 without a
      token, 403 for a refused token, 202 for notifications only; settings keep a masked key, drop
      the key when the URL changes, refuse an external URL unless allowed (audited); chat needs a
      Graylog sign-in; another user's conversation is not found; the page's Markdown renderer
      (run in node) escapes before formatting and allows https links only.
- [ ] `tests/test_ai.py` (v1.33.1 additions): a reply cut at the length limit is continued and joined without
      repeating the cut line, every request asks for `ANSWER_TOKENS`, one still cut after the continuations is
      marked `truncated`; **against a real uvicorn** (TestClient reads every response to its end, so it cannot
      leave a page): an answer goes on after the stream is closed, the list and the conversation say it is
      running with its progress, a second question to it is 409, the answer is stored with its time; Stop ends
      one left running ("Stopped", audited); page wiring (copy / edit / answer again, follow, keys).
- [ ] `tests/test_ai.py` (v1.34.0 additions): each tool call is kept with the answer as a record of the query,
      the absolute range it ran over and its count / rows, never the rows or log text (and a result cut at
      the cap still records the arguments); the stored queries come back with a link to the same search in
      Graylog, per call server, none for a server since removed; conversations are found by title or message
      text (`%` / `_` literal, another user's never) and renamed (blank / too long 400, another user's 404,
      audited); a question left unanswered is answered once with `retry` (not stored twice, 409 when the last
      message is an answer, audited `retry=1`); an old `ai_messages` table gets `calls`; streaming: the client
      assembles text, tool-call deltas and usage from the chunk shapes measured on a real llama.cpp server,
      keeps `<think>` off the page, falls back to plain requests after an HTTP 400 and remembers it, turns a
      dropped connection into an LLM error, estimates tokens when no usage is sent; the chat loop resets the
      text when a round turns into tool calls and streams a continuation onto what is shown; **against a real
      uvicorn** a page that comes back reads the text written so far; number columns are right-aligned (node);
      the Markdown download (node) escapes `|`, demotes the answer's headings, lists the queries; a tool whose
      result does not report its range (mcp_graylog) gets it from its arguments and defaults, and a failed call
      keeps its query; page wiring (incident examples read `incidents`).
- [ ] `tests/test_login_identity.py` (5, v1.33.1): a Graylog login is signed out after a service restart (its
      Graylog identity is gone) and signing in again gives it back, `localadmin` is not; a login also signs in
      on every other configured server that accepts the account and leaves out one that refuses it; the model
      list (`POST /api/ai/models`) reads the URL in the form, sends the stored key only to the stored URL,
      reports an LLM error as 502; the model is a list, not a text field.
- [ ] `tests/test_ai.py` reasoning (4, v1.35.0): `chat_stream` passes `reasoning_content` / `reasoning` / a `<think>` block in content to `on_reasoning` as it grows, throttled, and ALL of it before the first answer text; `run_chat` emits `reasoning` deltas and a reset per request; a page that comes back gets `run.reasoning`; reasoning is never stored. Manual: ask a reasoning model a question with tools and watch the thinking box fill from the first seconds, fold when the answer starts, stay as you set it after a click.
- [ ] `tests/test_ai_query_syntax.py` (51, v1.35.0): every Graylog query form measured to give a wrong count or an error on Graylog Open 7.2.2 (regex flags, lower-case operators, leading wildcards, unquoted CIDR, a group without an operator, `OR NOT`, Enterprise `$name$` parameters) is refused by `call_tool` before Graylog is asked, with how to write it; every measured right form passes; the system prompt carries the rules and the Open / Enterprise difference.
- [ ] `tests/test_api_heap_hint.py` (12, v1.35.0): the API export estimate is about 200 records/s per GB of Graylog heap and counts as heap-bound under 4 GB; `GET /api/servers/api-heap` reads the chosen (or default) server's `/api/system/jvm`, caches it, says `available: false` for an unknown server or an unreadable Graylog, and `api_in_use` follows the default export mode and enabled API export schedules of that server; the export / schedule dialogs show the hint only for API mode on a small heap (latest choice wins), the sizing card only when API mode is in use; the text has its placeholders in all three languages.
- [ ] `tests/test_ai.py` follow-up questions (v1.35.0): `split_followups` takes the questions after the `[[follow-up]]` line (bullets, numbering, quotes stripped; at most 3, ≤ 200 characters, no repeats); while the answer streams the marker or its beginning never shows, and what was streamed equals what is stored; a cut-off answer offers none; they are stored (`ai_messages.followups`, migrated on an old database), returned in the done event and the conversation; the page shows them under the last answer only, escaped, and a click sends the question.
- [ ] `tests/test_ai.py` model-server wait notice (v1.35.0): no streamed chunk for `llm.SILENT_SEC` (no headers, or headers and no chunk) → `on_silent(True)`, then `on_silent(False)` at the first chunk, before any text; a server that answers at once gives none; a failing notice never fails the request; `run_chat` emits `waiting_model` and then the phase line it was on; the page translates it in all three languages.
- [ ] `tests/test_export_gap_refill.py` (14, v1.35.0): a chunk that failed in an earlier scheduled API run is
      exported again. `Exporter.find_gaps` returns holes between archives only (any stream, this server; not
      time before the first archive; under 60 s ignored; cut at the window); `export(refill_windows=)` exports
      them FIRST in the same job, pre-counts only the holes and the new range, never fetches archived hours, and
      runs even when there is nothing new; `_run_export_once` passes the holes behind the resume point within
      `gap_refill_hours` and the schedule's days, passes nothing when there are none (a healthy site's run is
      unchanged) or when it is 0; the Schedules page's Run now uses the same plan (`Exporter.plan_scheduled_run`); a timeout is noted as "Chunk N failed: ReadTimeout", not an empty reason.
      Live: on .36 the 03:00 run after 1.35.0 must refill 2026-11-21 03:00–04:00Z (note "Refilled 1 gap(s)").
- [ ] `tests/test_archive_status.py` (7, v1.35.0): the `archive_status` tool (chat + `/mcp`, replaces
      `archive_coverage`) gives per server the archive count, earliest/latest, hours since the latest and the
      GAPS (overlaps and touching archives merge, holes under an hour are left out, newest first, capped);
      corrupted/missing/tampered/failed archives; running jobs with an ETA; the last export/verify/cleanup
      jobs (report cleanup left out) with their notes cut to 300 chars and 7-day counts; schedules with the
      next run from the same rule as the Schedules page (`scheduler.next_fire_time`); disk free and months
      left. Manual: ask the chat "how is archiving doing, did last night's export work" and check the answer
      against Job History and the dashboard.
- [ ] `scripts/check-mcp-graylog.py` (run by `run-tests.sh`): the vendored file matches its
      manifest and is the published upstream version; a newer upstream fails the release check
      (`--update` takes it in whole).
- [ ] **`scripts/e2e-ai-test.py` against a REAL Graylog** (MANDATORY for any change to
      `glogarch/ai/` or `web/routes/ai.py`): `bash scripts/datanode-stack/up.sh`, then run it with
      the printed env (and `AI_URL` / `AI_MODEL` / `AI_KEY` for the real-LLM step). It seeds 60
      failed logins, then checks exact counts, `/mcp` with a token Graylog issued (and a bogus one
      refused, audited), mcp_graylog through MCP (`get_log_sample`, `analyze_source_distribution`,
      `find_silent_sources` and its look-back cap, `*:*` answered quickly, the message-pulling tools
      not offered by default), that a real LLM states what its own query
      returned (whether the model picked the right query is printed as WARN), and (step 5) that a
      real detector run opens the password-spraying incident, its AI-analysis evidence matches
      Graylog, and a real model returns a valid verdict naming no address missing from the
      evidence. 2026-11-19: ALL PASS on Graylog 7.2.2 with Python 3.10 and (in docker) 3.12;
      2026-11-20 (1.33.1): ALL PASS on 7.2.2, Python 3.10. 2026-11-21 (1.34.0): ALL PASS on 7.2.2 (28 checks,
      incl. the streamed text adding up to the stored answer and each query recorded with its range).

**By hand (each release that touches it)**

- [ ] AI Chat page against a test Graylog: sign in to Graylog on the page, ask a question, watch the
      progress line (round, tool), read the answer with its query, model, time, tokens and tools;
      Stop works; conversations list, reopen and delete; Settings: test connection, save, MCP config
      snippet, mcp_graylog status. Ask, go to another page, come back: the list says "Answering…",
      opening it follows the progress and the answer arrives whole; hover a question / an answer / a table
      (copy, edit, answer again, copy table); message times; model picked from the list. (1.34) The answer
      streams in with a caret and the elapsed time counts; leave and come back mid-answer, the text so far is
      there and grows; "Queries: N" opens each query with range and count, Open in Graylog shows the same
      search and count; search the list (title and message text), Today / Yesterday groups; rename in the
      header (Enter / Esc); Download as Markdown; Stop, then "Answer it" answers once (also after a reload);
      number columns right-aligned.
      en / zh-TW / ja, both themes, ~1436 px.
- [ ] **`scripts/ui-ai-chat-test.py` (1.34)** against a jt-glogarch whose AI chat is on: `UI_URL=... UI_USER=<Graylog
      login or token> UI_PASS=... python3 scripts/ui-ai-chat-test.py` must print ALL PASS (streaming with caret and time,
      leaving and coming back mid-answer, the Queries panel with Graylog links and copy, rename / search / Markdown
      download, Stop at once then "Answer it" answered once, deleting the followed conversation frees the page; it
      deletes what it created). 2026-11-21 on .36 with a real LLM: ALL PASS (17 checks).

### mcp_graylog 1.12.0 event tools and Zulip formatting (v1.35.0)

**Automated**

- [ ] `tests/test_ai.py::test_event_tools_are_offered_and_search_events_gets_the_long_range`: the five event
      tools are offered by default, debug tools never; `search_events` may cover 31 days, message tools 24 h.
- [ ] `scripts/e2e-ai-test.py` `events_step` (real Graylog): an HTTP notification whose URL holds a token and
      whose description holds an e-mail, a URL and an IP, bound to an event definition; through /mcp
      `list_event_definitions` names both, `list_event_notifications` and `get_event_definition` return none of
      the URL, token, password or addresses, `search_events` over 2 days finds the triggered event and
      `get_event_source_messages` its messages. 2026-11-22: ALL PASS on 7.2.2 (with the real LLM) and 6.3.15.
- [ ] `tests/test_notify_zulip.py`: one bold-label line per figure, no code block, list items for errors,
      rich code spans kept, log text sent as entities (no formatting, mention, stream link, emoji, KaTeX or
      link); `rich` reaches the Zulip sender from the channel list.

**Manual**

- [ ] A Zulip notification on a phone and a desktop: no sideways scrolling, figures one per line.

### Security notification layout, incident context and WAF blocking (v1.35.0)

**Automated**

- [ ] `tests/test_security_incidents.py`: a scan the WAF blocked (let through < min_count) is low; partly
      through keeps its severity with blocked / passed; 1,000+ (or the detector's `blocked_min_count`) keeps
      it; the blocked count failing leaves the incident as before; the blocked query comes from the field map;
      the runner stores `metrics.context` and notifies with it.
- [ ] `tests/test_security_context.py`: context = top 3 per field over the incident's own query, site field
      names, the entity field skipped, nothing for a silent host, a failed field left out, at most 12 findings
      (highest first).
- [ ] `tests/test_notify_rich.py`: heading + one labelled line per item (no duplicate labels), reporter / site
      / paths / responses / WAF line; bold only on our headings and labels (Telegram, Zulip, Slack `*`), a link
      line and a value with a colon are never labels.
- [ ] `scripts/e2e-security-test.py` `waf_step` (real Graylog): 30 blocked events -> low, 10 blocked + 20
      through -> medium with blocked/passed; the context names the reporting host, the site, the responses
      (mapped `http_status`) and 3 paths.

**Manual**

- [ ] A security notification on Zulip / Telegram, phone and desktop: heading bold, labels bold, no sideways
      scroll; the Security page shows the context lines and the WAF result under each incident's figures.

### Field mapping for the built-in detections (v1.35.0)

**Automated**

- [ ] `tests/test_security_fieldmap.py`: with no map the probes are EXACTLY the old ones (same searches
      after an upgrade); validation (unknown key, one field, at most 4, `gl2_*` / non-field names, query length,
      defaults and empty boxes not stored); a broken stored map falls back key by key; the engine counts the
      mapped fields and stores metrics under GIM names (`card:user_name`), queries name the mapped field, the
      machine-account exclusion follows the account field; mapped queries for IDS / WAF / silent / volume /
      success-after-fail / new-source; the detector rows and the AI evidence use the map; `candidates()` picks
      by value shape and name (not `useragent`, `request_id`, GeoIP-derived fields; destination-like last);
      `detect()` on a log4-shaped fake: exact shares, events with none of the fields named by input, no
      sampling when the query matches nothing; API: save (400 on bad, stored only non-defaults, audited),
      the general settings save never writes the map, detection tries the form as sent.
- [ ] `tests/test_security_fieldmap.py` (v1.48.0): an IDS severity stored as text (Graylog refuses a minimum of
      a text field) is read through one query per level; any other refusal is still shown as an error; `-` from
      Graylog (a metric without a value, an address written as `-`) is "no value", not text; every ready format
      passes validation, belongs to its group, and has no word without a field name.
- [ ] `scripts/e2e-security-test.py` `text_severity_step` (real Graylog): of two signatures with the severities
      `high` and `info` only the first is reported; with no severity field the analysis still completes.
- [ ] Security → Settings → Field mapping: *Fill in for a log format…* opens with a click, fills only the boxes of
      its own group, returns to its label, and nothing is stored before *Save field mapping*. A new or changed
      format is first checked in a throwaway Graylog with sample logs of the product.
- [ ] `scripts/e2e-security-test.py` `fieldmap_step` (real Graylog): non-GIM login events are invisible with
      the defaults and found once mapped (bruteforce, spray, success-after-fail via `IpAddress`, metrics under
      GIM names, coverage 65/5), and `detect()` finds `IpAddress` / `TargetUserName` with Graylog's exact
      `count(field)` (with + without = all). 2026-11-22: ALL PASS on 7.2.2 and 6.3.15.

**Manual**

- [ ] Security → Settings → Field mapping: Find fields on each group shows counts and examples; Use fills the
      box (a list field puts it first); Save, Export, Import, Back to defaults; both themes at about 1436 px.

### Rich security notifications (v1.32.1)

**Automated**

- [ ] `tests/test_notify_rich.py` (4): Telegram rich HTML escapes title and body, turns code spans into
      `<code>`, uses only b / i / code, no `<pre>` and no backticks; job notifications keep `<pre>`; incident
      and AI notifications are sent rich, have no indented lines, one block per incident with the entity on
      its own line; the e-mail HTML is paragraphs with escaped code.

**Manual**

- [ ] A real incident notification in Telegram (phone) and e-mail reads as formatted text, not a code block.

### Weekly security summary (v1.32.0)

**Automated**

- [ ] `tests/test_security_digest.py` (6): contents over 7 days (new by severity vs older incidents, top
      detections, open, cases, runs, suppressions matched, risk); health (no run = warning whatever the
      incidents, more failures than good runs = warning); the text (warning title for a week without runs,
      "turned off" stated, counts, our detection names plain, log text cannot start a line); API (cron
      validated, empty box keeps the stored schedule, preview gives the exact text, send, a send failure is a
      502 with the reason, audit); schedule off by default, POSIX day of week, a bad stored cron falls back;
      labels and placeholders in all languages.

**Manual**

- [ ] Security → Settings: Preview shows the text in the notification language; Send now asks first and
      arrives in a real channel; after saving with the switch on, the job `internal-security-digest` exists.

### Suppressions (v1.31.0)

**Added in v1.61.0 (MISP intelligence, what a web scan counts)**

- [ ] `tests/test_misp.py`: no connection while off; a key that can change data is refused and the check changes nothing; the key is not sent when the certificate fingerprint differs (real TLS); paging, limits, events left out by title; a failed, incomplete or sharply smaller download keeps the previous list; settings changed during a sync discard that download; event titles do not go to an external LLM; the look back checks MISP indicators; the key is masked in the settings API.
- [ ] `tests/test_security_incidents.py`: static files do not count, except with parameters or when refused; many ordinary requests are recorded as low, enough violations keep their severity; a failed query leaves the result as before and records the error; a site without a verdict field only leaves out static files.
- [ ] `scripts/e2e-security-test.py`, `waf_step` (real Graylog): the filter for static files really matches. A mistake in a Lucene regular expression finds nothing and reports no error, so it has to be checked on a real Graylog.
- [ ] `scripts/ui-sim-test.py`: test, save and progress of the MISP card; the fingerprint is shown when the certificate is not trusted; button labels stay on one line.
- [ ] Manual: connect a real MISP, compare the number of indicators and look one address up.

**Added in v1.60.0 (rule upkeep, query time, three more looks of the hunt)**

- [ ] `tests/test_security_upkeep.py`: every query of an analysis is timed, also one that fails; runs of earlier versions have no
      time and do not break the average; a 1.59 database gets the new column and keeps its rules; each advice appears when it
      should and not on a rule that is off, new or built in (no match); one answer per incident, and the person's correction
      counts; only the last 30 days; queries shared by several detections are added up once.
- [ ] `tests/test_security_hunt.py`: DNS names are read most asked first, reverse lookups and bare host names are left out; the
      accounts of settings and mail; every look has its text in three languages.
- [ ] `scripts/e2e-security-test.py` `hunt_and_time_step` (real Graylog): the times, and every search of the hunt is answered.
- [ ] `scripts/ui-sim-test.py`: the upkeep panel, its filters, the number opens the incidents, the name opens the rule.
- [ ] Manual: after one analysis the coverage panel shows times; both themes, three languages and 390 px.

**Added in v1.59.0 (jt-ipam assets, Wazuh alerts, known vulnerabilities)**

- [ ] `tests/test_security_wazuh.py`: both switches and the detection are off by default and ask nothing while off; device and
      agent lists are read page by page, a much shorter answer or an error keeps the previous list; a name or address two
      devices share identifies neither; suggestions leave out what the asset list names, and only what is sent is added;
      vulnerability events are applied in order across runs (found, solved, found again), a run that is cut goes on from
      where it stopped; an address outside is not told it has no agent.
- [ ] `tests/test_security_blindspots.py`: 12 searches; devices without logs; important assets without a working agent.
- [ ] `scripts/e2e-security-test.py` `wazuh_step` (real Graylog): alerts per agent and rule, vulnerability events read in parts.
- [ ] `scripts/ui-sim-test.py`: the vulnerability switch is sent; the suggestion list shows 200 rows, its type list is
      opened by a real click, and what is ticked is sent; names are escaped.
- [ ] Manual, with a real jt-ipam: tick Assets, save, Sync now: the numbers match jt-ipam, and the asset list shows types.

**Added in v1.58.0 (service accounts, administrator rights, files, DNS, data sent out)**

- [ ] `tests/test_security_usage.py`: the five detections are off by default; names with `*`, `DOMAIN\\name` and `name@domain`
      match, a name that would match every account is refused; first use of administrator rights learns 14 days, reports an
      account once, remembers 90 days and learns again after a gap of 7 days; amounts are compared per hour whatever the
      window; an account that never opened a file counts as usually 0 once the series is 7 days old, a new DNS client does
      not; traffic between internal addresses is not counted; text bytes and missing bytes are named as the reason.
- [ ] `scripts/e2e-security-test.py` `usage_step` (real Graylog): distinct files, DNS queries and the sum of bytes per
      source and destination; a remote desktop login is found and a network login is not; each incident's query finds its events.
- [ ] `scripts/ui-sim-test.py`: service accounts are sent one per line or comma, a space inside a name is kept; the five
      detections have a name and a hint in the settings.

**Added in v1.57.1 (up to 10,000 own public addresses)**

- [ ] `tests/test_known_benign.py`: 10,000 entries that cannot be merged are saved, written to the configuration file, read
      again unchanged, and compared within a time limit; entry 10,001 is refused; adjacent entries merge without adding an
      address and never wider than one entry may be; the network index answers like reading every network (random sets).
- [ ] The chat note names 50 entries, says how many there are and keeps the suppressions after them; a lookup result names
      its own addresses after the data (`tests/test_ai_136.py`), not for an AI-only login.
- [ ] `tests/test_security_block.py`: 2,000 addresses are checked against 10,000 own addresses within a time limit.
- [ ] `scripts/ui-sim-test.py` "own addresses": a pasted column with tabs, commas and repeats is counted once each, and
      10,000 rows are sent whole.

**Added in v1.57.0 (an entry before any incident)**

- [ ] `test_an_entry_before_any_incident`: the API lists the site's Sigma and correlation rules, takes an entry for any
      of them with no incident, and refuses a condition on a detection that does not count events.
- [ ] `scripts/ui-sim-test.py` "suppressions": the add button opens an empty dialog (real clicks), saving without a
      detection, entity or reason says which one is missing inside the dialog, a refusal is shown there too, and what is
      sent carries no incident; the dialog opened from an incident keeps its own title.

**Automated**

- [ ] `tests/test_security_suppress.py` (7): entity normalization (networks canonical, too-wide networks,
      bad values refused); matching (exact, every detection, every server vs one server, IPv4/IPv6 networks,
      a name never inside a network, expired ignored, log values not trimmed); hits counted; the API
      (validation messages, network canonicalized, close the incident, same entry replaces reason and expiry,
      Sigma detections, delete, audit); the runner drops a suppressed finding before it becomes an incident
      and records the hit; prune keeps live and recently expired entries; UI wiring, escaped confirm, labels
      in all languages.

**Manual**

- [ ] Incidents: the suppress button opens the dialog (detection or every detection, entity editable,
      reason required, expiry, close the incident); after saving the incident is closed and the entry is in
      Suppressions under the table; Run now with the entity still active increases its matches; removing it
      asks first. en / zh-TW / ja, both themes, ~1436 px.

### Unusual message volume (v1.30.0)

**Automated**

- [ ] `tests/test_security_anomaly.py` (10): off by default (no aggregation of all messages unless enabled);
      both fields collected, one failing field does not stop the other; the usual rate counts quiet hours as 0
      and leaves out days the analysis did not run, needs 5 days; a spike against a learned history (metrics,
      query with exclusions, medium at >= 20x); thresholds (5x, min per hour, a 30-minute window scaled to per
      hour, a noisy history inside its spread is not a spike); learning (history < 7 days, a never-seen host);
      one row per hour, last run wins, prune; the runner decides BEFORE recording this run's volume; not mapped
      to ATT&CK; labels in all languages; the AI evidence explains the metrics.
- [ ] `scripts/e2e-security-test.py` (real Graylog): a 600-message burst is counted per host and per category
      by the two real aggregations, the history logic against 10 days of 20/h finds both (30x, medium), and the
      incident's query finds the burst. 2026-11-20: ALL PASS on 7.2.2.

**Manual**

- [ ] Security → Settings: the detection row says the minimum is per hour and that it needs 7 days of history.

### Account logged in from a new source (v1.29.0)

**Automated**

- [ ] `tests/test_security_new_source.py` (4): off by default; pairs collected from two groupings
      (empty values are coverage, machine accounts excluded); learning (account history < 7 days),
      memory (a source unused for 30 days is new again), one finding per account with its new sources,
      severity by external source, a pair seen now is known next run; prune forgets old pairs; T1078
      and labels in all languages.
- [ ] `scripts/e2e-security-test.py` (real Graylog): the two-grouping aggregation returns the seeded
      (account, source, 3) and the history logic flags the account. 2026-11-20: ALL PASS on 7.2.2.

### Security overview (v1.29.0)

**Automated**

- [ ] `tests/test_security_overview.py` (5; plus the CSV export: filters, formula cells neutralized,
      techniques column, audit): the summary (14 local days, per-severity counts, open by
      severity, cases, top detections and techniques, risk top, days clamped to 90); the chart is SVG
      with no inline style (the CSP), one segment per non-zero severity, a title per day, a legend;
      ATT&CK "watched" merges the last 24 hours of runs (a quiet run does not turn a detection into
      no data); i18n keys.

**By hand (each release that touches it)**

- [ ] Security Incidents opens on Overview: tiles (incidents and investigations open their tabs), the
      chart's hover numbers and table view, the three lists. en / zh-TW / ja, both themes, ~1436 px.

### Threat intelligence (v1.28.0)

**Automated**

- [ ] `tests/test_threat_intel.py` (10): feed parsing (comments, junk, CIDR normalized); matching
      (address and network, several feeds, non-addresses); refresh replaces a feed, a failed one
      keeps the previous entries and records the error; an empty or oversized feed is refused and
      only fixed https URLs are fetched; off by default and only selected feeds are used; the risk
      factor x2; the API (settings clamp and filter feeds, refresh refused while off, incidents and
      ranking marked, audits); the AI evidence explains the listing; the scheduler job follows the
      switch and interval; i18n keys.
- [ ] `scripts/upgrade-compat-test.sh`: `sec_ti_entries` and `sec_ti_feeds` are created.

**By hand (each release that touches it)**

- [ ] Assets & risk tab: turn the lists on, Download now (three counts and times), an incident from a
      listed address shows the list tag and a x2 factor. en / zh-TW / ja, both themes, ~1436 px.

### Review fixes (v1.29.0)

**Automated**

- [ ] `tests/test_security_review_fixes.py` (9): an empty settings box keeps the stored value and
      numbers are clamped (retention never 0); scheduled and manual runs share one lock; Run now
      answers before the AI finishes; an unparsable network asset does not break risk; whole-address
      comparison and `:port` in the unverified check; mid-query leading wildcards refused for
      mcp_graylog; an unexpected LLM error leaves a row; confirm dialogs escape user text; the case
      report cannot carry links or HTML (node).

### Behaviour baselines and blind spots (v1.52.0)

**Automated**

- [ ] `tests/test_security_baseline.py`: learning periods, each of the five detections with and without a finding, a
      changed habit is reported once, midnight, travel speed and nearby places, private destinations, proxies, an
      analysis window that is too long, no critical asset, a 1.51 database
- [ ] `tests/test_security_blindspots.py`: the four states of a source, no category anywhere, a failed query, assets by
      name, address and network, rules that failed or were quiet, clocks ahead (a wrong year too), one check at a time, the last result kept
- [ ] `scripts/e2e-security-test.py` (step for baselines and blind spots) on a real Graylog
- [ ] `scripts/ui-sim-test.py`: the blind-spot panel, filter by state, the link to ATT&CK coverage

**Manual**

- [ ] Start a check, watch the progress, compare two sources of the list with a Graylog search
- [ ] Both themes, three languages and 390 px: the panel and the five rows in Settings

### Security analysis after a restart, hover labels (v1.56.1)

- [ ] `pytest tests/test_security_incidents.py -k "restart or registered"`: the next analysis counts from the last run, an overdue
      one starts a minute after the service, and the job is registered even when the last run cannot be read
- [ ] `scripts/ui-sim-test.py`: a tab's hover label follows a change of language
- [ ] Restart the service with an interval of 120 minutes: Security Incidents → "Next run" stays where it was

### Block list for firewalls (v1.56.0)
**Automated**

- [ ] `pytest tests/test_security_block.py`: off by default, a reason and an end time are required, refused addresses (private,
      own, asset, server, public DNS, reader, requester, protected, networks that are too large), an entry ends by itself, an
      address protected later leaves the list, switched off gives the placeholders only, a database error is a 503 and never a
      shorter list, wrong address and reader get 404, the AI only proposes the incident's own address, the secret stays out of
      the access log
- [ ] `scripts/ui-sim-test.py`: a proposal and its number on the tab, the facts in the dialog, a dropdown inside a dialog with a
      real click, approve, take off

**Manual**

- [ ] Make the URL, read it with `curl -k` from an allowed and from another address. Approve an address and read again
- [ ] With a real firewall: the entry arrives, traffic is blocked, and it is gone after "Take off the list"
- [ ] Protect an address that is on the list: it is marked and no longer served
- [ ] Both themes, three languages and 390 px. A read-only account sees the page without buttons that change anything

### AI threat hunt (v1.55.0)
**Automated**

- [ ] `pytest tests/test_security_hunt.py`: what counts as new (upper and lower case are one account), too little history, long
      lists and values of open incidents are counted, one failing search does not end the others, only values of the leads can be
      looked up, unproven parts are marked, message text is not stored, a quiet day asks no model, stop and failure, answers reach
      the next hunt, routes, schedule and briefing
- [ ] `scripts/ui-sim-test.py`: the result, leads and earlier hunts, answer with a reason and undo, a refused start

**Manual, with the real LLM server**

- [ ] Run a hunt on a Graylog with a new account and a new program. Compare every finding with the logs its button opens
- [ ] Stop during the look-ups: the result is still written. Leave the page and come back: the progress is still shown
- [ ] Both themes, three languages and 390 px: the card and the group in Settings

### Correlation rules from a description (v1.54.0)
**Automated**

- [ ] `pytest tests/test_rule_draft.py`: a field that does not exist, a word without a field, a query Graylog refuses, a full-text
      field as the entity and a time window written in seconds all go back to the model; what stays wrong is reported; values
      are only looked up for fields that exist; look-ups and corrections end; stop, failure and token limits; nothing is saved
- [ ] `scripts/ui-sim-test.py`: the panel opens, an example fills the text, close

**Manual, with the real LLM server**

- [ ] One description of each kind: a sequence, an absence, several different values, and one a rule cannot express (a time
      of day). Compare thresholds and minutes with the description, and check that the refusal names what works instead
- [ ] The draft opens in observe mode and is tested at once; the rule list is unchanged until Save
- [ ] Leave the page while a draft is being written and come back: it is still there. Stop keeps the text
- [ ] Without an LLM server the button to write the draft is disabled and the reason is shown
- [ ] Both themes, three languages and 390 px

### Risk ranking without IDS signatures (v1.53.1)
- [ ] `pytest tests/test_security_entity.py -k signatures`: incidents that name an IDS signature are not ranked, and the
      caller still gets them to count.
- [ ] Assets & risk tab on a site with an IDS: only addresses, accounts and hosts are listed; the line under the help text
      says how many signature incidents are open, and "Show them" opens the incident list with that detection selected.
      Without such incidents the line is not shown.
- [ ] `pytest tests/test_security_entity.py -k recurring`: the briefing lists the same detection on the same subject once, with
      its count; the total and "… and N more" still count incidents.

### Look back in the archives (v1.53.0)

**Automated**

- [ ] `tests/test_archive_index.py`: values in fields and in text, IPv6, names, hashes, accounts; the limit on different
      values; a damaged or missing archive is tried again after a day; an index removed or from another version; pauses for
      an export or a full disk; both kinds of look back; what was not read is said; each contact reported once; the API
- [ ] `tests/test_no_outside_connection.py`: a test cannot open a connection to another machine
- [ ] `scripts/e2e-archive-test.sh` step [10]: a seeded connection is found in the archives of both export modes
- [ ] `scripts/ui-sim-test.py`: result, sources of a value, typed values kept, switches

**Manual**

- [ ] Turn the index on at a site with real archives: watch memory and the size of the index, run an export meanwhile
- [ ] Look up an address you know from Graylog and compare the count

### AI looks further, feedback on verdicts, notes about the site (v1.51.0)

**Automated**

- [ ] `tests/test_security_investigate.py`: only listed checks and only values from the evidence, each limit (rounds,
      searches, tokens, time), stop and switch-off between rounds, a failed step, a model that gives no plan, kinds of
      a harmless verdict, feedback and its numbers, filter and export, notes (approval, end date, networks too large),
      a 1.50 database
- [ ] `scripts/e2e-ai-investigate-test.py` on a real Graylog and language model: a break-in with a planted
      instruction in a log message; counts equal Graylog's own, the instruction is not followed, no message text stored
- [ ] `scripts/ui-sim-test.py`: the AI verdicts tab, add, edit and delete a note, the empty note is refused
- [ ] `scripts/ui-sim-test.py`: a long model name stays inside its card at 1440 and 1100 px in three languages (v1.55.1)
- [ ] `tests/test_capture_width.py`: a dashboard wider than 900 px, or with a box that scrolls sideways, is in the
      summary PDF with its right edge; a chart does not make the page wider at each step (v1.55.1)
- [ ] `scripts/ui-tab-width-check.py` against a site with real data: every Security Incidents tab at 1440, 1100 and
      390 px in three languages, nothing reaches past its card

**Manual**

- [ ] Start an analysis with the setting on, watch the progress, press Stop: the verdict uses what was found so far
- [ ] Both themes, three languages and 390 px: the tab, the steps, the feedback form

### View of one source or subject, daily briefing (v1.50.0)

**Automated**

- [ ] `tests/test_security_entity.py`: score by age and status, the record of a day (once, last analysis wins), change
      over 7 days with missing days, timeline order and kinds, letter case, observed findings, briefing text in three
      languages, settings and schedule, a site with more than 1,000 incidents
- [ ] `tests/test_chart_extremes.py`: `entity trend`, `entity spark`: one day, all zero, nothing recorded, 1e15, 390 px
- [ ] `scripts/ui-sim-test.py`: a link with `?entity=` opens the view, unknown name says so, ranking name opens it,
      preview of the daily briefing

**Manual**

- [ ] Both themes, three languages and 390 px: the view with a long host name, the ranking, the settings group
- [ ] A day without an analysis is a gap in the chart, a recorded zero a mark on the baseline
- [ ] Send the briefing to a real channel and open its link

### Correlation rules, observe mode and backtest (v1.49.0)

**Automated**

- [ ] `tests/test_correlation.py`: order, window, gap, count, different values, an absent step, one attack = one
      finding, the matcher compared with trying every combination, the query budget, a step that was cut off,
      times without an offset (a backtest once showed `NaN/NaN/NaN`)
- [ ] `tests/test_correlation_api.py`: rule flow, version conflict (409), rollback, examples can be saved as they
      are, a backtest runs and can be cancelled, observed findings stay out of incidents, notifications and AI
- [ ] `scripts/e2e-security-test.py`: `correlation_step` on a real Graylog: an ordered rule, the wrong order, a
      start without its end, observe mode, a second run that reports nothing again, a backtest over an earlier day
- [ ] `scripts/ui-sim-test.py`: the whole flow with real clicks: example, form/YAML, save, version 2, difference,
      backtest chart, observe panel, delete; the row's buttons do not overlap

**Manual**

- [ ] Both themes, three languages and 390 px: the rule form, the examples, the backtest chart, the observe panel
- [ ] With a backtest open, saving or switching a rule redraws the list and the panel stays open

### Sigma rules (v1.27.0)

**Automated**

- [ ] `tests/test_sigma_regex.py` (v1.45.0): the PCRE of `|re` becomes a Lucene expression with the same
      meaning (compared with Python on the same texts): `\d \w \s`, lazy quantifiers, `(?i)`, `^a|b$`, an empty
      alternative; the characters that are operators only in Lucene are escaped; look-ahead, `\b`, back
      references and possessive quantifiers are refused. An expression too large for OpenSearch (which gives
      no error for it and finds nothing) has its gaps widened, so it matches everything the rule matches and
      possibly more; the rule list, the preview and the rule library say so. Inside a NOT it is refused (v1.48.0)
- [ ] The converted queries of a whole SigmaHQ package go through OpenSearch's `_validate/query?explain=true`
      on a TEST cluster with the fields mapped: none invalid, none `MatchNoDocsQuery`. Repeat after a change
      in `sigma.py` or `sigma_regex.py`, and raise `CONVERTER` when a rule now gives another query
- [ ] After an upgrade with another `CONVERTER` the stored rules are converted again once: none is switched
      off or on by it, a rule that is refused now keeps its earlier query (`tests/test_sigma_library.py`)
- [ ] `tests/test_security_sigma.py`: conversion of every supported shape (NOT kept as NOT inside an OR,
      `|re` anchoring, literal `\*` and `<>=` escaped) (equality as a
      phrase, lists, `all`, startswith wildcard, contains/endswith/leading-wildcard as regex,
      Lucene escaping, literal `\*`, null/exists, numeric comparisons, `re`, keywords, list of maps,
      and/not, `1 of`, `all of them`, parentheses, condition lists); `message` searched as a
      phrase and `short_message` mapped to it, regex refused there; the field map; 16 refusals each
      with its reason (expand, fieldref, modifiers that do not go together, look-ahead in a regex, aggregation, near, unknown selection, no match,
      unclosed parenthesis, inner keyword wildcard, non-numeric gt, empty selection, no condition,
      no title, no detection, two documents, bad YAML) and the size cap; level, id and ATT&CK tags;
      the engine (per group, threshold, empty group, a failing rule recorded, the global exclusion);
      DB rules and results; the notification uses the rule title and techniques; the API (preview,
      add, enable, the cap, a field map that reconverts, test, delete, audits); a rule's incident
      shows its title and techniques; the page escapes rules (node); i18n keys.
- [ ] `scripts/e2e-security-test.py` (real Graylog): a converted rule with a phrase, a contains
      regex, a startswith wildcard and NOT endswith counts exactly 15 per host on 3 hosts (45);
      `short_message|contains` matches the 61 messages. 2026-11-20: ALL PASS on 7.2.2 and 6.3.15.
- [ ] `scripts/upgrade-compat-test.sh`: `sec_sigma_rules` is created on an upgraded DB.

**By hand (each release that touches it)**

- [ ] Sigma tab: paste a refused rule (reason shown, translated), paste a good rule (Convert shows
      the query and ATT&CK chips), save (disabled), enable, Test 24 h, field map save reconverts;
      an incident from a rule shows its title. en / zh-TW / ja, both themes, ~1436 px.

### SigmaHQ rule library (v1.33.0)

**Automated**

- [ ] `tests/test_sigma_library.py` (9): a release zip read in memory (`rules*/…/*.yml` only, duplicate ids and
      files without an id skipped, a rule that does not convert kept with its reason, fields after the field map,
      keywords → `message`), size limits (zip, expanded size, not a zip, no rules); only https GitHub hosts;
      refresh: download, then "current" without downloading, a redirect to another host refused and the library
      kept with the error; rules added from the library follow a new release (enabled / group by / threshold
      kept, disabled when it no longer converts, auto update off leaves it), a pasted rule with the same id is
      never replaced; API (off by default, refresh refused while off, unknown package, filters: convertible /
      fields in Graylog / log source / level / text, add = disabled + `origin=library`, already added, field map
      reconverts the library, audits); schedule off by default; page wiring and i18n.
- [ ] `scripts/e2e-security-test.py` `sigma_library_step` (real Graylog, GitHub stand-in): the package is stored,
      Graylog's field list is read from `/api/system/fields`, a rule on a field Graylog never saw is marked, and
      the library entry's query counts 45 like the pasted rule. 2026-11-20: ALL PASS on 7.2.2 and 6.3.15.
- [ ] `scripts/upgrade-compat-test.sh`: `sec_sigma_library`, `sec_sigma_library_meta` and `sec_sigma_rules.origin`
      exist after an upgrade.

**By hand (each release that touches it)**

- [ ] Sigma tab: Download settings (on, package), Check now downloads (release, counts, Graylog fields shown),
      filters, a missing field struck through, Add / Add selected (rules appear disabled in Sigma rules with a
      SigmaHQ link), Download again. en / zh-TW / ja, both themes, ~1436 px.

### Log source went silent (v1.26.0)

**Automated**

- [ ] `tests/test_security_silent.py` (6): off by default; two windows (baseline ends where the
      recent one starts), the global exclusion applies; still sending / under min_count / empty
      are not silent; min_count configurable; a truncated recent list reports nothing and says
      why; a failed query is recorded; ATT&CK T1685 (T1562 before v19) and labels in all languages.
- [ ] `scripts/e2e-security-test.py` (real Graylog): a host whose 60 messages are 3 h old is silent
      with baseline 60, a host still sending is not. 2026-11-20: ALL PASS on 7.2.2 and 6.3.15.

### Assets and risk ranking (v1.25.0)

**Automated**

- [ ] `tests/test_security_risk.py` (24): asset values validated and normalized (addresses,
      networks, case-insensitive hosts/accounts, markup refused); matching (exact address over
      networks, narrowest network, v6 never in a v4 network, accounts case-insensitive); the score
      and its explanation (severity, external, asset criticality, AI verdict; closed incidents do
      not count; order); assets in the DB (upsert by kind+value, unknown id, delete); the API
      validates, refuses editing into another asset (409), marks incidents, ranks, imports lines
      with per-line errors, audits; AI evidence and the chat's ranking tool know the asset; the page
      escapes asset names and criticality (node); i18n keys.
- [ ] `scripts/upgrade-compat-test.sh`: `sec_assets` is created on an upgraded DB.

**By hand (each release that touches it)**

- [ ] Assets & risk tab: add, edit, delete and import assets; an incident on an asset shows the
      tag; the ranking's window select; a score opens into its incidents and factors. en / zh-TW /
      ja, both themes, ~1436 px.

### Investigations / cases (v1.24.0)

**Automated**

- [ ] `tests/test_security_cases.py` (8): case lifecycle and the append-only timeline (created,
      incident added/removed, status/assignee/conclusion changes, notes; duplicates and unknown
      incidents ignored; reopening clears closed_at; unknown case = None); fields outside the
      whitelist are ignored; retention keeps incidents that are in a case; the chat tools read
      cases; the API validates (title, severity, status, empty note, no incidents), 404s, lists
      the case on its incidents, and audits every change with the signed-in user; the case dialog
      escapes titles, notes, entities and refuses a non-http Graylog link (node); the Markdown
      report escapes free text, code-spans log values and survives a backtick; i18n keys.
- [ ] `scripts/upgrade-compat-test.sh`: the three new tables are created on an upgraded DB.

**By hand (each release that touches it)**

- [ ] Security Incidents page: Case button on an incident → new case → the dialog: edit title,
      status, severity, assignee, description, conclusion, Save; add a note; remove an incident;
      Download report; the incident row shows the case badge; the Investigations tab lists and
      filters cases. en / zh-TW / ja, both themes, ~1436 px.

### MITRE ATT&CK mapping (v1.23.0)

**Automated**

- [ ] `tests/test_security_logins.py` (1.63.0): failed logins followed by a success, judged by account and order: guessed,
      usual, several accounts, mixed, other accounts, accounts not named, list cut off, all successes first (dropped),
      a failing query (the incident stays as before); the notification in three languages: failed logins, accounts,
      explanation, no "attacker" for an inside address; names from logs are escaped.
- [ ] `tests/test_security_logins.py` (1.63.1): one login recorded as a failure and a success is `paired` (low inside, high
      outside), also when the time window cuts a login in two, and hides no guess, spray or old password next to it; an
      incident from before 1.63.1 is corrected once and gets no daily reminder, a judged guess is never lowered, a later
      guess is raised and sent.
- [ ] `tests/test_security_context.py` (1.63.0): new incidents get their names first; earlier names are kept.
- [ ] `tests/test_security_inside.py` (1.64.0): an IDS alert from the site's own public address: inside hosts, programs (file
      name only) and the target's name; the alert's port first, another port labelled; several targets told apart; other
      findings, a site without own addresses and an inside target cost nothing; a failed query is noted; at most five per
      run, new ones first; missing fields are not searched; a later run keeps the result for the same target only; not
      offered as a suppression condition; three languages. `scripts/e2e-security-test.py` does it on a real Graylog,
      `scripts/ui-sim-test.py` checks the incident list.
- [ ] `scripts/e2e-security-test.py`: against a real Graylog an old password next to ordinary use is low, an account
      that gets in after six failures is high, and the outside address names its account.
- [ ] `scripts/ui-sim-test.py`: a login incident shows both account lists and the explanation, names as text.
- [ ] `tests/test_security_attack.py` (1.62.1): the web scanner detection maps to T1595.003 (many different paths), not
      T1595.002; the name exists in all three languages; an incident recorded by an older version shows it too.
- [ ] `tests/test_security_attack.py` (19): every detection maps to known techniques and tactics;
      MITRE URL paths; IDS signatures by keyword (scan, exploit, web attack, malware/C2, DoS,
      brute force; INFO/POLICY map to nothing); coverage states (watched, no data, query error,
      turned off, not run yet, IDS signatures only; a technique takes the best of its own detections,
      signature-only when only the IDS sees it; tactic order kept);
      the notification line carries the ids; AI evidence and the chat's incident tool carry them;
      the incidents API and `/api/security/attack`; the page's chips are escaped and link only to
      attack.mitre.org (node); i18n keys in all three languages.

**By hand (each release that touches it)**

- [ ] Security Incidents page: technique chips under the detection name open MITRE's page; the
      ATT&CK button shows the tactic table with states matching the Coverage table. en / zh-TW /
      ja, both themes, ~1436 px.

### Security pages and Sigma select-all (v1.36.1)

- [ ] `tests/test_sigma_library.py`: `ids_only=1` returns only addable ids; `/api/security/sigma-bulk` enables up to `sigma_max_rules` and reports the rest as `cap`, disables, refuses a non-boolean. `tests/test_security_attack.py`: every tactic / technique in `attack.py` has en (= MITRE), zh-TW and ja names. `tests/test_phone_layout.py`: untranslated text hidden until `.i18n-ready`, shown after 1.2 s anyway.
- [ ] By hand (~1436 px, both themes, 390 px): incidents list columns aligned, icon buttons one size, verdict dot, dates on two lines; overview chart about 210 px high, tiles one height and left-aligned; ATT&CK matrix in Chinese with English under it, states in one column; Settings / Coverage / ATT&CK each collapse from their own button and the bar button shows pressed; Sigma library: header box selects the page, "select all N matching", add in batches; Sigma rules: select all, enable / disable, cap message; no English flash when moving between pages.

### AI chat: statistics, paging, budgets, loops, several LLMs, preview (v1.36.0)

**Automated**

- [ ] `tests/test_ai_136.py` (33): loop guards (an exact repeat and a reworded sentence in the
      reasoning are caught; tables, HTML and lists of hosts are not; a looping answer is cut to its
      first copy; the same call whatever the key order); kept results (a big result becomes valid
      JSON within the budget with a summary of every column; `read_result` where / contains / sort /
      group / fields; text in pages; another user cannot read it; expiry); `aggregate` (the Graylog
      request, the hidden count(field) probes, first/last seen as ISO times, time buckets made coarser,
      more than 10,000 rows refused, a missing metric field noted); `summarize_messages` (pages of 500,
      patterns merged when they differ in one word); paging past Graylog's 10,000 window refused; model
      profile (llama.cpp `/props`, `/v1/models`, the setting wins, unknown assumed); a small context
      gets the core tools only and smaller results; repeated tool calls not run again; a reasoning
      loop stopped and asked again once, twice = stopped; history keeps the newest turns with their
      queries and lists older questions; a single-server config becomes the first server and is
      written back; limits site / server / user; pins capped at 5, listed first, kept by the prune;
      messages converted to the Claude shape (Claude's own turn unchanged, tool results in one user
      message); Claude request choices (no temperature, adaptive thinking, `tool_choice: none`,
      effort, JSON schema, fallback only on the Claude API); a full tool round through the real
      `anthropic` SDK against a mock transport (request headers and body, thinking blocks sent back
      with their signature); private keys never reach an OpenAI-compatible server; several servers
      saved (Claude needs allow_external, keys kept when masked, follow a rename, dropped on a new
      URL, duplicate names refused, legacy fields written back); unknown LLM refused in the chat; pin
      409 at 6; the preview's sandbox CSP, `X-Frame-Options: SAMEORIGIN` on the preview only, Chart.js
      inlined, Mermaid strict and its text cannot close the script, download, another user's message
      404; the bundled Mermaid matches its manifest.

**By hand (each release that touches it)**

- [ ] Against a throwaway Graylog with a real model: a breakdown question uses `aggregate`
      (numbers match Graylog), "what kinds of messages" uses `summarize_messages`, "make an HTML
      dashboard" gives a page whose Preview renders its charts; in the preview, `document.cookie`,
      `fetch('/api/...')` and `parent.document` are all refused (headless Chromium). The progress
      line shows the model and its context.
- [ ] Settings → LLM servers: add a Claude API server (allow_external required), test, set the
      default, rename (the key follows); the chat's server picker switches per question.
- [ ] Conversation list: fold it, fold a group, pin up to 5 (the 6th is refused); the thinking switch
      under the box folds or shows the thinking. Preview pane beside / wide / new tab / download.
      en / zh-TW / ja, both themes, ~1436 px, and with the preview open the box's buttons do not
      overlap.
- [ ] While a lookup runs, its own timer counts beside the answer's; each finished lookup stays
      listed with its time and result; the query list under the answer shows each lookup's time.

**Added 2026-11-27 (still 1.36.0)**

- [ ] `tests/test_ai_136.py` +7: a stopped, unanswered question is marked for the model (and not once it
      is answered); `stopped_at` stored for questions only; the dashboard follows the page theme (light /
      dark colours in the prompt, unknown = light, the page sends `getTheme()`); the reply may use a quarter
      of the reported context (262,144 -> 65,536; unknown -> 8,192); `preview_blocks(partial=True)` counts
      a block still being written; the live preview serves only the owner's running answer (sandbox CSP,
      `no-store`, 404 for another user or once done); folding, live preview, splitter and the stopped label
      on the page. `tests/test_ai.py::test_stop_ends_an_answer_left_running` also checks `stopped_at`.
- [ ] By hand: Stop a question while the model thinks -> the question shows "Stopped" (also after reopening
      the conversation); a code block over 15 lines starts folded with "Expand (N lines)"; asking for a
      dashboard opens the preview by itself while the page is written and keeps it current, the stored
      page replaces it when the answer is done, closing the pane keeps it closed for that answer; in the
      light theme the new dashboard is light; drag the pane's left edge (width kept, double-click resets);
      the finished-lookups list lines up in columns; the LLM server card fields line up at ~1436 and ~1180 px.
- [ ] `tests/test_ai_136.py` (also): Markdown preview escaped (no script, no javascript: link), table / list /
      mermaid rendered, theme light / dark, `.md` download; the conversation list's `more` / `limit` (pinned not
      counted, capped at 1000). By hand: a finished dashboard opens in the pane when the stream ends normally AND
      when it is cut (headless check routes `/api/ai/chat` to a stream with and without `done`); the preview
      header is as tall as the conversation's; your bubble is dark with white text; the suggestions are tinted;
      "Show older conversations" adds 50; login page: the note is a reminder box and both controls are 34 px.

### AI chat: long streamed answers (v1.38.2)

- [ ] `tests/test_ai.py::test_a_long_streamed_answer_is_not_cut_by_the_envelope_bytes`: a stream bigger than 4 MB on the wire (the measured 234-byte envelope per chunk) whose text is small comes back whole; it fails with the old byte limit. `test_streamed_text_and_runaway_bytes_are_still_capped`: too much kept text, and a server sending chunks with no text, both still stop with "LLM response too large".
- [ ] Real model: ask for an HTML dashboard in a conversation that already holds two answers; the answer is stored and the preview opens (no "LLM response too large").
- [ ] `tests/test_ai.py::test_a_queued_request_is_reported_although_the_server_sends_an_empty_chunk`: an empty first chunk plus keep-alive lines, then silence, still shows the waiting notice and clears it at the first text; it fails with the old "any chunk" rule.
- [ ] Real model: while another client holds the model server's only slot, ask a question; after 60 s the progress line reads "Waiting in line for the model server", and turns back to the step once the answer starts.
- [ ] AI chat list: the fold button beside New chat has a border, the same height as New chat, in both themes, unfolded and folded.
- [ ] AI chat bar: the model name chip shows `qwen3.8-flash-next-iq3_s` whole (q, p, _ tails and f, l tops not cut) in both themes; a long name still ends in an ellipsis.

### AI chat: finding fields, empty results, second UI pass (v1.38.2)

- [ ] `tests/test_ai_zero_hint.py` (21): a fake Graylog that behaves as measured on log4 (message/source analysed, every
      other string field a keyword matched whole and case included, a bare word looked up in every field). An empty
      `message:blocked` comes back with `action:Blocked` and its count; `app:adguardhome` with `app:AdGuardHome`; an
      unknown field with similar names; a value the field never holds with its real values; part of a value with the
      whole values; an innocent condition is not blamed; probes stay within the budget. `find_fields` lists the fields,
      exact value counts of state-like fields, and where a word is (equal / contains / text).
- [ ] Live, read-only, one hour on log4: `find_fields query=source:dns-01 word=blocked` names `action:Blocked` with
      its count; the zero-result check of `source:dns-01 AND message:blocked` gives the same try query.
- [ ] Real model: ask "AdGuard 今天擋了哪些網站" on a site where the state is a field value; the answer uses the
      field and value find_fields returned, never "no blocked records" after an empty `message:` query.
- [ ] /security risk ranking: each row has Incidents (opens the incident list filtered to it) and Open in Graylog
      (`field:"value"` over the span of its incidents); the incident count is a link (`tests/test_security_risk.py`).
- [ ] Sigma installed rules: filters (search, source, level, state incl. fields missing) and pages of 100; the library's
      source menu shows installed/total; adding stays on the library; the package bar and download-settings cards.
- [ ] Graylog dashboard from an answer: every widget carries the chosen range (`tests/test_ai_137.py`); in Graylog the
      widget editor shows that range, not "5 minutes ago".
- [ ] Look at 1436 px and 390 px, both themes: /security status card (header line + three tiles), Settings /
      Coverage / ATT&CK open one at a time with a drop-down, grouped analysis settings, Operation Audit tabs share one
      layout, dashboard sizing tiles, AI chat bar chips, AI settings fold strips light up whole.

### Security Incidents: status strip and Sigma tabs (v1.38.2)

- [ ] `tests/test_security_ui_strip.py` (5): the strip has five labelled items and no "·" separator, the run note is escaped, the time zone is set apart, open high > 0 is red and clickable; the number filters the list to open / high / 24 h; Sigma rules and the SigmaHQ library are two tabs (tablist, aria-controls, remembered, arrow keys) and adding library rules switches to the rules tab; no text says the rules card is "above"; the Enabled cell is a one-line switch.
- [ ] /security at about 1436 px and 390 px, both themes, zh-TW / en / ja: the status strip reads as one row of labelled items with the actions at the right (no divider at the start of any line, also when the strip wraps at about 1150 px; two columns at phone width); clicking the open-high number shows the incident list filtered to open, high, last 24 hours.
- [ ] /security → Sigma rules: the two tabs show their counts; switching shows one card at a time; reload keeps the tab; Left/Right/Home/End move between tabs; the header buttons (Field map, Add rule, Download settings, Check now) still work; at about 1150 px and 1436 px no Enabled label or Test button wraps.

### Settings changed by someone else meanwhile (v1.45.0)

Automated: `tests/test_settings_rev.py` (also fails when a new settings form is not covered).

- [ ] Open the same settings form in two browsers with two accounts. Save in the first, then change something and save in the second: a dialog names the first account and the time; nothing is saved yet
- [ ] Cancel: the typed values stay on screen and the stored settings are the first account's
- [ ] Replace: saved, and `settings_overwritten` is in the operation log
- [ ] Saving twice in a row from one browser asks nothing; saving another form asks nothing
- [ ] AI settings: with the panel open, add an LLM card, let an answer finish (the status reloads), save: no question unless somebody else saved

### AI chat: what can be done with an answer, shift handover (v1.45.0)

- [ ] `tests/test_ai_followup.py`: the block list leaves own and internal networks out, takes only values of the answer, four formats; a comparison shifts both ends and draws no conclusion when Graylog held nothing then; a message goes to the picked channels only; another user's answer is 404 everywhere; a handover reads only the user's own conversations, keeps every question, drops figures they do not hold, stores nothing when cut off, and keeps jt-ipam data from an external LLM
- [ ] Live: "More actions" under an answer opens each of the four dialogs; with nothing to offer, the dialog says why instead of an empty list
- [ ] Block list: save and open all four formats; pasted into the CLI of a test FortiGate, the script makes address objects and groups only
- [ ] Saved search: asks for the Graylog sign-in first; "Open in Graylog" shows the same query, streams and time range as the answer
- [ ] Send to colleagues: the text that arrives equals the preview, the note stands before the question, a case adds its link
- [ ] Compare: a grouped search against the week before gives the numbers Graylog gives for that period
- [ ] Shift handover: closing the window while it is written still leaves it in the list of conversations; a second start says one is being written

### Messages without an input, and follow-ups in a small context (v1.45.0)
- [ ] `tests/test_aggregate_by_input.py`: a figure grouped by `gl2_source_input` that Graylog refuses is asked
  again (a total by `source`, a breakdown with `_exists_:gl2_source_input` and a note), any other error is passed
  on, and no code sends such a request on its own.
- [ ] Live: put a few messages without `gl2_source_input` in an index (what Bulk import leaves), ask the AI chat to
  count them, and compare the period with the day before: figures, no HTTP 400.
- [ ] `tests/test_ai_compact.py::test_a_small_context_still_searches_for_a_follow_up` (16,000 and 32,000 tokens) and
  `::test_the_newest_pair_is_kept_whatever_the_room`.

### AI chat: compressing long chats (v1.45.0)

- [ ] `tests/test_ai_compact.py`: off by default; a chat that fits makes no extra request; the newest turns stay word for word; the next question does not summarise again; figures the chat does not have are dropped; a failure, a spent limit or Stop stores nothing; jt-ipam data is not passed on; the number of requests is bounded; an old database gets the columns.
- [ ] Live, setting on, a chat longer than a quarter of the context: "Summarizing the earlier part" shows, then the answer; the line in the chat opens and shows the summary; a question about an early finding is answered; the next question starts without a summary; after a reload the line is still there. Light and dark, phone width, three languages.
- [ ] Setting off: the same chat makes no extra request and shows no line unless a summary was stored before.

### Investigations: evidence saved from AI chat (v1.38.2)

- [ ] `tests/test_case_evidence.py` (12): a saved conversation becomes items (conversation, each html / mermaid block, queries, one log item per query that worked, runs of one query whose ranges overlap joined into one, a manifest); the conversation copy points to big blocks instead of holding them; collection uses the signed-in user's session; not signed in = log items failed with the reason; summary PDFs of that conversation (by that user) are copied and verified, and survive the report file's deletion; messages saved as `.json.gz` with the per-query cap and the total cap (rest skipped), sha256, 0600 files in a 0700 folder, manifest; log text never in the DB rows, audit, notes or logs; a failing query leaves no half file; interrupted items read as interrupted; preview sandboxed (CSP + SAMEORIGIN); a stored file name is never a path; the table is added to an old database and never pruned; `case-evidence/` and `jt-library/` are git-ignored before upgrade git steps; the page (node) renders the conversation inert (`<script>`, `javascript:` links) and an old AI note as Markdown; the Markdown report lists the evidence.
- [ ] `GL_URL=… GL_PASS=… GELF_PORT=… PYTHONPATH=<repo> python3 scripts/e2e-case-evidence-test.py` against a throwaway stack prints RESULT: ALL PASS (each query's file = Graylog's count, no duplicates, only matching messages, sha256, manifest, per-query cap exact, audited, file modes).
- [ ] On .36 at about 1436 px, both themes, zh-TW / en / ja: save a conversation with a dashboard as an investigation; the case dialog lists the evidence; each item opens on click (rendered conversation, sandboxed dashboard, queries with 在 Graylog 開啟, log item with counts and SHA-256, download works); the list shows Collecting… until the messages are saved.


- [ ] Mermaid diagrams (`tests/test_ai_137.py`, headless Chromium): the demo's real timeline with times inside events and a flowchart with unquoted punctuation are drawn and marked repaired; a correct diagram is drawn as written with no note; an unrepairable one shows no "Syntax error in text" picture but the failure box in the reader's language with the reason and the source, and a good diagram beside it still draws. `tests/test_ai.py::test_a_diagram_the_preview_cannot_draw_is_sent_back_to_the_model_once` (node): only from the page's own preview frame, newest answer only, once per diagram, not while live, never for the answer to a fix request.
- [ ] Flowchart labels wrap under display scaling (`tests/test_ai_137.py::test_a_long_label_wraps_under_display_scaling`, Chromium launched with `--force-device-scale-factor` 1, 1.333 and 1.5): every label's text fits its box (width and height). Without the wrap rule in `_MERMAID_STYLE` it fails at 1.333 (a 563 px label in a 200 px box). Playwright's `deviceScaleFactor` emulation does not reproduce it; the launch flag does.
  Includes the accounts video's two labels with a query token (`event_category:authentication …`): without `overflow-wrap:anywhere` they measure 218 px in a 217 px box.
- [ ] An HTML dashboard the AI writes looks like jt-glogarch in the page's theme (`tests/test_ai_136.py::test_the_dashboard_uses_the_look_of_jt_glogarch` pins the UI's own colours, radius and font in the prompt). By hand: ask for a dashboard in light and in dark and compare it with a jt-glogarch page: same background, white (dark) cards with a hairline border and 10 px corners, state colours as tinted pills, no gradients or thick coloured borders.
- [ ] A step that found nothing (count or rows 0, word not found) has a dashed card and a "No data" tag (`tests/test_case_evidence_full.py::test_a_step_that_found_nothing_says_so` runs the page's own rule in node); an older step without a count looks as before. By hand: open the queries of an answer with such a step, both themes.
- [ ] A Graylog's limits are learnt before the first query (`tests/test_ai_limits.py`, 9): a Graylog whose field list is over 2,048 fields gets every bare word or phrase searched in `message` from the first search (field-scoped terms, `*` and empty left alone), a small one keeps bare words searching every field, the list is read once per server, a field-limit refusal the list did not predict is retried once scoped and remembered, a failed step shows the query it really sent, the link opens the rewritten search, and the model's system prompt states the limits (bare words, the message-reading tools' hours, 31 days for counts). By hand on a site over the limit: ask about a host over 7 days and check no step fails with "field expansion for [*]".
- [ ] Small layout checks (`tests/test_table_sort_whole_list.py::test_small_layout_fixes_of_2026_12_01`, `::test_log_lines_take_their_colour_from_their_own_level`): Content Packs list has an outer frame; System Logs is readable in both themes, an `[info]` line with an `error=` field is not red, Refresh / Clear are as tall as the line-count list; the dashboard Notifications card lists channels with logos and the same space above and below.
- [ ] Identities, more: a name not in the directory is found by a live lookup (cached an hour); an AI chat only account's widening uses only its own lookups; People card: confirm "Jason Cheng ↔ jason" (then a search on either covers both), reject a pair, add/delete a person; an account incident shows the person tag and the notification a Person line. Internal DNS domains make host names internal; a jt-ipam-known host reachable from the internet shows the warning tag and ports; jt-ipam customer/section filters narrow the internal subnets. Dashboard: four health cards (last archive, ratio, jobs 24 h with failures red, integrity). Sigma: `logsource:product:windows = <query>` scopes a rule, no line = unchanged (`tests/test_identity.py`, `tests/test_ipam.py`, `tests/test_security_sigma.py`).
- [ ] Prompt ideas: the User trail group (4 ideas) shows in en / zh-TW / ja between Security investigation and Operations; a click puts the text in the box; the timeline dashboard idea renders a vertical timeline in the preview pane (`tests/test_ai.py::test_every_prompt_idea_has_its_text_in_every_language`).
- [ ] `scripts/ui-sim-test.py` step 9 on a live site: the newest AI conversation shows the scheduled-question, false-positive and alert buttons and each dialog opens without a JS error (looked at only, nothing created). The one-off report range is set through the date picker's `.value` (the native input is hidden since 1.38), and waits poll with `evaluate` (the page's CSP refuses `wait_for_function` strings). The import dialog's capacity estimate answers `pending` without a target login (`tests/test_archive_ids_endpoint.py`).
- [ ] AI chat network graph with ip= follows the chain six hops through connections that were not refused, only NEW connections after a host was reached (not its habitual ones of the seven days before), with ports per hop and red = blocked or failed logins (`tests/test_ai_graphs.py`; on the demo data: attacker -> app-02 -> db-01 -> nas-01 -> dc-01 -> fs-02 -> outside, backups/DNS/browsing excluded).
- [ ] The network graph takes the chat's full width; a six-hop chain opens whole and readable (no fit click), a small graph stays centered at full size; screenshot both at the recorder's size (1920x1080 CSS, scale 1.333) (`tests/test_ai_graphs.py` pins the CSS width, the long-chain column width and the open-whole rule).
- [ ] A summary PDF table wider than its card fits the page (`tests/test_report_table_fit.py`: real Chromium at the print width, six and seven columns with long field names fit after `FIT_TABLES_JS`, a table that fits keeps its classes); on a real summary PDF, read the pages with wide tables: nothing past the card's right edge, headers break only after `_` `(` `.`.
- [ ] A long flowchart with subgraphs in a summary PDF fills each page down to about one row of boxes (`tests/test_summary_pdf_layout.py::test_a_subgraph_frame_is_not_one_uncuttable_block` and `test_the_flowchart_really_cuts_inside_a_subgraph`, real Chromium + Mermaid: no piece taller than `PIECE_H`); on a real summary PDF, read every page of the flowchart: no page ends with a blank area taller than one row, unless the next box itself is that tall (a decision diamond).
- [ ] A flowchart subgraph title stays on one line inside its frame at display scale 1, 1.333 and 1.5, also when it is wider than the subgraph's boxes (`tests/test_ai_137.py::test_a_subgraph_title_stays_on_one_line_inside_its_frame`).
- [ ] The PDF footer title ends before the time and is cut with "…" when long (`tests/test_report_footer.py`); on a real English summary PDF with a long title, read the footer.
- [ ] A dashboard table is one picture in the summary PDF, never its cells; no two pictures overlap; a label beside its value card stays with it (`tests/test_summary_pdf_layout.py`, real Chromium); on a real summary PDF of a dashboard with a comparison table in a big card, no page of label-less cells and no table shown twice.
- [ ] `aggregate` leaves out min/max/sum/avg/stddev/percentile on a text field and says why; a Graylog type refusal drops that metric and asks again; date min/max read as times (`tests/test_ai_field_types.py`); against a real Graylog, `max:<keyword field>` with other metrics returns the others.
- [ ] A message list of more than six columns puts its long fields on a line under each record; short values (time, address, method) never split, headers break at `_` / camelCase (`tests/test_report_table_fit.py`, real Chromium); read the message list pages of a real summary PDF.
- [ ] The summary's check-before-use line never lists half of an address that ends a sentence (`198.51.100.200.` is not the number 198.51; `tests/test_ai_137.py`).
- [ ] The Jason Tools library ships exactly the owner-approved packs, now with BIND DNS and UCS domain controller (`tests/test_packs.py`, `tests/test_contentpack_guard.py`); each new pack's download guide carries its BIND/UCS side settings (`contrib` build: `test_bind_pack.py` / `test_ucs_pack.py` / all-packs isolation on a throwaway Graylog 7.1 and 7.2).
- [ ] A UI string that names the same placeholder twice is filled with `replaceAll` (`tests/test_i18n_repeated_placeholders.py`; `.replace` fills only the first).
- [ ] AI chat alert grouped by a field is created in a REAL Graylog: `scripts/e2e-ai-dashboard-test.py` alert step (created disabled, key field defined in field_spec, grouped, removed). Unit tests only see our own JSON; this step is what catches Graylog refusing it (the 1.39.0 shape fails it with Graylog's 400).
- [ ] A Mermaid label holding an e-mail address or URL is drawn as written, not as "Unsupported markdown: link"; the list and link fixes go in one drawing and a turned drawing starts from the fixed source (`tests/test_ai_graphs.py`; checked in headless Chromium with the bundled Mermaid 11.4.1).
- [ ] AI chat reply with only the follow-up block, or a loop stop with no text: treated as empty and asked again within the same cap; a looping answer that has text is kept, not retried (`tests/test_ai.py`).
- [ ] AI chat empty reply: asked again at most `MAX_EMPTY_RETRIES` (3) times with an `empty_retry` progress event each time, a recovered answer kept, the error names the retries (`tests/test_ai.py`); a too-wide flowchart in the preview pane is drawn the other way when that is narrower (`tests/test_ai_graphs.py`); no i18n key twice in a language block (`tests/test_i18n_unique_keys.py`).
- [ ] Operation audit names what was created and removed between two cache refreshes (`tests/test_audit_names.py`): a Graylog 7 create (`{"entity": {...}}`) shows its title; a delete of a stream or dashboard made seconds earlier shows that title in the list and the sensitive-operation notification, not `stream:6b27dc4a...`; two creates of the same kind in that second leave the id; stored rows are named at start; lists are read past 100.
- [ ] Operation audit: a refresh really replaces the resource-name cache (targets show names, not ids); a user change names the account and lists roles/permissions added and removed and changed fields against the last known state, then remembers the new state (`tests/test_audit_user_change.py`). E-mail notifications: label rows in one table, the jt-glogarch link in words, a URL from a log never a link; UTC times written with a space are localized (`tests/test_notify_rich.py`).
- [ ] AI chat scheduled questions: a cron must fire and at most hourly; name, question, server, LLM and e-mail addresses are checked; a run answers as the server's own connection into a new conversation of the owner, stores the result (ok / failed with the reason / skipped while AI chat is off), e-mails the summary PDF and notifies only when chosen; the scheduler registers only enabled schedules while AI chat is on; routes are audited and AI-chat-only accounts cannot reach them (`tests/test_ai_scheduled.py`). Live: one real run on the demo stack, its conversation, PDF and notification.
- [ ] AI chat alert from a search: the button lists each distinct search of the answer once with every field it was grouped by; the definition counts with `type: count` (measured 7.2.2), wrapped then flat once (Graylog 6), disabled when not ticked; created only with the user's Graylog session (403 `need_signin` otherwise), audited, and AI-chat-only accounts cannot reach it (`tests/test_ai_alert.py`). On a throwaway Graylog: create from a real answer, read the definition back (query, streams, condition, range, state), delete it.
- [ ] AI chat false positive: the button under an answer lists only the open incidents of that server whose entity the answer names (not jason2 for jason, not closed ones) and the other addresses; each tick goes through the suppression API, closes the incident when asked, and AI-chat-only accounts cannot reach it (`tests/test_ai_false_positive.py`).
- [ ] Summary PDF: a 60-event timeline starts under its title and breaks between events; a dashboard with a long event list shows it in one flowing card at readable size, not one card per row; sections follow one another (dashboard reports keep a page each), a wide left-to-right flowchart is drawn top to bottom, a tall drawing is cut between its boxes, a section title is never last on a page, a long table runs on over the pages (`tests/test_summary_pdf_layout.py`). Identity: an OR list of the person's fields gets each other name once, one note (`tests/test_identity.py`). A lone process with no recorded parent draws no tree; a network graph with no connections returns no graph and says so (`tests/test_ai_graphs.py`). A real summary PDF passes `scripts/pdf-layout-check.py` (run by `scripts/ai-summary-live-check.py`): no section title alone at a page foot. A zh-TW answer with 认证 or 网络 is stored as 認證, 網路; code spans unchanged; the text of an html / mermaid block is fixed too, also while it streams into the preview pane (`tests/test_zh_tw_fix.py`).
- [ ] Page titles: every page shows only its icon and title, no description line under it, at the same height (`tests/test_page_titles.py`).
- [ ] Dashboard health cards draw trends (`tests/test_dashboard_trends.py`): free disk (from the second sampled day), export minutes, daily ratio, jobs per hour with failures red, integrity runs with failures red; a reload does not stack a second line. Security page: hover the open high-severity tile in both themes, its label stays readable.
- [ ] Login after a restart (`tests/test_login_restart_notice.py`): signed in with a Graylog account, restart the service, the next page or API call lands on the login page with "service restarted"; after an upgrade it says updated and shows the version; a user who signed out or never signed in sees no notice.
- [ ] Graphs under an AI answer (`tests/test_ai_graphs.py`): process tree joins by GUID (Sysmon) and by host + PID (4688), draws a parent from before the range once, folds repeats, marks attacker patterns, focus keeps ancestors and descendants; network graph sums ports, counts blocked, numbers by first seen, colours zones, skips empty sides; the connection fields with most data are picked; the graph is kept with the step; the page draws into its canvas (not the header icon) and each node links its own Graylog search. By hand on .36 at ~1436 px, both themes: ask about one address's connections and what ran on a Windows host; zoom, drag, click a node, open its Graylog link.
- [ ] Name prefix and other people (`tests/test_identity.py`: prefix_clauses, namesakes, exclude_namesakes, tool layer): `user_name:jason*` over values jason, jason@corp, jason2 becomes `(user_name:jason* AND NOT user_name:("jason2"))` and the step shows "Left out 1 other account"; NOT / regex / top_values on that field / more than 50 values are left as written; a saved person's alias stays, a rejected pair is left out.
- [ ] Query rules up front (`tests/test_query_patterns.py`): the system prompt holds the range, date, +/-, fuzzy, proximity, clause-limit, escape and method lines; find_fields gives each field a `search` kind (number / keyword / text / source / timestamp) from the server's field types; `timestamp:["…T…" TO …]` is refused. Live, read-only: find_fields on a real Graylog shows http_status as number and client_ip as keyword.
- [ ] Wildcards and regex (`tests/test_query_patterns.py`): `EventID:462*` and `http_response_code:/5.*/` are refused with a range to use; `username:/^jason.*/` is refused, `/jason.*/` and `jason*` run; `username:*jason` runs only when Graylog's `/api/search/validate` says OK; an unknown name is looked up as `(jason* OR Jason* OR JASON*)` and a word regex only when that finds nothing. Live, read-only: the same checks against a real Graylog's field types.
- [ ] A widened search then Find fields (`tests/test_case_evidence_full.py::test_a_widened_query_where_the_word_was_found_is_kept_whole`): the place the word was found keeps its whole query, Open in Graylog parses (no red error in the widget); a query too long to keep whole shows "no Graylog link" and a case collects nothing from it. By hand: in AI chat ask about mail one person sent to a domain, open the Find fields step in Graylog.
- [ ] Identities across sources (`tests/test_identity.py`, 48): Security → Identities lists identity fields per input with role, the pipeline lookup links, Rebuild now, a try-a-name box (jason → login, e-mail, Nextcloud display name and its UUID; not jason2, not jason@other domain, not bounce addresses); unticking a field / adding a field / a manual link saves and rebuilds; in AI chat a step that searched user_name:jason shows "also searched under N other names" and its Graylog link carries the widened query; NOT user_name:jason2 excludes jason2's other names; the AI settings switch turns widening off; detectors' queries are never widened; AI chat only accounts get no question note. Entra ID sign-in fields `appDisplayName`, `resourceDisplayName`, `deviceDisplayName`, `displayMessage` are not listed as identity fields; `displayName` and `UserDisplayName` are (1.39.5).
- [ ] AI chat writes full-text terms correctly (`tests/test_query_fixes.py`, 49; 1.39.6): a step with `message:pve-01` runs as `message:"pve-01"`, a bare `pve-01` as `"pve-01"`, `message:*ixgbe*` as `message:ixgbe*`, each shown in the query list with the note and used by the Graylog link; `source:pve-01` is not rewritten and `source:*web*` runs as `source:/.*web.*/`, while `vmid:*05` is refused with the range advice; `aggregate` with `latest:message` runs (no count of message is sent) and `card:message` / `count:message` are listed as left out. A timestamp range without quotes or milliseconds runs as `"YYYY-MM-DD HH:MM:SS.sss"`; four groupings run as three with a note; `sort: "destination_port asc"` with that grouping orders the rows; 30 × 5 × `timestamp:1m` over a day runs with a coarser time step and a note; `"sum:x desc"` in quotes, `destination_port:<1024` as a grouping, `now-2h30m` and an argument the tool does not take all run, a misspelt argument is refused with the right name.
- [ ] AI chat never shows a reply that is only `{}` (`tests/test_ai.py`): `{}`, `[]`, `null` and a fenced `{}` count as an empty reply and the model is asked again with "in words ... (not JSON)"; still empty after the retries → no answer text and the "returned no answer" error. A whole reply `{"name": ..., "arguments": {...}}` (also fenced) runs as a tool call; `{"name": "MayChan", "count": 3}` stays text.
- [ ] A tool call with its arguments at the top level runs (`tests/test_ai.py`, 1.39.8): a whole reply `{"name": "find_fields", "query": ..., "range_from": ..., "range_to": ...}` (also fenced) runs as that tool call and the page shows the answer, not the JSON; a name that is not a tool offered in the request, or a key that is not one of its parameters, stays text; in a step where no tool may run, such a reply is asked again in words.
- [ ] The Graylog account of AI chat can be switched (1.39.8, browser): signed in, the status bar shows the account and a Switch account button; it opens the sign-in form, Cancel closes it and clears the typed password, signing in with another account shows that name and the next question reads as it. Alerting shows the same button next to "Changes are made as Graylog user".
- [ ] AI chat with a Graylog account without the Admin role (1.39.8; `tests/test_ai_136.py` limited-account tests, `tests/test_ai_only_access.py`; by hand on a throwaway Graylog with a Reader account): no stream shared → the status bar shows the role, a red note says no record can be read, and count / sample / summary steps say the account lacks the permission and to share streams (Viewer); one stream shared → the amber note names it, count equals the administrator's count for that stream, sample and summary read messages (summary reports `streams_searched`); an administrator account shows `Admin` and no note. A refused login lists the account's roles, the roles that may sign in and, with AI chat on, the AI-chat-only way.
- [ ] Check an account in the AI chat only settings (1.39.9; `tests/test_ai_only_access.py`; by hand on a throwaway Graylog with a Reader account): an unknown name says the server has no such account; a Reader with no role listed and no stream says it cannot sign in and that no stream is shared; typing `Reader` in the roles box (not saved) turns it into "AI chat only"; with AI chat off it says AI chat is off; one stream shared lists it by title; an administrator shows full access and every stream; without a Graylog sign-in on the page and a server connection that may not read users, it asks to sign in to Graylog as an administrator. "How to set up" opens the steps. Light and dark, en / zh-TW / ja, 390 px without sideways scrolling.
- [ ] mcp_graylog tools for an account without the Admin role (1.39.9, mcp_graylog 1.14.1; by hand with a Reader account): no stream shared → `get_log_sample`, `search_logs_paginated`, `analyze_source_distribution`, `analyze_field_distribution` say the account cannot read any stream; two streams shared → all answer and the distributions equal the administrator's; `search_logs_paginated` with `query` `*` and one stream answers for both accounts (no `() AND streams:`).
- [ ] LLM context window check (`tests/test_context_check.py`, 15): a page number above the server's window → "This page" critical; a server window under the measured need → "LLM server" critical with that server's setting (raw numbers, `OLLAMA_CONTEXT_LENGTH=65536`), llama.cpp slots counted in `-c`; between need and recommended → warning; a model maximum under the need → "Model"; Ollama not loaded / no figure → to check; an answer whose largest request exceeded the real window → note on the answer and a card finding. Look at the card in zh-TW / ja, both themes.
- [ ] jt-ipam connection (`tests/test_ipam.py`, 9): off by default; Test shows server, version and tool count and refuses a key that can change data (impact_prepare_scenario is not such a tool); Save with a masked key keeps it for the same URL and asks again for a new URL; Sync now fills the subnet count; an address in a jt-ipam public subnet is not external; a new incident on a known address shows its host tag (tooltip lists the fields), an unknown internal one shows "Not in jt-ipam"; notifications carry the Host line; with an external LLM and the switch off, AI analysis evidence has no ipam data and chat offers no ipam_ tools; AI chat only accounts and MCP clients never see ipam_ tools. Real checks against jt-ipam are read-only.
- [ ] Web search through mcp_searxng (`tests/test_websearch.py`, 21; by hand against a real mcp_searxng): off by default and no `web_search` tool; Test shows the server and searches nothing, a server without `web_search` is refused at Save, a non-http URL is refused, turning it off needs no server; with it on, ask about a CVE: the answer cites URLs and the call list shows the search text and the pages (new tab); a search holding an internal address, an internal domain name or a blocked word is refused before sending (the server log shows no request); the fifth search of a question is refused at the default 4; one site holding the results is cut to two; MCP clients and incident analysis never get the tool, AI chat only accounts only with the switch on; a saved case keeps the pages. en / zh-TW / ja, both themes, 390 px.
- [ ] Vulnerability lookup (`tests/test_cve_lookup.py`, 13; by hand against the real sources): off by default and no `cve_lookup` tool; Test shows each source with its time; with all sources off Save is refused; the NVD key is masked and kept on save, "Remove the stored key" clears it; ask about a fresh CVE id: the call list shows the id, its score, the red "exploited" note when it is in KEV and links to NVD / MSRC / CISA (new tab), and the answer describes only what the records say; an unknown id is said to be unknown; a source that times out is named as not checked; only the CVE id leaves (no other request parameter); MCP clients and incident analysis never get the tool, AI chat only accounts only with the switch on; a saved case keeps the lookups. en / zh-TW / ja, both themes, 390 px.
- [ ] Summary PDF timelines (`tests/test_summary_pdf_layout.py::test_a_short_timeline_is_never_split_and_a_long_one_leaves_no_event_alone`, real Chromium print): a timeline of up to 12 events is never split; a longer one keeps three events together at each end.
- [ ] Published scripts are Bandit-clean (`tests/test_scan_exclusions.py::test_published_scripts_are_clean_for_a_third_party_bandit_run`).
- [ ] AI data flow, checks and scheduled results (`tests/test_ai_review_140.py`, `tests/test_external_review_139.py` 40 offline cases): an answer that used jt-ipam never reaches an LLM outside the private network (chat history, also read back from the database, and the summary PDF) unless jt-ipam allows it; a scheduled question whose LLM or Graylog server is gone stops before querying and notifies; an unchecked scheduled answer (cut off, error, no query, all queries failed) sends no PDF or result, only the notice; a benign verdict with low confidence or incomplete evidence keeps the risk score (risk page shows it not applied); figures not in any query result are listed under the answer; a count without rows is an error; stream-by-stream reads say partial and count a message once. By hand: switch a conversation that used jt-ipam to an external LLM and read the request in the LLM server's log.
- [ ] Network graph layout (`tests/test_ai_graph_layout.py`, real Chromium): a connection that skips a column and a dense graph (9 addresses in the middle column, four column-skipping connections) draw no line behind a card that is not one of its ends, and every step number is visible (none within 12 px of another).
- [ ] Source scanning scope (`tests/test_scan_exclusions.py`, 8): `sonar-project.properties`, `.semgrepignore`, `.snyk`, `pyproject.toml` `[tool.bandit]` and both tables in SECURITY.md list the same paths; `.gitattributes` marks the vendored and generated ones; each excluded path exists; product code (`glogarch/`, `deploy/`, the customer-run scripts) is never excluded; dropping a line from a file turns the test red. `bandit -c pyproject.toml -r .` reports nothing from an excluded path.
- [ ] AI chat only accounts (`tests/test_ai_only_access.py`, 7): a Graylog account whose role or name is listed in AI settings → "AI chat only accounts" signs in to /ai-chat; the menu shows AI chat only; any other page redirects there; other APIs answer 403 "This account may use AI chat only"; the settings button, the incident examples, export and save-to-case buttons are hidden unless their switch is on; it downloads only its own summary PDFs; incident/case/archive tools are not offered; removing the role signs it out at once; an unlisted non-admin is still refused. Test with a real Reader account on a throwaway Graylog, never production.
- [ ] System Logs shows operations per day for 30 days above the Audit Log list (failed logins red, tooltip per day); the default export mode note sits inside its card with an icon.
- [ ] Paged tables sort the whole list (`tests/test_table_sort_whole_list.py`, 4): in Alerting, Security incidents and Operation Audit, clicking a heading reorders page 1 from the whole list (e.g. Alerting title descending shows the last title of all definitions on page 1, incidents by severity show the high ones first even when they are old); the heading shows the arrow of the current order, including the default one; headings without a sort key (actions) do nothing; an unknown sort key falls back to the default order.
- [ ] Security settings: switches lock only their own fields, Save answers next to the button (`tests/test_security_settings_ui.py`, 5; `scripts/ui-security-settings-check.py` against a test instance, light and dark). Schedule off locks "every (minutes)" only; Graylog and look-back stay editable (Run now uses them); automatic AI analysis off locks its severity, count and verdict notifications; the weekly summary off locks its time; with the schedule off a note under the switch says the analysis runs only on Run now and the rest of the form still applies to it (gone when switched on); a locked select does not open; Save shows "Saving…" then the result beside the button; an edit clears it.
- [ ] A drawing taller than a page stays on one page with its title in the summary PDF (`tests/test_reports.py`: a 400x2600 image after a text card renders on the title's page and nothing runs over; several slices keep their page breaks). By hand: a conversation with a long Mermaid flowchart → summary PDF → the flowchart's page shows the title and the whole drawing.
- [ ] Chart ideas and prompt ideas (`tests/test_ai.py`): chart ideas come apart from the next questions in either order and stop at the other marker; neither marker shows while the answer streams; they are stored (old databases get the column), come back with the conversation and show under the last answer only; the system prompt asks for different chart kinds; every prompt idea and tip has its text in en, zh-TW and ja, and the click handler accepts only the keys the dialog renders. By hand: ask a question, click a chart idea, the answer draws it in the preview; open Prompt ideas (the light-bulb icon left of Send, no words) at ~1436 px and 390 px in both themes, a click fills the box without sending.
- [ ] Table cells holding `|` (`tests/test_ai.py`): a `|` inside a code span or written as `\|` stays in its cell on the chat page (node runs the real `aiMarkdown`), in the Markdown preview and in the summary PDF's table reader; every row is as wide as the header; text in a code span is not made bold or a link.
- [ ] Case evidence progress (`tests/test_case_evidence.py`): while matching logs are saved, waiting queries show "Waiting…" and the one being read "Collecting n of m…"; a full save keeps its own progress bar.
- [ ] A long question gives a whole-word title (`tests/test_conversation_title.py`, 3): a short question is kept whole (spaces collapsed); a long English question is cut at the last space within 80 characters and ends with `…`; text without spaces is cut at 80 with `…`; `tests/test_ai.py` checks the chat start event carries that title, the stored conversation has it, and the page uses it. By hand: the Graylog dashboard dialog shows that title as the default name.
- [ ] A table in an AI answer copies as Markdown (`tests/test_ai_table_markdown.py`, 4, in Chromium): the table keeps its spreadsheet copy button and gets a Markdown one beside it; the copy has a header row, a `---` row with number columns `---:`, `|` and `\\` escaped, a line break in a cell turned into a space; a code block still has one copy button. By hand: paste into a GitHub issue preview; it renders as a table.
- [ ] Dashboard warnings about archiving (`tests/test_archive_alerts.py`, 11). The archive disk below `export.min_disk_space_mb` shows "Archiving has stopped" (the exporters' own start rule); archives more than 36 hours behind show when Graylog starts deleting logs that were never archived (the index set with the shortest retention decides; Graylog's own event sets, the restored-archive sets jt-glogarch created and sets that never delete are left out; the write index's epoch range is ignored), or the period already deleted; any of these with no enabled channel or error notifications off adds "Nobody will receive this warning" with a link to the notification settings; all well = no banner. Graylog's index ranges are read once per 10 minutes. By hand on a test instance: set `min_disk_space_mb` above the free space → the red banner, in en, zh-TW and ja, light and dark, and at phone width.
- [ ] Graylog dashboard from an AI answer is laid out tidily (`tests/test_gl_dashboard_layout.py`, 6): single numbers side by side in the first row, short; half-width charts paired (even past a wide one) with one height per row; a table with 4 or more columns and a time chart across the page; every row filled to 12 columns, no hole between rows; titles name at most two metrics ("Count and 4 more by source_ip"); a step that found nothing (count 0, no rows) starts unticked with a "no data when asked" label. By hand: create one with numbers, a bar chart, a narrow and a wide table and a trend on a throwaway Graylog and look at it at about 1436 px.
- [ ] Full-text fields are never grouped (`tests/test_ai_limits.py`, 6): `aggregate` grouped by `message` alone returns message patterns (counts, first/last time, `exact: false`) and sends no grouping by it; with other fields it is left out with a note; the site's `/api/views/fields` decides (a non-enumerable field is treated the same; `source`, enumerable and full text, is grouped), read once per server; unreadable types still keep `message`/`full_message` out; `top_values field=message` returns patterns; the system prompt names the fields that cannot be grouped. By hand: ask "what kinds of errors did the order service log" and check no step fails with "script_exception".
- [ ] A range longer than a tool may read is narrowed, never refused (`tests/test_ai_limits.py`, 3; `tests/test_ai.py`): `summarize_messages` over 7 days reads the last 24 h (the request to Graylog spans 24 h), the result carries `range_narrowed` naming `count_messages` / `aggregate`; a range ending at a fixed time keeps its end; counts over 60 days run over 31 days; the recorded step and its link show the narrowed range. By hand: ask about a week and check no step fails with "over the ... h limit".
- [ ] "Open in Graylog" searches what the step searched (`tests/test_case_evidence_full.py`): `find_fields` / `discover_fields` link the fields the word was found in (or the word itself), streams go in the link's `streams` parameter (Graylog selects them in its picker) and into the case fetch's query, stream names are resolved to ids before the call and shown on the step, an old record with names only gets no link with a note, mcp_graylog's `query_rewritten` is applied, event tools and `read_result` get none, an OR query is bracketed before a condition is added, a step that searched everything (`*`, `*:*`) and an incident with such a query open an empty Graylog search (Graylog marks `*` as a parse error); the step shows, copies and exports that search, and a case fetches the messages of the same search. By hand: in AI chat, open a `find_fields` step that has a word and check the Graylog search holds it; open a step whose query is `*` and check Graylog shows no red mark in the search bar.
- [ ] Case evidence over the per-query limit keeps the oldest and the newest half in time order without a duplicate and says which span is missing; **Save every message** writes every message, stops at the case size (kept, says so), Cancel leaves no file, a restart drops the half file, refusals (over 1,000,000, case 2 GB, free disk, already saved, nothing to save) come before anything starts, one per server, sign-in needed (`tests/test_case_evidence_full.py`). The logs item names the archives of its time range and whether they cover it without a gap. By hand on a throwaway Graylog: save a conversation whose query matches more than 10,000, press Save every message, watch the progress, open the full item and compare its count with Graylog.

### Project pages: AI chat guide (v1.38.2)

- [ ] `python3 scripts/pages/build.py` exits 0 (it fails when a tool in the AI page's table has no `ai_tn_*` label in the UI's i18n.js, and on zh/ja punctuation or term lint), then `python3 scripts/pages/check_diagrams.py` prints nothing.
- [ ] `ai.html`, `index.html` and `how.html` at about 1436 px and 390 px in en / zh-TW / ja: no horizontal overflow, no page error, every screenshot `screenshots/ai_*_<en|zhtw|ja>.png` loads; the menu item and the AI-section button reach `ai.html` in the page's language.
### AI analysis of security incidents (v1.22.0)

**Automated**

- [ ] `tests/test_security_ai.py` (20; an answer cut off at the token limit is asked again with more; the verdict notification is opt-in, lists only the chosen
      verdicts and carries the summary in all three languages): the model's JSON is validated (fences, `<think>`, text
      around it, unknown verdict or confidence refused, lists capped); addresses the answer names
      but the evidence does not are flagged (IPv4 and compressed IPv6, version numbers ignored);
      the window is capped to 24 h; automatic picks are new or escalated, highest first, capped;
      evidence queries are all about the incident, empty fields dropped, successful logins
      checked; response format falls back json_schema -> json_object on HTTP 400; a `</data>` in
      an example message cannot close the data block; example messages are NOT stored; an
      unusable answer is asked again, then recorded as failed without hiding the last verdict;
      LLM down / budget used up = an error row and no Graylog queries once the budget is gone;
      analyses are deleted with their incident; automatic analysis needs both switches and stops
      at the first failure (audited); defaults are off; the API refuses when off, 404 for an
      unknown incident, 202 then 409 while running, lists the verdict, audits; settings validate
      the severity and cap the count; the page escapes what the model wrote (node); every page
      key is in all three languages.
- [ ] `scripts/e2e-ai-test.py` step 5 (above).

**By hand (each release that touches it)**

- [ ] Security Incidents page against a test Graylog with the AI on: AI button on a row, Analyse,
      the running line, the verdict chip in the row afterwards, the evidence section, an earlier
      analysis under "Earlier analyses", "Ask in AI chat" opens the chat with the question filled
      in; settings: automatic analysis switch, severity, count. en / zh-TW / ja, both themes,
      ~1436 px.

### Test Results

- [ ] `./scripts/run-tests.sh` passes — `TEST-RESULTS.md` generated
- [ ] `TEST-RESULTS.md` committed with this release

---

### AI chat: Graylog dashboard, summary PDF, timeline (v1.37.0)

**Automated**

- [ ] `tests/test_ai_137.py` (51): recorded calls keep `group_by` / `metrics` as lists, older str() records
      still make charts and a cut one makes none; the chart kind follows the groupings (time first =
      over time, one field and one metric = top values, else a table); only successful aggregate /
      top_values / count calls with a range become charts, the same question twice is one; the re-run
      uses the recorded query and absolute range through the chat tool's own code, and a Graylog
      refusal is said, not raised; report widgets (lines per value capped with a note, bars, tables
      capped with a note, numbers, ISO times shown local); Graylog JSON (metrics -> series incl.
      percentile, widgets mapped to search types, titles, positions, "*" as the empty query, the
      dashboard's range choices, nothing picked refused); summary JSON validated and unknown chart ids
      dropped; numbers and addresses missing from the conversation, the re-run data and the query
      parameters are listed; findings carry their charts in one section, recommendations and limits
      together, the query appendix puts each query on its own line; the model's text escaped on the
      page; text sections in the report template escaped; the timeline parses its time formats,
      escapes labels, draws bars and points without style attributes; dialog titles follow the language.
- [ ] **`scripts/e2e-ai-dashboard-test.py`** against a throwaway Graylog (`scripts/datanode-stack/up.sh`):
      seeds GELF, re-runs every chart (count 100 / 300), creates the dashboard through the product code,
      reads it back (five widgets each mapped to its search type, chart types and titles kept), executes
      its search (no errors, every widget has rows, the number widget equals the re-run), removes only its
      own dashboard, and a broken view is refused with Graylog's reason. Must print `RESULT: ALL PASS` on
      7.2.2 and 6.3.15.

**By hand (each release that touches it)**

- [ ] On an answer with queries: the dashboard button opens the dialog (title, range, charts with
      title and type); Create gives "Open in Graylog", and the dashboard opens there with every widget
      drawn; a custom range with the end before the start is refused; signed out of Graylog -> the
      sign-in box. An answer with no chartable query shows no button.
- [ ] Summary report: the header button lists the conversation's charts; Make the PDF shows progress,
      then Download; the PDF has the cover, contents, summary (with "check before use" when a value is
      not in the data), findings with their charts, recommendations and limits, the query appendix;
      it is in Reports → history. With an LLM that fails, the PDF still comes with charts and the
      dialog says the text is missing. Cancel from Job History stops it.
- [ ] A table with start / end times shows "Timeline"; it draws below the table at the chat's width
      with round time steps. en / zh-TW / ja, both themes, ~1436 px and 390 px (no sideways scroll).

- [ ] Summary PDF review items: Mermaid / HTML dashboard / SVG / timeline pictures in the PDF (`tests/test_ai_137.py::test_pictures_are_drawn_offline` runs a real headless Chromium and proves the page's fetch and image never reach a local listener); model chart titles; highlighted key facts (`marked` is the only markup); ISO/UTC -> short local times (`localize_times`); formal section names; "Look" from a report (logo, watermark); cover model row (AI settings); progress phases and the streamed request; empty time buckets filled. By hand: a real conversation with a sequence diagram and an HTML dashboard -> PDF in both a light report look and none.
- [ ] AI settings cards fold and each Save works; the open conversation is tinted; the report editor's close button stays in its title bar when the form scrolls.

- [ ] Save as an investigation case: the case opens from the link, its timeline holds the conversation in plain text (no `###` / `**`), a big HTML block is replaced by a line; audit row. Summary look card in AI settings: logo upload / clear, colour, watermark; the PDF cover shows them and the model + server lines; history lists the title. Every dialog (archives, schedules, audit, reports, security x4, AI, packs x5, alerting x3, settings) has its × in the title bar, still there after scrolling, and it closes the dialog (`scratchpad` check: `modalx.py`). Chip text centred on the icons (pixel check in headless Chromium with Noto Sans CJK).

- [ ] `tests/test_security_export.py`: text / detection / time filters (a % is literal, a Sigma title is searched), the detection list, every export format (CSV prefixes formula-looking cells; XLSX and ODS are well-formed, hold no formula, ODS starts with its uncompressed mimetype; JSON and Markdown follow the filters), an unknown format refused, the old `.csv` link kept, the format audited. By hand: open the .xlsx in Excel and the .ods in LibreOffice; incidents list at ~1436 px in both themes (edges, pills, the action block within its column).
- [ ] Library: 13 published packs (`tests/test_packs.py::PUBLISHED`, `test_contentpack_guard.py::PUBLISHED_PACKS`); each installs from the Content Packs page and its download carries the guide.

### 1.38.0

- [ ] **Real summary PDF (every release touching AI chat, summary PDF or reports):** run `scripts/ai-summary-live-check.py --conversation <id>` on .36 (as the service user; the live DB is only read), fetch the PDF, render every page and read them: cover, findings, dashboard blocks (whole, light, right size, none cut), timelines, charts, recommendations, query list.


- [ ] `tests/test_notify_webhook.py`: JSON body, HMAC signature a receiver can recompute, no signature without a secret, TLS verify off, the receiver's error text, missing URL sends nothing, the one channel list, masked URL / secret kept on save, SSRF refused, form fields present. By hand: point it at a request catcher and check the signature.
- [ ] `tests/test_ui_138.py`: app-audit tiles (24 h counts and trends), loading row in tables, date picker wired and value format kept, report pictures turned light, plain finding cards, plain current-page row, Sigma select-all reports what it left out. `tests/test_halfwidth_slash.py`: no full-width slash.
- [ ] By hand at ~1436 px, light and dark: sidebar, dashboard, archives (date picker open and set), security incidents (tags), op-audit both tabs (tiles), reports (loading row, Verify button); an AI summary PDF from a conversation with an HTML dashboard (blocks, none cut), and a timeline of events, of counts and of from-to rows.
- [ ] Pages: `python3 scripts/pages/build.py` prints no LINT; the label/line overlap check is clean in all three languages.

### Known-benign list, retention hint, threat-intel feeds (v1.41.0)

- [ ] `tests/test_known_benign.py`: a condition is checked before it is stored (match-all, unbalanced, leading wildcard, control characters, length); conditional rules wait for a count while unconditional ones drop; what a condition leaves decides the finding (nothing left = dropped, some left = kept with that count, its query narrowed and `metrics.known_benign`, a failed count keeps the finding unchanged); at most `MAX_CONDITION_CHECKS` counts per run; an old database gets `sec_suppressions.condition` and keeps its rows; own addresses are canonical, too-wide ones refused, and are not external in incidents; the chat note lists own addresses and rules in force (not another server's, not expired; not for AI chat only logins); an incident analysis gets `incident.known_benign`; a scheduled answer naming only known addresses is labelled and still sent; the API refuses `*` without a condition and a condition on a detection that does not count events, and never closes an incident through a conditional rule; the runner applies the conditions and counts the hits.
- [ ] `tests/test_incident_retention_hint.py`: Graylog's oldest kept message comes from its index ranges (event index sets and uncalculated ranges left out, cached, unknown = no hint); an incident whose last event is older is marked `graylog_gone` with what the archive holds; Graylog down = the list as before.
- [ ] `tests/test_threat_intel.py`: Spamhaus DROP as JSON lines for IPv4 and IPv6 in one feed (both files must arrive), the new feeds offered but not selected by default, every feed has its description in three languages.
- [ ] By hand on .36: suppress an IDS incident with a condition picked from its own suggestions (`source_ip` + port), Run now, check the incident disappears or shows the remaining count; the Graylog link of an incident older than Graylog's retention shows the hint; tick a new threat-intel list, Download now, check its count.
- [ ] Real model on .36: with own addresses set, ask AI chat about the IDS alerts of the last day; the answer names the own traffic as known, not as an infection.

### Security page language switch, hidden elements (v1.41.1)

- [ ] `tests/test_static_sweeps.py::test_a_class_with_its_own_display_still_honours_is_hidden`: every class written together with `is-hidden` whose own later rule sets `display` has a `.x.is-hidden { display: none }` (the schedule-off note, search downloads and an empty sizing box showed).
- [ ] `tests/test_static_sweeps.py::test_the_security_page_redraws_on_a_language_switch`: the security page listens for `langchange` and redraws the status, incidents, suppressions and the open tab, never the settings form.
- [ ] By hand on .36: switch the language on /security (incidents tab open, suppression list unfolded): everything follows without a reload; with the schedule on, the "schedule is off" note is not shown.

### Off-site copies, restore drill, ID number masking (1.65.0)

- [ ] `tests/test_id_masking.py`: the check digit rule (national ID, both resident certificate formats), what is masked
      and what keeps its text, both switches off by default, every notification channel, both request kinds of the model
      client, the MCP endpoint; a number typed in a question is sent as typed; no code sends to a model or a channel
      around the masking.
- [ ] `tests/test_offsite.py`: every archive arrives and the folder can be copied back; a second run copies nothing; a drive that
      is not mounted, a missing or unreadable marker, another installation's storage and a full disk stop the run with a
      reason; a damaged archive is not copied while the others are; an existing file of the same name is kept; a copy that
      reads back wrong does not count; one lost connection is survived; one message per failing streak. S3 against a local
      fake: signature example of AWS, wrong secret, short upload, path style and virtual host.
- [ ] `tests/test_restore_drill.py`: a good archive passes, also when its messages hold joined words (`user_name=root`, a web address); missing, changed or damaged records fail; a red or full cluster is
      "not run" and no failure of the archive; only `jt-restore-drill-*` is touched and it is removed on success, failure,
      cancel and after a killed run; archives take turns.
- [ ] `scripts/e2e-archive-test.sh` step [11] on a real OpenSearch: API and OpenSearch archives are copied and compared, drills
      from the original and from the copy pass, a damaged copy fails, no drill index is left.
- [ ] `scripts/ui-sim-test.py`: the Off-site Copies page (kind dropdown shows the right fields, test, save, the question
      about another installation's storage), the drill tab with a failed drill and its reason, the masking switches.
- [ ] By hand once per larger change: a real NAS mount with the `ReadWritePaths` drop-in from CONFIG.md, unmount it (the
      next run stops with "may not be mounted" and writes nothing below the mount point), mount again (it goes on).
- [ ] **Never point a drill at a production cluster while testing.** An empty target means the OpenSearch of the archive's server.

### What came of an attack, Attackers tab, detections against AI-driven attacks (1.66.0)

- [ ] `tests/test_security_outcome.py`: each result and what it rests on (refused, redirected, answered, 500, login, firewall,
      an inside host that called back), a missing field gives "cannot be told" and not "no sign", an incident keeps the
      worst result of its runs, one that turns to "needs a look" is notified once, CDN and public DNS addresses are not one
      attacker, `multi_attack` counts ways and not alerts, bulk close leaves out what changed since the page was read and
      what the AI found to have succeeded, a Graylog that does not answer holds up neither the run nor the analysis.
- [ ] Same file, text aimed at an AI: percent signs, entities, invisible characters and full-width letters are decoded first,
      ordinary log lines are not flagged, a verdict of "benign" becomes "unclear" when the records carry such text.
- [ ] `scripts/e2e-security-test.py` `attack_step` (real Graylog): requests for AI paths and the text in a URL are found, answered
      paths and codes are right, refusals and no login give "no sign", an inside host that contacts the attacker is named,
      one address in four ways becomes one incident and its query finds the events again.
- [ ] `scripts/ui-sim-test.py`: the Attackers tab with faked rows (escaping, opening a row, filter, search, look up, close
      with the question), nothing on a real server is closed. By eye: both themes and phone width.
- [ ] `tests/test_database_close.py`: closing the database while other threads read does not end the process, and the file is
      released afterwards.
- [ ] By hand on a site with a WAF: the result of a few incidents agrees with the records behind them.

### Decoys (1.71.0)

- [ ] `tests/test_security_decoys.py`: what each kind accepts, every name escaped in its query (a name with
      `$`, `.`, `+`, quotes), accounts in three notations and any case, a path and everything below it, files
      with either separator; severity by where the attempt came from; no query without names; one failed
      kind does not hide the others; the check, saving, clearing a list; signed out = 401.
- [ ] `tests/test_decoy_draft.py`: names in use, names that say what they are, and names that could not be
      counted never reach the page; a second request only for the kinds with too few; nothing is stored.
- [ ] `scripts/e2e-security-test.py` (on the test Graylog): a record of each kind is sent and found, and a
      similar name is not.
- [ ] `ui-sim-test.py`: the check sends what was typed, markup in a name stays text, an emptied list is
      gone after saving; a proposed name is added with a click and appears in the list.
- [ ] `tests/test_security_beacon.py` (regular connections): fixed and varying intervals, start and end
      logged separately, 400 samples of ordinary traffic without one hit; nothing during the first 7 days
      or after a gap; a known network is not reported, one that goes on is; a run reads at most 20
      destinations and the rest get their turn. In `e2e-security-test.py`: 29 connections every five
      minutes are found, 29 at irregular times and the time service are not.
- [ ] After a change to `decoy_draft.py`: one real run against an LLM server. Read the names: they
      follow the naming of the site and contain no person's name.

### Quick check between two runs, blocking without a person (1.67.0)

- [ ] `tests/test_security_fast.py`: off by default and after an upgrade, nothing before the first full run, gives way to a full run,
      a loaded or silent Graylog, the same limits as a full run, one incident whichever of the two saw it first, a change of the
      settings takes effect without a restart, the AI works on one incident at a time; under a broad attack (30 sources) only three findings are looked up further, and an
      attack that was let in is not asked about again.
- [ ] `tests/test_security_auto_block.py`: every condition on its own prevents a block, "observe" puts nothing on the list a firewall
      reads, the limit per hour, an address a person took off is left alone for 30 days, a repeated attack, the 5-in-7-days question
      to a person, the notification.
- [ ] `scripts/e2e-security-test.py` `quick_step` (real Graylog): skipped before the first full run, then finds the attack; the
      next one opens nothing new and asks less, neither more than 50 searches; a block only after a sure verdict.
- [ ] `scripts/ui-sim-test.py`: choosing "Observe only" with a real click, what would have been blocked is listed apart, the quick
      check in the security settings is sent.
- [ ] By hand: with "Observe only", read the list of the firewall with `curl -k`: an observed address is not in it. Turn the
      quick check on and look at the time of its queries on the Graylog host; the "Next run" tile names it.
- [ ] Both themes, three languages and 390 px: block list settings and the observed list.

### Closing what is over, known networks, one row of tabs (1.68.0)

- [ ] `tests/test_security_settle.py`: each reason on its own, and everything that must hold an incident back (needs a look, the AI says it
      succeeded, marked, opened again, in an open investigation, no analysis within a day); an incident seen again after the page was read
      stays open; taking back opens exactly that closing; off by default and after an upgrade; one that cannot be looked up does not hold
      up the others; the filter, the export column, the briefing in three languages.
- [ ] `tests/test_security_new_source.py`: another address in a network the account was using for a week is low and names the network; a
      network that is new, or only days old, stays medium; an ongoing incident keeps every source.
- [ ] `scripts/ui-sim-test.py`: the dialog with faked answers (three languages, escaping, opening a reason, unticking, the question above the
      dialog, exactly the ticked ids are sent); the tabs are one row with the open one in it at five widths in three languages, the menu
      lists exactly those that did not fit, Escape closes it.
- [ ] On a site with real data: open the dialog, read a few incidents of each reason, and compare them with their records before closing.
- [ ] By eye, both themes: the dialog with a long list at 390 px, the "More" menu.

## Upgrade Compatibility Test (mandatory)

    REPO=/path/to/git-clone bash scripts/upgrade-compat-test.sh [version ...]

Builds REAL state with an OLD release's OWN code (taken from git history) — 12
archives with files on disk, three schedules, and a config.yaml in the old format
— then hands that state to the CURRENT code and asserts the three
non-negotiable upgrade principles:

1. **Never lose data** — archive rows, message counts and files intact after
   `_migrate()`; nothing deleted anywhere in the upgrade path.
2. **Never leave the system unusable** — the old `config.yaml` loads, legacy
   `api_audit:` migrates to `op_audit`, fields added since then take defaults.
3. **Never stop scheduled archiving** — every pre-existing schedule survives AND
   is registered with APScheduler; a cleanup schedule storing a SHORTER retention
   than the one in force is reconciled upward, and the cleanup run is proven to
   use the safe value (otherwise the first 04:00 after the upgrade would delete
   200–1095-day-old archives).

Verified from **1.7.9, 1.7.15, 1.9.2, 1.10.13, 1.11.0, 1.12.0, 1.12.10, 1.13.0,
1.13.20, 1.13.40** — all ALL PASS. Run it whenever you touch a schema migration,
a config default, the scheduler, or any code that reinterprets stored state.

## Design-Review Pitfall Checklist

Every item below has actually shipped as a bug in this project — the incident is
cited so the check is concrete rather than abstract. Walk this list for any
change to export, import, de-duplication, storage, progress reporting or a chart. It is
much cheaper than the incident.

### 1. Scale — does the cost grow with the DATA, or with the WORK?

- [ ] Does the work scale with the amount of NEW work, or with total data volume?
  *De-duplication ran only after each document had been fetched and parsed, so a
  re-export dragged an entire 344M-document index across the network just to
  discover it was already archived. Progress sat at "0%" for 14 h at several
  unrelated sites (v1.13.53).*
- [ ] Any `fetchall()` or list comprehension over a whole table?
  *70K archive rows were materialized to render one page (v1.13.47).*
- [ ] Any whole-file `json.load()` / read-into-memory?
  *Bulk import loaded an entire 1.2 GB archive as Python objects (v1.13.47).*
- [ ] Is a per-item query or HTTP call issued inside a loop over millions of items?
- [ ] Does a "check" get more expensive as history accumulates? Merge/aggregate it
  so it scales with the number of RANGES, not the number of records.

### 2. First run, empty state, and UPGRADE

- [ ] **Does the fix itself delete data on upgrade?** A behaviour correction is
  applied to state that was written under the OLD behaviour, and the first
  scheduled run after the upgrade acts on it unattended.
  *v1.13.56 made cleanup schedules honour their own `retention_days` — correct in
  isolation, but a site whose Schedules page showed "200 Days" while config.yaml
  said 1095 was really keeping 3 years, so the next 04:00 run would have deleted
  every archive between 200 and 1095 days old. v1.13.57 reconciles the stored
  value on startup instead: never shorten what the previous version was keeping,
  log both numbers, and let the operator opt in.*
- [ ] Which direction is destructive? Apply the change only in the SAFE direction
  automatically; require an explicit action for the destructive one.
- [ ] Would changing a DEFAULT alter behaviour for anyone who never set it?
  *`retention_days` was left at 1095 for exactly this reason — lowering it would
  silently shorten retention everywhere it was not set explicitly, and the next
  cleanup would delete data those sites still expect (v1.13.57).*

- [ ] Fresh install, nothing configured, zero archives: no crash, no false warning.
  *The sizing advisor reported "ok" when `/proc/meminfo` was unreadable — a claim
  it could not support (v1.13.50).*
- [ ] The FIRST use of a new target/resource, not just the steady state.
  *The first bulk import to a new index pattern ALWAYS failed: creating a Graylog
  index set only writes MongoDB metadata; the index and deflector alias are not
  provisioned until the deflector is cycled (v1.13.53).*
- [ ] Does a newly created remote resource need time to become usable? Poll for
  readiness — do not assume, and do not just sleep a fixed amount.
  *Writing <1 s after the cycle put documents into an index Graylog then replaced;
  they were reported as indexed and were silently gone (v1.13.54).*

### 3. Mode and topology switching

- [ ] Run the same job in the OTHER mode: is state written by mode A understood by
  mode B?
  *API-mode archives store `stream_id = NULL`; the dedup rule
  `stream_id NOT LIKE '<prefix>%'` never matched them, so switching between API
  and OpenSearch archiving stored the same logs twice (v1.13.55).*
- [ ] Do the two modes agree on BOUNDARIES?
  *API chunks start at the requested time (10:43:58-11:43:58) while OpenSearch
  chunks are hour-aligned (11:00-12:00), so "one archive fully contains this
  chunk" could never hold across modes (v1.13.55).*
- [ ] Co-located versus separate hosts.
  *Sizing budgeted ~8 GB for an OpenSearch that was running on another host
  (v1.13.47).*
- [ ] A fast path that "bypasses" a component still loads the same machine.
  *Bulk import was deliberately built with "no back-pressure" because it bypasses
  Graylog — but it drives the same OpenSearch and the same RAM, 5-10x faster
  (v1.13.48).*
- [ ] Is a partial view being treated as complete? A stream-filtered archive or a
  sister index holds only part of the hour; counting it as coverage skips an
  export and loses the rest (v1.13.55).

### 4. NULL, boundaries and formats

- [ ] SQL three-valued logic: `NULL NOT LIKE 'x%'` is NULL, **not true**. Match
  `IS NULL` explicitly or wrap in `COALESCE` (v1.13.55).
- [ ] Is `0` a legitimate value being treated as "unknown"?
  *`if remaining:` discarded a count of 0, so a fully-archived index still ran a
  guaranteed-empty scan (v1.13.53).*
- [ ] The date/time FORMAT the remote system expects.
  *Graylog maps `timestamp` as `uuuu-MM-dd HH:mm:ss.SSS` and rejects an ISO-8601
  value with `parse_exception`; a range filter must carry an explicit `format`,
  or it errors — or worse, filters nothing (v1.13.53).*
- [ ] Timezone: archive times are naive local, and re-imported messages land ~8 h
  earlier on Asia/Taipei. Any time assertion must account for it.
- [ ] Off-by-one on grid alignment (`k = max(0, floor((first - t_from)/step))`).

### 5. Interruption and inconsistency

- [ ] Cancel must be polled INSIDE long operations, not only between units.
  *A 500-message batch takes tens of seconds on a loaded box, so Cancel looked
  dead (v1.13.45).*
- [ ] Long sleeps must be interruptible (a flat `sleep(5)`/30 s pause loop ignored
  cancel and user resume).
- [ ] The database says one thing, the disk another: an archive row whose FILE was
  deleted must not be skipped forever.
  *`verify` marks it `missing` and dedup counts only `completed` rows, so the next
  export re-archives exactly that range — asserted by e2e step [6].*
- [ ] A corrupt or truncated single item must fail THAT item, not abort the run.
- [ ] Locks, claims and in-memory registries released in `finally`.

### 6. Resource ceilings

- [ ] Is the REQUEST SIZE bounded, or only the item count?
  *`batch_docs=10000` produced a ~93 MB `_bulk` request for 9 KB Windows Event Log
  documents; OpenSearch's default `http.max_content_length` is 100 MB, and the
  whole request is held in the coordinating node's heap (v1.13.49).*
- [ ] The same question on the READ side.
  *A 10,000-document search page is ~90 MB for wide documents — a fetch-phase heap
  spike plus an equally large parse on our side (v1.13.49).*
- [ ] PEAK memory, not just steady state — the peak is what the OOM killer sees.
- [ ] Disk: does the CONFIGURED retention actually fit?
  *`retention_days` defaults to 1095 (3 years); at a measured ~557 GB/month that
  needs ~19.6 TB, so on a 2.8 TB disk cleanup silently deletes at ~5 months
  (v1.13.52).*

### 7. Silent failure

- [ ] No `except: pass` around anything load-bearing — log it.
  *A missing `import json` disabled the page-size guard entirely while every test
  still passed (v1.13.50).*
- [ ] Does a failure actually SURFACE to the operator?
  *The scheduled export's failure path called `create_job` inside a try/except
  that always failed, so a broken export left nothing in Task Log — only
  `last_run` moved.*
- [ ] Does "success" mean the data is really there? Verify at the DESTINATION.
  *Bulk reported 4,900 documents indexed that Graylog then replaced (v1.13.54).*
- [ ] Does a cleanup/maintenance command actually delete what it created?
  *`streams-cleanup` matched stream TITLES, but bulk names its stream
  "jt-glogarch Restored (&lt;prefix&gt;)" — it found 0 streams and silently failed at
  its only job (v1.13.51).*

### 8. Progress and perception

- [ ] Does the progress DENOMINATOR match what will actually be processed, and
  does the numerator advance for SKIPPED work too? *("0%" for 14 h — v1.13.53.)*
- [ ] Never gate the UI on a single transport.
  *The progress bar updated only from the SSE stream, so when the stream stalled
  the bar froze although the job was advancing and the poll had fresh data
  (v1.13.44).*
- [ ] Does a paused or throttled state SAY so? A frozen bar reads as "stuck"
  (v1.13.42).
- [ ] Colour must convey severity: informational text must not look like a warning
  (orange info lines alarmed a customer — v1.13.41).

### 9. Test blind spots

- [ ] Is there an e2e step for EVERY import/export path?
  *Bulk was never covered, so a whole-file `json.load()` OOM risk survived many
  releases (v1.13.48).*
- [ ] Does the test set up state that the PRODUCT should create itself?
  *The e2e pre-created the bulk index and alias, which both masked the
  first-import bug and raced with Graylog's own provisioning (v1.13.54).*
- [ ] Would the test still pass if the feature were silently disabled? If yes, it
  is not testing the feature.
- [ ] Does the test clean up after itself? Leftover state changes the next run's
  code path — and hid a first-import bug for several releases.

### 10. Charts and drawings

- [ ] Is the chart drawn with the LARGEST data a site can have, not the size it was written with?
  Years of days, thousands of points, one point, all zero, huge values, identical timestamps.
  *A fixed gap per bar went negative past 2,667 days and the archive timeline stayed empty at a
  site with eight years of archives (1.41.4).*
- [ ] Does any size come from a fixed constant subtracted from, or a floor imposed on, a share of
  the width? Both break once the share gets small: negative widths are not drawn, a floor pushes
  the newest marks out of the box.
- [ ] `Math.max(...list)` / `Math.min(...list)` on a list without a cap throws past ~100k items.
- [ ] Added to `tests/test_chart_extremes.py` (charts) or `tests/test_graph_extremes.py` (graphs)?

## Running Tests

```bash
# Full suite + generate TEST-RESULTS.md (required before every GitHub push)
./scripts/run-tests.sh

# Or run manually:
python3 -m pytest tests/ -v

# No test connects to another machine (tests/conftest.py refuses it). The live round trip is:
GL_PASS=<password> bash scripts/e2e-archive-test.sh

# Version + structure checks
./scripts/check-version.sh
```

## Test Results File

`TEST-RESULTS.md` is auto-generated by `./scripts/run-tests.sh` and must be
committed with every GitHub push. It records: pass/fail status, version,
timestamp, platform, full pytest output, and version check result.

See the latest results: [TEST-RESULTS.md](TEST-RESULTS.md)

## SBOM (every release)

`./scripts/run-tests.sh` writes `github/sbom.cdx.json` (CycloneDX 1.5) from the
INSTALLED packages, run from `/tmp` so the checkout's stale `*.egg-info` cannot
answer, and stops the release when the installed jt-glogarch is not the version
being released (reinstall with `--force-reinstall` first). Commit it with every
push, like `TEST-RESULTS.md`.

- [ ] `github/sbom.cdx.json` shows this release's version and lists every runtime
      dependency of `pyproject.toml` (`tests/test_sbom.py` checks both).
- [ ] An offline bundle contains `sbom.cdx.json`; `build-offline-bundle.sh` aborts
      without one. It lists every wheel in the bundle with SHA-256, the Chromium
      build and the font.
- [ ] `sudo -u jt-glogarch glogarch sbom -o /tmp/s.json` on the staging host gives
      valid JSON with the deployed version (`glogarch sbom > file` too: warnings go
      to stderr).

## Security scan (larger releases)

Every **larger version change** (minor/major, e.g. `1.11.0`, `2.0.0` — not routine
patch releases unless they change the web surface) must pass an **OWASP ZAP** scan
before it is considered done. **Fix every finding until there are zero High /
Medium / Low risk alerts** (or suppress a false positive with a documented reason).

```bash
# Baseline (passive: spider + passive rules — no attack payloads, no data changes)
docker run --rm -t zaproxy/zaproxy zap-baseline.py -t https://<host>:8990

# Full active scan sends SQLi/XSS payloads and can create/modify data via the API —
# run ONLY against a clean/scratch instance, with explicit approval.
```

The app already sets a strong header/cookie baseline via `SecurityHeadersMiddleware`
(`glogarch/web/app.py`): strict CSP, HSTS, `X-Frame-Options: DENY`, `nosniff`,
Referrer/Permissions-Policy, COOP/COEP, and `HttpOnly; SameSite=Strict; Secure`
cookies — so most common ZAP header/cookie findings are pre-empted.

Save each scan report under `zap/<YYYY-MM-DD>/` (JSON + summary). **Do NOT commit these to GitHub** (they contain scan-target hosts) — `zap/` is git-ignored.

### What a user sees and clicks on every page (v1.45.1)

- [ ] Graylog Ops opens on Overview with its list; each of the five tabs shows its own part only and sets the `#` of the address; `/cluster-ops#refused` opens that tab; a button in Overview leads to the right tab (`scripts/ui-sim-test.py`, `tests/test_cluster_ops.py`).
- [ ] Graylog Ops: while a watch runs under Missing messages, switching to another tab and back does not stop it.
- [ ] `scripts/ui-sim-test.py`: on 15 pages every visible dropdown is really clicked and must open (setting the value from code does not count), list bullets stay inside their box, a form row is level, and every `num` column is right-aligned.
- [ ] Graylog Ops → test port: the button is as tall as the fields beside it.
- [ ] Graylog Ops → Fields per index set: the index limit is the one of the index (`GET <prefix>_deflector/_settings/index.mapping.total_fields.limit?include_defaults=true`), not the search limit; a server without an OpenSearch connection shows "Not read" (`tests/test_clause_limit.py`).
- [ ] Graylog Ops → a field already pinned in the index set shows "Pinned" and no pin button (`tests/test_cluster_ops.py`).
- [ ] Capture running, a list open: it stays open past the next refresh.

### Graylog Ops: performance (v1.46.0)

- [ ] `tests/test_ops_perf.py`: every rule with figures that must and must not raise it, every finding in three languages, the last full stage is named as the bottleneck, counters that restart, missing metrics, trend gaps (an outage is a gap, a changed interval is not), retention, settings, the check while Graylog does not answer, the notification with the real function.
- [ ] `tests/test_chart_extremes.py`: the trend chart with 1 point, all zero, huge values, gaps, 7 days.
- [ ] `scripts/ui-sim-test.py`: Performance opens, "Measure now" fills the six stages, each stage opens its details when clicked, the charts are drawn, the PDF downloads.
- [ ] **Load test on a disposable Graylog, never on production**: (A) OpenSearch limited in CPU or disk while messages arrive: the bottleneck is OpenSearch / Output Buffer, not the Process Buffer that fills behind it. (B) one processor thread and a slow pipeline: the bottleneck is the Process Buffer, and the pipeline is named as the step that takes the time.
- [ ] A node whose own API address cannot be reached shows "Not read" for CPU, memory and disk, and the rest of the page still works.
- [ ] AI explanation: opens in AI Chat, uses the figures of the page only, and names the same bottleneck.
- [ ] Read every page of the PDF.
- [ ] Performance switched off in Settings: no sample is taken, and the page says so.
- [ ] `tests/test_perf_cluster_metrics.py`: Graylog leaves out a node that answers too late, so names are read in parts and a missing node is asked again; a slow lookup that is rarely called is not a cause; single ones are in the page, the PDF and the material for the model.
- [ ] `tests/test_ops_perf.py`: only the finding about discarded messages may speak of lost messages; two findings must not use one parameter name for different things.
- [ ] "Measure now" on a site with more than 100 extractors: every node lists "Single extractors and lookup tables". A test stack has too few extractors to show this defect.
- [ ] `tests/test_reports.py`: a lone value in a PDF line chart is drawn as a point.
- [ ] No function name is defined twice across the page scripts (`tests/test_static_sweeps.py::test_no_page_function_is_defined_twice`): they share one scope, and the second one silently replaces the first.
- [ ] `scripts/ui-sim-test.py`: Acknowledge, Close and Reopen of a security incident are clicked with the mouse; each sends its status and the list shows it.
- [ ] `scripts/ui-sim-test.py`: fields side by side in the report form are level in both content modes, with and without the time range field, in all three languages.
- [ ] `scripts/ui-sim-test.py`: on every page, controls side by side have the same height, no tab row has a scrollbar and no table reaches past its card.
- [ ] `scripts/ui-sim-test.py`: every visible button is hovered in both themes; its text keeps a contrast of at least 3:1.

### Sign-in security and the system log (v1.47.0)

- [ ] `tests/test_login_security.py`: salted hash, a hash of an earlier version still signs in and is replaced only after success, a config file that cannot be written does not stop the sign-in, damaged hashes refuse.
- [ ] `tests/test_login_security.py`: five failures pause the name, the pause ends by itself and stays at 5 minutes at most, other addresses and names are not affected, an unreachable Graylog is not counted.
- [ ] `tests/test_login_security.py`: an unknown typed name is in neither the audit log nor the system log; a known one is.
- [ ] `tests/test_login_security.py`: one event is one line, no colour codes outside a terminal, a traceback shows no local variables, no password or token in any entry.
- [ ] `tests/test_login_security.py`: only a new archive gap is reported; the gaps present at start are counted once.
- [ ] Upgrade: with a `localadmin` hash of an earlier version in `config.yaml`, sign in after the upgrade, restart, sign in again.
- [ ] Live: six wrong passwords for `localadmin` show the pause with its seconds in all three languages and both themes; after the pause the right password works.
- [ ] Live: `journalctl -u jt-glogarch` shows the version at start, the sign-ins and no colour codes.
- [ ] `scripts/ui-sim-test.py`: the pause after too many failed sign-ins is shown with its seconds in all three languages.

### Refused fields: several at once, decimal numbers, reasons (v1.62.0)

- [ ] `tests/test_cluster_ops.py`: a type race is recognised in both directions as the same row, a too long value names its field, every other failure keeps a short reason without document id or secret.
- [ ] `tests/test_cluster_ops.py`: only fields seen with number types alone are offered as decimal number; anything else is string.
- [ ] `tests/test_cluster_ops.py`: a list with one bad entry is refused before anything is sent; when Graylog refuses one field, those set before it are recorded and shown as pinned.
- [ ] `scripts/ui-sim-test.py`: tick boxes, select all, one question per index set and the pinned label, by real clicks. The answers are made in the test, so no field type is changed.
- [ ] Live on a test Graylog: without a pin, messages with whole numbers and decimals sent in parallel right after a rotation lose some; with the field pinned as decimal number, none over four rotations.
- [ ] Upgrade: "other" failures counted by an earlier version show that no reason was kept.

### Operation Audit port taken (v1.69.0)

- [ ] `tests/test_audit_bind.py`: with the UDP port taken, or an address that is not of this host, the service starts, `/api/audit/status` and `/api/health` say why, health stays healthy, and the port is used as soon as it is free.
- [ ] `tests/test_audit_bind.py`: one notification after five tries, naming the port and not nginx.

### Two-step sign-in (v1.69.0)

- [ ] `tests/test_two_step.py`: the codes are those of RFC 6238 and of an independent library; the QR code is the same, point by point, as that of an independent library.
- [ ] `tests/test_two_step.py`: a code works once, also with 40 requests at the same time; five wrong ones pause the account, the right code does not help during the pause, and the pauses grow up to an hour.
- [ ] `tests/test_two_step.py`: with the password alone no page and no API answers, two-step sign-in can be neither set up anew nor turned off, and the waiting step ends by itself, with a sign-out and with a restart.
- [ ] `tests/test_two_step.py`: a database error while signing in lets nobody in, and the page says that the database cannot be written.
- [ ] `tests/test_two_step.py`: a recovery code works during a pause; a pause or a used code from a time when the clock was ahead does not lock the account.
- [ ] `tests/test_two_step.py`: a session ends 8 hours after the sign-in although pages were opened meanwhile; turning two-step sign-in on ends the other sessions of the account only, also after it was turned off on the command line.
- [ ] `tests/test_two_step.py`: a Graylog account is the same account whichever way its name is typed and with an API token.
- [ ] `tests/test_two_step.py`: requiring it asks for the own account first, accounts without it set it up while signing in, and an administrator cannot reset the own account.
- [ ] `tests/test_two_step.py`: neither the key nor a recovery code is in an API answer, a later page, the audit log or the output of the command.
- [ ] `scripts/ui-sim-test.py`: turned on from the sidebar, refused code, recovery code, the list in the settings and turned off, by real clicks. It is the last part and leaves the account as it was.
- [ ] Live: scan the QR code with a real phone, sign in with its code in all three languages and both themes, also at phone width.
- [ ] `scripts/ui-sim-test.py`: Enter in the code field does not choose between new recovery codes and turning it off.
- [ ] Upgrade: every account signs in with the password alone as before; the settings show that nobody uses it.

### A page whose data cannot be read (v1.71.0)

- [ ] `scripts/ui-sim-test.py` block 1a answers every `/api/` request with HTTP 500 and opens all 15 pages: each one shows the error, none keeps a visible "Loading", and there are no JS errors. A new page goes into that list in the same release.
- [ ] Same block: pressing Save on the notification page and on the seven settings forms sends nothing, because the form was never filled. With `formWasRead()` switched off, the check lists all seven addresses.
- [ ] By hand: with a list on the screen, stop the service. The rows stay; after a reload the page says that loading failed.

### Archives dated in the future, and what the ISO 27001 records leave out (v1.71.0)

- [ ] `tests/test_archives_dated_ahead.py`: with one archive dated next year, a scheduled export starts after the newest ordinary archive in both modes, the card, the alert and the report count no missing days for it, and the disk estimate uses the days that hold an archive.
- [ ] `tests/test_report_evidence.py`: archiving that stopped shows the days after the last archive and "some records"; one day without archives at the end is not reported; the newest gaps are listed, not the oldest.
- [ ] `tests/test_report_evidence.py`: checks by hand are in the table, altered archives have their own column, and a check stored by an earlier version counts them as well.
- [ ] `tests/test_report_evidence.py`: every action written to the audit log is in the list of changes or in the list of what changes nothing. An unknown one shows as "Other operations".
- [ ] `tests/test_security_settle.py`: an incident is only replaced by a newer one that includes every address, account and host of it (two visitors of one decoy).
- [ ] `tests/test_settings_api.py`: the last server cannot be removed while no local admin password is set.
- [ ] Live: a scheduled integrity check with an altered archive ends as failed, the note names the number in three languages, and one notification arrives.

### Setup wizard, other sites and file rights (v1.70.0)

- [ ] `tests/test_settings_api.py`: once the emergency password is set, neither an old cookie nor a second browser can use the wizard. Without any Graylog server the wizard needs a sign-in and has no password step.
- [ ] `tests/test_settings_api.py`: a change requested with `Sec-Fetch-Site: cross-site` or `same-site` is refused, reading and the own page work.
- [ ] `tests/test_upgrade.py`: the database loses the read right of other accounts and keeps that of the group; a backup is mode 0640, earlier ones lose the right of other accounts only, files of others stay as they are, and a failed backup leaves no file.
- [ ] `tests/test_os_upgrade_paths.py`: both upgrade scripts back up without the installed package, and a file system that refuses a change of mode does not stop them.
