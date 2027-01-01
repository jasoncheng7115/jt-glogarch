# jt-glogarch v1.71.2

**Language**: **English** | [繁體中文](README-zh_TW.md) | [日本語](README-ja.md)  
**Website**: <https://jasoncheng7115.github.io/jt-glogarch/>

**Graylog Open Archive** — Archive & restore logs for Graylog Open (6.x / 7.x)

[![License](https://img.shields.io/badge/License-AGPL%20v3-blue.svg)](LICENSE)
[![Version](https://img.shields.io/badge/version-1.71.2-green.svg)]()
[![Python](https://img.shields.io/badge/python-3.10%2B-blue.svg)]()

Graylog Open does not include the Archive feature available in the Enterprise edition.
**jt-glogarch** fills this gap by providing a complete log archival and restoration
toolkit, supporting **two export modes**:

1. **Graylog REST API** — Standard, works with any Graylog Open install
2. **OpenSearch Direct** — Bypasses Graylog and queries OpenSearch directly (~5× faster)

It exports logs to compressed archives (`.json.gz`) with SHA256 integrity verification,
and can restore them back into any Graylog instance via GELF (UDP / TCP).

> **Author:** Jason Cheng ([Jason Tools](https://github.com/jasoncheng7115))
> **License:** AGPL-3.0-or-later



---



## Table of Contents

- [Features](#features)
- [Architecture & How It Works](#architecture--how-it-works)
- [Use Cases](#use-cases)
- [Quick Start](#quick-start)
- [Installation Details](#installation-details)
- [Configuration](#configuration)
- [Web UI Guide](#web-ui-guide)
  - [Dashboard](#dashboard)
  - [Archive List](#archive-list)
  - [Record Search](#record-search-since-v1140)
  - [Job History](#job-history)
  - [Schedules](#schedules)
  - [Notification Settings](#notification-settings)
  - [System Logs](#system-logs)
  - [Operation Audit](#operation-audit)
- [Import (Restore) Workflow](#import-restore-workflow)
- [Performance & Tuning](#performance--tuning)
- [CLI Reference](#cli-reference)
- [Troubleshooting / FAQ](#troubleshooting--faq)
- [License & Author](#license--author)



---



## Features


### Dual Export Modes

| Feature | Graylog API | OpenSearch Direct |
|---|---|---|
| Speed | ~730 records/s | ~3,300 records/s |
| Pagination | Time-window (works around 10K offset limit) | `search_after` (no limit) |
| Stream filter | ✅ Yes | ❌ No (per index) |
| Requires | Graylog API token | OpenSearch credentials |
| Memory guard | Graylog heap from GC metrics: paces itself, pauses on real pressure | N/A |
| Best for | Stream-specific exports, clusters where OpenSearch is locked down | Bulk historical exports, time-sensitive jobs |
| Graylog 7 Data Node | ✅ Supported | ✅ Beta: connect Data Node access first (see below) |

> **Graylog 7 Data Node (beta, since 1.19.0):** a Data Node's OpenSearch accepts only client certificates, and jt-glogarch can ask your Graylog to issue one: **Settings → Graylog servers → Edit → Graylog Data Node (beta) → Connect Data Node**. From then on **OpenSearch Direct export** and **OpenSearch Bulk import** work for that server; until you connect, use Graylog API export and GELF import.
>
> - **Needs:** the server's Graylog account is an Admin (Graylog permission `ca_clientcert:create`), and this host reaches port 9200 of every Data Node. The dialog fills in the addresses Graylog reports (`https://<hostname>:9200`); if a hostname does not resolve here, put the IP address instead.
> - **What it gets:** Graylog signs a certificate with the cluster's own CA and maps it to the OpenSearch role `all_access`. The read-only role `readall` cannot list indices or aliases (measured on 7.2.2), so it is not enough for an export. The key, certificate and CA are kept in `certs/datanode/<server>/` next to `config.yaml`, mode 0600 for the service user, and are never shown by the UI or the API. The server certificate is always checked against that CA; tick *Also check the Data Node hostname* to verify the name as well.
> - **Renewal:** automatic, a third of the lifetime before it expires (default lifetime 90 days), before each OpenSearch Direct run and in a daily check at 04:45. If the certificate is refused (for example its role mapping was removed) it is issued again. If it still cannot be used, a scheduled OpenSearch Direct run archives through the Graylog API and notifies you, so archiving does not stop.
> - **Disconnect** removes the certificate from the OpenSearch role mapping and deletes the files. It asks first when a schedule exports that server with OpenSearch Direct.
> - Detection now reads `GET /api/system/cluster/datanodes`; the old `GET /api/datanodes` probe answered 404 on 7.2.2, so earlier versions did not recognise a Data Node there.
> - Tested end to end with `scripts/e2e-datanode-test.py` on Graylog 6.3.15, 7.0.15, 7.1.11 and 7.2.2 with their own Data Nodes (OpenSearch 2.15.0, 2.19.3, 2.19.5 and 3.7.0): OpenSearch Direct export, Bulk import found by Graylog Search, renewal, recovery after the role mapping was removed, and the scheduled fallback. Graylog 6.3 takes a single role in its certificate request; jt-glogarch handles both forms.

> **Graylog API mode & `index.max_result_window`:** Graylog API export uses time-window offset pagination bounded by OpenSearch's `index.max_result_window` (default **10000**). jt-glogarch keeps every request within this limit automatically, so on a default cluster **no change is needed**. However, if your cluster has **lowered** `max_result_window` below 10000, API-mode export can fail with `500 Result window is too large`. Restore it to at least the default:
>
> ```
> PUT <index>/_settings
> { "index.max_result_window": 10000 }
> ```
>
> For extreme single-millisecond bursts (>10000 messages sharing one millisecond, which offset pagination cannot split), use **OpenSearch Direct** mode instead.


### Smart Deduplication

- **Same-mode** exact match prevents re-exporting identical time ranges
- **Cross-mode** coverage check prevents duplicates when switching between API and OpenSearch
- **Resume from interruption** — completed chunks are never re-exported


### Archive Management

- **Streaming write** — never holds all messages in memory
- Auto file splitting at configurable size (default 50MB)
- SHA256 integrity verification with `.sha256` sidecar files (`--workers N` for parallel)
- **Optional tamper-evidence** — keyed HMAC-SHA256 + off-box ledger detects deliberate tampering, not just corruption (see below)
- Scheduled SHA256 re-verification
- Retention-based auto-cleanup (with write-in-progress race guard)
- **Off-site copies (optional)** — every archive is also copied to a NAS folder or S3-compatible storage and checked by SHA-256
- **Restore drill (optional)** — one archive at a time is restored into a temporary index and compared; the history downloads as CSV
- Rescan archives from disk (detect orphan / missing files)
- **DB backup** — `glogarch db-backup` online snapshot with auto-prune
- **DB rebuild** — `glogarch db-rebuild` reconstruct metadata DB from archive files (disaster recovery)
- **SBOM** — `glogarch sbom` CycloneDX 1.5 list of what this host runs (see *Software Bill of Materials*)


### Archive Tamper-Evidence (optional, since v1.12.0)

By default every archive carries a **SHA256** (detects corruption). You can
optionally enable a **keyed HMAC-SHA256** so tampering is detectable even against
an insider who can edit *both* the archive file **and** the database — plain
SHA256 can't (they'd just update both to match). **Off by default**; enable it
only where you need it.

```yaml
# config.yaml
integrity:
  enabled: true
  hmac_key_file: /opt/jt-glogarch/.hmac_key   # or supply the key via the JT_HMAC_KEY env var
  ledger_enabled: true
```

```bash
sudo -u jt-glogarch glogarch integrity-init      # generate the secret key — BACK IT UP OFF-BOX
# set integrity.enabled: true in config.yaml, then:
sudo -u jt-glogarch glogarch integrity-seal      # seal existing archives (attests from now on)
sudo -u jt-glogarch glogarch verify              # reports TAMPERED (HMAC mismatch) vs CORRUPTED (SHA256)
sudo -u jt-glogarch glogarch integrity-manifest -o /off-box/manifest.json   # keep a hash ledger off the host
```

- **Key precedence:** env `JT_HMAC_KEY` (base64/hex) > `hmac_key_file` (mode 0600).
- **Root-proof mode:** don't store the key file — pass `JT_HMAC_KEY` only at
  seal/verify time and keep the manifest off-box; then even a root/service-user
  attacker who rewrites the files + DB is caught against the external copy.
- **`verify`** (and scheduled verify) flags a sealed archive whose keyed HMAC no
  longer matches as **`TAMPERED`** (red badge + a 🚨 notification), distinct from
  `CORRUPTED` (SHA256).
- **Honest limit:** sealing an already-tampered file only attests it *from now on*
  — it can't prove the past. Losing the key falls back to SHA256 only.

See [CONFIG.md](CONFIG.md) → `integrity` for full details.


### Import (Restore)

Two import modes (selectable in the import dialog):

- **GELF (Graylog Pipeline)** — default. Sends each message via GELF TCP/UDP
  through the full Graylog input → process → indexer chain. Compatible with
  pipeline rules, extractors, stream routing, and alerts.
- **OpenSearch Bulk** — direct write to OpenSearch via `_bulk` API. 5-10×
  faster, skips Graylog processing entirely. For "restore as-is" use cases.

Both modes:
- Preserve original `timestamp`, `source`, `level`, `facility`, and all custom fields
- Run a complete pre-flight compliance check before any data is sent
- Reconcile after import: 0 indexer failures = compliance pass

GELF mode also has:
- **Flow control** — pause/resume, real-time speed adjustment
- **Journal monitoring** — auto-throttle based on target Graylog journal status (Graylog API)


### Web UI

- **Dashboard** — Grafana-style sparkline stat cards, server status, recent jobs
- **Archive List** — Filtering, sorting, batch operations, drag-to-select timeline
- **Record Search** — Search inside the archives themselves without restoring anything: pick a time range, match terms and field filters, matches highlighted in place, download the whole result set as CSV or JSON Lines
- **Job History** — Real-time progress (SSE), elapsed time, cancel, source/mode badges
- **Schedule Management** — Cron editor, inline progress, "Run Now"
- **Notification Settings** — 7 channels with language selection
- **System Logs** — Real-time log viewer + audit log
- **Operation Audit** — Track who did what on Graylog (60+ operation types, filterable, sensitive operation alerts)
- **Reports** — Generate branded PDF reports from Graylog dashboards and archive statistics; "Generate" can take a one-off From/To for that run only, without changing the report (gradient cover, table of contents, KPI summary, header/footer/page numbers, CJK fonts). Scheduling + email delivery. Needs the optional render engine (headless Chromium): run `sudo bash scripts/install-report-engine.sh` to enable. **Since v1.70.0** a report can include the records for an ISO 27001 audit (off by default): for 12 controls of Annex A, what is on record about archive coverage, integrity checks, restore drills, sign-ins and changes, monitoring and incidents. It shows records and does not state conformity.
- **Content Packs (since v1.18.0)** — View, edit, install, uninstall, download and upload the content packs on each connected Graylog, plus a Jason Tools library (the published packs below; a site's own packs stay local). Preview a dashboard's layout, see what an install would do on that Graylog before it happens, and review every edit as a diff; an edit is saved as a new revision, so nothing installed changes.
  - **Public packs:** only packs the author has released are listed here.
    - Built into the Jason Tools library (since v1.18.1): **Windows Active Directory**, **Linux 登入與 SSH** (Linux SSH and sudo logins), **Apache HTTP Server**, **QNAP NAS**, **SQL Server**, **Windows 登入事件** (Windows logon events), **Synology NAS** (the last three since v1.36.0), **FortiADC**, **FortiWAN**, **Proxmox VE**, **Microsoft DNS Server**, **NetFlow**, **PCAP 封包分析** (PCAP packet analysis) (the last six since v1.37.0), **BIND DNS** and **UCS 網域控制站** (UCS domain controller) (these two since v1.39.2; their guides include the BIND and UCS side settings), **Wazuh**, **UniFi**, **Nginx**, **IIS** and **Hyper-V** (these five since v1.41.2), **VMware vCenter** (since v1.41.3), **Linux auditd** (since v1.41.4). Install them from the Content Packs page; each download comes with an SOP (.md) for a new install, an upgrade from an earlier version and an uninstall.
    - Separate download: [CubeCOS / OpenStack Log Pipeline](https://github.com/jasoncheng7115/it-scripts/blob/master/graylog/cubecos_contentpack_graylog63.json), 1 pipeline and 147 rules for CubeCOS, OpenStack, Ceph and Masakari logs (the pack states Graylog 6.3 or later). Download it there and upload it on the Content Packs page.
- **Graylog Ops (since v1.42.0)** — who sent the messages Graylog could not store. Graylog Open records no input or source for a write failure; this page works the sender out from the messages that did get in with the same field (certain / likely / unknown), counts failures per field and day, lists fields typed differently in different indices before they drop messages, and shows each index set's field count against the cluster's own limit above which a search without a field name is refused (OpenSearch's indices.query.bool.max_clause_count, read from OpenSearch). "Pin as string" or "pin as decimal number" (since v1.62.0, several fields at once) sets Graylog's own custom field type on an index set (applies at the next rotation, made with the signed-in user's Graylog account, audited). The scheduled check runs hourly by default (it can be turned off on the page); a new sender is notified once.
- **Graylog Ops: a sent log does not show in Search (since v1.43.0)** — watch a Graylog input while the device sends one log, and the page says where it stopped: input not running, nothing arrived, format not readable, dropped by a rule, processing paused or behind, refused by OpenSearch, or stored with a wrong time. Or open a temporary UDP/TCP port on the jt-glogarch host to see what the device really sends, its likely format and the input type that reads it. Reads only; nothing changes in Graylog.
- **Graylog Ops: the text and the sender of refused messages (since v1.44.0)** — an optional capture agent on each Graylog host keeps the recent input traffic in memory and hands over only the messages OpenSearch refused. The page shows who sent them and what they said, and can send them again into an index set of their own (`jt_failures`), where the refused value is stored as text and can be searched. The agent runs under an account that may read packets and nothing else, opens no port and writes nothing to disk. Inputs with TLS and Beats inputs cannot be read.
- **Graylog Ops: performance (since v1.46.0)** — which stage slows Graylog down and why: the way of a message from the input over the buffers and the disk journal to OpenSearch, with live figures and the bottleneck marked, CPU, memory and disk of every node, trends, and a recommendation with the figures it rests on. A notification when a bottleneck lasts, a PDF report, and an explanation by your language model. Read-only: no Graylog or OpenSearch setting is changed.
- **Alerting (since v1.17.0)** — Graylog event definitions and notifications in bulk: quick filters, title-tag chips (`[Vendor]` / `Product - `), multi-keyword search (`checkpoint -notif:Zulip`), shift-click and select-all-matching, then add / remove / replace a notification on hundreds of definitions at once. Every change is previewed first, keeps each definition enabled or disabled, skips definitions someone edited in Graylog meanwhile, runs as a Task Log job and can be undone from Change history. A health check lists enabled definitions nobody is notified about, notifications that were deleted or are unused, and definitions that never or no longer match. Changes are made with the logged-in user's own Graylog account (its permissions apply); the password is exchanged for a Graylog session at login and never stored.
- **Security Incidents (since v1.20.0, off by default)** — On a schedule, counts security events in Graylog (failed logins, IDS alerts that were not blocked, WAF events) and groups them into incidents: brute force from one source, password spraying (one source, many accounts), one source or one account failing on many hosts, a login that succeeds after failures from the same address, IDS alerts not blocked, web scanners. Only counts are read (Graylog's aggregation API, 6–7 searches per run), never the messages, and a run is skipped while Graylog is under memory pressure. Incidents carry first/last seen, a NEW badge (not seen for 90 days), and a link to the events in Graylog search; an ongoing incident is notified once, not every run. A coverage table shows, per detection, whether this site's events carry the field it needs, so a detection that cannot work says so instead of showing zero. Field names follow the GIM convention (`event_category`, `event_outcome`, `source_ip`, `user_name`); each detection also tries the usual alternate (`client_ip`) and can be tuned or excluded per site.
- **Security overview (since v1.29.0)** — The Security Incidents page opens on an overview: open incidents, active investigations, ATT&CK techniques watched, a 14-day chart of new incidents by severity, the top detections and techniques, and the riskiest entities.
- **Threat intelligence (since v1.28.0, off by default)** — Public lists of known-bad addresses (Spamhaus DROP IPv4 + IPv6, Tor exits, abuse.ch Feodo Tracker; since v1.41 also CINS Army, blocklist.de, Emerging Threats compromised hosts, IPsum and C2IntelFeeds, each chosen on the page), downloaded daily; listed incident sources are marked, score higher and are explained to the AI analysis.
- **MISP (since v1.61.0, off by default)** — The indicators of your own MISP server are read once a day with a read-only key and used like the public lists; the mark on an incident names the MISP event.
- **Correlation rules from a description (since v1.54.0)** — Say in your own words what a rule should find. The LLM server writes a draft with the fields and queries of the site, jt-glogarch checks it against Graylog, and it opens in the editor for review. Nothing is saved or enabled by itself.
- **AI threat hunt (since v1.55.0)** — On request or every day, fixed searches find accounts, login sources, programs, event actions, IDS signatures and often queried DNS names of the last 24 hours that the 7 days before did not have, and accounts that changed settings or sent mail for the first time in 7 days. The LLM server looks closer at them and names what a person should check, with the reason and a link to the logs. It opens no incident and changes nothing. Off by default.
- **Decoys (since v1.71.0)** — Enter accounts, addresses, paths, files or texts that nobody has a reason to use. One record that names one opens an incident with the source. The names can be checked against the last 30 days before they are saved, and the site's LLM can propose names in the style of the site. Empty by default.
- **Regular connections to one outside address (since v1.71.0, off by default)** — A program under remote control connects to its server at a fixed interval. This detection reports hosts that do so towards networks new to the site, after learning for 7 days. Needs firewall records.
- **Quick check between two analyses (since v1.67.0)** — Every few minutes, only the detections of an attack going on now (password guessing, IDS alerts let through, web scans, a combined attack) are run over the last minutes, with the same limits as a full analysis, so such an attack is noticed sooner. It is skipped while Graylog is under load. Off by default.
- **Block list for firewalls (since v1.56.0)** — A text list of addresses at a secret URL that FortiGate, PAN-OS, OPNsense, pfSense and other firewalls can read; a rule on the firewall does the blocking. The AI analysis can propose an address, a person approves it, and every entry has an end time. Since v1.67.0 an attacking address can also be blocked for a few hours without a person when fixed conditions and the AI verdict agree (separate switch, off by default, can be observed first). Internal, public DNS, protected and the site's own addresses are refused. jt-glogarch holds no firewall account. Off by default. See [BLOCKLIST.md](BLOCKLIST.md).
- **What came of an attack, by attacker (since v1.66.0)** — Every web scan, password guessing and IDS incident says how far the attacker got according to the site's own records: refused, no sign of success, needs a look, or cannot be told, with the paths that got an answer, the accounts that signed in and the inside hosts that called back. The Attackers tab groups the open incidents by external address, those that need a look first. One address attacking in several ways becomes one incident; requests for exposed AI services and log text written as an order to an AI can be detected too.
- **Closing what is over (since v1.68.0)** — Lists the open incidents that have a reason to be closed, for example an attack whose records show no sign of success or a host that sends again, and closes them together after a look; what was closed together can be opened again. It can also run after each analysis (off by default). Incidents that need a person are left out.
- **Correlation rules (since v1.49.0)** — Connect several kinds of events about the same account, address or host within one time window into one incident, for example many failed logins followed by a successful one. Written in a form or as YAML, with versions, examples, an observe mode that only lists what a rule finds, and a backtest over the last 7, 30 or 90 days (also for Sigma rules).
- **Sigma rules (since v1.27.0)** — Paste a Sigma detection rule: it is converted to a Graylog query (shown first, tested against the last 24 hours, saved disabled) and runs with every security analysis; matches become incidents with the rule's title, level and ATT&CK tags. What cannot be converted is refused with the reason; an expression too large for OpenSearch is searched wider, and the rule says so. A per-site field map maps Sigma's field names to yours.
- **SigmaHQ rule library (since v1.33.0, off by default)** — Downloads SigmaHQ's official rule packages (checked daily), converts every rule with your field map and marks the fields your Graylog has never seen, so you can pick the rules that can actually match here; added rules start disabled and follow later releases.
- **Weekly security summary (since v1.32.0, off by default)** — A scheduled summary of the week through the notification channels: new and open incidents, investigations, top detections and entities, AI verdicts, suppressions, and above all whether the analysis actually ran.
- **Daily security briefing (since v1.50.0, off by default)** — The last 24 hours against the seven days before: new incidents, what waits for a decision, the three sources or subjects with the highest risk and why, and hosts that stopped sending logs.
- **Suppressions (since v1.31.0)** — Mark a detection on an entity (or a network) as known and accepted, with a reason and an expiry: the detection keeps running and counts its matches on the suppression, but opens no incident and sends no notification. Since v1.41 a suppression may carry a condition (a Graylog query, e.g. one address and port): only the events matching it are taken out, and the rest of the detection still counts. Together with the site's own public addresses (Security settings, up to 10,000 entries since v1.57.1), this known-benign list is also given to the AI chat, scheduled questions and incident analysis, so accepted traffic is not reported as a threat. Since v1.57 an entry can also be added before any incident exists.
- **Field mapping (since v1.35.0)** — The built-in detections read GIM field names (what the Jason Tools parsing packs write). If your logs keep the peer address, the account or the event type under other names, say where in Security → Settings → Field mapping; *Find fields* looks at the last 7 days of matching events in Graylog, shows which fields hold what and how many events have them, and names the inputs whose events have nothing extracted (they need a parsing rule). Since v1.48.0 *Fill in for a log format* puts ready values into the boxes for Windows (Winlogbeat, NXLog), Fortinet FortiGate, Sophos Firewall, Suricata and ModSecurity 2/3.
- **Unusual message volume (since v1.30.0, off by default)** — A host or event category sending far more than it usually does at this time of day (at least 5x the median of the same hour over the last 14 days, and outside its usual spread) becomes an incident, after 7 days of history.
- **Compared with what is usual (since v1.52.0, off by default)** — Five detections learn first and then report what differs: a login at an unusual time, an account not used for 30 days, a server new to the account, logins from places too far apart, and an important server that connects to a new external network. The incident says what was usual.
- **More unusual behaviour (since v1.58.0, off by default)** — A service account that logs in at a console or over remote desktop, an account that uses administrator rights for the first time in 90 days, and far more files opened, DNS queries or data sent out than usual at this time of day.
- **jt-ipam and Wazuh beside the asset list (since v1.59.0, off by default)** — The asset list shows device types and Wazuh agent states from jt-ipam and suggests devices to add; blind spots names devices without logs and important assets without a working agent. High importance Wazuh alerts become incidents, and hosts with open critical or high vulnerabilities rank higher.
- **Rule upkeep (since v1.60.0)** — Every rule with its incidents of the last 30 days, how many people called harmless and how long its query takes. Rules that fail, are mostly harmless, find too much, are slow or never matched come first.
- **Blind spots (since v1.52.0)** — A check you start lists log sources that are not parsed, sources whose detections are off, assets that send no logs, rules that failed or never match, and clocks that run ahead.
- **Look back in the archives (since v1.53.0, off by default)** — An index of the addresses, names and file hashes in the archives answers whether a value appeared in any archived log, also after Graylog deleted it. The archives can be checked again after every update of the threat lists.
- **Account logged in from a new source (since v1.29.0, off by default)** — A successful login from a source the account has not used for 30 days becomes an incident (ATT&CK T1078), after a 7-day learning period per account.
- **Log source went silent (since v1.26.0, off by default)** — A host that sent logs during the previous day and nothing in the last 2 hours becomes an incident (ATT&CK T1685): logging that stops is how an attacker hides and how a broken forwarder looks.
- **Assets and risk ranking (since v1.25.0)** — Mark the addresses, networks, hosts and accounts that matter, with a criticality; incidents on them are marked, the AI analysis is told, and a risk ranking orders the entities behind the open incidents with every point explained (severity, external source, asset criticality, AI verdict, age). Since v1.50.0 the score falls with time and each entity has its own view: the score over the last 30 days, the incidents it is made of, login sources and accounts, and a timeline of everything recorded about it.
- **Investigations (since v1.24.0)** — Group incidents into a case with an assignee, status and conclusion; an append-only timeline keeps notes and every change, and the case downloads as a Markdown handoff report. Incidents in a case are kept past the retention period as evidence; every change is audited.
- **MITRE ATT&CK mapping (since v1.23.0)** — Each security incident shows the ATT&CK techniques it is evidence of (IDS alerts by signature keywords), and an ATT&CK view lists per tactic which techniques the detections cover and whether each is really watched at this site (the detection is on and the logs carry the field it needs).
- **AI analysis of security incidents (since v1.22.0, off by default)** — An AI button on each incident asks the model for a verdict (malicious, suspicious, benign or unclear), its confidence, the key findings, recommended actions and what would make it harmless. The evidence comes from fixed queries about that incident (exact counts and top values in its time window, successful logins by the same source or account, a few example messages, the entity's earlier incidents), so the model chooses no queries; about ten Graylog searches per analysis. Example messages are sent to the model but not stored. The answer is validated, and an address it names that is not in the evidence is flagged on the page. Optionally, new or escalated incidents are analysed after each run (at most 3 per run, after the notification). Since v1.51.0 the model can look further before its verdict (off by default): it picks checks from a fixed list, only about names and addresses already in the evidence, within limits of rounds, searches and time; every step is shown. People can mark a verdict right or wrong, and write notes about the site that the AI takes into account. Advice only: it changes nothing. "Ask in AI chat" continues the investigation in the chat.
- **AI Chat and MCP server (since v1.21.0, off by default)** — Ask about your logs and incidents in plain language on the AI Chat page: the model looks things up with read-only tools (exact counts and top values through Graylog's aggregation API, security incidents, archive coverage, and the tools of [mcp_graylog](https://github.com/jasoncheng7115/jasontools-mcp/tree/main/mcp_graylog), kept unmodified) and answers with the query it used. Under each answer you can open the exact queries it ran, with their time range and result, and run the same search in Graylog; the answer streams onto the page as it is written. It reads with your own Graylog account, so Graylog's permissions apply; every lookup is in the audit log. Any OpenAI-compatible LLM server works (llama.cpp, vLLM, LM Studio, Ollama's `/v1`); a server outside the private network is refused unless you allow it, because the log data the tools return is sent to it. The same tools are available to external AI clients (Claude Desktop, Open WebUI, opencode) at `/mcp`, authenticated with each user's Graylog API token. mcp_graylog 1.10.2 also covers Graylog's own health: cluster and node metrics, indexer failures, system notifications, and log sources that went silent. **Since v1.37.0** an answer's queries can become a real Graylog dashboard (title, time range, charts and chart types picked in a dialog; built by jt-glogarch, created with your own Graylog session, create-only), a conversation can be turned into a summary PDF by the report engine (the model writes the findings, the charts are the queries asked again, and any number or address in the text that is not in the data is flagged on the first page), and a table with start / end times can be drawn as a timeline.
- **AI chat: what to do with an answer (since v1.45.0)** — Save the outside addresses it names as a block list file (FortiGate, pfSense / OPNsense, plain text, CSV; a file only, nothing is sent to a firewall), save its search in Graylog, send the conclusion to colleagues, compare with an earlier period, and turn your recent conversations into a shift handover. Long chats can be compressed automatically (off by default).
- Dark/Light theme, English/Traditional Chinese/Japanese
- Collapsible sidebar, HTTPS, session authentication


### Notifications

Telegram • Discord • Slack • Microsoft Teams • Nextcloud Talk • Zulip • Standard webhook (HMAC) • Email (SMTP)

Triggers: export complete, import complete, cleanup complete, errors, verification failed, sensitive operations, audit alerts.
Messages in English / Traditional Chinese / Japanese.


### Scheduling (APScheduler)

- **Export** — Cron-based with API or OpenSearch mode
- **Cleanup** — Auto-remove expired archives
- **Verify** — Periodic SHA256 integrity check
- Predefined frequencies (hourly, daily, weekly, monthly first Saturday, custom cron)
- "Run Now" for all types


### Safety & Performance

- **Emergency local login** — when Graylog is offline, login with `localadmin` account (password stored as a salted scrypt hash, generate with `glogarch hash-password`)
- **Two-step sign-in** — each account can ask for a code from an authenticator app (TOTP) after the password, with recovery codes; an administrator can require it for every account (off by default, see [CONFIG.md](CONFIG.md#two-step-sign-in))
- **Health check endpoint** — `GET /api/health` (no auth), returns DB/disk/scheduler status for Prometheus / Uptime Kuma
- **Graylog heap guard** — judges Graylog's heap from its GC metrics, slows the API export down page by page as the heap after GC rises past 70 %, pauses on a full GC or at 90 %, resumes once it clears (stops after 30 min if it never does)
- **OpenSearch transient error retry** — auto backoff on 500/502/503/429
- Concurrent export lock per server + concurrent import lock per archive
- Adaptive rate limiting with CPU-based backoff
- Secret sanitization — passwords/tokens auto-redacted from error messages
- Archive directory ownership auto-repair (root-created dirs auto-chowned)
- **`glogarch streams-cleanup`** — clean up bulk-import-created Streams / Index Sets
- Thread-safe SQLite (WAL mode)
- Disk space monitoring



---



## Architecture & How It Works

### Overview

```
+-----------------+     +------------------+     +------------------+
|  Graylog Open   |     |   jt-glogarch    |     |  Graylog Open    |
|  (Production)   |     |                  |     |  (Query / DR)    |
|                 |     |  +------------+  |     |                  |
|  Logs --------->|---->|  | .json.gz   |  |---->|  Restored Logs   |
|                 | API |  | Archives   |  | GELF|                  |
|  OpenSearch     | or  |  | + SHA256   |  |  or |  Searchable in   |
|  Indices        | OS  |  +------------+  | Bulk|  Graylog UI      |
+-----------------+     +------------------+     +------------------+
      Export (API          Storage + DB             Import (GELF TCP
      or OpenSearch)       + Web UI + CLI           or OS Bulk)
```

### Internal Architecture

```
+--------------------------------------------------------------------+
|                            jt-glogarch                             |
|                                                                    |
|   +-------------+         +------------------------------+         |
|   |   Web UI    | <-----> |  FastAPI + Jinja2 + JS SPA   |         |
|   |   (HTTPS)   |         +------------------------------+         |
|   +-------------+                                                  |
|                                                                    |
|   +-------------+    +-----------------+    +-------------+        |
|   |  REST API   |    |   APScheduler   |    |     CLI     |        |
|   +------+------+    +--------+--------+    +------+------+        |
|          |                    |                    |               |
|          +--------------------+--------------------+               |
|                               |                                    |
|                               v                                    |
|   +------------------------------------------------------------+   |
|   |          Export / Import / Cleanup / Verify                |   |
|   +-------+----------------+----------------+------------------+   |
|           |                |                |                      |
|           v                v                v                      |
|   +-------------+  +---------------+  +---------------+            |
|   |   SQLite    |  |   Streaming   |  |  GELF Sender  |            |
|   |     DB      |  |    Writer     |  |  (UDP / TCP)  |            |
|   +-------------+  +-------+-------+  +-------+-------+            |
|                            |                  |                    |
+----------------------------+------------------+--------------------+
                             v                  v
                    +----------------+  +----------------+
                    |    .json.gz    |  |    Graylog     |
                    | Archive Files  |  |   GELF Input   |
                    +----------------+  +----------------+
```


### Export Flow (Graylog API mode)

1. Build hourly time chunks for the requested range
2. For each chunk:
   - Skip if already archived (same-mode dedup)
   - Skip if covered by OpenSearch archive (cross-mode dedup)
   - Query Graylog Universal Search with stream filter and time range
   - Stream messages directly to gzip file (no full buffering)
   - Compute SHA256, write `.sha256` sidecar
   - Record in SQLite DB
3. Every ~15 s check Graylog (heap from GC metrics, journal, buffers); slow down as its heap after GC rises, pause on real pressure, resume once it clears
4. Send notification with results


### Export Flow (OpenSearch Direct mode)

1. List all OpenSearch indices for the configured prefix
2. Skip the active write index
3. Filter to "keep N most recent" indices (or by time range)
4. For each index, **single-scan** the entire index sorted by timestamp
5. Split documents into hourly archive files as scan progresses
6. Each completed hourly file is recorded immediately (resume-friendly)
7. Send notification with results



---



## Use Cases


### 1. Compliance — Long-term Log Retention

Your security team requires 1 year of authentication logs, but Graylog Open's index
retention is set to 90 days for performance. Schedule a daily export of the
authentication stream and let `jt-glogarch` archive everything beyond 90 days to
cheap storage.

> Setup: Schedule → Daily 03:00 → API mode → Stream filter `authentication-stream`


### 2. Forensics — Restore Old Logs for Investigation

A security incident from 6 months ago needs investigation, but those logs were
rotated out of Graylog. Find the relevant archive on the Archive List page,
click "Import", point at your active Graylog instance with GELF UDP, and re-inject.

> Workflow: Archive List → Filter time range → Select archives → Batch Import → GELF UDP


### 3. Migration — Move from Old to New Graylog Cluster

Export everything from the old cluster via OpenSearch Direct (fast bulk export),
then import to the new cluster via GELF.

> Workflow: OpenSearch Direct mode → Export by index → Transfer files → Import to new GELF


### 4. Disaster Recovery — Off-site Archive

Schedule daily exports to a mounted NFS / S3 / cloud storage location. Even if
your Graylog cluster dies, you have searchable archives.

> Setup: Mount remote storage to `/data/graylog-archives` → Schedule daily export


### 5. Cost Reduction — Reduce Hot Storage

Your OpenSearch hot tier is expensive. Archive older indices to compressed
storage (~10× compression ratio) and rely on the active OpenSearch only for
recent searches.

> Setup: OpenSearch mode → Export "keep recent 30 indices" → Cleanup with retention 90 days


### 6. Operation Audit — Independent Tracking of Graylog Admin Actions

Compliance frameworks (ISO 27001, PCI-DSS, GDPR, etc.) require an audit trail
of administrator actions, but Graylog's built-in audit log is managed by
Graylog itself — **any user with admin rights can delete or tamper with it**,
which makes it untrustworthy from an auditor's perspective. `jt-glogarch`
side-channels every API call that passes through nginx into a SQLite database
that **Graylog admins cannot access**. It captures 60+ operation types
(create / modify / delete of streams, pipelines, users, searches, content
packs, lookup tables, etc.), supports real-time notifications for sensitive
operations (multi-channel), and a heartbeat detector that alerts immediately
if nginx forwarding is disabled.

> Setup: Operation Audit page → Get nginx config template → Apply on each Graylog node → Enable notifications



---



## Quick Start


### Requirements

- Python 3.10+
- Graylog 6.x or 7.x (Open edition)
- OpenSearch 2.x (optional, for direct mode)
- Linux: Ubuntu 24.04 or newer, Debian 12 or newer (RHEL 9 also tested)


### Install (5 minutes)

```bash
# 1. Clone the repository
sudo git clone https://github.com/jasoncheng7115/jt-glogarch.git /opt/jt-glogarch
cd /opt/jt-glogarch

# 2. Run the install script (creates user, dirs, SSL cert, systemd service)
sudo bash deploy/install.sh

# 3. Edit the config with your Graylog details
sudo vi /opt/jt-glogarch/config.yaml

# 4. Start the service
sudo systemctl enable --now jt-glogarch

# 5. Open the Web UI
echo "Open: https://$(hostname):8990"
```

Login with your Graylog credentials.

### Upgrade

jt-glogarch supports **two** upgrade paths. Both back up the database first,
never overwrite `config.yaml`, and restart the service — the difference is only
in how the new code reaches the host.

#### A. Online upgrade (host has internet)

**Recommended — always runs the latest upgrade script (single run, any version):**

```bash
curl -fsSL https://raw.githubusercontent.com/jasoncheng7115/jt-glogarch/main/deploy/upgrade.sh | sudo bash
```

This fetches and runs the **newest** `upgrade.sh` directly, so a big jump (e.g.
1.7.9 → latest) installs the code **and** all runtime deps (incl. the PDF-report
Chromium + CJK font) in **one** run — and it includes the current data-safety
fixes. It then pulls the repo, snapshots `jt-glogarch.db` into
`/var/backups/jt-glogarch/`, applies new config defaults, force-reinstalls the
package, and restarts. Safe to run while jt-glogarch is active.

<details><summary>Alternative: run the on-disk script</summary>

```bash
sudo bash /opt/jt-glogarch/deploy/upgrade.sh
```

Works too, but note that on the **first** run this executes the *old* script
already on your box:

- If you're on **< 1.10.4**, prefer the `curl | sudo bash` form above — the old
  script's git-stash step could disturb untracked files. From 1.10.4 the script
  ignores `config.yaml` / `certs/` / the DB before any git operation.
- If you're on **< 1.10.0**, run it a **second** time so the now-updated script
  installs the PDF-report deps (look for
  `=== PDF Reports runtime deps (Chromium + CJK font) ===`). Upgrades between
  1.10.x versions install everything in a single run.

</details>

#### B. Offline / air-gapped upgrade (host has NO internet)

For customer sites that cannot reach the internet. You build a **self-contained
bundle** on any internet-connected machine, carry it in (USB / scp), and run it
locally — pip never touches the network (`--no-index`).

**Step 1 — on an internet-connected machine** (same Python major.minor and OS
arch as the target; e.g. CPython 3.10 on linux x86_64):

```bash
# Download the latest source (no git needed) and build — tested end to end:
curl -L -o jt-glogarch-src.tar.gz \
  https://github.com/jasoncheng7115/jt-glogarch/archive/refs/heads/main.tar.gz
tar xzf jt-glogarch-src.tar.gz && cd jt-glogarch-main
bash scripts/build-offline-bundle.sh
# → produces dist/jt-glogarch-<version>-offline.tar.gz  (~370 MB, mostly Chromium)
sha256sum dist/jt-glogarch-*-offline.tar.gz   # note it — verify after transfer
```

(Equivalent with git: `git clone https://github.com/jasoncheng7115/jt-glogarch.git && cd jt-glogarch`.)

The bundle contains the jt-glogarch wheel, **every runtime dependency wheel**
(46 of them), **the source tree**, the offline installer, and the PDF-report
pieces — the Playwright wheel, a matching **Chromium** build and a CJK font.
Everything the upgrade needs.

**Step 2 — carry `jt-glogarch-<version>-offline.tar.gz` to the target host** (USB,
internal file share, scp — whatever your air-gap policy allows).

**Step 3 — on the target host (as root):**

```bash
tar xzf jt-glogarch-<version>-offline.tar.gz
cd jt-glogarch-<version>-offline

# Host has NO jt-glogarch yet — first install (since v1.14.5):
sudo bash install-offline.sh

# Host already runs jt-glogarch — upgrade:
sudo bash upgrade-offline.sh
```

`install-offline.sh` creates the service user, stages the source into
`/opt/jt-glogarch`, installs everything from the bundled wheels, generates the
self-signed certificate and installs the systemd unit — then
`systemctl enable --now jt-glogarch` and open `https://<host>:8990/` for the
first-run setup wizard. It refuses to run over an existing install, and it
checks the bundle's Python version against the host **before** writing anything.

`upgrade-offline.sh` backs up the DB, refreshes the `/opt/jt-glogarch` source
tree, installs the package + any missing dependencies **from the bundled wheels
only** (no network), restarts the service, and verifies `GET /api/health`
reports the new version. On a host with no install it points you at
`install-offline.sh` rather than stopping.

> The bundle's compiled dependency wheels (uvloop, httptools, watchfiles,
> pydantic-core…) are platform-specific — build it on the **same Python
> _minor_ version and CPU architecture** as the target host. A `cp310` wheel
> will not install on Python 3.12. For the report pieces the build host also
> needs `python3-venv` and a CJK font (`fonts-wqy-zenhei`); the script prints a
> warning and carries on without them.

**PDF Reports ARE in the bundle.** It ships the Playwright wheel, PyMuPDF,
Pillow, a Chromium build matching that exact Playwright version (~277 MB) and a
CJK font, and `upgrade-offline.sh` installs all of them — that is most of the
~370 MB.

What a tarball cannot carry is Chromium's **OS shared libraries** (`libnss3`,
`libatk1.0-0`, `libxkbcommon0`, `libgbm1`, `libasound2`, …). An online host gets
them from `playwright install-deps`, which needs a package manager and the
network; an air-gapped host must install them from its own distro media. Without
them, report rendering fails at runtime.

**Since v1.14.5 the installer checks this for you.** Every install/upgrade path
runs `verify_report_engine`, which launches Chromium as the `jt-glogarch` user
and renders a real PDF. If it cannot, the script names the missing shared
libraries (via `ldd`) and the final summary says PDF Reports do not work on this
host — while making clear that archiving, restore and the Web UI are unaffected.
Earlier versions reported "Complete" and the failure only appeared hours later
in a scheduled report.

To re-check at any time:

```bash
sudo bash -c 'source /opt/jt-glogarch/deploy/report-deps.sh && verify_report_engine'
```

### Uninstall

```bash
sudo bash /opt/jt-glogarch/deploy/uninstall.sh
```

Stops the service, removes the systemd unit, and `pip uninstall`s the
package. Then asks **separately** before deleting any of:

- `/data/graylog-archives` (the actual archive `.json.gz` files)
- `/etc/jt-glogarch` (config dir, if you used it)
- `/opt/jt-glogarch` (source + DB + certs — losing this means losing the
  job/audit history and SSL keypair)
- the `jt-glogarch` system user

Defaults to **keep** for every destructive prompt. If you also wired
nginx to forward audit syslog into port 8991, remove the corresponding
`access_log syslog:server=...` line from your Graylog nodes' nginx
config and reload nginx.

### Setup Operation Audit (nginx)

jt-glogarch includes a built-in Operation Audit feature that tracks who did what on Graylog. It works by receiving access logs from nginx reverse proxies on your Graylog servers. **Enabled by default** — just configure nginx.

> Skip this section if you don't need operation auditing.

**On each Graylog server**, install and configure nginx as a reverse proxy:

```bash
# 1. Install nginx (skip if already installed)
sudo apt install -y nginx

# 2. Create SSL certificate (skip if you already have one)
sudo openssl req -x509 -newkey rsa:2048 -nodes \
    -keyout /etc/ssl/private/graylog.key \
    -out /etc/ssl/certs/graylog.crt \
    -days 3650 -subj "/CN=$(hostname)"

# 3. Add audit log format to /etc/nginx/nginx.conf
#    Add INSIDE the http { } block, BEFORE any "include" lines:
```

```nginx
    log_format graylog_audit escape=json
            '{'
            '"time":"$time_iso8601",'
            '"remote_addr":"$remote_addr",'
            '"method":"$request_method",'
            '"uri":"$uri",'
            '"args":"$args",'
            '"status":$status,'
            '"body_bytes_sent":$body_bytes_sent,'
            '"request_body":"$request_body",'
            '"http_authorization":"$http_authorization",'
            '"http_cookie":"$cookie_authentication",'
            '"user_agent":"$http_user_agent",'
            '"request_time":$request_time,'
            '"server_name":"$server_name"'
            '}';
```

```bash
# 4. Create Graylog site config: /etc/nginx/sites-available/graylog
```

```nginx
server {
        listen 443 ssl;
        server_name graylog.example.com;

        ssl_certificate /etc/ssl/certs/graylog.crt;
        ssl_certificate_key /etc/ssl/private/graylog.key;

        location / {
                proxy_pass http://127.0.0.1:9000/;
                proxy_http_version 1.1;
                proxy_set_header Host $host;
                proxy_set_header X-Real-IP $remote_addr;
                proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
                proxy_set_header X-Graylog-Server-URL https://$host/;
                proxy_pass_request_headers on;
                proxy_buffering off;
                client_max_body_size 8m;
        }

        # Operation Audit — send access logs to jt-glogarch
        access_log syslog:server=JT_GLOGARCH_IP:8991,facility=local7,tag=graylog_audit graylog_audit;
        client_body_buffer_size 64k;
}

# Optional: redirect HTTP to HTTPS
server {
        listen 80;
        return 301 https://$host$request_uri;
}
```

```bash
# 5. Replace JT_GLOGARCH_IP with your jt-glogarch server IP in the config above

# 6. Enable the site and test
sudo ln -sf /etc/nginx/sites-available/graylog /etc/nginx/sites-enabled/
sudo nginx -t && sudo systemctl reload nginx

# 7. Open UDP port 8991 on the jt-glogarch server firewall
#    (run this on the jt-glogarch server, not the Graylog server)
sudo ufw allow 8991/udp

# 8. IMPORTANT: Block direct access to Graylog port 9000
#    Only allow localhost (nginx) and other Graylog cluster nodes.
#    This forces all users through nginx, ensuring complete audit coverage.
#    Replace CLUSTER_NODE_IP with each Graylog node IP in your cluster.
sudo ufw deny 9000
sudo ufw allow from 127.0.0.1 to any port 9000
sudo ufw allow from CLUSTER_NODE_IP to any port 9000
# Repeat the above line for each Graylog cluster node
```

After setup, open the jt-glogarch Web UI → **Operation Audit** page to verify data is flowing in.

> **Important:**
> - The `log_format` block must be placed **before** `include` lines in `nginx.conf`
> - Replace `JT_GLOGARCH_IP` with the actual IP of your jt-glogarch server
> - Replace `CLUSTER_NODE_IP` with each Graylog cluster node IP
> - **Port 9000 must be blocked** from external access — if users can bypass nginx, their operations will not be audited
> - For Graylog clusters, repeat steps 3-8 on **every** Graylog node
> - After blocking port 9000, access Graylog via `https://<hostname>` (port 443) instead
> - See [AUDIT-OPERATIONS.md](AUDIT-OPERATIONS.md) for the full list of tracked operations



---



## Installation Details


### Manual Installation

If you prefer not to use `install.sh`:

```bash
# 1. Install Python dependencies
pip install --no-build-isolation --no-cache-dir /opt/jt-glogarch

# 2. Create system user
useradd -r -s /bin/false -d /opt/jt-glogarch jt-glogarch

# 3. Create archive storage
mkdir -p /data/graylog-archives
chown -R jt-glogarch:jt-glogarch /data/graylog-archives

# 4. Generate self-signed SSL certificate
mkdir -p /opt/jt-glogarch/certs
openssl req -x509 -newkey rsa:4096 -nodes \
  -keyout /opt/jt-glogarch/certs/server.key \
  -out /opt/jt-glogarch/certs/server.crt \
  -days 3650 -subj '/CN=jt-glogarch'

# 5. Copy config template
cp /opt/jt-glogarch/deploy/config.yaml.example /opt/jt-glogarch/config.yaml
chown jt-glogarch:jt-glogarch /opt/jt-glogarch/config.yaml

# 6. Install systemd unit
cp /opt/jt-glogarch/deploy/jt-glogarch.service /etc/systemd/system/
systemctl daemon-reload
systemctl enable --now jt-glogarch
```


### Verifying the Installation

```bash
# Service status
systemctl status jt-glogarch

# Live logs
journalctl -u jt-glogarch -f

# Test Web UI (should return HTTP 200)
curl -sk https://localhost:8990/login -o /dev/null -w '%{http_code}\n'

# Health check (should return version + healthy)
curl -sk https://localhost:8990/api/health
```


### Upgrading

When a new version is available on GitHub, upgrade with one command:

```bash
sudo bash /opt/jt-glogarch/deploy/upgrade.sh
```

The upgrade script automatically: backs up DB → git pull → pip install → restart service → verify version.

> - `config.yaml` and `jt-glogarch.db` are not tracked by git — they won't be overwritten
> - New config fields added in newer versions use sensible defaults automatically
> - DB schema is auto-migrated on service startup (`_migrate()`)
> - Check the [CHANGELOG](CHANGELOG.md) after upgrading for any breaking changes



---



## Configuration

The config file lives at `/opt/jt-glogarch/config.yaml` and **must be owned by `jt-glogarch`**.

After installation, just fill in the Graylog connection info. Everything else can be configured from the Web UI.

```yaml
# === Required: Graylog connection ===
servers:
  - name: log4
    url: "http://YOUR_GRAYLOG_IP:9000"
    auth_token: "YOUR_GRAYLOG_API_TOKEN"

default_server: log4

# === Required: archive storage path ===
export:
  base_path: /data/graylog-archives

# === Optional: OpenSearch direct mode (skip if not using) ===
opensearch:
  hosts:
    - "http://YOUR_OS_IP:9200"
  username: admin
  password: "YOUR_OS_PASSWORD"

# === Optional: DB path (default is fine) ===
database_path: /opt/jt-glogarch/jt-glogarch.db
```

> Schedules, notifications, import settings, and retention policies can all be configured in the Web UI under "Schedules" and "Notification Settings".
> For the full config reference, see [CONFIG.md](CONFIG.md) or [`deploy/config.yaml.example`](deploy/config.yaml.example).

### Archiving Multiple Sources

jt-glogarch can archive **multiple Graylog servers**, each with its **own OpenSearch cluster**. List every server under `servers:`, then create **one export schedule per server** (the export and schedule dialogs in the Web UI let you pick which server to archive).

```yaml
servers:
  # Server A — with its own OpenSearch cluster (for OpenSearch-mode export).
  - name: graylog-main
    url: "http://192.168.1.10:9000"
    auth_token: "TOKEN_A"
    verify_ssl: false
    opensearch:                       # per-server cluster; `hosts` are
      hosts:                          # failover NODES of THIS one cluster
        - "http://192.168.1.10:9200"
        - "http://192.168.1.11:9200"
      username: admin
      password: "OS_PASSWORD_A"
      verify_ssl: false

  # Server B — a different site with a different OpenSearch cluster.
  - name: graylog-siteB
    url: "http://10.0.0.5:9000"
    auth_token: "TOKEN_B"
    verify_ssl: false
    opensearch:
      hosts:
        - "http://10.0.0.5:9200"
      username: admin
      password: "OS_PASSWORD_B"
      verify_ssl: false

default_server: graylog-main

# Global fallback — used by any server WITHOUT its own `opensearch:` block.
opensearch:
  hosts:
    - "http://192.168.1.10:9200"
  username: admin
  password: "OS_PASSWORD_A"
  verify_ssl: false
```

**Notes:**
- **Graylog API mode** needs no OpenSearch at all — just list each server under `servers:` and schedule one export per server.
- **OpenSearch Direct mode** uses the server's own `opensearch:` block if present, otherwise the global `opensearch:` block. The `hosts` list within a block is the **failover nodes of a single cluster**, *not* separate clusters — to archive separate clusters, give each its own server entry.
- CLI: `glogarch export --server graylog-siteB --mode opensearch` and `glogarch test-opensearch --server graylog-siteB` operate on that server's cluster.



---



## Web UI Guide

The Web UI is the **primary interface**. CLI is available for automation and scripting.

Login uses your Graylog credentials — there is no separate user database. Authentication is delegated to the Graylog REST API.

![Login](images/login.png)


### Dashboard

![Dashboard](images/dashboard.png)

The home page shows six key statistics, most with sparkline charts:

| Card | What it shows |
|---|---|
| **Total Archives** | Number of completed archive files |
| **Total Records** | Total log records archived |
| **Original Size** | Pre-compression total size |
| **Compressed** | On-disk total size (after gzip) |
| **Days Archived** | Days that hold at least one archive, the first and latest of them, and how many days in between have none (hover for the dates) |
| **Disk Available** | Free space on the archive volume |

The sparkline behind each card shows the last 30 days of daily activity.
Hover over any bar to see exact values for that day.

Below the cards:
- **Servers** — Connected Graylog servers and their status
- **OpenSearch** — Connection test status (right-click a host to make it primary)
- **Notifications** — Active notification channels with a "Send test" button
- **Recent Jobs** — Last 5 jobs with progress, source/mode badges, elapsed time


### Archive List

![Archive List](images/archives.png)

This is where you manage all your archives.

**Top section:**
- **Archive Path** — Current storage location with "Settings" (change path) and "Rescan" (sync from disk)
- **Archive Timeline** — A daily distribution chart showing the entire history of your archives
  - Bar height = number of records that day
  - **Drag** to select a time range (hour-level precision) — auto-fills the filter and applies it
  - **Hover** any column to see day, archives, records, size
  - Red marks = days with no archives (gaps)
  - Click **Clear selection** to reset

**Filters:** Server, Stream, Time From, Time To. Click "Filter" to apply.

**Table:**
- Sortable columns (server-side sort, persists across pages)
- **Batch select** — Use checkboxes, Shift+select-all for cross-page batch
- **Per-row actions:** Import (single), Delete

**Batch actions** (when rows are selected):
- **Batch Import** — Opens import modal with GELF settings + flow control
- **Batch Delete** — Removes files from disk and marks records as deleted

**Column settings** — Toggle columns on/off (saved in localStorage)


### Record Search (since v1.14.0)

![Record search](images/record_search.png)
![Record search — expanded record](images/record_search_expanded.png)

Look inside the archived files **without importing them back into Graylog
first** — for the one-off question ("what did that host do six months ago?")
where re-importing the whole period would take tens of minutes and this takes
seconds to a few minutes.

- **A time range is mandatory**, deliberately: archives have no index, so the
  range is the only thing that can prune the corpus before a file is opened.
  Drag on the Archive timeline, or fill in From / To.
- **Keywords** — free text, matched anywhere in the record, case-insensitive.
  `firewall deny` requires both; `"connection refused"` is one phrase.
- **Field filters** — one named field, exact value: `source=fw01 level=4`.
  A field filter typed into the Keywords box is matched as literal text and
  finds nothing, which is why they are separate boxes.
- **The cost is stated before the search runs** — how many archives, roughly how
  many records, and an estimate.
- **Matches are highlighted** in the Record column and the expanded record, so
  the reason a row is in the results is visible without re-reading the line.
- **Download every matching record** as CSV (UTF-8 BOM, so Excel doesn't mangle
  non-ASCII) or JSON Lines (every field). It exports **all pages, not the page
  on screen**, streamed straight to disk — memory stays flat whether it is 500
  rows or a million.
- **Search gives way to archiving** — while an export or import is running it
  slows down between archives and says so on screen.

> Not a query engine: no dashboards, charts, aggregations, query language,
> wildcards, regular expressions, OR / NOT, or sorting by a field. For real
> analysis, import that period back into Graylog and use its full search.


### Job History

![Job History](images/tasks.png)
![Job History — running job detail](images/tasks2.png)

Shows all export, import, cleanup, and verify jobs.

| Column | Description |
|---|---|
| ID | First 8 chars of job UUID |
| Type | export / import / cleanup / verify with badges (manual/scheduled, API/OpenSearch) |
| Status | running / completed / failed / cancelled |
| Progress | Inline bar + percentage; running jobs show current chunk/index |
| Records | done / total with bold/dimmed format |
| Started | Job start time |
| Completed | Job end time |
| Elapsed | Duration |
| Error | Error message if failed |
| Actions | Cancel button for running jobs |

Jobs that completed with **0 new records** are dimmed and show "no new data" — this
is normal for scheduled exports when nothing new accumulated.


### Schedules

![Schedules](images/schedules.png)

Manage automated jobs. Three types are supported:

#### Export Schedule

```
Name:       auto-export
Type:       Export
Frequency:  Daily 03:00
Mode:       OpenSearch Direct
Retention:  Last 60 indices    ← Or "N days" for API mode
```

For OpenSearch mode, you choose **how many recent indices** to export. The
"available indices" timeline at the bottom shows which indices exist (and which
is the active write index, which is always excluded).

#### Cleanup Schedule

```
Name:       auto-cleanup
Type:       Cleanup
Frequency:  Monthly day 1 04:00
Retention:  1095 days
```

Removes archive files older than the retention period and updates the DB.

#### Verify Schedule

```
Name:       auto-verify
Type:       Verify
Frequency:  Monthly first Saturday 03:00
```

Re-verifies SHA256 checksum of all archives. Failed checksums are marked as
**corrupted** in the DB and shown in the Archive List with a red warning icon.

**Run Now button** — All schedule types support manual immediate execution.
For export jobs, the inline progress is shown directly on the schedule row.


### Notification Settings

![Notification Settings](images/notification.png)

Configure where notifications are sent.

**Notification Language** — Choose English, 繁體中文 or 日本語. This applies to
**all** notification messages (test notification, export complete, errors, etc.).

**Trigger Events** — Check which events should send notifications:
- Export complete
- Import complete
- Cleanup complete
- Error
- Verify failed
- Sensitive operation (Operation Audit — user deletion, auth changes, etc.)
- Audit alert (Operation Audit — no syslog received for 10+ minutes)

**Channels** — Configure each channel. **Unchecking "Enabled"** automatically
collapses the channel's settings to keep the page tidy.

> **Credential masking:** All sensitive fields (Bot Token, Chat ID, webhook URLs,
> Nextcloud token / username / password, SMTP host / user / password, etc.) are
> rendered as masked password inputs. Click the eye-icon button on the right of
> each field to temporarily reveal the value. Browser autocomplete is disabled
> on these fields to prevent accidental autofill.

| Channel | Required Fields |
|---|---|
| Telegram | Bot token, Chat ID |
| Discord | Webhook URL |
| Slack | Webhook URL |
| Microsoft Teams | Webhook URL |
| Nextcloud Talk | Server URL, Token, Username, Password |
| Zulip | Server URL, Bot email, Bot API key, Stream (Topic optional, default `jt-glogarch`) |
| Standard webhook (v1.38.0) | URL, signing secret (optional), verify TLS. JSON body `{source, host, title, message, time}`; with a secret, `X-JT-Signature: sha256=<HMAC-SHA256(secret, X-JT-Timestamp + "." + body)>` |
| Email (SMTP) | Host, Port, TLS, User, Password, From, To |

Click **Send test notification** to verify all enabled channels work. Test messages
are sent in the configured language.


### System Logs

![System Logs](images/syslog.png)

Real-time tail of `journalctl -u jt-glogarch` plus an audit log of user actions
(login, export started, settings saved, etc.).


### Operation Audit

![Operation Audit](images/op_audit.png)

Track who did what on Graylog — compliance-grade auditing independent from Graylog itself.

**Key advantages:**
- Records full request body — you can see exactly what was changed, what query was searched, what account was created
- Audit records stored independently from Graylog — administrators cannot delete their own audit trail

**How it works:**
- nginx on each Graylog node sends JSON access logs via UDP syslog to jt-glogarch (port 8991)
- jt-glogarch receives, parses, classifies into 60+ operation types, resolves usernames, and stores in SQLite
- IP allowlist auto-built from Graylog Cluster API — zero configuration needed
- Only meaningful operations are recorded; background polling, static assets, metrics are automatically filtered

**Page layout:**

1. **Status bar** — Listener status (running/disabled), UDP port, last received timestamp, record count, retention days, heartbeat alert
2. **Stat cards** (last 24h) — Total operations, unique users, login failures, sensitive operations, with sparkline trends
3. **Filter bar** — Time range, username, HTTP method, URI pattern, status code, sensitive only toggle
4. **Results table** — Time, server, username, method (color-coded badge), URI, status (color-coded), operation type, target name (human-readable resource name), sensitive marker
5. **Detail modal** — Click any row to see full detail including formatted JSON request body with syntax highlighting and copy button
6. **Settings section** — nginx configuration snippet with copy button, listener toggle

![Operation Audit Detail](images/op_audit_detail.png)

**Username resolution chain:**

| Method | Description |
|--------|-------------|
| Basic Auth | Username extracted from `Authorization` header |
| Token Auth | Resolved via per-user Graylog token API, cached by prefix |
| Session Auth | Session ID from `Authorization` header, resolved via Graylog Sessions API |
| Cookie Session | Session ID from `$cookie_authentication` cookie in nginx log |
| IP Cache | Falls back to client IP → last known user mapping |
| Single User | When only one human account exists, auto-attributed |

**Target name resolution:**

Resource IDs in URIs are automatically resolved to human-readable names via the Graylog API cache (refreshed every 6 minutes):
inputs, streams, index sets, dashboards/views, pipelines, pipeline rules, event definitions, event notifications, lookup tables/adapters/caches, content packs, authentication services, outputs, users, roles.

**Sensitive operation alerts:**

When `op_audit.alert_sensitive` is enabled, sensitive operations (user deletion, stream deletion, authentication changes, system shutdown, etc.) trigger notifications via all configured channels.

**Heartbeat monitoring:**

If the listener is running and Graylog is reachable but no syslog has been received for 10+ minutes, an alert is triggered — indicating a silent failure in the audit pipeline (e.g., nginx misconfiguration, network issue).

**Config:**
```yaml
op_audit:
  enabled: true          # enabled by default
  listen_port: 8991      # UDP syslog port
  retention_days: 180    # independent from archive retention (default 180 days)
  max_body_size: 65536   # max request body size to store (64KB)
  alert_sensitive: true  # send alerts on sensitive operations
```

**Retention:** Audit records are automatically cleaned up by the scheduled cleanup job. The `op_audit.retention_days` setting (default 180 days) is independent from the archive retention policy (default 1095 days). Estimated storage: ~2 KB per record, ~360 MB per year at 1000 operations/day.

> For the complete list of 60+ tracked operation types, see [AUDIT-OPERATIONS.md](AUDIT-OPERATIONS.md).
>
> For nginx setup instructions, see [Quick Start — Setup Operation Audit](#setup-operation-audit-nginx).



---



## Import (Restore) Workflow

The import flow is built around a **compliance pipeline** designed to guarantee
**zero message loss + zero indexer failures**. Key safeguards (all run automatically
before any GELF send):

1. **Cluster health check** — refuses to import into a RED OpenSearch cluster
2. **GELF input verification** — must exist on the configured port and be RUNNING
3. **Capacity check** — calculates how many indices the import will create from
   the rotation strategy and aborts if the target's deletion-based retention
   policy would erase data we just wrote
4. **Field mapping conflict resolution** — reads each archive's recorded `field_schema` from the DB, finds fields where archives have intra-conflict types or where the target's current mapping is numeric while archives have string values, and **automatically pins those fields as `keyword` on the target** via Graylog's custom field mappings API
5. **OpenSearch field-limit override** — automatically PUTs an OpenSearch index
   template that raises `index.mapping.total_fields.limit` to 10000, eliminating
   the rotation failure that hits Graylog's default 1000-field limit when many
   custom mappings are set
6. **Index rotation** — issues a single deflector cycle so the new mappings
   take effect on the new active write index
7. **GELF send** with TCP backpressure + Graylog journal monitoring (auto-pause
   when uncommitted entries exceed 500K)
8. **Post-import reconciliation** — queries Graylog's indexer-failures count
   and compares against the pre-import baseline; any non-zero delta is recorded
   as a compliance violation in the job's `error_message`

### Required: Target Graylog API credentials

Since v1.3.0, the import dialog **requires** a Graylog API URL + token (or
username/password). The same credentials power preflight, journal monitoring,
and reconciliation. There is no longer a "no monitoring" option.

### Two import modes (since v1.3.0)

The import dialog has a **mode selector** at the top:

| Mode | Speed | Goes through | Use when |
|---|---|---|---|
| **GELF (Graylog Pipeline)** (default) | ~5,000 msg/s | Graylog Input → Process buffer → Output buffer → OpenSearch | You need Graylog rules (pipelines, extractors, stream routing, alerts) to run on the imported data |
| **OpenSearch Bulk** | ~30,000-100,000 msg/s | Direct OpenSearch `_bulk` API | You're restoring already-processed historical data and want maximum speed |

**Bulk mode trade-offs:**
- ✅ **5-10x faster** (no GELF framing, no Graylog journal write, no buffer pressure)
- ✅ **Per-document precise reconciliation** from `_bulk` response (no reliance on Graylog's circular failure buffer)
- ✅ **No alert side-effects** (messages don't go through stream routing)
- ❌ **Skips ALL Graylog processing rules** — pipelines, extractors, stream routing, alerts. The data lands in OpenSearch as-is from the archive.
- ❌ **Needs OpenSearch credentials** in addition to the Graylog API ones (auto-detected by default).

**Where bulk-imported data goes:**
- Bulk mode writes to a **dedicated index pattern** (default `jt_restored_*`),
  not the live `graylog_*` indices. This keeps restored data fully isolated from
  live traffic.
- Each daily index is named `<pattern>_YYYY_MM_DD` based on the message
  timestamp. So importing 4/7 + 4/8 produces `jt_restored_2026_04_07` and
  `jt_restored_2026_04_08`.
- During preflight, jt-glogarch automatically:
  1. Writes an OpenSearch index template for `<pattern>_*` with
     `total_fields.limit: 10000` and all string-typed fields pinned as
     `keyword` (avoids type-conflict rejections)
  2. Pre-creates each daily index (Graylog clusters typically have
     `action.auto_create_index = false`)
  3. **Auto-creates a Graylog Index Set** for the prefix so the restored
     data is searchable from the Graylog UI immediately. No manual
     "System / Indices" configuration needed.

**Deduplication:**
- Archives preserve `gl2_message_id`, which bulk mode uses as the OpenSearch
  document `_id`. Re-importing the same archive overwrites existing documents
  instead of creating duplicates.
- Two other strategies are available: `none` (allow duplicates) and `fail`
  (abort if a duplicate is detected).



### Step 1 — Select Archives

Go to **Archive List**, optionally filter by time range or stream, then select
archives via checkboxes. Click **Batch Import**.


### Step 2 — Configure GELF Target

```
GELF Host:    192.168.1.10
Port:         32202   ← Default for TCP. Switches to 32201 if you select UDP.
Protocol:     TCP   ← Default. Reliable, has backpressure
              UDP   ← Faster but can drop messages on buffer overflow
Target Name:  log-recovery
```

> The Port field auto-switches when you change the Protocol selector
> (TCP → 32202, UDP → 32201). If you've manually edited the port, your value is
> kept. Make sure your target Graylog has matching GELF Inputs configured on
> these ports.

> **⚠️ UDP vs TCP — important warning:**
> - **TCP (recommended, default):** Has built-in backpressure. When the target Graylog
>   input buffer fills, the TCP send blocks naturally and jt-glogarch slows down,
>   so a full buffer never drops messages. Only a connection that breaks mid-import
>   (e.g. Graylog restarted) can lose the messages in transit at that moment; the
>   import then says so and is not reported as verified. Throughput is usually set
>   by the target's input — 4,600 msg/s measured into a small Graylog 7.1.
> - **UDP (not recommended for bulk import):** Faster (~5,000-10,000 msg/s) but
>   **silently drops packets** when Graylog can't keep up. There is no error
>   reported back to jt-glogarch — `messages_done` will say "X sent" but the
>   target Graylog may have only received a fraction of that. Symptoms: visible
>   gaps in the imported timeline. **Loss rates of 20-30% are common** when
>   importing millions of messages over UDP without flow control.
>
> If you must use UDP, journal monitoring (Graylog API) is always-on and will
> auto-throttle when the target's uncommitted journal entries exceed 500K.
> Even then, UDP cannot fully prevent drops during the initial burst.


### Step 3 — Set Initial Speed

Use the **Batch Delay (ms)** slider to set how long to wait between batches.
- 5-50ms = aggressive (use only with monitoring)
- 100ms = balanced default
- 500-1000ms = conservative


### Step 4 — Provide Target Graylog API Credentials (REQUIRED)

This is **mandatory** since v1.3.0. The same credentials are used for preflight,
journal monitoring, and post-import reconciliation.

```
Graylog API URL:  http://192.168.1.10:9000
API Token:        YOUR_TOKEN          ← either Token...
   — OR —
Username:         admin               ← ...or Username + Password
Password:         ******
```

> The dialog will not let you start an import without these. Backend also
> rejects with HTTP 400 if missing.


### Step 5 — Start & Monitor

After clicking **Start Import**, the modal switches to a control panel:

- **Pause / Resume** — Halt the import without losing progress
- **Speed slider** — Adjust delay in real-time without restarting
- **Journal badge** — Shows current Graylog journal status:
  - 🟢 normal — full speed
  - 🟡 slow — uncommitted entries 100K-500K, delay tripled
  - 🟠 paused — uncommitted entries 500K-1M, auto-pause 30s
  - 🔴 stop — uncommitted entries >1M, import aborted + admin notification


### Auto-throttling Rules

| Journal `uncommitted_entries` | Action |
|---|---|
| < 100,000 | Normal speed (your set delay) |
| 100,000 — 500,000 | Slow mode (3× delay) |
| 500,000 — 1,000,000 | Pause 30 seconds |
| > 1,000,000 | Stop import + send notification |



---



## Performance & Tuning

### Hardware sizing (co-located single VM)

The most common deployment puts jt-glogarch on the **same VM** as the target
Graylog + OpenSearch (+ MongoDB). RAM is the binding constraint: two JVMs plus
the page cache OpenSearch depends on will exceed a small box, and a heavy import
then tips it into **swap** (imports crawl) or the **OOM killer** (jobs die as
"Interrupted by service restart").

**jt-glogarch computes the recommendation for your own box** — see the
**Hardware Sizing** card on the Dashboard (or `GET /api/sizing`). It reads
`/proc/meminfo`, the CPU count and the running Graylog/OpenSearch `-Xmx`, and
sizes against your archive count. Rough guide:

| Deployment | RAM | Cores |
|---|---|---|
| Archive-only node (Graylog/OpenSearch elsewhere) | 4 GB | 4 |
| Co-located, light (< 10K archives) | 16 GB | 8 |
| Co-located, heavy (≥ 10K archives / large imports) | **32 GB** | **16+** |

Rules that matter more than the table:

- **Never let the box swap.** Sustained swap use means imports will crawl — add
  RAM or lower the heaps. It is the single best predictor of a bad import.
- **Both JVM heaps together ≤ 50% of RAM.** OpenSearch needs file cache roughly
  equal to its heap (Lucene reads through the page cache); starving it is why
  indexing and search crawl even when there appears to be free RAM.
- **Pin `-Xms` = `-Xmx`** on both JVMs, each ≤ 31 GB (compressed oops).
- Leave 2–3 GB headroom for MongoDB, the kernel and agents.

jt-glogarch itself is modest (~200 MB steady — it streams archives rather than
loading them) and throttles automatically on target backpressure and low host
memory, shrinking its own batch size when RAM gets tight instead of stopping.

### Benchmarks (with default config)

| Mode | batch_size | delay | Speed | 1 Hour (~175K records) |
|---|---|---|---|---|
| Graylog API | 1,000 | 5ms | ~730 rec/s | ~4 minutes |
| OpenSearch Direct | 10,000 | 2ms | ~3,300 rec/s | ~1 minute |


### When to use which mode

**Use Graylog API mode when:**
- You need stream-level filtering
- Your OpenSearch is locked down (no direct access)
- You want the export to adapt to Graylog's heap (it paces itself)

**Use OpenSearch Direct mode when:**
- You need to export large historical volumes quickly
- You have OpenSearch credentials
- You want index-level granularity


### Tuning Tips

**For Graylog API mode** — If your Graylog cluster has plenty of headroom:
```yaml
export:
  batch_size: 2000              # Default 1000
  delay_between_requests_ms: 0  # Default 5ms
  jvm_memory_threshold_pct: 90.0
```
> ⚠️ Watch the JVM memory guard — if your Graylog OOMs, lower these.

**For OpenSearch Direct mode** — Already aggressive by default. You can push
batch_size to 20000+ on a beefy OpenSearch cluster.



---



## CLI Reference

The CLI is provided for automation and scripting. The Web UI is the primary
interface for day-to-day operations.

```bash
glogarch --help
```

| Command | Description |
|---|---|
| `glogarch server` | Start the Web UI + scheduler (this is what systemd runs) |
| `glogarch export` | Manual export (`--mode api|opensearch --days 180`) |
| `glogarch import` | Import archives (`--archive-id N --target-host HOST`) |
| `glogarch list` | List archives with filters |
| `glogarch verify` | Verify all archives — SHA256, plus keyed HMAC (reports `TAMPERED`) when integrity is enabled |
| `glogarch cleanup` | Remove expired archives |
| `glogarch integrity-init` | Generate the HMAC key for tamper-evidence (optional feature) |
| `glogarch integrity-seal` | Seal existing archives with an HMAC (compute + ledger) |
| `glogarch integrity-manifest` | Export the integrity ledger (hashes) for off-box safekeeping |
| `glogarch status` | Show system status |
| `glogarch schedule` | Manage scheduled jobs |
| `glogarch config` | Print a config template |


### Example: One-shot CLI export

```bash
sudo -u jt-glogarch glogarch export \
  --mode opensearch \
  --days 30
```


### Example: Restore archives from CLI

**GELF mode (default, goes through Graylog pipeline):**
```bash
sudo -u jt-glogarch glogarch -c /opt/jt-glogarch/config.yaml import \
  --archive-id 42 \
  --target-api-url http://192.168.1.20:9000 \
  --target-api-username admin \
  --target-api-password 'YOUR_PASSWORD' \
  --target test-restore
```

**OpenSearch Bulk mode (5-10x faster, skips Graylog processing):**
```bash
sudo -u jt-glogarch glogarch -c /opt/jt-glogarch/config.yaml import \
  --archive-id 42 \
  --mode bulk \
  --target-api-url http://192.168.1.20:9000 \
  --target-api-username admin \
  --target-api-password 'YOUR_PASSWORD' \
  --target-index-pattern jt_restored \
  --dedup-strategy id \
  --target test-restore
```

In bulk mode, the OpenSearch URL is auto-detected (`port 9000 → 9200`).
Pass `--target-os-url`, `--target-os-username`, `--target-os-password`
to override.

**Time-range bulk import:**
```bash
sudo -u jt-glogarch glogarch -c /opt/jt-glogarch/config.yaml import \
  --from 2026-04-07 --to 2026-04-09 \
  --mode bulk \
  --target-api-url http://192.168.1.20:9000 \
  --target-api-username admin \
  --target-api-password 'YOUR_PASSWORD' \
  --target full-restore
```



---



## Troubleshooting / FAQ

### After upgrading the OS (e.g. Ubuntu 22.04 → 24.04) the service keeps restarting

`journalctl -u jt-glogarch` shows `ModuleNotFoundError: No module named 'glogarch'` (or
`fastapi`, `click`, …). An OS release upgrade changes `python3` (22.04 has 3.10, 24.04 has
3.12), and everything pip installed for the old Python is invisible to the new one. Nothing
is lost — archives, database and settings are untouched — but the service cannot start
until it is reinstalled for the new Python. Run the normal upgrade once, **after** the OS
upgrade (and after the reboot):

```bash
sudo bash /opt/jt-glogarch/deploy/upgrade.sh
```

It says that Python changed, backs up the database first, reinstalls jt-glogarch and every
dependency (and the PDF report browser) for the new Python, restarts the service and checks
that it is healthy and every schedule is registered. `/usr/local/lib/python3.10/` is no
longer used afterwards. An **air-gapped** host needs an offline bundle built on the same
Python as the host now runs (e.g. build it inside `docker run ubuntu:24.04` for 3.12); a
bundle for the old Python is refused before anything is changed.


### After an upgrade, PDF reports fail: "Executable doesn't exist at …/chromium_headless_shell-NNNN/…"

Only PDF reports are affected; archiving, restore and everything else keep working. The
upgrade installed a newer Playwright that needs a newer Chromium build than the one in
`/opt/jt-glogarch/.playwright/` (e.g. `chromium-1228` present, `…-1243` needed). Before
v1.16.2 the upgrade saw "a Chromium is there" and skipped it; since v1.16.2 it checks for
the exact build and downloads it. To fix it now on a host with internet access:

```bash
sudo PLAYWRIGHT_BROWSERS_PATH=/opt/jt-glogarch/.playwright python3 -m playwright install chromium
sudo chown -R jt-glogarch:jt-glogarch /opt/jt-glogarch/.playwright
sudo bash -c 'source /opt/jt-glogarch/deploy/report-deps.sh && verify_report_engine'
```

No restart is needed. An air-gapped host upgrades with an offline bundle built for the new
version, which carries the matching Chromium.



### Cleanup deletes far earlier than my retention setting — or the disk fills up

`retention.retention_days` defaults to **1095 (3 years)**, which almost no archive
disk can actually hold. Whichever limit is reached first wins, and the loser is
silent:

- **Disk too small for the policy.** At a measured ~557 GB/month, three years
  needs ~19.6 TB. On a 2.8 TB disk the cleanup job effectively expires data at
  ~5 months — nowhere near the configured policy, and nothing used to say so.
  The Dashboard's **Hardware Sizing** card now reports exactly this: what the
  configured retention needs, how many months the disk really holds, and a
  warning when they disagree. Either expand the disk or lower `retention_days`
  so the policy is honest.
- **Check what is actually in force.** The Schedules page shows the cleanup
  schedule's own `retention_days`. Before v1.13.56 that number was displayed but
  never applied — the value from `config.yaml` was used instead. On upgrade, a
  displayed value SHORTER than the one really in force is reconciled to the value
  in force (logged as a warning), so the upgrade cannot delete archives the
  previous version was keeping. Set it again in the UI if you do want the shorter
  retention.

The default is deliberately left at 1095: lowering it would silently shorten
retention for every site that never set it explicitly, and the next cleanup run
would delete data those sites still expect to have.

### Upgrade stops with "Not possible to fast-forward, aborting"

The published history was rewritten on 2026-09-13 (session URLs were stripped
from old commit messages), so an install cloned before that date holds commits
GitHub no longer has. `git pull --ff-only` cannot cross that, and the upgrade
stops before changing anything — the running service is untouched and keeps
archiving on schedule.

v1.14.11 and later recover automatically. To get there from an older install,
either use the offline bundle (it does not use git at all), or point the clone
at the published history once:

```bash
cd /opt/jt-glogarch
sudo git fetch origin
sudo git reset --hard origin/main
sudo bash deploy/upgrade.sh
```

`config.yaml`, the database, `certs/` and `reports/` are git-ignored, so the
reset does not touch them. If you had edited tracked files, save them first
(`git stash list` holds anything the upgrade script stashed).

### Service won't start after an OS upgrade — `ModuleNotFoundError: No module named 'glogarch'`

An OS major upgrade (e.g. **Ubuntu 22.04 → 24.04**) changes the system Python
(3.10 → 3.12). Packages are installed per-Python-version, so the old install is
left behind and the service can't import `glogarch`. This affects any
pip-installed app, not just this one. **Fix: re-run the installer** — it
reinstalls under the new Python:

```bash
sudo bash /opt/jt-glogarch/deploy/install.sh
```

(On 24.04 the installer auto-retries with `--ignore-installed` if pip aborts on a
Debian-managed dependency such as PyYAML.)


### Can't reach Graylog — how do I log in / set an admin password?

On first run with no servers configured, opening the Web UI redirects to the
**setup wizard**. Its order is ① Graylog server → ② OpenSearch (optional) →
③ archive path → ④ **backup admin account** → ⑤ done; the local admin password
you set in the last step is the `localadmin` account. You can also generate the
hash manually:

```bash
sudo -u jt-glogarch glogarch hash-password   # put the hash in config.yaml → web.localadmin_password_hash
```

You normally sign in with your Graylog account; `localadmin` works even when
Graylog is offline.


### How do I factory-reset (re-initialize)?

Three things are stored **independently** — know which you're clearing:

| Item | Location | Contents |
| --- | --- | --- |
| Settings | `/opt/jt-glogarch/config.yaml` | connections, schedules, notifications, `localadmin` password, paths |
| Database | `/opt/jt-glogarch/jt-glogarch.db` | archive records, job history, audit |
| Archive files | `/data/graylog-archives/` | the actual log files (the real data) |

**Reset settings only, keep archives (most common):**

```bash
sudo systemctl stop jt-glogarch
sudo mv /opt/jt-glogarch/config.yaml /opt/jt-glogarch/config.yaml.bak   # back up, then remove
sudo systemctl start jt-glogarch
```

On restart `servers` is empty → the Web UI redirects to the setup wizard (initial
state). Notes:

- **You must restart the service** — settings are cached in memory at startup, so
  deleting the file without a restart does nothing (this is why it can look like
  "deleting config.yaml had no effect").
- Search order is `/opt/jt-glogarch/config.yaml` → (else) `~/.jt-glogarch/config.yaml`
  → `/etc/jt-glogarch/config.yaml`; if another copy exists it loads that — remove it too.
- Your archive **files are untouched**. But the default DB path (`glogarch.db`)
  may differ from your original, so the archive list can **look empty** — the old
  DB and files are still there. After setting the archive path back in the wizard,
  rebuild the DB from disk and the list returns:

  ```bash
  sudo -u jt-glogarch glogarch db-rebuild
  ```

**Full wipe (also deletes archived data — irreversible):**

```bash
sudo systemctl stop jt-glogarch
sudo rm -f /opt/jt-glogarch/config.yaml
sudo rm -f /opt/jt-glogarch/jt-glogarch.db /opt/jt-glogarch/glogarch.db*   # archive records, job history, audit
sudo rm -rf /data/graylog-archives/*                                       # ⚠ this deletes the archived log files themselves!
sudo systemctl start jt-glogarch
```


### "Permission denied" when writing to `/data/graylog-archives/`

The service runs as the `jt-glogarch` user. Make sure the archive directory is owned by it:
```bash
sudo chown -R jt-glogarch:jt-glogarch /data/graylog-archives
```


### Web UI shows "Not authenticated" but I just logged in

Self-signed certificate issue. Browser may have rejected the cookie. Try:
1. Click "Advanced" → "Proceed to site" on the SSL warning
2. Open in incognito window
3. Or use a real certificate via Let's Encrypt


### Pip install shows `Successfully installed UNKNOWN-0.0.0`

Old `setuptools` cannot read `pyproject.toml` metadata. Fix:
```bash
pip install --upgrade setuptools wheel
rm -rf /opt/jt-glogarch/build /opt/jt-glogarch/*.egg-info
pip install --no-build-isolation --no-cache-dir --force-reinstall /opt/jt-glogarch
```


### Scheduled job didn't run at the expected time

`jt-glogarch` uses APScheduler, which **inherits the system timezone**. If your
system is set to UTC and you wrote `cron: "0 3 * * *"` thinking "3 AM local time",
it will actually fire at 03:00 UTC (e.g. 11:00 in Asia/Taipei).

**Check the system timezone:**
```bash
timedatectl
```

**Set it to your local timezone:**
```bash
sudo timedatectl set-timezone Asia/Taipei
sudo systemctl restart jt-glogarch
```

After restart, the scheduler picks up the new timezone. You can verify the next
fire time with:
```bash
python3 -c '
from apscheduler.triggers.cron import CronTrigger
from apscheduler.schedulers.asyncio import AsyncIOScheduler
from datetime import datetime
s = AsyncIOScheduler()
print("scheduler tz:", s.timezone)
t = CronTrigger.from_crontab("0 3 * * *", timezone=s.timezone)
print("next fire:", t.get_next_fire_time(None, datetime.now(s.timezone)))
'
```


### Scheduled export reports "0 records" for the OpenSearch mode

Most likely the resume point jumped past your indices. This was fixed in v1.0.0 —
OpenSearch mode now relies on per-chunk dedup instead of resume points to avoid gaps.
Make sure you're on v1.0.0+.


### API export pauses or stops due to JVM heap pressure

When using API mode, jt-glogarch reads the source Graylog every ~15 s. Graylog 7 keeps every
search's full result in memory for 5 minutes, so an API export holds Graylog heap in proportion to
its own speed (measured ≈ 10 KB per exported message). The guard therefore judges the heap by
Graylog's garbage-collector metrics — heap still in use right after a collection, full GCs, GC
time — not by raw used %, which swings 75–95 % on a healthy JVM:

- above **70 %** heap after GC the export **slows down page by page** (up to 5 s per page at 90 %),
  settling at the rate that Graylog can hold;
- a **full GC**, or **90 %** heap after GC, **pauses** it; because Graylog drops those cached
  results only while it serves another search, a heap pause longer than 5 minutes sends a few
  1-message searches so the heap can actually fall;
- if the pressure has not cleared after **30 minutes** (`health_max_pause_min`) the run stops —
  what it archived stays archived — and a scheduled run tries once more an hour later
  (`health_stop_retry_min`) before leaving the rest to its next run; one notification either way.

Measured on a 3 GB Graylog 7.1: the paced export ran at 478 messages/s with one full GC in six
hours and the heap after GC never above 86 %, where the previous used % check averaged 330–360
messages/s and spent over half of each night paused. Every knob: CONFIG.md → *Heap pressure on
Graylog 7*.

**Option 1 — Hold Graylog's heap lower** (no Graylog restart needed). The heap an API export
holds follows its speed, and pacing already sets that speed; to keep more headroom, start
slowing down earlier:
```yaml
export:
  health_pace_start_pct: 60              # default 70 — heap after GC where pacing starts
  health_pace_max_delay_sec: 8           # default 5 — delay per page at jvm_memory_hard_pct
```

**Option 2 — Increase Graylog heap** (recommended if server has ≥16 GB RAM):
```bash
# Edit /etc/default/graylog-server (or graylog-server.conf)
GRAYLOG_SERVER_JAVA_OPTS="-Xms8g -Xmx8g"
sudo systemctl restart graylog-server
```

The export's sustainable rate grows with Graylog's heap: each extra GB holds roughly 350–400 more messages/s over Graylog's 5-minute result cache, up to about 890 messages/s, where Graylog's own per-search cost caps API mode.

**Option 3 — Use OpenSearch Direct mode** (best for large exports):

OpenSearch mode bypasses Graylog entirely — zero JVM impact, 5× faster. Use this when jt-glogarch can reach your OpenSearch.

> **Note:** with a Graylog 7 Data Node, connect Data Node access (beta) in Settings first; see *Dual Export Modes*.


### Archive timeline shows red marks (gaps)

Red marks indicate days where no archives exist. This is informational. Run a
manual export with the appropriate time range to fill those gaps.


### Import is too slow / too fast

Use the **speed slider** in the import modal during the import. You can adjust
the batch delay in real-time. For very large imports, enable journal monitoring
so it auto-throttles.


### Verify reports archives as "corrupted"

Either the file was modified after archiving (rare) or there's bit-rot on the
storage. The corrupted archives can still be inspected manually, but they will
not pass integrity checks. Re-export the affected time range to replace them.


### Can I run two jt-glogarch instances against the same Graylog?

Yes, but use different archive paths. The DBs are independent.


### What's the difference between "stream" and "index"?

- **Stream** = a Graylog logical filter (e.g. "all auth logs")
- **Index** = an OpenSearch storage unit (rotated periodically)

API mode operates on streams. OpenSearch Direct mode operates on indices.


### Can I run jt-glogarch in Docker?

Not officially supported yet, but the project is a standard Python package
without OS-specific dependencies — a Dockerfile would be straightforward to add.



---



## License & Author

**License:** [GNU AGPL v3 or later](LICENSE)

**Author:** Jason Cheng — [Jason Tools](https://github.com/jasoncheng7115)

**Repository:** https://github.com/jasoncheng7115/jt-glogarch

**Security:** report vulnerabilities as described in [SECURITY.md](SECURITY.md), not in a public issue.


### Third-Party Licenses

- [Iconoir](https://iconoir.com) — MIT License (embedded SVG icons)
- [FastAPI](https://fastapi.tiangolo.com) — MIT License
- [APScheduler](https://apscheduler.readthedocs.io) — MIT License

See [THIRD-PARTY-LICENSES.md](THIRD-PARTY-LICENSES.md) for details.

### Software Bill of Materials (SBOM)

jt-glogarch provides a CycloneDX 1.5 SBOM in three places (since v1.19.1):

| Where | What it lists |
|---|---|
| [`sbom.cdx.json`](sbom.cdx.json) in this repository | The versions this release was built and tested with. Regenerated for every release. |
| `sbom.cdx.json` in each offline bundle | Exactly the files that bundle ships: every wheel with its SHA-256 and licence, the Chromium build for PDF reports, the CJK font. |
| `glogarch sbom -o sbom.cdx.json` on an installed host | What that host actually runs. Dependencies are installed by pip as version ranges, so two hosts can run different versions; this is the one to hand to an auditor. |

Each lists jt-glogarch, every Python package it runs on (development tools excluded), the third-party files inside the package (Chart.js, Iconoir icons, the report world map) and the Chromium build that Playwright uses for PDF reports. `glogarch sbom` needs no configuration and no network, and can run as the service user: `sudo -u jt-glogarch glogarch sbom -o /tmp/sbom.cdx.json`.
