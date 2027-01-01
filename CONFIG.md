# jt-glogarch Configuration Reference

**Language**: **English** | [繁體中文](CONFIG-zh_TW.md)

The config file lives at `/opt/jt-glogarch/config.yaml` and must be owned by `jt-glogarch`.

Most settings can be configured from the Web UI ("Schedules" and "Notification Settings" pages).
The reference below is for manual editing and automated deployments.

---

## servers — Graylog Connection

```yaml
servers:
  - name: log4                          # Custom name (used for archive directory)
    url: "http://192.168.1.10:9000"    # Graylog REST API URL
    auth_token: "your-api-token"        # API Token (recommended)
    # username: admin                   # Or username/password (pick one)
    # password: admin
    verify_ssl: false                   # HTTPS certificate verification

default_server: log4                    # Default server to use
```

> Get an API Token: Graylog → System → Users → Your Account → Edit Tokens → Create Token

### Multiple servers (multi-source archiving)

List every Graylog server under `servers:`. Each export job — manual or scheduled — targets **one** server (chosen in the Web UI export/schedule dialog, or via `glogarch export --server <name>`). To archive several servers automatically, create **one export schedule per server**.

Each server may carry its **own** OpenSearch cluster via a per-server `opensearch:` block (used by OpenSearch-mode export). When omitted, the global top-level `opensearch:` block is used as fallback:

```yaml
servers:
  - name: graylog-main
    url: "http://192.168.1.10:9000"
    auth_token: "TOKEN_A"
    verify_ssl: false
    opensearch:                         # cluster behind THIS server
      hosts:
        - "http://192.168.1.10:9200"
        - "http://192.168.1.11:9200"   # failover NODES of the SAME cluster
      username: admin
      password: "OS_PASSWORD_A"
      verify_ssl: false

  - name: graylog-siteB
    url: "http://10.0.0.5:9000"
    auth_token: "TOKEN_B"
    verify_ssl: false
    opensearch:
      hosts: ["http://10.0.0.5:9200"]
      username: admin
      password: "OS_PASSWORD_B"
      verify_ssl: false

default_server: graylog-main
```

---

## export — Export Settings

```yaml
export_mode: opensearch                 # api or opensearch

export:
  base_path: /data/graylog-archives     # Archive storage path
  batch_size: 1000                      # API mode: messages per request
  chunk_duration_minutes: 60            # Time span per archive file (minutes)
  gap_refill_hours: 168                 # Scheduled API export: re-export holes earlier runs left (a failed
                                        # chunk) within this many hours before the resume point (0 = off)
  max_file_size_mb: 50                  # Auto-split if file exceeds this
  min_disk_space_mb: 500                # Stop export if disk below this
  delay_between_requests_ms: 5          # Delay between API requests (ms)
  query: "*"                            # Search query (default: all)
  streams: []                           # Limit to specific streams (empty = all)
  index_sets: []                        # OpenSearch mode: restrict to these index set IDs.
                                        # EMPTY = archive ALL index sets (safe default —
                                        # a restricted list logs which index sets it skips).
  fields: []                            # Limit to specific fields (empty = all)

  # --- Adaptive backpressure guard (see below) ---
  jvm_memory_threshold_pct: 75.0        # heap SOFT tier: pause when SUSTAINED above this %
  jvm_memory_hard_pct: 90.0             # heap HARD tier: pause immediately at/above this %
  health_heap_sustained_samples: 2      # consecutive soft-over reads before pausing
  health_heap_signal: auto              # auto = judge heap from Graylog's GC metrics when it exposes them
                                        # (see "Heap pressure on Graylog 7" below); used = raw used % always
  health_gc_overhead_pct: 10.0          # GC metrics: pause when GC time is >= this % of wall time (sustained)
  health_pace_start_pct: 70.0           # API export: start slowing down at this % of heap after GC
  health_pace_max_delay_sec: 5.0        # API export: wait this long per page at jvm_memory_hard_pct
  health_search_cache_flush_sec: 310    # heap-bound pause longer than this: send 1-message searches each
                                        # minute so Graylog drops expired search results (0 = off)
  health_guard_enabled: true            # Master switch for the guard
  health_sample_interval_sec: 15        # FIXED wall-clock sampling cadence (not per-chunk!)
  health_rise_samples: 3                # Consecutive climbs before a signal is "rising"
  health_journal_min_delta: 200         # Min journal-entry growth/sample to count as rising
  health_buffer_min_delta: 64           # Min ring-buffer growth/sample to count as rising
  health_pause_interval_sec: 15         # How often to re-check while paused
  health_max_pause_min: 30              # Stop the export if still high after this many minutes
  health_stop_retry_min: 60             # A scheduled run stopped that way tries once more after this (0 = next run)
  health_resume_drain_ratio: 0.7        # Resume once a signal falls to <= peak * this
  connection_failure_limit: 10          # Abort after this many consecutive connection failures
```

### Adaptive backpressure guard

A heavy export loads the **same** OpenSearch cluster Graylog indexes into. On a
busy or HDD-backed cluster this can starve ingestion — the disk journal and ring
buffers back up and Graylog stops collecting logs (worst case: it wedges until
restarted). The guard samples Graylog's own health between chunks/batches and
**pauses the export the moment ingestion falls behind, resuming once it drains**.

**Applies to BOTH `export_mode: api` and `export_mode: opensearch`** — one guard,
one set of thresholds (below). OpenSearch-direct still loads the cluster, so it
watches the same Graylog signals.

**Sampling is fixed wall-clock time** (`health_sample_interval_sec`, 15 s),
*not* per chunk. The guard is checked on every batch in both modes but only
actually reads Graylog every 15 s — so a long chunk is monitored throughout, and
the trend thresholds below have meaningful reaction times (a chunk-only cadence
could leave minutes between reads and make them useless).

Signals and what makes each PAUSE the export:

