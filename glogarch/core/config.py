# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright (C) 2026 Jason Cheng (Jason Tools)
"""Configuration loading and validation."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from pydantic import BaseModel, Field, field_validator

from glogarch.utils import yamlio


class OpenSearchConfig(BaseModel):
    hosts: list[str] = Field(default_factory=list)  # e.g. ["http://192.168.1.11:9200"]
    username: str | None = None
    password: str | None = None
    verify_ssl: bool = False
    # Client-certificate (mutual TLS) authentication, PEM files. A Graylog
    # Data Node's OpenSearch accepts nothing else. When `ca_file` is set the
    # server certificate is ALWAYS checked against that CA; `verify_ssl` then
    # only adds the hostname check (a Data Node certificate names the node's
    # hostname, which jt-glogarch often reaches by IP).
    client_cert_file: str | None = None
    client_key_file: str | None = None
    ca_file: str | None = None
    # Set when the block was provisioned from a Graylog Data Node by
    # jt-glogarch (beta): the certificate is issued through Graylog's
    # `POST /api/ca/clientcert` and renewed automatically before it expires.
    datanode: bool = False
    datanode_principal: str | None = None
    datanode_roles: list[str] = Field(default_factory=list)
    datanode_lifetime_days: int = 90
    # ISO time the current certificate stops being valid (UTC, naive).
    cert_not_after: str | None = None

    def uses_client_cert(self) -> bool:
        return bool(self.client_cert_file and self.client_key_file)


class GraylogServerConfig(BaseModel):
    name: str
    url: str  # e.g. "https://graylog.example.com/api"
    auth_token: str | None = None
    username: str | None = None
    password: str | None = None
    verify_ssl: bool = True
    # Optional per-server OpenSearch cluster for OpenSearch-mode export.
    # When unset, the global top-level `opensearch:` block is used as fallback.
    # `hosts` within are failover NODES of THIS server's single cluster.
    opensearch: OpenSearchConfig | None = None


class ExportConfig(BaseModel):
    base_path: str = "/data/graylog-archives"
    chunk_duration_minutes: int = 60
    # Scheduled API export: refill holes earlier runs left (a failed chunk) within
    # this many hours before the resume point. 0 = off (the pre-1.35 behaviour).
    gap_refill_hours: int = 168
    max_file_size_mb: int = 50
    query: str = "*"
    streams: list[str] = Field(default_factory=list)
    index_sets: list[str] = Field(default_factory=list)
    fields: list[str] = Field(default_factory=list)
    batch_size: int = 1000
    min_disk_space_mb: int = 500
    delay_between_requests_ms: int = 5
    # JVM heap uses TWO tiers so we back off well before the ceiling without
    # false-tripping on a momentary GC peak:
    #   * soft (75%) pauses only when SUSTAINED (health_heap_sustained_samples)
    #   * hard (90%) pauses immediately on a single reading (safety net)
    jvm_memory_threshold_pct: float = 75.0  # soft: pause when sustained above this %
    jvm_memory_hard_pct: float = 90.0       # hard: pause immediately at/above this %
    health_heap_sustained_samples: int = 2  # consecutive soft-over reads before pausing
    # How heap pressure is judged. "auto": from Graylog's garbage-collector
    # metrics whenever it exposes them — heap still in use right after a
    # collection >= jvm_memory_hard_pct, any full GC, or GC time sustained
    # >= health_gc_overhead_pct of wall time (the soft used% tier is then not
    # used: used/max counts garbage, and a healthy JVM swings 75-95%). Falls
    # back to "used" when the metrics are missing. "used": always the raw
    # used/max two-tier check above.
    health_heap_signal: str = "auto"
    health_gc_overhead_pct: float = 10.0    # GC pause time % of wall time (sustained)
    # Graylog 7 keeps every search's full result in memory for 5 minutes after
    # it was last read, and only drops expired ones when a LATER search runs.
    # An API export therefore holds Graylog heap in proportion to its own
    # speed, and a pause that stops searching can never let that heap go.
    #   * pacing (API export): slow down page by page as Graylog's heap after
    #     GC rises past health_pace_start_pct, up to health_pace_max_delay_sec
    #     per page at jvm_memory_hard_pct — a steady sustainable rate instead
    #     of running into full GCs and stopping.
    #   * while a heap-bound pause lasts longer than this, send a few 1-message
    #     searches every minute so Graylog drops the expired results (0 = off).
    health_pace_start_pct: float = 70.0
    health_pace_max_delay_sec: float = 5.0
    health_search_cache_flush_sec: int = 310
    # --- Adaptive backpressure guard (applies to BOTH API and OpenSearch export) ---
    # Pause the export whenever Graylog is falling behind on ingestion — JVM heap
    # high, or the disk journal / process-output-input buffers keep climbing — and
    # resume only once they drain. Protects log collection on any storage (incl.
    # slow HDD) where a heavy export would otherwise starve indexing.
    health_guard_enabled: bool = True
    health_sample_interval_sec: int = 15    # FIXED wall-clock sampling cadence (not per-chunk)
    health_rise_samples: int = 3            # consecutive climbs before "rising" trips
    health_journal_min_delta: int = 200     # min journal-entry growth/sample to count
    health_buffer_min_delta: int = 64       # min buffer growth/sample to count
    health_pause_interval_sec: int = 15     # re-check cadence while paused
    health_max_pause_min: int = 30          # give up (stop export) after this long paused
    health_stop_retry_min: int = 60         # scheduled run stopped that way: try once more after this (0 = next run)
    health_resume_drain_ratio: float = 0.7  # resume when signal <= peak * this
    connection_failure_limit: int = 10      # consecutive connection failures → abort


class ImportConfig(BaseModel):
    gelf_host: str = "localhost"
    gelf_port: int = 32202
    gelf_protocol: str = "tcp"  # "udp" or "tcp"
    batch_size: int = 500
    delay_between_batches_ms: int = 100
    # Local box-memory guard (jt-glogarch usually shares the VM with Graylog +
    # OpenSearch). Pause the import when MemAvailable falls this low so a big
    # import can't OOM-kill the box. Fail-open if /proc/meminfo is unreadable.
    mem_pause_mb: int = 700    # MemAvailable <= this -> pause
    mem_slow_mb: int = 1400    # MemAvailable <= this -> slow
    # Default restore target (pre-filled into the import dialog so the operator
    # doesn't retype it every time). All optional; the dialog still lets the
    # user override per-import.
    target_api_url: str = ""        # e.g. "http://192.168.1.10:9000"
    target_api_token: str = ""      # API token (preferred)
    target_api_username: str = ""   # or username + password
    target_api_password: str = ""


class IntegrityConfig(BaseModel):
    """Optional tamper-evidence for archives (default OFF — opt-in per customer).

    When enabled, each archive is sealed with an HMAC-SHA256 (keyed) in addition
    to the plain SHA256, and an independent ledger entry is recorded. Without the
    key an attacker who edits both the archive file AND the DB checksum still
    can't forge a valid HMAC. The key comes from env `JT_HMAC_KEY` (base64/hex)
    if set, otherwise from `hmac_key_file`. For root-proof protection, do NOT
    store the key file — supply it via env only at seal/verify time and keep the
    ledger off-box.
    """
    enabled: bool = False
    hmac_key_file: str = "/opt/jt-glogarch/.hmac_key"
    ledger_enabled: bool = True


class RetentionConfig(BaseModel):
    enabled: bool = True
    retention_days: int = 1095
    # Projected-archive-retention alert: when the estimated months of archive
    # disk headroom (compressed footprint per month of log × free disk) falls
    # below this, a notification is sent by the daily internal check. 0 = off.
    disk_alert_months: float = 1.0
    # Job-history rows grow forever (every scheduled run adds one); prune
    # TERMINAL rows older than this. Default 0 = keep forever: pruning is
    # OPT-IN because a nonzero default would have an upgrade silently delete
    # history the previous version was keeping (the automate-only-the-safe-
    # direction rule). The polling cost is solved by idx_jobs_created either
    # way; set e.g. 365 if the table's size itself becomes a concern.
    job_history_days: int = 0



class RateLimitConfig(BaseModel):
    requests_per_second: float = 2.0
    adaptive: bool = True
    max_cpu_percent: float = 80.0
    backoff_seconds: float = 10.0


class ScheduleConfig(BaseModel):
    export_cron: str | None = "0 * * * *"
    export_days: int = 180
    cleanup_cron: str | None = "0 3 * * *"


class TelegramConfig(BaseModel):
    enabled: bool = False
    bot_token: str = ""
    chat_id: str = ""


class DiscordConfig(BaseModel):
    enabled: bool = False
    webhook_url: str = ""


class SlackConfig(BaseModel):
    enabled: bool = False
    webhook_url: str = ""


class TeamsConfig(BaseModel):
    enabled: bool = False
    webhook_url: str = ""


class NextcloudTalkConfig(BaseModel):
    enabled: bool = False
    server_url: str = ""       # e.g. "https://cloud.example.com"
    token: str = ""            # conversation token
    username: str = ""
    password: str = ""


class ZulipConfig(BaseModel):
    enabled: bool = False
    server_url: str = ""       # e.g. "https://chat.example.com"
    bot_email: str = ""        # the bot's email address (Zulip API user)
    api_key: str = ""          # the bot's API key
    stream: str = ""           # stream (channel) name
    topic: str = "jt-glogarch"


class WebhookConfig(BaseModel):
    """A standard webhook (1.38): JSON POSTed to any URL. With a secret, every request carries
    X-JT-Timestamp and X-JT-Signature = "sha256=" + HMAC-SHA256(secret, "<timestamp>." + body)."""
    enabled: bool = False
    webhook_url: str = ""
    secret: str = ""
    verify_ssl: bool = True


class EmailConfig(BaseModel):
    enabled: bool = False
    smtp_host: str = ""
    smtp_port: int = 587
    smtp_tls: bool = True
    smtp_user: str = ""
    smtp_password: str = ""
    from_addr: str = ""
    to_addrs: list[str] = Field(default_factory=list)  # can send to multiple recipients
    subject_prefix: str = "[jt-glogarch]"


class NotifyConfig(BaseModel):
    language: str = "zh-TW"  # "en", "zh-TW" or "ja"
    on_export_complete: bool = True
    on_import_complete: bool = True
    on_cleanup_complete: bool = False
    on_error: bool = True
    on_verify_failed: bool = True
    on_sensitive_operation: bool = True
    on_audit_alert: bool = True
    on_security_incident: bool = True
    # The address people open jt-glogarch at (https://host:8990). When set,
    # security notifications link to each incident; empty = no links (default).
    link_base_url: str = ""
    telegram: TelegramConfig = Field(default_factory=TelegramConfig)
    discord: DiscordConfig = Field(default_factory=DiscordConfig)
    slack: SlackConfig = Field(default_factory=SlackConfig)
    teams: TeamsConfig = Field(default_factory=TeamsConfig)
    nextcloud_talk: NextcloudTalkConfig = Field(default_factory=NextcloudTalkConfig)
    zulip: ZulipConfig = Field(default_factory=ZulipConfig)
    webhook: WebhookConfig = Field(default_factory=WebhookConfig)
    email: EmailConfig = Field(default_factory=EmailConfig)


class ApiAuditConfig(BaseModel):
    enabled: bool = True
    # Interface the syslog receiver binds to. Default keeps the previous
    # behaviour (all interfaces); a multi-homed box can pin it to the one
    # network the Graylog nodes reach it on. The IP allowlist still applies
    # either way — this narrows the exposed surface, it is not the control.
    listen_host: str = "0.0.0.0"  # nosec B104 - documented default, configurable above
    listen_port: int = 8991
    retention_days: int = 180
    max_body_size: int = 65536
    alert_sensitive: bool = True


class WebConfig(BaseModel):
    host: str = "0.0.0.0"  # nosec B104 - a service listener; operator-configurable
    port: int = 8990
    ssl_certfile: str = "/opt/jt-glogarch/certs/server.crt"
    ssl_keyfile: str = "/opt/jt-glogarch/certs/server.key"
    # Local admin password, as a salted scrypt hash. Empty string = disabled (default).
    # Generate with: glogarch hash-password. The unsalted SHA-256 of versions before
    # 1.47 still works and is replaced at the next localadmin sign-in.
    localadmin_password_hash: str = ""
    # Graylog roles that may sign in (case-insensitive); an account holding the
    # `*` permission always may. ["*"] admits every Graylog account (not
    # recommended).
    allowed_graylog_roles: list[str] = Field(default_factory=lambda: ["Admin"])
    # Two-step sign-in (1.69): an account turns it on for itself; True makes every
    # account set it up at its next sign-in.
    two_step_required: bool = False


class SecurityConfig(BaseModel):
    """Security incident analysis (added 1.20, glogarch/security/).

    OFF by default: turning it on makes this host query the configured Graylog
    every `interval_minutes`, which an upgrade must not start on its own."""
    enabled: bool = False
    server: str = ""                 # blank = default server
    interval_minutes: int = 15
    window_minutes: int = 60         # each run looks at the last N minutes
    # Quick check between two runs (added 1.67, security/fastlane.py), OFF by default: the few detections that
    # say "under attack now", over a short window, every N minutes.
    fast_enabled: bool = False
    fast_minutes: int = 5
    reopen_hours: float = 24.0       # quiet this long -> a later sighting is a new incident
    new_days: int = 90               # NEW badge: entity not seen by the detector for N days
    notify_min_severity: str = "high"  # low | medium | high | off
    renotify_hours: float = 24.0     # an ongoing incident is mentioned again after N hours
    retention_days: int = 180
    # Close what is over by itself (added 1.68, security/settle.py), OFF by default: with a reason each, and only
    # after it was quiet this many days.
    settle_auto: bool = False
    settle_days: int = 7
    exclude_query: str = ""          # Lucene, applied to every detector
    internal_domains: list[str] = Field(default_factory=list)   # host names under these (and single-label names) are internal (1.39)
    # The site's own public addresses or networks (1.41): not external in incidents, and named to the AI
    # (chat, scheduled questions, incident analysis) as this site's own, like the known-benign suppressions.
    own_addresses: list[str] = Field(default_factory=list)
    # accounts used by programs, not people (1.58, detection service_interactive); `*` = any text
    service_accounts: list[str] = Field(default_factory=list)
    # Names that exist only to be touched (1.71, security/decoys.py): account, address, path, file, text -> names.
    # None at first; without any the two decoy detections ask Graylog nothing.
    decoys: dict[str, list[str]] = Field(default_factory=dict)

    @field_validator("decoys", mode="before")
    @classmethod
    def _decoys_as_text(cls, v):
        """`account: 10023` or `account: [10023]` in a hand-edited file is a name, not a reason not to start."""
        if not isinstance(v, dict):
            return {}
        return {str(k): [str(x) for x in (r if isinstance(r, (list, tuple)) else [r]) if x is not None]
                for k, r in v.items() if r is not None}

    # keep which hosts have high or critical vulnerabilities, read from Wazuh's events (1.59, security/vulns.py)
    use_wazuh_vulns: bool = False
    # Per detector: {"enabled": bool, "min_count": int, "exclude": str}
    detectors: dict[str, dict] = Field(default_factory=dict)
    # Where this site's logs keep what the built-in detectors read (added 1.35,
    # security/fieldmap.py): key -> query or field(s); a missing key = the GIM default.
    field_map: dict[str, str] = Field(default_factory=dict)
    # AI analysis after a run (added 1.22; needs ai.analysis_enabled): new or
    # escalated incidents at or above this severity, at most N per run.
    ai_auto: bool = False
    ai_auto_min_severity: str = "high"
    ai_auto_max_per_run: int = 3
    ai_notify_verdicts: list[str] = Field(default_factory=list)   # e.g. ["malicious"] (added 1.29)
    # Stepwise investigation (added 1.51, security/investigate.py): the model asks for more evidence from a
    # fixed menu, a few rounds, before its verdict. OFF: it adds searches on the site's Graylog and LLM calls.
    ai_investigate: bool = False
    ai_investigate_rounds: int = 3
    # Sigma rules (added 1.27): Sigma field -> Graylog field, and a cap on how
    # many enabled rules run (each is one aggregation per run).
    sigma_field_map: dict[str, str] = Field(default_factory=dict)
    sigma_max_rules: int = 50
    corr_max_rules: int = 20          # correlation rules that may be enabled (1.49)
    # Sigma rule library (added 1.33): SigmaHQ's release package, downloaded about
    # once a day when on (OFF by default: internet egress is the site's call).
    # auto_update: rules added from the library follow upstream changes.
    sigma_library_enabled: bool = False
    sigma_library_package: str = "core"
    sigma_library_auto_update: bool = True
    # Threat-intel lists (added 1.28): downloaded from fixed public feeds, OFF by default.
    ti_enabled: bool = False
    ti_feeds: list[str] = Field(default_factory=lambda: ["spamhaus_drop", "tor_exit", "feodo"])
    ti_refresh_hours: int = 24
    # Index of the addresses, names and file hashes in the archives (added 1.53, archive/ioc_index.py), for the
    # look back; it reads every archive once, so OFF by default. retro_auto: after a refresh of the
    # threat-intelligence lists, look for contacts with listed addresses in the archives.
    archive_index: bool = False
    retro_auto: bool = False
    # Weekly summary through the notification channels (added 1.32), OFF by default.
    # POSIX cron, local time; default Monday 08:00.
    digest_enabled: bool = False
    digest_cron: str = "0 8 * * 1"
    # Daily briefing through the notification channels (added 1.50), OFF by default.
    briefing_enabled: bool = False
    briefing_cron: str = "0 8 * * *"
    # AI threat hunt (added 1.55, security/hunt.py), OFF by default: about 20 searches a day over the last
    # 8 days on the site's Graylog, then up to 30 more and a few LLM calls. Before the briefing on purpose.
    hunt_enabled: bool = False
    hunt_cron: str = "30 6 * * *"
    # Block list firewalls read (added 1.56, security/blocking.py), OFF by default. A person approves every
    # address unless block_auto is "on"; the list's secret address is kept as its SHA-256 only.
    block_enabled: bool = False
    block_hours: int = 24
    block_ai_propose: bool = False
    # Blocking without a person (added 1.67): off | observe (only notes what it would have blocked) | on.
    block_auto: str = "off"
    block_auto_hours: int = 4
    block_auto_max_per_hour: int = 5
    block_protected: list[str] = Field(default_factory=list)
    block_readers: list[str] = Field(default_factory=list)      # who may read the list; empty = any address
    block_token_hash: str = ""


LLM_KINDS = ("openai", "anthropic")
ANTHROPIC_URL = "https://api.anthropic.com"


class LLMServerConfig(BaseModel):
    """One LLM server (1.36: several servers, pick one, no
    re-entering everything to switch). `openai` = any OpenAI-compatible server
    (llama.cpp, vLLM, LM Studio, Ollama's /v1); `anthropic` = the Claude API
    through the official SDK. External hosts need `allow_external`."""
    name: str
    kind: str = "openai"
    url: str = ""                    # openai: http://10.0.0.5:8080/v1; anthropic: https://api.anthropic.com
    model: str = ""
    api_key: str = ""                # secret: masked by the API, kept on a masked save
    timeout_seconds: int = 300
    allow_external: bool = False
    temperature: float = 0.2         # openai only: the Claude API refuses sampling settings
    context_tokens: int = 0          # 0 = ask the server (llama.cpp /props, vLLM, LM Studio, Ollama, Claude models API)
    effort: str = ""                 # anthropic only: low|medium|high|xhigh|max; "" = the model's default
    daily_tokens: int = 0            # this server's own limits; 0 = none
    monthly_tokens: int = 0


class AiConfig(BaseModel):
    """AI chat + MCP endpoint (added 1.21, glogarch/ai/). Everything OFF by default.

    The LLM servers are `llm_servers` (1.36); `url` / `model` / `api_key` /
    `timeout_seconds` / `allow_external` / `temperature` are the single server of
    1.21-1.35: a config that has only them gets that server as `llm_servers[0]`
    on load, and a save writes the default OpenAI-compatible server back into them,
    so going back to an older version keeps working. A
    private-network server by default; an external one only after
    `allow_external` is set (audited, and the page keeps warning)."""
    enabled: bool = False
    url: str = ""                    # legacy single server (see above)
    model: str = ""
    api_key: str = ""
    timeout_seconds: int = 300
    allow_external: bool = False
    temperature: float = 0.2
    llm_servers: list[LLMServerConfig] = Field(default_factory=list)
    default_llm: str = ""            # name in llm_servers; "" = the first
    max_tool_rounds: int = 6
    max_range_hours: float = 24.0    # cap for tools that pull messages
    daily_tokens: int = 0            # whole site, every user and server; 0 = no limit
    monthly_tokens: int = 0
    user_daily_tokens: int = 0       # per signed-in user (1.36); 0 = no limit
    user_monthly_tokens: int = 0
    chat_retention_days: int = 90
    mcp_enabled: bool = False        # /mcp for external AI clients (Graylog token auth)
    mcp_graylog_tools: list[str] = Field(default_factory=list)  # empty = the default set
    analysis_enabled: bool = False   # AI analysis of security incidents (added 1.22)
    summary_cover_llm: bool = True   # summary PDF cover names the LLM server and model (1.37)
    summary_style: dict = Field(default_factory=dict)   # summary PDF look: logos, kicker, author, colour, watermark (1.37)
    # Graylog accounts that may sign in for AI chat ONLY (1.39): by role or by user name; the page
    # and its own APIs, nothing else. Export (summary PDF, Graylog dashboard, Markdown) and saving
    # to a case are separate switches, off by default.
    chat_roles: list[str] = Field(default_factory=list)
    chat_users: list[str] = Field(default_factory=list)
    chat_export: bool = False
    chat_to_case: bool = False
    ipam_tools: list[str] = Field(default_factory=list)   # jt-ipam tools offered in chat; empty = the default set
    compact_history: bool = False    # long chats: summarise the turns that no longer fit (1.45, ai/compact.py)
    identity_expand: bool = True     # a search on one name of a person covers all their names here (identity/)

    def model_post_init(self, __context: Any) -> None:
        if not self.llm_servers and self.url:
            self.llm_servers = [LLMServerConfig(
                name=(self.model or "LLM")[:60], kind="openai", url=self.url, model=self.model,
                api_key=self.api_key, timeout_seconds=self.timeout_seconds,
                allow_external=self.allow_external, temperature=self.temperature)]
        if self.llm_servers and self.default_llm not in {s.name for s in self.llm_servers}:
            self.default_llm = self.llm_servers[0].name

    def llm(self, name: str | None = None) -> LLMServerConfig | None:
        """The server by exact name, else the default, else None."""
        if name:
            hit = next((s for s in self.llm_servers if s.name == name), None)
            if hit is not None:
                return hit
        return next((s for s in self.llm_servers if s.name == self.default_llm),
                    self.llm_servers[0] if self.llm_servers else None)

    def mirror_legacy(self) -> None:
        """Write an OpenAI-compatible server (the default when it is one) into the
        1.35 fields, so an older version reading this file still finds an LLM."""
        d = self.llm()
        o = d if d is not None and d.kind == "openai" else next(
            (s for s in self.llm_servers if s.kind == "openai"), None)
        if o is None:
            self.url = ""
            return
        self.url, self.model, self.api_key = o.url, o.model, o.api_key
        self.timeout_seconds, self.allow_external, self.temperature = o.timeout_seconds, o.allow_external, o.temperature


class IpamConfig(BaseModel):
    """jt-ipam over its MCP endpoint (1.39). OFF by default: nothing connects until it is on.
    A read-only API key is required (a key that can change data is refused at test and save).
    `use_internal`: jt-ipam's subnets count as internal networks (synced daily);
    `use_enrich`: incident addresses get their jt-ipam record (host, device, owner, port...);
    `use_assets` (1.59): devices and Wazuh agents beside the asset list (read daily);
    `use_chat`: AI chat may call jt-ipam's read tools (picked in the AI settings);
    `allow_external_llm`: jt-ipam data may go to an LLM outside the private network."""
    enabled: bool = False
    url: str = ""
    api_key: str = ""
    verify_ssl: bool = True
    timeout_seconds: int = 15
    use_internal: bool = True
    use_enrich: bool = True
    use_assets: bool = False
    use_chat: bool = True
    allow_external_llm: bool = False
    enrich_max_per_run: int = 20
    internal_customers: list[str] = Field(default_factory=list)  # only these customers' subnets count as internal; empty = all
    internal_sections: list[str] = Field(default_factory=list)   # only these sections' subnets; empty = all


class MispConfig(BaseModel):
    """A MISP server as a threat-intelligence source (1.61). OFF by default: nothing connects until it
    is on. A read-only Auth Key is required (one that can change data is refused at test and save).
    `cert_sha256`: accept exactly this certificate, for a MISP whose certificate this host does not trust;
    `days`: indicators changed in the last so many days (0 = all);
    `to_ids_only` / `published_only`: only indicators MISP marks for detection, only published events;
    `skip_events`: leave out events whose title contains one of these. The defaults are the two lowest
    levels in the event titles of the maltrail and IPsum style feeds: single sightings, many of them wrong."""
    enabled: bool = False
    url: str = ""
    api_key: str = ""
    verify_ssl: bool = True
    cert_sha256: str = ""
    timeout_seconds: int = 120
    days: int = 90
    to_ids_only: bool = True
    published_only: bool = True
    skip_events: list[str] = Field(default_factory=lambda: ["- level 1 -", "- level 2 -"])
    refresh_hours: int = 24


class WebSearchConfig(BaseModel):
    """Web search for AI chat through an mcp_searxng server (1.40). OFF by default: nothing leaves
    for the internet until it is on. jt-glogarch calls the running server over MCP streamable HTTP
    (the server keeps its own cache and rate limits, shared by every program that uses it).
    A search text holding an internal address, an internal host name or a blocked word is never
    sent (`integrations/websearch.outbound_problem`)."""
    enabled: bool = False
    url: str = ""                    # the MCP endpoint, e.g. http://searxng-mcp.example:8021/mcp
    verify_ssl: bool = True
    timeout_seconds: int = 45
    max_results: int = 8             # results per search (1-10)
    language: str = "en-US"          # default search language; the model may ask for another
    max_per_question: int = 4        # searches one question may make
    ai_only_accounts: bool = False   # AI-chat-only logins may search too
    blocked_words: list[str] = Field(default_factory=list)   # never sent: company, customer, project names


class CveLookupConfig(BaseModel):
    """Vulnerability lookup for AI chat (`integrations/cve.py`). OFF by default: nothing is
    asked of the internet until it is on. Only a CVE id leaves; the source URLs are fixed."""
    enabled: bool = False
    nvd: bool = True                 # NVD CVE API 2.0
    kev: bool = True                 # CISA Known Exploited Vulnerabilities catalog
    msrc: bool = True                # Microsoft Security Response Center update guide
    nvd_api_key: str = ""            # optional: 50 instead of 5 NVD requests per 30 s
    verify_ssl: bool = True
    timeout_seconds: int = 20        # per source request
    max_per_question: int = 6        # lookups one question may make
    ai_only_accounts: bool = False   # AI-chat-only logins may look up too


class OpsConfig(BaseModel):
    """Cluster Ops (1.42, `clusterops/`). ON by default, hourly: a run sends one count request per
    server and reads failure details only when there are new ones, so the load is small, and a
    sender whose values Graylog keeps rejecting should be found without anyone opening the page.
    A site that saved the setting keeps its own choice. "Check now" works either way."""
    enabled: bool = True             # read new write failures and check fields on a schedule
    interval_minutes: int = 60       # how often (one count request per server; details only when new)
    notify: bool = True              # a new sender of rejected values -> one notification
    digest: bool = True              # one summary of yesterday's failures, at digest_hour local time
    digest_hour: int = 8
    infer_days: int = 10             # how far back the sender aggregation looks
    max_failures_per_run: int = 2000 # failure details read per run (newest first)
    # refused messages found by a packet-capture agent (1.44, clusterops/capture.py)
    capture_days: int = 14           # kept this long, with their original text
    capture_ports: list[int] = Field(default_factory=list)  # watched besides the inputs' own ports
    resend_auto: bool = False        # send each one into the jt_failures index set as it is found
    # performance analysis (1.46, clusterops/perf.py): a few read-only requests per sample
    perf_enabled: bool = True
    perf_interval_seconds: int = 60  # 15..3600
    perf_notify: bool = True         # a bottleneck that lasts -> one notification
    perf_minutes: int = 10           # how long it has to last first
    perf_days: int = 7               # samples kept this long


class PrivacyConfig(BaseModel):
    """Personal data in what leaves this host. Off until switched on; records and archives never change."""
    mask_tw_id_notify: bool = False  # national ID / resident certificate numbers in notifications
    mask_tw_id_ai: bool = False      # ... in log content given to a language model (AI features and /mcp)


class OffsiteConfig(BaseModel):
    """A second copy of every archive on another storage (`glogarch/offsite/`). Off until switched on.
    Copies are added and checked; nothing on the target is ever deleted or replaced by jt-glogarch."""
    enabled: bool = False
    kind: str = "path"               # path (a mounted NAS or disk) | s3 (S3-compatible storage)
    path: str = ""
    # written into the marker file on the target; a run stops when the marker is not there
    # (a network drive that is not mounted looks like an empty folder)
    site_id: str = ""
    s3_endpoint: str = ""            # https://s3.ap-northeast-1.amazonaws.com, https://minio.example.com:9000
    s3_region: str = "us-east-1"
    s3_bucket: str = ""
    s3_prefix: str = ""
    s3_access_key: str = ""
    s3_secret_key: str = ""
    s3_path_style: bool = True       # https://host/bucket/key; off = https://bucket.host/key
    verify_ssl: bool = True
    check_hours: int = 1             # how often new archives are looked for, 1-24
    max_mb_per_second: int = 0       # 0 = no limit
    timeout_seconds: int = 60        # per network request, 10-600


class RestoreDrillConfig(BaseModel):
    """Restore one archive now and then into a throwaway index and compare it. Off until switched on."""
    enabled: bool = False
    interval_days: int = 30          # 1-365
    hour: int = 5                    # local hour of the day it may run, 0-23
    source: str = "local"            # local | offsite (reads the copy, not the original)
    max_messages: int = 200000       # only archives up to this many records, 100-1,000,000
    # empty = the OpenSearch of the server the archive came from
    target_url: str = ""
    target_username: str = ""
    target_password: str = ""
    verify_ssl: bool = False


class Settings(BaseModel):
    servers: list[GraylogServerConfig] = Field(default_factory=list)
    default_server: str = ""
    export_mode: str = "api"  # "api" or "opensearch"
    export: ExportConfig = Field(default_factory=ExportConfig)
    import_config: ImportConfig = Field(default_factory=ImportConfig, alias="import")
    opensearch: OpenSearchConfig = Field(default_factory=OpenSearchConfig)
    notify: NotifyConfig = Field(default_factory=NotifyConfig)
    retention: RetentionConfig = Field(default_factory=RetentionConfig)
    integrity: IntegrityConfig = Field(default_factory=IntegrityConfig)
    rate_limit: RateLimitConfig = Field(default_factory=RateLimitConfig)
    schedule: ScheduleConfig = Field(default_factory=ScheduleConfig)
    op_audit: ApiAuditConfig = Field(default_factory=ApiAuditConfig)
    security: SecurityConfig = Field(default_factory=SecurityConfig)
    ai: AiConfig = Field(default_factory=AiConfig)
    ipam: IpamConfig = Field(default_factory=IpamConfig)
    misp: MispConfig = Field(default_factory=MispConfig)
    web_search: WebSearchConfig = Field(default_factory=WebSearchConfig)
    cve_lookup: CveLookupConfig = Field(default_factory=CveLookupConfig)
    privacy: PrivacyConfig = Field(default_factory=PrivacyConfig)
    offsite: OffsiteConfig = Field(default_factory=OffsiteConfig)
    restore_drill: RestoreDrillConfig = Field(default_factory=RestoreDrillConfig)
    ops: OpsConfig = Field(default_factory=OpsConfig)
    web: WebConfig = Field(default_factory=WebConfig)
    database_path: str = "glogarch.db"
    log_level: str = "INFO"
    _config_path: str = ""  # Path to the loaded config file (not serialized)

    model_config = {"populate_by_name": True}

    @property
    def config_path(self) -> str:
        return self._config_path

    def has_server(self, name: str | None) -> bool:
        """Is `name` a configured server? `get_server()` falls back to the first
        server for an unknown name, so callers that must not silently archive a
        different server check this first."""
        return bool(name) and any(s.name == name for s in self.servers)

    def get_server(self, name: str | None = None) -> GraylogServerConfig:
        """Get server config by name, or the default server."""
        target = name or self.default_server
        for s in self.servers:
            if s.name == target:
                return s
        if self.servers:
            return self.servers[0]
        raise ValueError(f"No server configured (requested: {target!r})")

    def get_opensearch(self, server_name: str | None = None) -> OpenSearchConfig:
        """Resolve the OpenSearch cluster for a given Graylog server.

        Returns the server's own `opensearch` block when set (multi-cluster
        archiving), otherwise falls back to the global top-level `opensearch:`
        block. Resolution never raises — an unconfigured server yields the
        global block (which may itself be empty)."""
        try:
            server = self.get_server(server_name)
        except ValueError:
            return self.opensearch
        if server.opensearch is not None and server.opensearch.hosts:
            return server.opensearch
        return self.opensearch


# Singleton
_settings: Settings | None = None


def load_settings(config_path: str | Path | None = None) -> Settings:
    """Load settings from YAML file."""
    global _settings

    search_paths = [
        config_path,
        Path("config.yaml"),
        Path.home() / ".jt-glogarch" / "config.yaml",
        Path("/etc/jt-glogarch/config.yaml"),
    ]

    for p in search_paths:
        if p is None:
            continue
        p = Path(p)
        if p.is_file():
            with open(p) as f:
                data: dict[str, Any] = yamlio.load(f) or {}
            # Backward compat: api_audit → op_audit
            if "api_audit" in data and "op_audit" not in data:
                data["op_audit"] = data.pop("api_audit")
            elif "api_audit" in data:
                data.pop("api_audit")
            # A top-level key that is present but empty in YAML (e.g. `servers:`
            # with every entry commented out) parses to None. Newer pydantic
            # rejects None for a typed field — so drop None-valued top-level keys
            # and let the model apply its default (e.g. servers → []).
            data = {k: v for k, v in data.items() if v is not None}
            _settings = Settings(**data)
            _settings._config_path = str(p.resolve())
            return _settings

    # Return defaults if no config file found
    _settings = Settings()
    return _settings


def get_settings() -> Settings:
    """Get the current settings singleton."""
    global _settings
    if _settings is None:
        return load_settings()
    return _settings