| Signal | Pauses when | Threshold (default) |
|---|---|---|
| JVM heap from GC metrics (default when Graylog exposes them) | heap still `>=` the hard tier right after a collection; any full GC since the last reading; GC time `>=` N % of wall time, sustained | `jvm_memory_hard_pct: 90`, `health_gc_overhead_pct: 10` + `health_heap_sustained_samples: 2` |
| JVM heap % (hard) — no GC metrics, or `health_heap_signal: used` | a single reading is `>=` the hard tier | `jvm_memory_hard_pct: 90` |
| JVM heap % (soft) — same | **sustained** `>=` the soft tier for N reads | `jvm_memory_threshold_pct: 75` + `health_heap_sustained_samples: 2` |
| disk journal (uncommitted entries) | it keeps **rising** | `health_rise_samples: 3` + `health_journal_min_delta: 200` |
| input / process / output buffers | any keeps **rising** | `health_rise_samples: 3` + `health_buffer_min_delta: 64` |
| Graylog unreachable | immediately (**fail-safe**) | — |

- **Two-tier heap** (raw used %, when GC metrics are unavailable): the soft tier (75 %) backs off well before the ceiling, but
  only when heap stays high for `health_heap_sustained_samples` reads so a single
  GC-sawtooth peak doesn't cause a needless pause; the hard tier (90 %) pauses on
  one reading to catch an acute spike. Reaction: soft ≈ 2×15 s = 30 s, hard ≤ 15 s.
- **"Rising"** means `health_rise_samples + 1` = **4 consecutive samples** (~60 s
  at the 15 s cadence), each growing by at least the min-delta (journal ≥ 200
  entries each → ≥ 600 net; buffers ≥ 64 each). This filters normal jitter and
  only trips on a genuine backlog.
- **While paused** it re-reads every `health_pause_interval_sec` (15 s).
- **Resume** requires heap `<` threshold, nothing still rising, AND every
  journal/buffer signal fallen to `<=` its pause-time peak × `health_resume_drain_ratio`
  (0.7 → dropped ≥ 30 % from the peak). i.e. it must actually come back down, not
  just stop climbing.
- **Give up:** if load stays high for `health_max_pause_min` (30 min) the run
  ends there — once, not chunk by chunk or index by index. Every hour already
  archived stays archived and the open hour is discarded, so the next run
  continues from it. A scheduled run then tries **once** more after
  `health_stop_retry_min` (60 min) — retrying a minute later only meets the same
  load — and otherwise leaves the rest to its next scheduled run. One
  notification either way; the job row says how many records were archived
  before the stop.
- **Circuit breaker:** `connection_failure_limit` (10) consecutive connection
  failures aborts the run instead of hammering a dead server.
- **Fail-safe:** if Graylog can't be read — exactly when it may be in trouble —
  that counts as pressure and the export pauses (it does NOT treat "unreadable"
  as healthy).

Every pause is written to the system log and shown on the running job with the
exact signal(s) that triggered it.

#### Heap pressure on Graylog 7: GC metrics, pacing and cached search results

- **GC metrics, not used/max.** With `health_heap_signal: auto` (default) the heap is judged from
  Graylog's own garbage-collector metrics (the `jvm.*` set; G1, Parallel and Serial names are
  recognised). Used/max counts garbage the next young collection frees: a healthy 3 GB Graylog
  swings between 75 % and 95 % with no export running, so that check paused a nightly API export
  for over half its run. Without GC metrics the used % two-tier check above applies.
- **Why an API export fills Graylog's heap.** Graylog 7 keeps every search's complete result in
  memory for 5 minutes after it was last read (at most 1,000 searches). The heap an API export
  holds is roughly its own rate over the last 5 minutes — measured ≈ 10 KB of Graylog heap per
  exported message on a site with ≈ 2.4 KB messages, i.e. a 3 GB Graylog reached 90 % after GC at
  ≈ 760 messages/s.
- **Pacing (API export only).** Above `health_pace_start_pct` of heap after GC the export waits
  between pages, rising linearly to `health_pace_max_delay_sec` at `jvm_memory_hard_pct`, so it
  settles at the rate that Graylog can hold instead of running into full GCs. The log shows
  `export pacing adjusted` whenever the delay changes. OpenSearch-direct does not search Graylog
  and is never paced.
- **A pause cannot release that heap on its own.** Graylog drops expired results only while it
  serves another search. Once an export pauses nothing searches, so the heap it left behind stays:
  on a real site it sat at 90–91 % after GC through whole 30-minute pauses (the collector ran
  dozens of cycles and found it all in use), then fell to 74 % within five minutes of four small
  searches. So a heap-bound pause that lasts longer than `health_search_cache_flush_sec` (310 s,
  just past the 5-minute expiry) sends a few 1-message searches each minute and logs
  `asked Graylog to release expired search results`. Journal/buffer pauses never send them.
- **The API-mode ceiling is Graylog's per-search cost.** Every Graylog 7 search also reads the
  field types of every index it covers, whatever the page size: ≈ 550 ms per request on a site
  with 119 indices / 150,000 fields vs ≈ 40 ms on a small one. At 1,000 messages per page that
  caps API mode near 890 messages/s. Fewer retained indices or fewer distinct fields make every
  Graylog search faster, not just the export.

---

## import — Import Settings

```yaml
import:
  gelf_host: localhost                  # GELF target host
  gelf_port: 32202                      # GELF port
  gelf_protocol: tcp                    # tcp (default, has backpressure) or udp
  batch_size: 500                       # Messages per batch
  delay_between_batches_ms: 100         # Delay between batches (ms)
```

> GELF host, port, and rate can be overridden in the Web UI import dialog.

---

## opensearch — OpenSearch Direct

```yaml
opensearch:
  hosts:                                # Failover NODES of ONE cluster
    - "http://192.168.1.10:9200"       # (NOT separate clusters)
    - "http://192.168.1.11:9200"
  username: admin
  password: "your-password"
  verify_ssl: false
```

> Skip this section entirely if not using OpenSearch direct mode.

**Global vs per-server.** This top-level `opensearch:` block is the **global fallback**. A server with its own `servers[].opensearch:` block uses that instead. The `hosts` list is always the **failover nodes of a single cluster** — to archive *different* OpenSearch clusters, give each cluster its own server entry with a per-server `opensearch:` block (see [Multiple servers](#multiple-servers-multi-source-archiving)).

| You want to archive… | How |
|---|---|
| One cluster, multiple nodes | `hosts: [node1, node2, …]` (failover) |
| Multiple separate clusters | One `servers[]` entry per cluster, each with its own `opensearch:` block |

> CLI: `glogarch test-opensearch --server <name>` tests the cluster resolved for that server.

### Graylog Data Node (client certificate, beta)

A Data Node's OpenSearch takes only client certificates. **Set it up in the Web UI** (Settings → Graylog servers → Edit → Graylog Data Node (beta) → Connect Data Node); it writes this per-server block, which you should not edit by hand:

```yaml
servers:
  - name: graylog-dn
    url: "http://192.168.1.20:9000"
    username: admin                     # must be a Graylog Admin (ca_clientcert:create)
    password: "..."
    opensearch:
      hosts: ["https://datanode1:9200"] # Graylog's transport_address, or the IP
      verify_ssl: false                 # true = also check the Data Node hostname
      client_cert_file: /opt/jt-glogarch/certs/datanode/graylog-dn/client.crt
      client_key_file:  /opt/jt-glogarch/certs/datanode/graylog-dn/client.key   # 0600
      ca_file:          /opt/jt-glogarch/certs/datanode/graylog-dn/ca.crt       # always checked
      datanode: true                    # issued through Graylog, renewed automatically
      datanode_principal: jt-glogarch-<host>-graylog-dn
      datanode_roles: [all_access]
      datanode_lifetime_days: 90
      cert_not_after: '2027-02-12T15:42:21'
```

| Key | Meaning |
|---|---|
| `client_cert_file` / `client_key_file` | PEM certificate and unencrypted key for mutual TLS. With them no Basic auth is sent. |
| `ca_file` | The server certificate is always verified against this CA; `verify_ssl` then adds only the hostname check. |
| `datanode` | `true`: jt-glogarch renews the certificate a third of its lifetime before expiry (before each OpenSearch Direct run and daily at 04:45), and re-issues it when OpenSearch refuses it. A scheduled OpenSearch Direct run that still cannot use it archives through the Graylog API and notifies. |
| `datanode_roles` | `all_access`: the read-only `readall` cannot list indices or aliases (measured on 7.2.2). Graylog only accepts roles that already have a role mapping. |

The three files live under `certs/` next to `config.yaml`, which upgrades never touch. *Disconnect* in the same dialog removes the principal from the role mappings and deletes them. Bulk import picks the block up when the import target URL is this server's URL.

---

## schedule — Scheduling

```yaml
schedule:
  export_cron: "0 3 * * *"             # Export schedule (cron format)
  export_days: 180                      # Export the last N days each run
  cleanup_cron: "0 4 * * *"            # Cleanup schedule
```

> Schedules can be managed from the Web UI "Schedules" page.
> These are initial defaults; Web UI saves will overwrite them.

---

## retention — Retention Policy

```yaml
retention:
  enabled: true
  retention_days: 1095                   # Delete archives older than this (default: 3 years)
```

---

## integrity — Archive Tamper-Evidence (optional, default OFF)

Adds a **keyed HMAC-SHA256** on top of the plain SHA256 so that editing an
archive file *and* its DB checksum can no longer forge a valid integrity value
— only someone with the secret key can. Off by default; enable per deployment.

```yaml
integrity:
  enabled: false                          # opt-in; when true, new archives are HMAC-sealed
  hmac_key_file: /opt/jt-glogarch/.hmac_key   # 0600; used unless JT_HMAC_KEY env is set
  ledger_enabled: true                    # record each seal in the integrity_ledger table
```

Setup:

```bash
glogarch integrity-init            # generate the key file (back it up off-box!)
# set integrity.enabled: true in config.yaml, then:
glogarch integrity-seal            # seal existing archives (attests from now on)
glogarch verify                    # reports TAMPERED (HMAC mismatch) vs CORRUPTED (SHA256)
glogarch integrity-manifest -o /safe/off-box/manifest.json   # keep a copy off the archive host
```

- **Key precedence:** env `JT_HMAC_KEY` (base64/hex) > `hmac_key_file`.
- **Root-proof mode:** don't store the key file — supply `JT_HMAC_KEY` only at
  seal/verify time and keep the manifest off-box. Then even a root/service
  attacker who rewrites the files + DB is caught against the external copy.
- **Honest limit:** sealing an already-tampered archive only attests it from
  that point on; it cannot prove the past. Losing the key means HMAC checks fall
  back to SHA256 only.

---

## rate_limit — Rate Limiting

```yaml
rate_limit:
  requests_per_second: 2.0             # API mode requests per second
  adaptive: true                        # Auto-adjust based on CPU usage
  max_cpu_percent: 80                   # Slow down above this CPU %
  backoff_seconds: 10                   # Wait time after slowdown
```

---

## notify — Notifications

```yaml
notify:
  language: zh-TW                       # en, zh-TW or ja
  link_base_url: ""                     # e.g. https://192.0.2.10:8990: security notifications link to each incident (empty = no links)
  on_export_complete: true
  on_import_complete: true
  on_cleanup_complete: false
  on_error: true
  on_verify_failed: true

  telegram:
    enabled: false
    bot_token: ""
    chat_id: ""

  discord:
    enabled: false
    webhook_url: ""

  slack:
    enabled: false
    webhook_url: ""

  teams:
    enabled: false
    webhook_url: ""

  nextcloud_talk:
    enabled: false
    server_url: ""
    token: ""
    username: ""
    password: ""

  zulip:
    enabled: false
    server_url: ""       # e.g. https://chat.example.com
    bot_email: ""        # the bot's email (Zulip: Personal settings > Bots)
    api_key: ""          # the bot's API key (masked in the Web UI)
    stream: ""           # stream (channel) the bot is subscribed to
    topic: "jt-glogarch"

  webhook:              # v1.38.0: JSON POST {source, host, title, message, time}
    enabled: false
    webhook_url: ""
    secret: ""           # signing secret: X-JT-Signature = sha256=HMAC-SHA256(secret, X-JT-Timestamp + "." + body)
    verify_ssl: true

  email:
    enabled: false
    smtp_host: ""
    smtp_port: 587
    smtp_tls: true
    smtp_user: ""
    smtp_password: ""
    from_addr: ""
    to_addrs: []
    subject_prefix: "[jt-glogarch]"
```

> All notification channels can be configured from the Web UI "Notification Settings" page.

---

## op_audit — Operation Audit (Graylog Operation Tracking)

```yaml
op_audit:
  enabled: true                           # Enable operation audit (receives nginx syslog)
  listen_port: 8991                       # UDP syslog listen port
  max_body_size: 65536                    # Max request body stored per entry (bytes)
  alert_sensitive: true                   # Notify on sensitive operations (DELETE user/stream/input etc.)
```

> Audit records are cleaned automatically when the scheduled cleanup runs, using the same `retention.retention_days` as archive files. No separate retention setting needed.


### How it works

Each Graylog server's nginx reverse proxy sends access logs via syslog UDP to jt-glogarch.
jt-glogarch parses the logs, decodes the Graylog username from the Authorization header,
classifies operations, and stores them in SQLite. Sensitive operations (user/stream/input
deletion, login/logout, etc.) trigger notifications.

The IP allowlist is **auto-built** from `servers[].url` + Graylog Cluster API
(`GET /api/system/cluster/nodes`), refreshed every 5 minutes. No manual IP configuration needed.

Token-based authentication is automatically resolved to the actual Graylog username
via the Users API cache (refreshed every 10 minutes).

### Setup

1. Open UDP port on jt-glogarch server firewall: `sudo ufw allow 8991/udp`
2. Add `log_format` to `/etc/nginx/nginx.conf` `http {}` block (once per server)
3. Add `access_log` + `client_body_buffer_size` to Graylog site config `server {}` block
4. `sudo nginx -t && sudo systemctl reload nginx`

See the Web UI "Operation Audit" page → "nginx Prerequisites" for the ready-to-copy config snippet.

---

## security — Security Incidents (v1.20.0, default OFF)

```yaml
security:
  enabled: false              # ON makes this host search the Graylog below every interval
  server: ""                  # blank = default_server
  interval_minutes: 15        # 5..1440
  window_minutes: 60          # each run counts the last N minutes
  fast_enabled: false         # v1.67.0: a quick check between two runs, only the detections of an attack going on now
  fast_minutes: 5             # 2..30; must be shorter than interval_minutes, otherwise there is no quick check
  reopen_hours: 24            # quiet this long ends an incident; a later sighting opens a new one
  settle_auto: false          # v1.68.0: after each run, close incidents that are over (the reason is kept; can be taken back)
  settle_days: 7              # 3..90: quiet this long before an incident counts as over, also in the manual list
  new_days: 90                # NEW badge when the detector has not seen the entity for N days
  notify_min_severity: high   # high | medium | low | off
  renotify_hours: 24          # an ongoing incident is mentioned again after N hours
  retention_days: 180
  exclude_query: ""           # Graylog query left out of every detection
  ai_auto: false              # v1.22.0: AI analysis after each run (needs ai.analysis_enabled)
  ai_auto_min_severity: high  # high | medium | low: new or escalated incidents from this severity
  ai_auto_max_per_run: 3      # 1..10; each is one model call and about ten Graylog searches
  ai_investigate: false       # v1.51.0: the AI picks further checks from a fixed list before its verdict
  ai_investigate_rounds: 3    # 1..6 rounds of up to 3 checks; at most 30 searches, 60,000 tokens, 15 minutes
  ai_notify_verdicts: []      # v1.29.0: e.g. [malicious, suspicious]: one follow-up notification after automatic analysis
  block_enabled: false        # v1.56.0: the list a firewall reads, see BLOCKLIST.md
  block_hours: 24             # how long an entry lasts unless another time is chosen
  block_ai_propose: false     # the AI analysis may propose an address; a person approves it
  block_auto: "off"           # v1.67.0: off | observe | on: block without a person when every fixed condition holds
  block_auto_hours: 4         # 1..24
  block_auto_max_per_hour: 5  # 1..50 addresses
  block_protected: []         # addresses and networks that must not be blocked
  block_readers: []           # firewalls that may read the list; empty = any address that knows the URL
  use_wazuh_vulns: false      # v1.59.0: keep each host's open vulnerabilities from Wazuh's events; they raise its risk rank
  own_addresses: []           # v1.39.0: the site's own public addresses and networks (up to 10,000 entries)
  decoys: {}                  # v1.71.0: names that exist only to be touched, at most 20 of each kind:
                              #   {account: [adm_backup2], address: [10.20.30.250], path: [/old-admin],
                              #   file: [finance/payroll_all.xlsx], text: [JT-DECOY-7Q4X2M9K]}
                              #   Empty: the detections decoy_path and decoy_used ask Graylog nothing.
  service_accounts: []        # v1.58.0: accounts used by programs ("svc_*"; * = any text); the detection
                              #   service_interactive reports only these
  field_map: {}               # v1.35.0: where this site keeps what the built-in detections read (Settings -> Field mapping);
                              #   keys q_auth_failure, q_auth_success, q_ids_passed, q_web_attack (queries),
                              #   f_peer, f_waf_peer (comma lists), f_account, f_host, f_ids_signature,
                              #   f_ids_severity, f_ids_peer, f_uri, f_vhost, f_category; missing = GIM default
                              #   (1.35) q_waf_blocked: which web attacks the WAF refused (read inside
                              #   q_web_attack); f_status: the HTTP response code (incident context)
                              #   (1.61) q_waf_normal: requests the WAF itself calls ordinary; they do not
                              #   count towards the severity of a web scan
  sigma_field_map: {}         # v1.27.0: Sigma field -> Graylog field (edited on the Sigma tab)
  sigma_max_rules: 50         # enabled Sigma rules, one aggregation each per run
  corr_max_rules: 20          # v1.49.0: correlation rules that may be enabled
  sigma_library_enabled: false   # v1.33.0: download SigmaHQ's rule packages (checked daily, github.com only)
  sigma_library_package: core    # core | core+ | core++ | emerging_threats | all
  sigma_library_auto_update: true  # rules added from the library follow new releases
  ti_enabled: false           # v1.28.0: download threat-intel lists (nothing about this site is sent)
  ti_feeds: [spamhaus_drop, tor_exit, feodo]
  ti_refresh_hours: 24        # 1..168
  archive_index: false        # v1.53.0: index the addresses, names and hashes in the archives (for Look back)
  retro_auto: false           # v1.53.0: check the archives after every update of the threat lists (needs both above)
  digest_enabled: false       # v1.32.0: weekly summary through the notification channels
  digest_cron: "0 8 * * 1"    # POSIX cron, local time (Monday 08:00); validated on save
  briefing_enabled: false     # v1.50.0: daily briefing through the notification channels
  briefing_cron: "0 8 * * *"  # POSIX cron, local time (every day 08:00); validated on save
  detectors:                  # per detection: enabled, min_count, exclude (all optional)
    account_multi_host:
      exclude: "user_name:/.*[$]/"   # the default: machine accounts (DC1$)
    waf_scanner:
      blocked_min_count: 1000        # v1.35.0: a scan the WAF blocked stays low (not notified at the
                                     #   default threshold) below this many events in the window
    account_new_source:              # v1.29.0, off by default (keeps every account/source pair; 7-day learning)
      enabled: false
    volume_anomaly:                  # v1.30.0, off by default (two aggregations of all messages per run;
      enabled: false                 #   keeps an hourly history per host and category, 7-day learning)
      min_count: 500                 # messages per HOUR (also needs >= 5x the usual and robust z >= 4)
    source_silent:                   # v1.26.0, off by default (aggregates a day of all messages per run)
      enabled: false
      min_count: 50                  # messages in the 24 h before the last 2 h
    account_off_hours:               # v1.52.0, off by default (needs window_minutes <= 180, and 10 days
      enabled: false                 #   with logins over two weeks for an account)
    account_dormant:                 # v1.52.0, off by default (no login for 30 days; needs logins watched
      enabled: false                 #   on 20 of the last 30 days)
    account_new_host:                # v1.52.0, off by default (14-day learning per account and server)
      enabled: false
    impossible_travel:               # v1.52.0, off by default (needs Graylog GeoIP on the login source;
      enabled: false                 #   7-day learning per account)
    new_destination:                 # v1.52.0, off by default (only addresses rated critical or high in
      enabled: false                 #   the asset list; 7-day learning per address)
    beaconing:                       # v1.71.0, off by default (firewall records with source and destination;
      enabled: false                 #   7-day learning; +1 search per run, and up to 20 that read times)
      min_count: 12                  # connections at a regular interval in one run; at least 8
      exclude: "destination_port:123"  # the default: the time service
    multi_attack:                    # v1.66.0, on by default: one external address with two or more kinds of
      enabled: true                  #   attack in 24 hours; reads the incidents, no search of its own
    ai_service_probe:                # v1.66.0, off by default (a site with its own AI service sees its clients)
      enabled: false
    log_prompt_injection:            # v1.66.0, off by default (text in the records written as an order to an AI)
      enabled: false
```

Every run reads Graylog's aggregation API (`POST /api/search/aggregate`, Graylog 6.x and 7.x;
measured on 6.3.15 and 7.2.2): 6 searches, plus one when a source with many failed logins
needs the successful-login check. Counts only, never messages. A run is skipped (and says so)
while Graylog's heap is at or above `export.jvm_memory_hard_pct`; an unreachable Graylog is a
failed run, and three failed runs in a row send one "Security analysis is not running"
notification. The first 24 hours after the first run are a learning period without NEW badges.
Notifications use the `security_incident` switch (`notify.on_security_incident`, default on)
and the usual channels. Settings are also editable on the Security Incidents page.

With `ai_auto`, the incidents a run opened or escalated are analysed by the AI model after the
notification is sent (never before: the model can take minutes). Analysis stops for that run at
the first failure (LLM down, token budget used up).

With `ai_investigate`, an analysis (manual or automatic) first runs its fixed queries, then lets the
model pick further checks from a fixed list, only about names and addresses already in the evidence.
Turning it off also ends an investigation that is running, before its next round.

---

## ai — AI Chat and MCP endpoint (v1.21.0, default OFF)

```yaml
ai:
  enabled: false              # the AI Chat page
  llm_servers:                # v1.36.0: one or more LLM servers
    - name: local             # shown in the chat's server picker
      kind: openai            # openai (llama.cpp, vLLM, LM Studio, Ollama /v1) | anthropic (Claude API)
      url: http://10.0.0.5:8080/v1   # anthropic: empty = https://api.anthropic.com
      model: ""
      api_key: ""             # masked by the API; masked on save = kept, only for the same type and URL
      timeout_seconds: 300    # 10..900
      allow_external: false   # outside the private network refused unless true (audited); Claude needs it
      temperature: 0.2        # openai only (the Claude API refuses sampling settings)
      context_tokens: 0       # 0 = ask the server (llama.cpp /props, /v1/models, LM Studio, Ollama, Claude)
      effort: ""              # anthropic only: low|medium|high|xhigh|max; "" = the model's default
      daily_tokens: 0         # this server's own limits; 0 = none
      monthly_tokens: 0
  default_llm: local          # used for incident analysis and as the chat's default
  url: ""                     # 1.21-1.35 single server: becomes llm_servers[0] on load; a save writes
  model: ""                   #   the default OpenAI-compatible server back here so an older
  api_key: ""                 #   version still finds it
  max_tool_rounds: 6          # then the model must answer from what it has
  max_range_hours: 24         # longest range for tools that pull messages; exact counts allow 31 days
  daily_tokens: 0             # whole site, every user and server; 0 = no limit; per UTC day
  monthly_tokens: 0
  user_daily_tokens: 0        # v1.36.0: per signed-in user; 0 = no limit
  user_monthly_tokens: 0
  chat_retention_days: 90     # 0 = keep forever
  mcp_enabled: false          # POST /mcp for external AI clients
  mcp_graylog_tools: []       # empty = the default read-only set
  analysis_enabled: false     # v1.22.0: the AI button on the Security Incidents page
```

The chat reads Graylog as the signed-in user (sign in to Graylog on the page; the password becomes
a Graylog session and is not stored). `/mcp` takes `Authorization: Bearer <Graylog API token>`
(or Basic `<token>:token`), checks the token's roles against `web.allowed_graylog_roles`, and
picks the server with the `X-Graylog-Server` header (default server otherwise); 120 requests a
minute per token. Every tool call, from the chat or MCP, is in the audit log as `ai_tool_call`.
Conversations keep the questions, the answers and the names of the tools used, not tool results.
mcp_graylog is never offered its two debug tools, the bulk export or the content pack details;
`find_silent_sources` may look back at most 31 days. `get_log_statistics`,
`get_log_level_analysis` and `analyze_error_patterns` are on by default: they answer with
aggregations (counts over the whole range), not by reading messages. An `mcp_graylog_tools` list
saved earlier is kept as it is, so a tool added to the defaults is offered there only once ticked.
A query of only `*` or `*:*` is sent to mcp_graylog as an empty query; another leading wildcard
is refused.

AI analysis of an incident (`analysis_enabled`) reads Graylog with the server connection the
detections use, through fixed queries about that incident (at most its last 24 hours): exact
counts and top values, successful logins by the same source or account, 8 example messages,
and the entity's earlier incidents. The example messages are sent to the model and not stored;
the counts, the model's answer and the model name are kept with the incident (and deleted with
it). It uses the default LLM server and the same token limits as the chat.

**v1.36.0.** Each request is sized to the model's context window (`context_tokens`, or what the server
reports): the answer length, how much of each tool result, how many earlier turns, and which tools
are offered. A tool result too big for that is kept in memory for 30 minutes (same user, channel
and Graylog server only, never on disk) and the model reads it a page at a time with `read_result`.
`aggregate` and `summarize_messages` do counting and pattern-finding in jt-glogarch: `aggregate`
caps a breakdown at 10,000 rows and 500 time buckets (OpenSearch's limit is 65,535 buckets);
`summarize_messages` reads at most 10,000 messages (Graylog's paging window) for at most 60 s.
A Claude server needs the Python package `anthropic` (a dependency since 1.36.0; imported only when
such a server is used).

**v1.39.7: context window check.** The LLM card (and its Test button) compares what the server
really runs per request (llama.cpp `/props` and slots, vLLM `max_model_len`, LM Studio, Ollama
`/api/ps` / Modelfile `num_ctx` / the model's own maximum), the `context_tokens` set here, and what
AI chat needs (its system rules and tool list, measured from the code, plus room for results and an
answer). Each finding names the side to change: **this page** (a number above the server's window:
Ollama cuts the start of a longer request, llama.cpp and vLLM refuse it; set 0 to use the server's
figure) or **the LLM server** (with the setting for that server: `OLLAMA_CONTEXT_LENGTH` / `num_ctx`,
`-c` and `--parallel`, `--max-model-len`, LM Studio's Context Length), or **the model** when its own
maximum is below what AI chat needs. An answer whose largest request was bigger than the server's
window says so on the page, and the card lists it until the service restarts. An Ollama model that is
not loaded shows only its Modelfile or Ollama's default: ask one question, then test again.

---

## ipam — jt-ipam (v1.39, default OFF)

Reads names, devices and networks from [jt-ipam](https://github.com/jasoncheng7115/jt-ipam) over its MCP endpoint. Set
it on the Settings page, where the connection can be tested before saving.

```yaml
ipam:
  enabled: false
  url: ""                    # jt-ipam's MCP endpoint
  api_key: ""                # a read-only key; a key that can change data is refused
  verify_ssl: true
  timeout_seconds: 15
  use_internal: true         # its subnets count as internal networks (read once a day)
  use_enrich: true           # incident addresses get their host, device, owner and switch port
  use_assets: false          # since v1.59: devices and Wazuh agents beside the asset list (read once a day)
  use_chat: true             # AI chat may use its read tools
  allow_external_llm: false  # its data may go to an LLM outside the private network
  enrich_max_per_run: 20     # addresses looked up per security analysis
  internal_customers: []     # only these customers' subnets count as internal; empty = all
  internal_sections: []      # only these sections' subnets; empty = all
```

## misp — MISP threat intelligence (v1.61, default OFF)

Reads the indicators of a [MISP](https://www.misp-project.org/) server as one more threat-intelligence list. Set it on
the Settings page, where the connection can be tested before saving. Works without `security.ti_enabled`, which is for
the public lists.

```yaml
misp:
  enabled: false
  url: ""                    # https://misp.example.com
  api_key: ""                # a read-only key; a key that can change data is refused
  verify_ssl: true
  cert_sha256: ""            # accept exactly the certificate with this SHA-256 fingerprint (own certificate)
  timeout_seconds: 120
  days: 90                   # indicators changed in the last so many days; 0 = all
  to_ids_only: true          # only indicators MISP marks for detection
  published_only: true       # only published events
  skip_events: ["- level 1 -", "- level 2 -"]   # leave out events whose title contains one of these
  refresh_hours: 24
```

In MISP, create a user whose role is read-only, then an Auth Key for it with *Read only* ticked and the address of this
host as the allowed IP. Up to 100,000 indicators are kept, the newest first.

## web_search — Web search for AI chat (v1.40, default OFF)

```yaml
web_search:
  enabled: false
  url: http://searxng-mcp:8021/mcp   # a running mcp_searxng server (MCP streamable HTTP)
  verify_ssl: true
  timeout_seconds: 45                # 5-120
  max_results: 8                     # results per search, 1-10
  language: en-US                    # en-US | zh-TW | ja-JP; the model may ask for another
  max_per_question: 4                # searches one question may make, 1-10
  ai_only_accounts: false            # AI chat only accounts may search too
  blocked_words: []                  # never sent: company, customer, project names (case ignored)
```

AI chat gets a `web_search` tool that calls the [mcp_searxng](https://github.com/jasoncheng7115/jasontools-mcp/tree/main/mcp_searxng)
server's `web_search` over MCP streamable HTTP. The server is called, not embedded: its search cache and
per-minute / per-hour limits are shared by every program using it. Before a search is sent, its text is
refused when it holds an address in the site's own space (private, loopback, link-local and other
non-public ranges, plus jt-ipam subnets when that connection is on), a host name or e-mail address under
`security.internal_domains`, or a blocked word. The tool is offered only in AI chat (not over `/mcp`, not
in incident analysis). Set it in System Settings → Web Search; Test lists the server's tools without
searching. Each search is audited as an `ai_tool_call`.

---

## cve_lookup — Vulnerability lookup for AI chat (v1.40.1, default OFF)

```yaml
cve_lookup:
  enabled: false
  nvd: true                          # NVD CVE API 2.0
  kev: true                          # CISA Known Exploited Vulnerabilities catalog
  msrc: true                         # Microsoft Security Update Guide
  nvd_api_key: ""                    # optional: 50 instead of 5 NVD requests per 30 s
  verify_ssl: true
  timeout_seconds: 20                # per source request, 5-120
  max_per_question: 6                # lookups one question may make, 1-20
  ai_only_accounts: false            # AI chat only accounts may look up too
```

AI chat gets a `cve_lookup` tool that reads the official records of up to 5 CVE ids per call from
`services.nvd.nist.gov`, `www.cisa.gov` (the KEV catalog, about 2 MB, downloaded at most every 6 hours and
kept in memory) and `api.msrc.microsoft.com`. Only the CVE id is sent; the addresses are fixed. The host
needs outbound HTTPS to them (a proxy from the environment, `HTTPS_PROXY`, is used). A source that fails is
reported as not checked. The NVD API key is masked in the page and the API; tick "Remove the stored key" to
clear it. Set it in System Settings → Vulnerability Lookup; Test looks up CVE-2021-44228 in each source.
Each lookup is audited as an `ai_tool_call`.

---

## privacy — Personal data masking (v1.65, default OFF)

```yaml
privacy:
  mask_tw_id_notify: false           # Taiwanese national ID numbers in notifications
  mask_tw_id_ai: false               # ... in log content given to a language model
```

URLs in web server and WAF records often carry a national ID or resident certificate number. With these switches on,
such a number leaves this host as `A1xxxxxx89` instead of `A123456789`. Set them in System Settings → Personal
Data Masking.

- Masked: numbers with a correct check digit that stand alone, including behind URL escapes (`%3D`). National ID numbers
  and both resident certificate formats.
- `mask_tw_id_notify` covers every notification channel. Attached PDF reports are not masked.
- `mask_tw_id_ai` covers AI chat, incident analysis, threat hunting, summaries and what the `/mcp` endpoint returns.
  A number somebody types in a question is sent as it is, because the search needs it.
- Not changed: records in Graylog, the archives, and what jt-glogarch shows on its own pages.
- Limits: a number cut in half by a shortened text is not recognised, and about one in ten other codes of the same
  shape (one letter and nine digits) has a matching check digit and is masked too.

---

## offsite — Off-site copy of the archives (v1.65, default OFF)

```yaml
offsite:
  enabled: false
  kind: path                         # path (a NAS mounted on this host) | s3 (S3-compatible storage)
  path: ""                           # /mnt/nas/jt-glogarch
  s3_endpoint: ""                    # https://s3.ap-northeast-1.amazonaws.com, https://minio.example.com:9000
  s3_region: us-east-1
  s3_bucket: ""
  s3_prefix: ""                      # optional folder in the bucket
  s3_access_key: ""
  s3_secret_key: ""
  s3_path_style: true                # https://host/bucket/key; false = https://bucket.host/key
  verify_ssl: true
  check_hours: 1                     # how often new archives are looked for, 1-24
  max_mb_per_second: 0               # 0 = no limit
  timeout_seconds: 60                # per request, 10-600
```

Copies every archive to a second storage, so that losing this host does not lose the archives. Set it on the
**Off-site Copies** page (Test connection first, then Save). `site_id` is written by the page; leave it alone.

- A file is read back (NAS) or checked by the storage (S3) against its SHA-256 before it counts as copied. An archive that
  no longer matches its own SHA-256 is reported and not copied.
- The first run copies everything there is; later runs copy what is new. A run that stopped goes on where it was.
- jt-glogarch does not delete or replace copies on the storage. Retention on this host does not touch them, so the
  storage needs a lifecycle rule or a clean-up of its own.
- Retention may delete an archive here before it was copied, if the storage was away for that long. The page shows how many
  archives are waiting, and a notification is sent when copying keeps failing.
- The storage carries a small marker file (`.jt-glogarch-offsite`). Without it a run stops: a network drive that is not
  mounted looks like an empty folder. A storage that belongs to another jt-glogarch is refused unless you confirm.

**NAS folder.** Mount it on this host and let the service account write to it. The systemd unit makes the file system
read-only for the service except for its own folders, so add the mount point:

```bash
sudo systemctl edit jt-glogarch
# [Service]
# ReadWritePaths=/mnt/nas/jt-glogarch
sudo systemctl restart jt-glogarch
```

**S3.** The key needs to list the bucket and to read and write objects below the prefix; delete is not needed. The test leaves
one small object (`.test`). Buckets with Object Lock and AWS S3, MinIO and similar storages that accept Signature V4 work.

**Getting the copies back.** The storage keeps the folder layout of the archive folder. Copy it back and rebuild the records:

```bash
sudo rsync -a --exclude='.jt-glogarch-offsite*' /mnt/nas/jt-glogarch/ /data/graylog-archives/
sudo chown -R jt-glogarch:jt-glogarch /data/graylog-archives
sudo -u jt-glogarch glogarch db-rebuild
```

Files without a record are added. An archive that was marked missing or damaged is available again when the file that came back
matches the recorded checksum (`restored` in the summary).

---

## restore_drill — Restore drill (v1.65, default OFF)

```yaml
restore_drill:
  enabled: false
  interval_days: 30                  # 1-365
  hour: 5                            # local hour it may start, 0-23
  source: local                      # local | offsite (reads the off-site copy)
  max_messages: 200000               # only archives up to this many records, 100-1,000,000
  target_url: ""                     # empty = the OpenSearch of the server the archive came from
  target_username: ""
  target_password: ""
  verify_ssl: false
```

Restores one archive now and then and compares it with what was archived. Set it on the **Off-site Copies** page, tab
**Restore Drill**; the history can be downloaded as CSV as evidence for an audit.

- A drill passes when the file matches its SHA-256, holds the recorded number of records, all of them are indexed and found by
  time, and 20 sampled records come back unchanged.
- The records go into a temporary index `jt-restore-drill-…` with one shard and no replica. It belongs to no Graylog index
  set and is deleted at the end. Enter another OpenSearch as the target to keep this off the production cluster.
- A drill is not run while the cluster is red, or its heap (90%) or disk (85%) is nearly full; it is tried again the next day.
- It does not test the import into Graylog itself (inputs, streams, field types).
- A failed drill is sent through the notification channels.

---

## web — Web UI

```yaml
web:
  host: 0.0.0.0                         # Listen address
  port: 8990                            # Listen port
  ssl_certfile: /opt/jt-glogarch/certs/server.crt
  ssl_keyfile: /opt/jt-glogarch/certs/server.key
  localadmin_password_hash: ""          # Emergency login (salted scrypt hash)
  allowed_graylog_roles: [Admin]        # Graylog roles that may sign in (since 1.18.2)
  two_step_required: false              # v1.69.0: every account must use two-step sign-in
```

### Who can sign in

A Graylog account signs in only if it holds a role listed in `allowed_graylog_roles`
(case-insensitive, default `Admin`) or the `*` permission, which Graylog's built-in
`admin` has. jt-glogarch reads the roles from Graylog at every sign-in, for password
and API-token logins alike; if it cannot read them, the sign-in is refused.

- Add a role to let its members in, for example `allowed_graylog_roles: [Admin, Archive Operators]`.
- `["*"]` admits every Graylog account and gives each of them every function here.
  Not recommended.
- Upgrading to 1.18.2 signs everybody out once. An account without an allowed role
  then sees "This Graylog account may not use jt-glogarch"; sign in with a Graylog
  administrator or `localadmin`, or add the role.

### Failed sign-ins (since 1.47.0)

Five failed sign-ins for one name from one address within 15 minutes pause sign-in for that name
from that address: 1 minute, then 2, then 5 at most. Thirty failures from one address, whatever the
names, pause the address the same way. The pause ends by itself, attempts made during a pause do not
make it longer, and other addresses are not affected. A restart of the service clears it. A sign-in
that no Graylog server answered is not counted as a failure.

Behind a reverse proxy that does not pass the client address, all users share the proxy's address.

The audit log keeps the typed name of a failed sign-in only when it is a known account; otherwise it
says `(not recorded: no known account)`, because a password is sometimes typed into the name field.

### Emergency Local Admin

When Graylog is offline, the Web UI is inaccessible because login is delegated to the Graylog API. Set a local emergency password to enable fallback login:

```bash
# Generate the hash
glogarch hash-password
# Enter password twice, then paste the hash into config.yaml
```

Since 1.47.0 the password is stored as a salted scrypt hash (`scrypt$...`). A hash made by an earlier
version (64 hexadecimal digits) still works; it is replaced by the new form at the next successful
`localadmin` sign-in. Versions before 1.47.0 cannot read the new form: after going back to one, set
the password again.

**Login credentials:** Username: `localadmin`, Password: the emergency password you set.

`localadmin` works whether or not Graylog is reachable (since 1.12.10), and the role check above does not apply to it. When Graylog is unreachable the login page shows an orange warning pointing to it.

### Two-step sign-in

Since 1.69.0 an account can ask for a second step after the password: a six-digit code from an
authenticator app (TOTP). Each account turns it on for itself with a click on its name at the foot of
the sidebar. An administrator can require it for every account under **System Settings → Two-step
Sign-in**; accounts without it then set it up at their next sign-in, and sessions that are signed in
go on until they end. A session ends 8 hours after the sign-in. Turning two-step sign-in on also ends
the account's other sessions.

Before requiring it, turn it on for your own account; the page asks for that. Edit
`two_step_required` in the file only if the page cannot be opened.

**Lost phone:** sign in with a recovery code, or have an administrator press **Turn Off** beside the
account. If no administrator can sign in, run this on the server:

```bash
sudo -u jt-glogarch glogarch two-step                  # the accounts that use it
sudo -u jt-glogarch glogarch two-step --off ACCOUNT    # turn it off for one of them
```

What to know:

- The clocks of the server and the phone have to agree within about 30 seconds. Use NTP on the server.
- An account is known by its Graylog user name, in capital or small letters, on every Graylog server.
  Signing in to the page with an API token of that account asks for the code too. A Graylog user that
  is also called `localadmin` is listed as `graylog:localadmin`.
- While it is required, an account that has not set it up yet does so with its password alone. Ask people
  to sign in soon after requiring it; the settings list who has it.
- It protects this web page. Signing in to Graylog itself, Graylog's API tokens and the `/mcp` address
  of jt-glogarch do not ask for a code.
- Somebody who knows the password but not the code can make the account wait by entering wrong codes.
  The audit log shows this as a warning: change the password. A recovery code still works during the wait.
- The keys are in the jt-glogarch database. Since 1.70.0 the service removes the read right of other
  accounts of the host from the database, and backups can be read by their owner only. Keep copies of the
  database as safe as the database itself. After starting with an empty database two-step sign-in is
  off for every account.

---

## Other

```yaml
database_path: /opt/jt-glogarch/jt-glogarch.db   # SQLite DB path
log_level: INFO                                    # DEBUG / INFO / WARNING / ERROR
```

---

## Config Search Order

1. CLI `--config` parameter
2. `./config.yaml` (current directory)
3. `~/.jt-glogarch/config.yaml`
4. `/etc/jt-glogarch/config.yaml`

First file found is used.

## Important Notes

- Saving settings from the Web UI **overwrites the entire config.yaml**. Manual edits made between page load and save will be lost.
- File owner must be `jt-glogarch` for Web UI to save: `chown jt-glogarch:jt-glogarch /opt/jt-glogarch/config.yaml`
