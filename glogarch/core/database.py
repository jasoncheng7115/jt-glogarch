# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright (C) 2026 Jason Cheng (Jason Tools)
"""SQLite database for archive tracking."""

from __future__ import annotations
from glogarch.utils.logging import get_logger

log = get_logger(__name__)

import hashlib
import json
import os
import re
import sqlite3
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path

import threading

from glogarch.core.models import (
    ArchiveRecord,
    ArchiveStatus,
    ImportHistoryRecord,
    JobRecord,
    JobStatus,
    ScheduleRecord,
)

SCHEMA_SQL = """
CREATE TABLE IF NOT EXISTS archives (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    server_name     TEXT NOT NULL,
    stream_id       TEXT,
    stream_name     TEXT,
    time_from       TEXT NOT NULL,
    time_to         TEXT NOT NULL,
    file_path       TEXT NOT NULL UNIQUE,
    file_size_bytes INTEGER NOT NULL DEFAULT 0,
    original_size_bytes INTEGER NOT NULL DEFAULT 0,
    message_count   INTEGER NOT NULL DEFAULT 0,
    part_number     INTEGER NOT NULL DEFAULT 1,
    total_parts     INTEGER NOT NULL DEFAULT 1,
    checksum_sha256 TEXT NOT NULL DEFAULT '',
    status          TEXT NOT NULL DEFAULT 'completed',
    created_at      TEXT NOT NULL,
    deleted_at      TEXT,
    UNIQUE(server_name, stream_id, time_from, time_to, part_number)
);

CREATE INDEX IF NOT EXISTS idx_archives_time
    ON archives (server_name, time_from, time_to);
CREATE INDEX IF NOT EXISTS idx_archives_status
    ON archives (status);

-- Export dedup hot path: covered_ranges() seeks (server, stream_id) directly.
-- At 200K archives the OR-form scan cost 475 ms per call x54 calls per
-- scheduled run; with this index + split queries it is a direct range seek.
CREATE INDEX IF NOT EXISTS idx_archives_srv_stream_time
    ON archives (server_name, stream_id, time_from);

CREATE TABLE IF NOT EXISTS jobs (
    id              TEXT PRIMARY KEY,
    job_type        TEXT NOT NULL,
    status          TEXT NOT NULL DEFAULT 'pending',
    progress_pct    REAL NOT NULL DEFAULT 0.0,
    messages_done   INTEGER NOT NULL DEFAULT 0,
    messages_total  INTEGER,
    config_json     TEXT,
    error_message   TEXT,
    started_at      TEXT,
    completed_at    TEXT,
    created_at      TEXT NOT NULL,
    source          TEXT NOT NULL DEFAULT ''
);

-- Job History polling: the UI reads the newest 50 jobs every ~2 s. Without
-- this index that is a full-table sort — measured 140 ms/call at 50K job rows
-- (7% of a core, forever, on the co-located VM); 2.9 ms with it.
CREATE INDEX IF NOT EXISTS idx_jobs_created ON jobs (created_at DESC);

CREATE TABLE IF NOT EXISTS schedules (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    name        TEXT NOT NULL UNIQUE,
    job_type    TEXT NOT NULL,
    cron_expr   TEXT NOT NULL,
    config_json TEXT,
    enabled     INTEGER NOT NULL DEFAULT 1,
    last_run_at TEXT,
    next_run_at TEXT
);

CREATE TABLE IF NOT EXISTS import_history (
    id            INTEGER PRIMARY KEY AUTOINCREMENT,
    archive_id    INTEGER NOT NULL REFERENCES archives(id),
    target_server TEXT NOT NULL,
    messages_sent INTEGER NOT NULL DEFAULT 0,
    imported_at   TEXT NOT NULL,
    job_id        TEXT REFERENCES jobs(id)
);

CREATE TABLE IF NOT EXISTS audit_log (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    timestamp   TEXT NOT NULL,
    username    TEXT,
    action      TEXT NOT NULL,
    detail      TEXT,
    ip_address  TEXT
);

CREATE INDEX IF NOT EXISTS idx_audit_timestamp
    ON audit_log (timestamp);

CREATE TABLE IF NOT EXISTS api_audit (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    server_name     TEXT NOT NULL DEFAULT '',
    timestamp       TEXT NOT NULL,
    remote_addr     TEXT NOT NULL DEFAULT '',
    username        TEXT NOT NULL DEFAULT '',
    method          TEXT NOT NULL DEFAULT '',
    uri             TEXT NOT NULL DEFAULT '',
    query_string    TEXT NOT NULL DEFAULT '',
    status_code     INTEGER NOT NULL DEFAULT 0,
    request_body    TEXT,
    user_agent      TEXT NOT NULL DEFAULT '',
    request_time_ms REAL NOT NULL DEFAULT 0.0,
    operation       TEXT NOT NULL DEFAULT '',
    is_sensitive    INTEGER NOT NULL DEFAULT 0,
    target_name     TEXT NOT NULL DEFAULT '',
    created_at      TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_api_audit_ts ON api_audit (timestamp);
CREATE INDEX IF NOT EXISTS idx_api_audit_user ON api_audit (username);
CREATE INDEX IF NOT EXISTS idx_api_audit_uri ON api_audit (method, uri);

CREATE TABLE IF NOT EXISTS reports (
    id           INTEGER PRIMARY KEY AUTOINCREMENT,
    name         TEXT NOT NULL UNIQUE,
    config_json  TEXT NOT NULL DEFAULT '{}',
    enabled      INTEGER NOT NULL DEFAULT 1,
    last_run_at  TEXT,
    created_at   TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS report_history (
    id           INTEGER PRIMARY KEY AUTOINCREMENT,
    report_id    INTEGER,
    report_name  TEXT NOT NULL DEFAULT '',
    file_path    TEXT NOT NULL DEFAULT '',
    filename     TEXT NOT NULL DEFAULT '',
    size_bytes   INTEGER NOT NULL DEFAULT 0,
    status       TEXT NOT NULL DEFAULT 'completed',
    error        TEXT,
    triggered_by TEXT NOT NULL DEFAULT 'manual',
    sha256       TEXT NOT NULL DEFAULT '',
    title        TEXT NOT NULL DEFAULT '',
    created_at   TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_report_hist ON report_history (report_id, created_at);

-- Alerting (Graylog event definitions): one row per definition a batch touched,
-- written BEFORE the change is sent, so a batch can be undone even after a
-- crash mid-run. status: pending (sent or about to be) | applied | failed |
-- restored (undone by a later batch).
CREATE TABLE IF NOT EXISTS alerting_changes (
    id                   INTEGER PRIMARY KEY AUTOINCREMENT,
    batch_id             TEXT NOT NULL,
    server               TEXT NOT NULL DEFAULT '',
    definition_id        TEXT NOT NULL,
    title                TEXT NOT NULL DEFAULT '',
    action               TEXT NOT NULL DEFAULT '',
    before_notifications TEXT NOT NULL DEFAULT '[]',
    after_notifications  TEXT NOT NULL DEFAULT '[]',
    status               TEXT NOT NULL DEFAULT 'pending',
    error                TEXT,
    username             TEXT NOT NULL DEFAULT '',
    undoes_batch         TEXT,
    created_at           TEXT NOT NULL,
    updated_at           TEXT
);
CREATE INDEX IF NOT EXISTS idx_alerting_batch ON alerting_changes (batch_id);
CREATE INDEX IF NOT EXISTS idx_alerting_server ON alerting_changes (server, created_at);

-- Security incidents (added 1.20, glogarch/security/). One row per
-- (server, detector, entity) episode: a later run that sees the same entity
-- while the incident is open updates it instead of opening another; a closed
-- one, or one quiet for longer than security.reopen_hours, starts a new row.
CREATE TABLE IF NOT EXISTS sec_incidents (
    id                INTEGER PRIMARY KEY AUTOINCREMENT,
    server            TEXT NOT NULL DEFAULT '',
    detector          TEXT NOT NULL,
    entity            TEXT NOT NULL,
    entity_field      TEXT NOT NULL DEFAULT '',
    severity          TEXT NOT NULL,
    status            TEXT NOT NULL DEFAULT 'open',
    is_new            INTEGER NOT NULL DEFAULT 0,
    external          INTEGER,
    first_seen        TEXT NOT NULL,
    last_seen         TEXT NOT NULL,
    runs              INTEGER NOT NULL DEFAULT 1,
    peak_count        INTEGER NOT NULL DEFAULT 0,
    last_count        INTEGER NOT NULL DEFAULT 0,
    metrics           TEXT NOT NULL DEFAULT '{}',
    query             TEXT NOT NULL DEFAULT '',
    notified_at       TEXT,
    notified_severity TEXT,
    status_by         TEXT,
    status_at         TEXT,
    close_reason      TEXT NOT NULL DEFAULT ''
);
CREATE INDEX IF NOT EXISTS idx_sec_inc_key ON sec_incidents (server, detector, entity, status);
CREATE INDEX IF NOT EXISTS idx_sec_inc_seen ON sec_incidents (last_seen);
-- When an entity was last seen by a detector: drives the NEW badge.
CREATE TABLE IF NOT EXISTS sec_seen (
    server     TEXT NOT NULL,
    detector   TEXT NOT NULL,
    entity     TEXT NOT NULL,
    first_seen TEXT NOT NULL,
    last_seen  TEXT NOT NULL,
    PRIMARY KEY (server, detector, entity)
);
CREATE TABLE IF NOT EXISTS sec_runs (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    server      TEXT NOT NULL DEFAULT '',
    started_at  TEXT NOT NULL,
    finished_at TEXT,
    window_from TEXT,
    window_to   TEXT,
    status      TEXT NOT NULL DEFAULT 'running',
    queries     INTEGER NOT NULL DEFAULT 0,
    findings    INTEGER NOT NULL DEFAULT 0,
    opened      INTEGER NOT NULL DEFAULT 0,
    coverage    TEXT NOT NULL DEFAULT '[]',
    errors      TEXT NOT NULL DEFAULT '[]',
    note        TEXT
);
CREATE INDEX IF NOT EXISTS idx_sec_runs ON sec_runs (server, id);

-- two-step sign-in (1.69): one row per account that turned it on (web/two_step.py)
CREATE TABLE IF NOT EXISTS two_step (
    account TEXT PRIMARY KEY,               -- the Graylog user name or localadmin, lower case
    secret TEXT NOT NULL,
    last_step INTEGER NOT NULL DEFAULT 0,   -- the newest code used; it and older ones are refused
    recovery TEXT NOT NULL DEFAULT '[]',    -- hashes of the recovery codes that are left
    fails INTEGER NOT NULL DEFAULT 0,       -- wrong codes in a row
    wait_until REAL NOT NULL DEFAULT 0,     -- epoch seconds
    created_at TEXT NOT NULL,
    used_at TEXT
);

-- The quick checks (added 1.67, security/fastlane.py). Apart from sec_runs on purpose: the next full run, the
-- coverage and the failing alert are worked out from sec_runs, and a quick check covers a few detections only.
CREATE TABLE IF NOT EXISTS sec_fast_runs (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    server      TEXT NOT NULL DEFAULT '',
    started_at  TEXT NOT NULL,
    status      TEXT NOT NULL,
    ms          INTEGER NOT NULL DEFAULT 0,
    queries     INTEGER NOT NULL DEFAULT 0,
    findings    INTEGER NOT NULL DEFAULT 0,
    opened      INTEGER NOT NULL DEFAULT 0,
    note        TEXT NOT NULL DEFAULT ''
);

-- AI analysis of a security incident (added 1.22). Advisory text from the model
-- plus the evidence it was given, WITHOUT the example messages (no second copy
-- of log text). Deleted with its incident.
CREATE TABLE IF NOT EXISTS sec_ai_analyses (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    incident_id INTEGER NOT NULL,
    created_at  TEXT NOT NULL,
    trigger     TEXT NOT NULL DEFAULT 'manual',
    username    TEXT NOT NULL DEFAULT '',
    lang        TEXT NOT NULL DEFAULT 'en',
    model       TEXT,
    verdict     TEXT,
    confidence  TEXT,
    result      TEXT,
    evidence    TEXT,
    unverified  TEXT NOT NULL DEFAULT '[]',
    tokens      INTEGER NOT NULL DEFAULT 0,
    elapsed_ms  INTEGER NOT NULL DEFAULT 0,
    error       TEXT NOT NULL DEFAULT ''
);
CREATE INDEX IF NOT EXISTS idx_sec_ai_inc ON sec_ai_analyses (incident_id, id);

-- Site knowledge for the AI (added 1.51, security/knowledge.py): short notes about
-- this organisation. The AI may only propose one; status 'approved' needs a person.
CREATE TABLE IF NOT EXISTS sec_knowledge (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    subject     TEXT NOT NULL DEFAULT '',
    text        TEXT NOT NULL,
    source      TEXT NOT NULL DEFAULT 'manual',
    status      TEXT NOT NULL DEFAULT 'approved',
    created_by  TEXT NOT NULL DEFAULT '',
    created_at  TEXT NOT NULL,
    decided_by  TEXT NOT NULL DEFAULT '',
    decided_at  TEXT,
    starts_at   TEXT,
    expires_at  TEXT,
    incident_id INTEGER
);

-- Investigations (added 1.24). A case groups incidents for one investigation.
-- Never deleted (closed instead): it is the record of what was looked at and
-- decided. Its timeline keeps notes and every change, append-only.
CREATE TABLE IF NOT EXISTS sec_cases (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    title       TEXT NOT NULL,
    status      TEXT NOT NULL DEFAULT 'open',
    severity    TEXT NOT NULL DEFAULT 'medium',
    assignee    TEXT NOT NULL DEFAULT '',
    description TEXT NOT NULL DEFAULT '',
    resolution  TEXT NOT NULL DEFAULT '',
    created_by  TEXT NOT NULL DEFAULT '',
    created_at  TEXT NOT NULL,
    updated_at  TEXT NOT NULL,
    closed_at   TEXT
);
CREATE INDEX IF NOT EXISTS idx_sec_cases_status ON sec_cases (status, updated_at);
CREATE TABLE IF NOT EXISTS sec_case_incidents (
    case_id     INTEGER NOT NULL,
    incident_id INTEGER NOT NULL,
    added_by    TEXT NOT NULL DEFAULT '',
    added_at    TEXT NOT NULL,
    PRIMARY KEY (case_id, incident_id)
);
CREATE INDEX IF NOT EXISTS idx_sec_case_inc ON sec_case_incidents (incident_id);
CREATE TABLE IF NOT EXISTS sec_case_notes (
    id         INTEGER PRIMARY KEY AUTOINCREMENT,
    case_id    INTEGER NOT NULL,
    created_at TEXT NOT NULL,
    username   TEXT NOT NULL DEFAULT '',
    kind       TEXT NOT NULL DEFAULT 'note',
    body       TEXT NOT NULL DEFAULT ''
);
CREATE INDEX IF NOT EXISTS idx_sec_case_notes ON sec_case_notes (case_id, id);
-- Case evidence: each dashboard, diagram, reference and record on its own and viewable, the matching
-- log messages saved as compressed .json. The case's OWN copy of what a conversation
-- produced: a conversation can be deleted, a case cannot. Text kinds live in `content`; log files,
-- PDFs and the manifest are files under <db dir>/case-evidence/case-<id>/ (sha256 kept here).
-- Never pruned: cases are never deleted.
CREATE TABLE IF NOT EXISTS sec_case_artifacts (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    case_id         INTEGER NOT NULL,
    kind            TEXT NOT NULL,
    title           TEXT NOT NULL DEFAULT '',
    content         TEXT,
    meta            TEXT NOT NULL DEFAULT '{}',
    state           TEXT NOT NULL DEFAULT 'done',
    file_name       TEXT,
    sha256          TEXT,
    size_bytes      INTEGER,
    conversation_id INTEGER,
    message_id      INTEGER,
    created_by      TEXT NOT NULL DEFAULT '',
    created_at      TEXT NOT NULL,
    updated_at      TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_sec_case_art ON sec_case_artifacts (case_id, id);

-- Assets (added 1.25): what matters at this site, for risk scores and context.
CREATE TABLE IF NOT EXISTS sec_assets (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    kind        TEXT NOT NULL,
    value       TEXT NOT NULL,
    name        TEXT NOT NULL DEFAULT '',
    criticality TEXT NOT NULL DEFAULT 'medium',
    owner       TEXT NOT NULL DEFAULT '',
    notes       TEXT NOT NULL DEFAULT '',
    created_at  TEXT NOT NULL,
    updated_at  TEXT NOT NULL,
    UNIQUE (kind, value)
);

-- Correlation rules (added 1.49, security/correlation.py). `definition` = the rule as JSON;
-- last_until = analysed up to here; mode 'observe' = findings go to sec_observed only.
CREATE TABLE IF NOT EXISTS sec_corr_rules (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    title       TEXT NOT NULL,
    severity    TEXT NOT NULL DEFAULT 'medium',
    enabled     INTEGER NOT NULL DEFAULT 0,
    mode        TEXT NOT NULL DEFAULT 'observe',
    definition  TEXT NOT NULL,
    version     INTEGER NOT NULL DEFAULT 1,
    created_by  TEXT NOT NULL DEFAULT '',
    created_at  TEXT NOT NULL,
    updated_by  TEXT NOT NULL DEFAULT '',
    updated_at  TEXT NOT NULL,
    last_run_at TEXT,
    last_until  TEXT,
    last_count  INTEGER,
    last_error  TEXT NOT NULL DEFAULT '',
    last_note   TEXT NOT NULL DEFAULT '',
    last_ms     INTEGER,
    last_queries INTEGER,
    last_hit_at TEXT
);
CREATE TABLE IF NOT EXISTS sec_corr_versions (
    rule_id     INTEGER NOT NULL,
    version     INTEGER NOT NULL,
    definition  TEXT NOT NULL,
    saved_by    TEXT NOT NULL DEFAULT '',
    saved_at    TEXT NOT NULL,
    note        TEXT NOT NULL DEFAULT '',
    PRIMARY KEY (rule_id, version)
);
-- events of an entity up to used_until (epoch ms) belong to a finding already made
CREATE TABLE IF NOT EXISTS sec_corr_state (
    rule_id     INTEGER NOT NULL,
    server      TEXT NOT NULL,
    entity      TEXT NOT NULL,
    used_until  INTEGER NOT NULL,
    updated_at  TEXT NOT NULL,
    PRIMARY KEY (rule_id, server, entity)
);
-- what a rule in observe mode found (added 1.49): no incident, no notification
CREATE TABLE IF NOT EXISTS sec_observed (
    server      TEXT NOT NULL,
    detector    TEXT NOT NULL,
    entity      TEXT NOT NULL,
    entity_field TEXT NOT NULL DEFAULT '',
    severity    TEXT NOT NULL,
    first_seen  TEXT NOT NULL,
    last_seen   TEXT NOT NULL,
    runs        INTEGER NOT NULL DEFAULT 1,
    metrics     TEXT NOT NULL DEFAULT '{}',
    query       TEXT NOT NULL DEFAULT '',
    PRIMARY KEY (server, detector, entity)
);
-- one row per local day and entity: the risk score at the last analysis of that day (added 1.50).
-- entity '' = the sum over every entity, and says the day was recorded at all. Kept 180 days.
CREATE TABLE IF NOT EXISTS sec_risk_daily (
    day          TEXT NOT NULL,
    entity       TEXT NOT NULL,
    entity_field TEXT NOT NULL DEFAULT '',
    score        REAL NOT NULL,
    incidents    INTEGER NOT NULL DEFAULT 0,
    PRIMARY KEY (day, entity)
);
CREATE INDEX IF NOT EXISTS idx_sec_risk_entity ON sec_risk_daily (entity, day);
-- the last backtest of each rule (added 1.49)
CREATE TABLE IF NOT EXISTS sec_backtests (
    detector    TEXT PRIMARY KEY,
    days        INTEGER NOT NULL,
    version     INTEGER,
    ran_by      TEXT NOT NULL DEFAULT '',
    ran_at      TEXT NOT NULL,
    result      TEXT NOT NULL
);

-- Sigma rules (added 1.27). The YAML as given, its conversion, run results.
CREATE TABLE IF NOT EXISTS sec_sigma_rules (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    sigma_id    TEXT NOT NULL DEFAULT '',
    title       TEXT NOT NULL,
    level       TEXT NOT NULL DEFAULT 'medium',
    tags        TEXT NOT NULL DEFAULT '[]',
    yaml        TEXT NOT NULL,
    query       TEXT NOT NULL DEFAULT '',
    error       TEXT NOT NULL DEFAULT '',
    group_by    TEXT NOT NULL DEFAULT 'source',
    threshold   INTEGER NOT NULL DEFAULT 1,
    enabled     INTEGER NOT NULL DEFAULT 0,
    created_by  TEXT NOT NULL DEFAULT '',
    created_at  TEXT NOT NULL,
    updated_at  TEXT NOT NULL,
    last_run_at TEXT,
    last_count  INTEGER,
    last_error  TEXT NOT NULL DEFAULT '',
    origin      TEXT NOT NULL DEFAULT '',
    note        TEXT NOT NULL DEFAULT '',
    last_ms     INTEGER
);

-- Sigma rule library (added 1.33): SigmaHQ's release package, replaced as a whole
-- on each download. Nothing here runs; a rule runs once added to sec_sigma_rules.
CREATE TABLE IF NOT EXISTS sec_sigma_library (
    sigma_id    TEXT PRIMARY KEY,
    path        TEXT NOT NULL DEFAULT '',
    title       TEXT NOT NULL DEFAULT '',
    status      TEXT NOT NULL DEFAULT '',
    level       TEXT NOT NULL DEFAULT '',
    author      TEXT NOT NULL DEFAULT '',
    modified    TEXT NOT NULL DEFAULT '',
    product     TEXT NOT NULL DEFAULT '',
    category    TEXT NOT NULL DEFAULT '',
    service     TEXT NOT NULL DEFAULT '',
    tags        TEXT NOT NULL DEFAULT '[]',
    yaml        TEXT NOT NULL,
    query       TEXT NOT NULL DEFAULT '',
    error       TEXT NOT NULL DEFAULT '',
    fields      TEXT NOT NULL DEFAULT '[]',
    note        TEXT NOT NULL DEFAULT ''
);
CREATE TABLE IF NOT EXISTS sec_sigma_library_meta (
    k TEXT PRIMARY KEY,
    v TEXT NOT NULL DEFAULT ''
);

-- Threat-intel lists (added 1.28): the entries of each downloaded feed.
CREATE TABLE IF NOT EXISTS sec_ti_entries (
    feed  TEXT NOT NULL,
    value TEXT NOT NULL,
    PRIMARY KEY (feed, value)
);
-- which MISP events name an indicator, the newest few (added 1.61)
CREATE TABLE IF NOT EXISTS sec_ti_refs (
    feed  TEXT NOT NULL,
    value TEXT NOT NULL,
    event TEXT NOT NULL,
    PRIMARY KEY (feed, value, event)
);
CREATE TABLE IF NOT EXISTS sec_ti_events (
    feed  TEXT NOT NULL,
    event TEXT NOT NULL,
    title TEXT NOT NULL DEFAULT '',
    date  TEXT NOT NULL DEFAULT '',
    PRIMARY KEY (feed, event)
);
-- free space on the archive disk, one row per local day, last reading wins (1.39 dashboard trend)
CREATE TABLE IF NOT EXISTS disk_samples (
    day          TEXT PRIMARY KEY,
    available_mb REAL NOT NULL
);
-- who is who per Graylog server (added 1.39, glogarch/identity/): k = 'directory' / 'overrides'
CREATE TABLE IF NOT EXISTS identity_cache (
    server     TEXT NOT NULL,
    k          TEXT NOT NULL,
    v          TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    PRIMARY KEY (server, k)
);

-- Cluster Ops (added 1.42, glogarch/clusterops/): Graylog write failures counted per local day and
-- field, the senders inferred for each field, and a k/v store per server (last failure read, checks)
CREATE TABLE IF NOT EXISTS ops_failures (
    server     TEXT NOT NULL,
    day        TEXT NOT NULL,
    kind       TEXT NOT NULL,
    field      TEXT NOT NULL DEFAULT '',
    ftype      TEXT NOT NULL DEFAULT '',
    index_set  TEXT NOT NULL DEFAULT '',
    count      INTEGER NOT NULL DEFAULT 0,
    first_at   TEXT,
    last_at    TEXT,
    last_index TEXT NOT NULL DEFAULT '',
    samples    TEXT NOT NULL DEFAULT '[]',
    PRIMARY KEY (server, day, kind, field, ftype, index_set)
);
CREATE TABLE IF NOT EXISTS ops_sources (
    server      TEXT NOT NULL,
    field       TEXT NOT NULL,
    result      TEXT NOT NULL,
    inferred_at TEXT NOT NULL,
    notified    TEXT NOT NULL DEFAULT '[]',
    PRIMARY KEY (server, field)
);
CREATE TABLE IF NOT EXISTS offsite_copies (
    target      TEXT NOT NULL,             -- which storage (offsite.targets.target_id)
    file_path   TEXT NOT NULL,             -- archives.file_path: an archive's id changes when it is written again
    db_sha      TEXT NOT NULL DEFAULT '',  -- archives.checksum_sha256 when it was copied
    sha256      TEXT NOT NULL DEFAULT '',
    size        INTEGER NOT NULL DEFAULT 0,
    key         TEXT NOT NULL DEFAULT '',  -- name on the target
    status      TEXT NOT NULL,             -- ok | failed | bad_local
    error       TEXT,
    attempts    INTEGER NOT NULL DEFAULT 0,
    tried_at    TEXT NOT NULL,
    copied_at   TEXT,
    PRIMARY KEY (target, file_path)
);

CREATE TABLE IF NOT EXISTS restore_drills (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    started_at  TEXT NOT NULL,
    finished_at TEXT,
    started_by  TEXT NOT NULL DEFAULT '',  -- scheduled | the user name that started it
    source      TEXT NOT NULL,             -- local | offsite
    status      TEXT NOT NULL,             -- passed | failed (the archive) | error (could not be run)
    file_path   TEXT NOT NULL DEFAULT '',
    server_name TEXT NOT NULL DEFAULT '',
    stream_name TEXT,
    time_from   TEXT,
    time_to     TEXT,
    expected    INTEGER NOT NULL DEFAULT 0,
    read_count  INTEGER NOT NULL DEFAULT 0,
    indexed     INTEGER NOT NULL DEFAULT 0,
    sampled     INTEGER NOT NULL DEFAULT 0,
    sha256      TEXT NOT NULL DEFAULT '',
    target      TEXT NOT NULL DEFAULT '',
    seconds     REAL NOT NULL DEFAULT 0,
    error       TEXT,
    job_id      TEXT
);

CREATE TABLE IF NOT EXISTS ops_state (
    server     TEXT NOT NULL,
    k          TEXT NOT NULL,
    v          TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    PRIMARY KEY (server, k)
);
-- performance samples (added 1.46, clusterops/perf.py): one row per reading of a Graylog cluster
CREATE TABLE IF NOT EXISTS ops_perf (
    server TEXT NOT NULL,
    at     REAL NOT NULL,
    v      TEXT NOT NULL,
    PRIMARY KEY (server, at)
) WITHOUT ROWID;
-- packet-capture agents (added 1.44): only the hash of an agent's token is kept
CREATE TABLE IF NOT EXISTS ops_agents (
    id         INTEGER PRIMARY KEY AUTOINCREMENT,
    server     TEXT NOT NULL,
    host       TEXT NOT NULL,
    token_hash TEXT NOT NULL UNIQUE,
    created_by TEXT NOT NULL DEFAULT '',
    created_at TEXT NOT NULL,
    seen_at    REAL NOT NULL DEFAULT 0,
    status     TEXT NOT NULL DEFAULT '{}',
    UNIQUE (server, host)
);
-- messages OpenSearch refused, found by an agent (raw = as received); times are epoch seconds
CREATE TABLE IF NOT EXISTS ops_caught (
    id         INTEGER PRIMARY KEY AUTOINCREMENT,
    server     TEXT NOT NULL,
    host       TEXT NOT NULL,
    ts         REAL NOT NULL,
    src        TEXT NOT NULL,
    port       INTEGER NOT NULL,
    proto      TEXT NOT NULL,
    field      TEXT NOT NULL,
    ftype      TEXT NOT NULL,
    value      TEXT NOT NULL,
    index_name TEXT NOT NULL,
    failed_at  REAL NOT NULL,
    named      INTEGER NOT NULL,
    total      INTEGER NOT NULL,
    refused    INTEGER NOT NULL,
    bytes      INTEGER NOT NULL,
    raw        BLOB NOT NULL,
    digest     TEXT NOT NULL,
    stored_at  REAL NOT NULL,
    sent_at    REAL NOT NULL DEFAULT 0,
    confirmed  INTEGER NOT NULL DEFAULT 0,
    UNIQUE (server, digest)
);
CREATE INDEX IF NOT EXISTS idx_ops_caught_time ON ops_caught (server, stored_at);

-- jt-ipam data kept between runs (added 1.39): k = 'subnets' / 'status', v = JSON
CREATE TABLE IF NOT EXISTS ipam_cache (
    k          TEXT PRIMARY KEY,
    v          TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS sec_ti_feeds (
    feed         TEXT PRIMARY KEY,
    refreshed_at TEXT,
    count        INTEGER NOT NULL DEFAULT 0,
    error        TEXT NOT NULL DEFAULT '',
    tried_at     TEXT
);

-- (account, source) pairs of successful logins (added 1.29, new login sources).
CREATE TABLE IF NOT EXISTS sec_pairs (
    server     TEXT NOT NULL,
    account    TEXT NOT NULL,
    source     TEXT NOT NULL,
    first_seen TEXT NOT NULL,
    last_seen  TEXT NOT NULL,
    PRIMARY KEY (server, account, source)
);
CREATE INDEX IF NOT EXISTS idx_sec_pairs_acct ON sec_pairs (server, account);

-- Behaviour baselines (added 1.52, security/baseline.py). kind: login (a = account),
-- host (account, server), geo (account, "lat,long|country"), dest (server, external network),
-- admin (account, server; the row "", "" = since and until when it was watched).
CREATE TABLE IF NOT EXISTS sec_baseline_pairs (
    server     TEXT NOT NULL,
    kind       TEXT NOT NULL,
    a          TEXT NOT NULL,
    b          TEXT NOT NULL,
    first_seen TEXT NOT NULL,
    last_seen  TEXT NOT NULL,
    PRIMARY KEY (server, kind, a, b)
);
CREATE INDEX IF NOT EXISTS idx_sec_baseline_b ON sec_baseline_pairs (server, kind, b);
-- The clock hours (bit 0-23, the server's local time) an account logged in, per day.
CREATE TABLE IF NOT EXISTS sec_account_days (
    server  TEXT NOT NULL,
    account TEXT NOT NULL,
    day     TEXT NOT NULL,
    hours   INTEGER NOT NULL,
    PRIMARY KEY (server, account, day)
);
CREATE INDEX IF NOT EXISTS idx_sec_account_days ON sec_account_days (server, day);
-- Open high and critical vulnerabilities per host, from Wazuh's events (security/vulns.py, 1.59).
CREATE TABLE IF NOT EXISTS sec_host_vulns (
    server     TEXT NOT NULL,
    host       TEXT NOT NULL,
    ip         TEXT NOT NULL DEFAULT '',
    cve        TEXT NOT NULL,
    package    TEXT NOT NULL DEFAULT '',
    severity   TEXT NOT NULL,
    first_seen TEXT NOT NULL,
    last_seen  TEXT NOT NULL,
    PRIMARY KEY (server, host, cve, package)
);
-- how far those events were read: `since` = the first moment covered, `behind` = more were waiting
CREATE TABLE IF NOT EXISTS sec_vuln_state (
    server  TEXT PRIMARY KEY,
    cursor  TEXT NOT NULL,
    since   TEXT NOT NULL,
    behind  INTEGER NOT NULL DEFAULT 0,
    read_at TEXT NOT NULL
);
-- The last blind spot check per server (security/blindspots.py).
CREATE TABLE IF NOT EXISTS sec_blind_checks (
    server TEXT PRIMARY KEY,
    ran_by TEXT NOT NULL DEFAULT '',
    ran_at TEXT NOT NULL,
    result TEXT NOT NULL
);

-- Look backs over the archives (security/retro_run.py, 1.53): the newest KEEP_RETRO.
CREATE TABLE IF NOT EXISTS sec_retro (
    id     INTEGER PRIMARY KEY AUTOINCREMENT,
    mode   TEXT NOT NULL,
    ran_by TEXT NOT NULL DEFAULT '',
    ran_at TEXT NOT NULL,
    asked  TEXT NOT NULL DEFAULT '',
    found  INTEGER NOT NULL DEFAULT 0,
    result TEXT NOT NULL
);

-- AI threat hunts (security/hunt.py, 1.55): the newest KEEP_HUNTS. marks = {finding index: {mark, note, by, at}}.
CREATE TABLE IF NOT EXISTS sec_blocks (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    value TEXT NOT NULL,
    status TEXT NOT NULL,
    origin TEXT NOT NULL,
    reason TEXT NOT NULL DEFAULT '',
    incident_id INTEGER,
    created_at TEXT NOT NULL,
    created_by TEXT NOT NULL DEFAULT '',
    approved_at TEXT,
    approved_by TEXT NOT NULL DEFAULT '',
    expires_at TEXT,
    closed_at TEXT,
    closed_by TEXT NOT NULL DEFAULT '',
    close_reason TEXT NOT NULL DEFAULT ''
);
CREATE INDEX IF NOT EXISTS idx_sec_blocks_status ON sec_blocks(status, expires_at);
CREATE TABLE IF NOT EXISTS sec_block_reads (
    ip TEXT PRIMARY KEY,
    first_at TEXT NOT NULL,
    last_at TEXT NOT NULL,
    reads INTEGER NOT NULL DEFAULT 0,
    entries INTEGER NOT NULL DEFAULT 0
);
CREATE TABLE IF NOT EXISTS sec_hunts (
    id         INTEGER PRIMARY KEY AUTOINCREMENT,
    server     TEXT NOT NULL DEFAULT '',
    ran_by     TEXT NOT NULL DEFAULT '',
    ran_at     TEXT NOT NULL,
    trigger    TEXT NOT NULL DEFAULT 'manual',
    status     TEXT NOT NULL,
    model      TEXT NOT NULL DEFAULT '',
    tokens     INTEGER NOT NULL DEFAULT 0,
    elapsed_ms INTEGER NOT NULL DEFAULT 0,
    error      TEXT NOT NULL DEFAULT '',
    leads      INTEGER NOT NULL DEFAULT 0,
    findings   INTEGER NOT NULL DEFAULT 0,
    result     TEXT NOT NULL,
    marks      TEXT NOT NULL DEFAULT '{}'
);

-- Messages per hour per host / event category, one row per UTC hour (added 1.30,
-- volume anomaly). The last run of an hour wins. Kept ~16 days.
CREATE TABLE IF NOT EXISTS sec_volumes (
    server TEXT NOT NULL,
    field  TEXT NOT NULL,
    key    TEXT NOT NULL,
    hour   TEXT NOT NULL,
    rate   REAL NOT NULL,
    PRIMARY KEY (server, field, key, hour)
);
CREATE INDEX IF NOT EXISTS idx_sec_volumes_hour ON sec_volumes (server, field, hour);

-- Suppressions (added 1.31): a known, accepted detection on one entity. server ''
-- = every server, detector '*' = every detection, entity = a value or a network.
CREATE TABLE IF NOT EXISTS sec_suppressions (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    server      TEXT NOT NULL DEFAULT '',
    detector    TEXT NOT NULL,
    entity      TEXT NOT NULL,
    reason      TEXT NOT NULL,
    created_by  TEXT NOT NULL DEFAULT '',
    created_at  TEXT NOT NULL,
    expires_at  TEXT,
    hits        INTEGER NOT NULL DEFAULT 0,
    last_hit_at TEXT,
    condition   TEXT NOT NULL DEFAULT '',   -- 1.41: only the events matching this Graylog query
    UNIQUE (server, detector, entity)
);

-- AI chat (added 1.21). One user's conversations are theirs only. A message
-- keeps the question or the final answer and the NAMES of the tools used, not
-- the tool results (log data does not get a second copy here).
CREATE TABLE IF NOT EXISTS ai_conversations (
    id         INTEGER PRIMARY KEY AUTOINCREMENT,
    username   TEXT NOT NULL,
    server     TEXT NOT NULL DEFAULT '',
    title      TEXT NOT NULL DEFAULT '',
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    pinned_at  TEXT,
    summary      TEXT NOT NULL DEFAULT '',
    summary_upto INTEGER NOT NULL DEFAULT 0,
    summary_ipam INTEGER NOT NULL DEFAULT 0
);
CREATE INDEX IF NOT EXISTS idx_ai_conv_user ON ai_conversations (username, updated_at);
CREATE TABLE IF NOT EXISTS ai_messages (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    conversation_id INTEGER NOT NULL,
    role            TEXT NOT NULL,
    content         TEXT NOT NULL DEFAULT '',
    model           TEXT,
    tools           TEXT NOT NULL DEFAULT '[]',
    tokens          INTEGER NOT NULL DEFAULT 0,
    elapsed_ms      INTEGER NOT NULL DEFAULT 0,
    created_at      TEXT NOT NULL,
    truncated       INTEGER NOT NULL DEFAULT 0,
    calls           TEXT NOT NULL DEFAULT '[]',
    followups       TEXT NOT NULL DEFAULT '[]',
    chart_ideas     TEXT NOT NULL DEFAULT '[]',
    llm             TEXT NOT NULL DEFAULT '',
    stopped_at      TEXT NOT NULL DEFAULT '',
    checks          TEXT NOT NULL DEFAULT '{}'
);
CREATE INDEX IF NOT EXISTS idx_ai_msg_conv ON ai_messages (conversation_id, id);
-- Tokens spent per UTC day, for the daily / monthly budget.
CREATE TABLE IF NOT EXISTS ai_usage (
    day    TEXT PRIMARY KEY,
    tokens INTEGER NOT NULL DEFAULT 0,
    calls  INTEGER NOT NULL DEFAULT 0
);
-- The same tokens by LLM server and signed-in user (1.36), for their own limits.
-- ai_usage stays the site total: its limits mean what they meant before.
CREATE TABLE IF NOT EXISTS ai_usage_detail (
    day      TEXT NOT NULL,
    llm      TEXT NOT NULL DEFAULT '',
    username TEXT NOT NULL DEFAULT '',
    tokens   INTEGER NOT NULL DEFAULT 0,
    calls    INTEGER NOT NULL DEFAULT 0,
    PRIMARY KEY (day, llm, username)
);
-- A question the AI chat answers on a schedule (1.39), as the server's own connection; each run is a
-- new conversation of `username`, optionally a summary PDF e-mailed and a notification.
CREATE TABLE IF NOT EXISTS ai_schedules (
    id                   INTEGER PRIMARY KEY AUTOINCREMENT,
    name                 TEXT NOT NULL,
    username             TEXT NOT NULL DEFAULT '',
    server               TEXT NOT NULL DEFAULT '',
    llm                  TEXT NOT NULL DEFAULT '',
    lang                 TEXT NOT NULL DEFAULT 'en',
    question             TEXT NOT NULL,
    cron                 TEXT NOT NULL,
    recipients           TEXT NOT NULL DEFAULT '',
    notify               INTEGER NOT NULL DEFAULT 0,
    pdf                  INTEGER NOT NULL DEFAULT 1,
    enabled              INTEGER NOT NULL DEFAULT 1,
    created_at           TEXT,
    updated_at           TEXT,
    last_run_at          TEXT,
    last_status          TEXT NOT NULL DEFAULT '',
    last_error           TEXT NOT NULL DEFAULT '',
    last_conversation_id INTEGER
);
"""


def _dt_to_str(dt: datetime | None) -> str | None:
    """Convert datetime to a naive-UTC ISO string for DB storage.

    If the input is timezone-aware, it is first converted to UTC
    (``astimezone(timezone.utc)``) before stripping tzinfo. This
    ensures the absolute point in time is preserved regardless of the
    source timezone — a previous implementation simply did
    ``replace(tzinfo=None)`` which silently stored local-time values
    as if they were UTC.
    """
    if dt is None:
        return None
    if dt.tzinfo is not None:
        dt = dt.astimezone(timezone.utc).replace(tzinfo=None)
    return dt.strftime("%Y-%m-%dT%H:%M:%SZ")


def _parse_ms_ts(s: str) -> datetime | None:
    """Parse a millisecond UTC timestamp as Graylog emits it
    ("2026-09-09T08:25:02.000Z") to a naive-UTC datetime."""
    if not s:
        return None
    raw = str(s).strip().rstrip("Z")
    if "." not in raw:
        raw += ".000"          # one format, so one parse and one clear failure
    try:
        return datetime.strptime(raw, "%Y-%m-%dT%H:%M:%S.%f")
    except ValueError:
        return None


def _load_json_list(s: str | None) -> list:
    if not s:
        return []
    try:
        v = json.loads(s)
        return v if isinstance(v, list) else []
    except Exception:
        return []


def _str_to_dt(s: str | None) -> datetime | None:
    """Parse an ISO string from the DB back to a naive-UTC datetime.

    The DB stores all timestamps as naive UTC with a ``Z`` suffix.
    This function strips timezone info after parsing so callers always
    get a naive ``datetime`` representing UTC — consistent with
    ``_dt_to_str``.
    """
    if not s:
        return None
    dt = datetime.fromisoformat(s.replace("Z", "+00:00"))
    if dt.tzinfo is not None:
        # Convert to UTC first (should already be, but be safe), then strip
        dt = dt.astimezone(timezone.utc).replace(tzinfo=None)
    return dt


# an archive may end this far ahead of the clock (a chunk is closed at its full hour) and still be "now"
FUTURE_SLACK = timedelta(hours=1)
AI_MAX_PINNED = 5   # pinned AI conversations per user


# Column sorts a paged list offers (key from the page -> fixed SQL expression). A table that
# pages on the server must sort here: sorting the rows on screen orders one page only.
_HOUR_KEY = re.compile(r"\d{4}-\d{2}-\d{2}[ T]\d{2}")   # substr(timestamp, 1, 13) of a stored time

INCIDENT_SORT = {
    "severity": "CASE severity WHEN 'high' THEN 3 WHEN 'medium' THEN 2 WHEN 'low' THEN 1 ELSE 0 END",
    "detector": "detector", "entity": "entity", "count": "last_count",
    "first_seen": "first_seen", "last_seen": "last_seen",
    "status": "CASE status WHEN 'open' THEN 0 WHEN 'acknowledged' THEN 1 ELSE 2 END",
}
AUDIT_SORT = {
    "time": "timestamp", "server": "server_name", "user": "username", "ip": "remote_addr",
    "operation": "operation", "target": "COALESCE(NULLIF(target_name, ''), uri)",
    "sensitive": "is_sensitive",
}


def _order_by(allowed: dict, sort: str, order: str) -> str:
    """'<expr> ASC|DESC, ' for a known key, '' otherwise (the caller's default order follows)."""
    expr = allowed.get(sort or "")
    if not expr:
        return ""
    return f"{expr} {'ASC' if str(order).lower() == 'asc' else 'DESC'}, "


class ArchiveDB:
    """SQLite-backed archive metadata store."""

    def __init__(self, db_path: str | Path):
        self.db_path = str(db_path)
        self._conn: sqlite3.Connection | None = None
        self._lock = threading.Lock()
        self._two_step_since: dict[str, str] | None = None

    def connect(self) -> None:
        Path(self.db_path).parent.mkdir(parents=True, exist_ok=True)
        self._conn = sqlite3.connect(self.db_path, check_same_thread=False, timeout=30)
        self._conn.row_factory = sqlite3.Row
        self._conn.execute("PRAGMA journal_mode=WAL")
        self._conn.execute("PRAGMA foreign_keys=ON")
        self._conn.execute("PRAGMA busy_timeout=30000")
        self._conn.executescript(SCHEMA_SQL)
        self._migrate(self._conn)
        self._close_to_others()

    def _close_to_others(self) -> None:
        """The file holds conversations, incidents and the secrets of two-step sign-in; earlier installations
        left it readable by every account of the host. The group keeps what it has."""
        for p in (self.db_path, self.db_path + "-wal", self.db_path + "-shm"):
            if not os.path.exists(p):       # ":memory:", or no journal yet
                continue
            try:
                mode = os.stat(p).st_mode & 0o777
                if mode & 0o007:
                    os.chmod(p, mode & 0o770)
            except OSError as e:
                log.warning("Other accounts of this host can read the database; its mode could not be changed",
                            file=p, error=str(e))

    def _rollback_safely(self) -> None:
        """Rollback any dangling transaction. Safe to call unconditionally.

        Python sqlite3 opens an implicit transaction on the first execute().
        If a write fails (e.g. 'database is locked'), the transaction is left
        dangling on the shared connection. Subsequent writes then immediately
        fail with 'database is locked' even though the underlying contention
        cleared. This helper restores the connection to a clean state.
        """
        try:
            self._conn.rollback()
        except Exception as e:
            log.debug("Rollback failed while restoring the connection", error=str(e))
        # Crash recovery: an archive flips to IMPORTING while being read by an
        # in-flight import job. The importer's finally block flips it back to
        # COMPLETED, but if the process is killed (-9 / OOM / crash), the row
        # gets stuck. On startup we know no import is currently running for
        # this DB connection, so any IMPORTING row is stale → recover it.
        n = self._conn.execute(
            "UPDATE archives SET status = 'completed' WHERE status = 'importing'"
        ).rowcount
        if n:
            import logging
            logging.getLogger("glogarch.db").warning(
                "Recovered %d archive(s) stuck in IMPORTING state on startup", n
            )
        self._conn.commit()

    @staticmethod
    def _migrate(conn: sqlite3.Connection) -> None:
        """Add columns that may be missing from older databases."""
        existing = {row[1] for row in conn.execute("PRAGMA table_info(jobs)").fetchall()}
        if "source" not in existing:
            conn.execute("ALTER TABLE jobs ADD COLUMN source TEXT NOT NULL DEFAULT ''")
        # Structured post-completion result (JSON) — e.g. OpenSearch export
        # index-set coverage {index_sets_covered, index_sets_skipped}. Nullable;
        # only some job types set it.
        if "result_json" not in existing:
            conn.execute("ALTER TABLE jobs ADD COLUMN result_json TEXT")
        existing_arc = {row[1] for row in conn.execute("PRAGMA table_info(archives)").fetchall()}
        if "original_size_bytes" not in existing_arc:
            conn.execute("ALTER TABLE archives ADD COLUMN original_size_bytes INTEGER NOT NULL DEFAULT 0")
        if "field_schema" not in existing_arc:
            conn.execute("ALTER TABLE archives ADD COLUMN field_schema TEXT")
        # Overflow holes: millisecond timestamps an API-mode archive
        # is knowingly missing. Nullable; only set when an overflow occurred.
        if "overflow_ms" not in existing_arc:
            conn.execute("ALTER TABLE archives ADD COLUMN overflow_ms TEXT")
        # Optional tamper-evidence HMAC (v1.12+) — nullable, only set when the
        # integrity feature is enabled.
        if "hmac_sha256" not in existing_arc:
            conn.execute("ALTER TABLE archives ADD COLUMN hmac_sha256 TEXT")
        # Independent integrity ledger (append-only in practice): a record of each
        # sealed archive's hashes, so a copy kept off-box can catch a privileged
        # attacker who rewrites both the archive files and the archives table.
        conn.execute("""
            CREATE TABLE IF NOT EXISTS integrity_ledger (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                archive_id INTEGER,
                file_path TEXT NOT NULL,
                sha256 TEXT NOT NULL,
                hmac_sha256 TEXT NOT NULL,
                size_bytes INTEGER NOT NULL DEFAULT 0,
                sealed_at TEXT NOT NULL
            )
        """)
        # api_audit: target_name column (v1.7.1+)
        try:
            existing_audit = {row[1] for row in conn.execute("PRAGMA table_info(api_audit)").fetchall()}
            if existing_audit and "target_name" not in existing_audit:
                conn.execute("ALTER TABLE api_audit ADD COLUMN target_name TEXT NOT NULL DEFAULT ''")
        except Exception as e:
            log.warning("Schema migration failed (api_audit.target_name) — audit inserts may break", error=str(e))
        # sec_sigma_rules.origin (1.33): 'library' = added from the downloaded library
        try:
            existing_sg = {row[1] for row in conn.execute("PRAGMA table_info(sec_sigma_rules)").fetchall()}
            if existing_sg and "origin" not in existing_sg:
                conn.execute("ALTER TABLE sec_sigma_rules ADD COLUMN origin TEXT NOT NULL DEFAULT ''")
        except Exception as e:
            log.warning("Schema migration failed (sec_sigma_rules.origin)", error=str(e))
        # observe mode and the last time a rule found something (1.49); 'active' = as before
        try:
            have = {row[1] for row in conn.execute("PRAGMA table_info(sec_sigma_rules)").fetchall()}
            if have and "mode" not in have:
                conn.execute("ALTER TABLE sec_sigma_rules ADD COLUMN mode TEXT NOT NULL DEFAULT 'active'")
            if have and "last_hit_at" not in have:
                conn.execute("ALTER TABLE sec_sigma_rules ADD COLUMN last_hit_at TEXT")
            if have and "last_ms" not in have:          # 1.60: how long its query took
                conn.execute("ALTER TABLE sec_sigma_rules ADD COLUMN last_ms INTEGER")
        except Exception as e:
            log.warning("Schema migration failed (sec_sigma_rules.mode)", error=str(e))
        # why an incident was closed (1.68, security/settle.py); '' = a person closed it, or it is not closed
        try:
            have = {row[1] for row in conn.execute("PRAGMA table_info(sec_incidents)").fetchall()}
            if have and "close_reason" not in have:
                conn.execute("ALTER TABLE sec_incidents ADD COLUMN close_reason TEXT NOT NULL DEFAULT ''")
        except Exception as e:
            log.warning("Schema migration failed (sec_incidents.close_reason)", error=str(e))
        # note (1.48): what a converted query does differently from its rule; '' = nothing (as before)
        for tbl in ("sec_sigma_rules", "sec_sigma_library"):
            try:
                have = {row[1] for row in conn.execute(f"PRAGMA table_info({tbl})").fetchall()}
                if have and "note" not in have:
                    conn.execute(f"ALTER TABLE {tbl} ADD COLUMN note TEXT NOT NULL DEFAULT ''")
            except Exception as e:
                log.warning("Schema migration failed (note)", table=tbl, error=str(e))
        # sec_ai_analyses.feedback* (1.51): what a person said about an analysis; '' = nothing said (as before)
        try:
            have = {row[1] for row in conn.execute("PRAGMA table_info(sec_ai_analyses)").fetchall()}
            for col, ddl in (("feedback", "TEXT NOT NULL DEFAULT ''"), ("feedback_verdict", "TEXT NOT NULL DEFAULT ''"),
                             ("feedback_note", "TEXT NOT NULL DEFAULT ''"),
                             ("feedback_by", "TEXT NOT NULL DEFAULT ''"), ("feedback_at", "TEXT")):
                if have and col not in have:
                    conn.execute(f"ALTER TABLE sec_ai_analyses ADD COLUMN {col} {ddl}")
        except Exception as e:
            log.warning("Schema migration failed (sec_ai_analyses.feedback)", error=str(e))
        # sec_suppressions.condition (1.41): a Graylog query fragment; '' = the whole finding (as before)
        try:
            existing_sup = {row[1] for row in conn.execute("PRAGMA table_info(sec_suppressions)").fetchall()}
            if existing_sup and "condition" not in existing_sup:
                conn.execute("ALTER TABLE sec_suppressions ADD COLUMN condition TEXT NOT NULL DEFAULT ''")
        except Exception as e:
            log.warning("Schema migration failed (sec_suppressions.condition)", error=str(e))
        # ai_messages.truncated: the answer still stopped at the length limit
        try:
            existing_am = {row[1] for row in conn.execute("PRAGMA table_info(ai_messages)").fetchall()}
            if existing_am and "truncated" not in existing_am:
                conn.execute("ALTER TABLE ai_messages ADD COLUMN truncated INTEGER NOT NULL DEFAULT 0")
            # ai_messages.calls: what each tool call asked Graylog (query, range, count)
            if existing_am and "calls" not in existing_am:
                conn.execute("ALTER TABLE ai_messages ADD COLUMN calls TEXT NOT NULL DEFAULT '[]'")
            # ai_messages.followups: the questions suggested under an answer (1.35)
            if existing_am and "followups" not in existing_am:
                conn.execute("ALTER TABLE ai_messages ADD COLUMN followups TEXT NOT NULL DEFAULT '[]'")
            # ai_messages.chart_ideas: requests to draw the answer as charts, under it
            if existing_am and "chart_ideas" not in existing_am:
                conn.execute("ALTER TABLE ai_messages ADD COLUMN chart_ideas TEXT NOT NULL DEFAULT '[]'")
            # ai_messages.llm: which LLM server answered (1.36, several servers)
            if existing_am and "llm" not in existing_am:
                conn.execute("ALTER TABLE ai_messages ADD COLUMN llm TEXT NOT NULL DEFAULT ''")
            # ai_messages.stopped_at: the user stopped this question before it was answered
            if existing_am and "stopped_at" not in existing_am:
                conn.execute("ALTER TABLE ai_messages ADD COLUMN stopped_at TEXT NOT NULL DEFAULT ''")
            # ai_messages.checks: where the answer's data came from (jt-ipam) and whether its figures were
            # found in the tool results (1.40)
            if existing_am and "checks" not in existing_am:
                conn.execute("ALTER TABLE ai_messages ADD COLUMN checks TEXT NOT NULL DEFAULT '{}'")
        except Exception as e:
            log.warning("Schema migration failed (ai_messages)", error=str(e))
        # ai_conversations.pinned_at: pinned to the top of the list (1.36, at most 5)
        try:
            existing_ac = {row[1] for row in conn.execute("PRAGMA table_info(ai_conversations)").fetchall()}
            if existing_ac and "pinned_at" not in existing_ac:
                conn.execute("ALTER TABLE ai_conversations ADD COLUMN pinned_at TEXT")
            # what the earlier part of a long chat says (ai/compact.py, 1.45): the messages stay as they are
            for col, kind in (("summary", "TEXT NOT NULL DEFAULT ''"), ("summary_upto", "INTEGER NOT NULL DEFAULT 0"),
                              ("summary_ipam", "INTEGER NOT NULL DEFAULT 0")):
                if existing_ac and col not in existing_ac:
                    conn.execute(f"ALTER TABLE ai_conversations ADD COLUMN {col} {kind}")
        except Exception as e:
            log.warning("Schema migration failed (ai_conversations.pinned_at)", error=str(e))
        # report_history: triggered_by column (manual vs scheduled)
        try:
            existing_rh = {row[1] for row in conn.execute("PRAGMA table_info(report_history)").fetchall()}
            if existing_rh and "triggered_by" not in existing_rh:
                conn.execute("ALTER TABLE report_history ADD COLUMN triggered_by TEXT NOT NULL DEFAULT 'manual'")
            if existing_rh and "sha256" not in existing_rh:
                conn.execute("ALTER TABLE report_history ADD COLUMN sha256 TEXT NOT NULL DEFAULT ''")
            if existing_rh and "title" not in existing_rh:
                conn.execute("ALTER TABLE report_history ADD COLUMN title TEXT NOT NULL DEFAULT ''")   # 1.37: AI summary titles
        except Exception as e:
            log.warning("Schema migration failed (report_history.triggered_by) — history inserts may break", error=str(e))

    @property
    def conn(self) -> sqlite3.Connection:
        c = self._conn   # read once: close() in another thread may clear it
        if c is None:
            self.connect()
            c = self._conn
        return c  # type: ignore[return-value]

    def close(self) -> None:
        """Let go of the connection; SQLite closes it when its last user is done.

        Reads take no lock, so a background job may be inside a query at this moment. Closing
        the connection under it ends the whole process with a segmentation fault.
        """
        with self._lock:   # a write in progress finishes first
            self._conn = None

    # --- Archives ---

    @staticmethod
    def _maybe_compress_schema(schema: str | None) -> str | None:
        """If field_schema JSON exceeds ~4 KiB, store as zlib+base64 with a
        sentinel prefix. Stays backwards-compatible: callers that read the
        column just need to detect the prefix and decompress.
        """
        if not schema or len(schema) < 4096:
            return schema
        import base64, zlib
        return "zlib:" + base64.b64encode(zlib.compress(schema.encode("utf-8"), 6)).decode("ascii")

    @staticmethod
    def decompress_schema(schema: str | None) -> str | None:
        """Inverse of _maybe_compress_schema. Safe on uncompressed input."""
        if not schema or not schema.startswith("zlib:"):
            return schema
        import base64, zlib
        try:
            return zlib.decompress(base64.b64decode(schema[5:])).decode("utf-8")
        except Exception:
            return None

    def record_archive(self, record: ArchiveRecord) -> int:
        with self._lock:
            try:
                cur = self.conn.execute(
                    """INSERT OR REPLACE INTO archives
                       (server_name, stream_id, stream_name, time_from, time_to,
                        file_path, file_size_bytes, original_size_bytes, message_count, part_number, total_parts,
                        checksum_sha256, status, created_at, field_schema, overflow_ms)
                       VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                    (
                        record.server_name,
                        record.stream_id,
                        record.stream_name,
                        _dt_to_str(record.time_from),
                        _dt_to_str(record.time_to),
                        record.file_path,
                        record.file_size_bytes,
                        record.original_size_bytes,
                        record.message_count,
                        record.part_number,
                        record.total_parts,
                        record.checksum_sha256,
                        record.status.value,
                        _dt_to_str(record.created_at),
                        self._maybe_compress_schema(record.field_schema),
                        record.overflow_ms,
                    ),
                )
                self.conn.commit()
                return cur.lastrowid  # type: ignore[return-value]
            except Exception:
                self._rollback_safely()
                raise

    def get_archive_field_schemas(self, archive_ids: list[int]) -> dict[int, str | None]:
        """Return {archive_id: field_schema_json or None} for the given ids.
        Used by import preflight to discover field types without re-scanning files.
        """
        if not archive_ids:
            return {}
        placeholders = ",".join("?" * len(archive_ids))
        rows = self.conn.execute(
            f"SELECT id, field_schema, file_path FROM archives WHERE id IN ({placeholders})",  # nosec B608 - '?' placeholders generated from list length; ids bound as params
            archive_ids,
        ).fetchall()
        return {r["id"]: self.decompress_schema(r["field_schema"]) for r in rows}

    def update_archive_status(
        self, archive_id: int, status: ArchiveStatus, **kwargs: str | int
    ) -> None:
        sets = ["status = ?"]
        vals: list = [status.value]
        if "checksum_sha256" in kwargs:
            sets.append("checksum_sha256 = ?")
            vals.append(kwargs["checksum_sha256"])
        if "file_size_bytes" in kwargs:
            sets.append("file_size_bytes = ?")
            vals.append(kwargs["file_size_bytes"])
        if "message_count" in kwargs:
            sets.append("message_count = ?")
            vals.append(kwargs["message_count"])
        if "original_size_bytes" in kwargs:
            sets.append("original_size_bytes = ?")
            vals.append(kwargs["original_size_bytes"])
        if status == ArchiveStatus.DELETED:
            sets.append("deleted_at = ?")
            vals.append(_dt_to_str(datetime.utcnow()))
        vals.append(archive_id)
        with self._lock:
            try:
                self.conn.execute(f"UPDATE archives SET {', '.join(sets)} WHERE id = ?", vals)  # nosec B608 - column names are fixed literals in the branches above; values bound
                self.conn.commit()
            except Exception:
                self._rollback_safely()
                raise

    # --- Integrity (optional tamper-evidence) ---

    def set_archive_hmac(self, archive_id: int, hmac_sha256: str) -> None:
        """Store the keyed HMAC for an archive (integrity sealing)."""
        with self._lock:
            try:
                self.conn.execute(
                    "UPDATE archives SET hmac_sha256 = ? WHERE id = ?",
                    (hmac_sha256, archive_id),
                )
                self.conn.commit()
            except Exception:
                self._rollback_safely()
                raise

    def add_ledger_entry(self, archive_id, file_path: str, sha256: str,
                         hmac_sha256: str, size_bytes: int, sealed_at: str) -> None:
        """Append an integrity-ledger record (independent hash provenance)."""
        with self._lock:
            try:
                self.conn.execute(
                    """INSERT INTO integrity_ledger
                       (archive_id, file_path, sha256, hmac_sha256, size_bytes, sealed_at)
                       VALUES (?, ?, ?, ?, ?, ?)""",
                    (archive_id, file_path, sha256, hmac_sha256, size_bytes, sealed_at),
                )
                self.conn.commit()
            except Exception:
                self._rollback_safely()
                raise

    def list_ledger(self) -> list[dict]:
        """All integrity-ledger entries, oldest first (for off-box manifest export)."""
        rows = self.conn.execute(
            """SELECT archive_id, file_path, sha256, hmac_sha256, size_bytes, sealed_at
               FROM integrity_ledger ORDER BY id"""
        ).fetchall()
        return [dict(r) for r in rows]

    def find_archive(
        self,
        server_name: str,
        stream_id: str | None,
        time_from: datetime,
        time_to: datetime,
    ) -> ArchiveRecord | None:
        """Find an existing archive for the exact time range."""
        if stream_id:
            row = self.conn.execute(
                """SELECT * FROM archives
                   WHERE server_name = ? AND stream_id = ? AND time_from = ? AND time_to = ?
                   AND status != 'deleted'
                   ORDER BY part_number LIMIT 1""",
                (server_name, stream_id, _dt_to_str(time_from), _dt_to_str(time_to)),
            ).fetchone()
        else:
            row = self.conn.execute(
                """SELECT * FROM archives
                   WHERE server_name = ? AND stream_id IS NULL AND time_from = ? AND time_to = ?
                   AND status != 'deleted'
                   ORDER BY part_number LIMIT 1""",
                (server_name, _dt_to_str(time_from), _dt_to_str(time_to)),
            ).fetchone()
        return self._row_to_archive(row) if row else None

    def is_time_range_covered(
        self,
        server_name: str,
        time_from: datetime,
        time_to: datetime,
        exclude_stream_id_prefix: str | None = None,
    ) -> bool:
        """Check if the given time range is already fully covered by any existing archive.

        Cross-mode dedup: finds any completed archive (regardless of stream_id/export mode)
        whose time range fully contains the requested range.
        Used to prevent re-exporting data when switching between API and OpenSearch modes.

        Args:
            exclude_stream_id_prefix: If set, archives whose stream_id starts with this
                prefix are excluded from the check. The OpenSearch exporter passes the
                current index-set prefix here so that sister indices in the same export
                run don't block each other (e.g., when an hourly chunk spans an index
                rotation boundary). API-mode archives are unaffected because their
                stream_id is a stream UUID, not an index name.
        """
        sql = (
            "SELECT 1 FROM archives "
            "WHERE server_name = ? AND status = 'completed' "
            "AND time_from <= ? AND time_to >= ? "
            "AND (overflow_ms IS NULL OR overflow_ms <> ?)"
        )
        params: list = [server_name, _dt_to_str(time_from), _dt_to_str(time_to),
                        self.SHORT_ARCHIVE]
        if exclude_stream_id_prefix:
            sql += " AND stream_id NOT LIKE ?"
            params.append(f"{exclude_stream_id_prefix}%")
        sql += " LIMIT 1"
        row = self.conn.execute(sql, params).fetchone()
        return row is not None

    def get_coverage_ratio(
        self,
        server_name: str,
        time_from: datetime,
        time_to: datetime,
    ) -> float:
        """Calculate what fraction of the given time range is covered by existing archives.

        Returns 0.0 to 1.0. Used by OpenSearch exporter to check if an index's time range
        is already mostly covered by API-mode archives.
        """
        total_seconds = max((time_to - time_from).total_seconds(), 1)
        rows = self.conn.execute(
            """SELECT time_from, time_to FROM archives
               WHERE server_name = ? AND status = 'completed'
               AND time_to > ? AND time_from < ?
               ORDER BY time_from""",
            (server_name, _dt_to_str(time_from), _dt_to_str(time_to)),
        ).fetchall()
        if not rows:
            return 0.0

        # Merge overlapping intervals and sum covered seconds
        intervals = []
        for r in rows:
            a_from = max(_str_to_dt(r["time_from"]), time_from)
            a_to = min(_str_to_dt(r["time_to"]), time_to)
            if a_from < a_to:
                intervals.append((a_from, a_to))

        if not intervals:
            return 0.0

        # Merge overlapping
        intervals.sort()
        merged = [intervals[0]]
        for start, end in intervals[1:]:
            if start <= merged[-1][1]:
                merged[-1] = (merged[-1][0], max(merged[-1][1], end))
            else:
                merged.append((start, end))

        covered = sum((end - start).total_seconds() for start, end in merged)
        return min(covered / total_seconds, 1.0)

    def get_archive(self, archive_id: int) -> ArchiveRecord | None:
        row = self.conn.execute(
            "SELECT * FROM archives WHERE id = ?", (archive_id,)
        ).fetchone()
        return self._row_to_archive(row) if row else None

    def _archive_cols_no_schema(self) -> str:
        """Column list for `archives` minus `field_schema`, derived from the LIVE
        table so migration-added columns (original_size_bytes, hmac_sha256, …)
        are included and a not-yet-migrated DB can't produce a bad SELECT."""
        if getattr(self, "_arch_cols_cache", None):
            return self._arch_cols_cache
        cols = [r[1] for r in self.conn.execute("PRAGMA table_info(archives)").fetchall()
                if r[1] != "field_schema"]
        self._arch_cols_cache = ", ".join(cols) if cols else "*"
        return self._arch_cols_cache

    def list_archives_for_search(
        self,
        server: str | None = None,
        stream_id: str | None = None,
        time_from: datetime | None = None,
        time_to: datetime | None = None,
    ) -> list[ArchiveRecord]:
        """Archives whose time range OVERLAPS the query window, oldest first.

        This is the search's only index. Overlap (not containment) is the
        correct test: an archive covering 09:00-10:00 must be scanned for a
        query of 09:30-09:45, and vice versa — a containment test would
        silently drop most of the matching data.

        Deleted/corrupted rows are excluded, and the order is deterministic
        (time, then id) because the search's resume cursor is an index into
        this list: an unstable order would make "load more" skip or repeat
        archives between pages.
        """
        q = "SELECT * FROM archives WHERE status = 'completed'"
        params: list = []
        if server:
            q += " AND server_name = ?"
            params.append(server)
        if stream_id:
            q += " AND stream_id = ?"
            params.append(stream_id)
        if time_to is not None:
            q += " AND time_from <= ?"
            params.append(_dt_to_str(time_to))
        if time_from is not None:
            q += " AND time_to >= ?"
            params.append(_dt_to_str(time_from))
        q += " ORDER BY time_from ASC, id ASC"
        rows = self.conn.execute(q, params).fetchall()
        return [self._row_to_archive(r) for r in rows]

    def list_archives(
        self,
        server: str | None = None,
        stream: str | None = None,
        time_from: datetime | None = None,
        time_to: datetime | None = None,
        status: ArchiveStatus | None = None,
        sort: str = "time_from",
        order: str = "DESC",
        include_schema: bool = False,
        limit: int | None = None,
        offset: int = 0,
    ) -> list[ArchiveRecord]:
        """List archives.

        `field_schema` is EXCLUDED by default: it averages ~2.5 KB (max 41 KB)
        per row, and nothing here consumes it — `_row_to_archive()` does not even
        copy it into `ArchiveRecord`, and preflight reads the column with its own
        targeted query. Selecting it made `fetchall()` materialize every schema
        blob at once purely to throw it away: a ~62 MB PEAK for a 24.5K-archive
        import, ~177 MB for a 69K-archive export dedup scan. Peak RSS is what
        trips the OOM killer on the common co-located single-VM deployment, so
        this spike is worth removing even though it is transient.
        """
        ALLOWED_SORT = {"time_from", "time_to", "message_count", "file_size_bytes", "created_at", "server_name"}
        sort_col = sort if sort in ALLOWED_SORT else "time_from"
        sort_dir = "ASC" if order.upper() == "ASC" else "DESC"
        cols = "*" if include_schema else self._archive_cols_no_schema()
        query = f"SELECT {cols} FROM archives WHERE 1=1"  # nosec B608 - cols is internal; sort/order come from the ALLOWED_SORT whitelist
        params: list = []
        if server:
            query += " AND server_name = ?"
            params.append(server)
        if stream:
            query += " AND (stream_id = ? OR stream_name = ?)"
            params.extend([stream, stream])
        if time_from:
            query += " AND time_to >= ?"
            params.append(_dt_to_str(time_from))
        if time_to:
            query += " AND time_from <= ?"
            params.append(_dt_to_str(time_to))
        if status:
            query += " AND status = ?"
            params.append(status.value)
        else:
            query += " AND status != 'deleted'"
        query += f" ORDER BY {sort_col} {sort_dir}"
        if limit is not None:
            # Push paging into SQL. The Archives page used to materialize EVERY
            # matching row (70K+ at customer scale) just to slice one page out of
            # it — a large allocation spike on every page view / refresh.
            query += " LIMIT ? OFFSET ?"
            params.extend([int(limit), int(offset or 0)])
        rows = self.conn.execute(query, params).fetchall()
        return [self._row_to_archive(r) for r in rows]

    def known_archive_paths(self) -> set[str]:
        """Files with a row in any state except deleted, of every server."""
        return {r[0] for r in self.conn.execute("SELECT file_path FROM archives WHERE status != 'deleted'")}

    def completed_archive_at(self, file_path: str) -> dict | None:
        """The completed archive row stored at this path, if there is one."""
        row = self.conn.execute(
            "SELECT id, time_from, time_to, message_count, file_size_bytes, "
            "original_size_bytes FROM archives "
            "WHERE file_path = ? AND status = 'completed'", (str(file_path),)).fetchone()
        if not row:
            return None
        d = dict(row)
        d["time_from"], d["time_to"] = _str_to_dt(d["time_from"]), _str_to_dt(d["time_to"])
        return d

    # In `overflow_ms`: the whole range of this row is known to be short. The
    # archive stays listed and restorable, it just does not count as covering
    # its time, so the next OpenSearch-direct run reads it again and replaces it.
    SHORT_ARCHIVE = '["*"]'

    def mark_archive_short(self, archive_id: int) -> None:
        with self._lock:
            try:
                self.conn.execute("UPDATE archives SET overflow_ms = ? WHERE id = ?",
                                  (self.SHORT_ARCHIVE, archive_id))
                self.conn.commit()
            except Exception:
                self._rollback_safely()
                raise

    def overflow_holes(
        self,
        server_name: str,
        time_from: datetime | None = None,
        time_to: datetime | None = None,
    ) -> list[tuple[str, str]]:
        """(overflow_ms_timestamp, archive_file_path) for every API-mode archive
        that is knowingly missing part of a millisecond in this window.

        The time-range hole in `covered_ranges()` lets an OpenSearch-direct run
        fetch that millisecond — but the API archive already holds the first
        10,000 records OF that millisecond, and a range cannot tell those from
        the unread rest. The OS exporter reads the ids archived in the hole
        from the file named here and excludes them by `gl2_message_id`, so the
        refill is exactly the unread records and nothing is archived twice.
        """
        sql = ("SELECT overflow_ms, file_path FROM archives "
               "WHERE server_name = ? AND status = 'completed' "
               "AND stream_id IS NULL AND overflow_ms IS NOT NULL")
        params: list = [server_name]
        if time_to:
            sql += " AND time_from <= ?"; params.append(_dt_to_str(time_to))
        if time_from:
            sql += " AND time_to >= ?"; params.append(_dt_to_str(time_from))
        out: list[tuple[str, str]] = []
        for o, fp in self.conn.execute(sql, params).fetchall():
            for ts in _load_json_list(o):
                if _parse_ms_ts(ts):
                    out.append((str(ts), fp))
        return out

    def archive_spans(
        self,
        server_name: str,
        time_from: datetime,
        time_to: datetime,
    ) -> list[tuple[datetime, datetime]]:
        """(time_from, time_to) of every completed archive of the server that
        touches [time_from, time_to], any stream or mode, oldest first, plus
        the newest one that ends before time_from (so a hole that starts before
        the window still has its left edge).
        Used to find holes earlier runs left (Exporter.find_gaps)."""
        before = self.conn.execute(
            "SELECT time_from, time_to FROM archives "
            "WHERE server_name = ? AND status = 'completed' AND time_to < ? "
            "ORDER BY time_to DESC LIMIT 1",
            (server_name, _dt_to_str(time_from))).fetchall()
        rows = before + self.conn.execute(
            "SELECT time_from, time_to FROM archives "
            "WHERE server_name = ? AND status = 'completed' "
            "AND time_from <= ? AND time_to >= ? ORDER BY time_from",
            (server_name, _dt_to_str(time_to), _dt_to_str(time_from))).fetchall()
        out = []
        for a, b in rows:
            fa, fb = _str_to_dt(a), _str_to_dt(b)
            if fa and fb:
                out.append((fa, fb))
        return out

    def covered_null_spans(
        self,
        server_name: str,
        time_from: datetime | None = None,
        time_to: datetime | None = None,
    ) -> list[tuple[datetime, datetime]]:
        """Merged ranges of API-mode (stream_id IS NULL) archives only.

        These are IDENTICAL for every index of a server, yet the export used
        to re-fetch them inside every covered_ranges() call — 54 times per
        scheduled run on a 27-index-set site. Compute once per run and pass
        the result to covered_ranges(null_spans=...)."""
        sql = ("SELECT time_from, time_to, overflow_ms FROM archives "
               "WHERE server_name = ? AND status = 'completed' "
               "AND stream_id IS NULL")
        params: list = [server_name]
        if time_to:
            sql += " AND time_from <= ?"; params.append(_dt_to_str(time_to))
        if time_from:
            sql += " AND time_to >= ?"; params.append(_dt_to_str(time_from))
        return self._merge_rows_with_holes(self.conn.execute(sql, params).fetchall())

    def covered_ranges(
        self,
        server_name: str,
        index_name: str,
        exclude_stream_id_prefix: str | None = None,
        time_from: datetime | None = None,
        time_to: datetime | None = None,
        null_spans: list[tuple[datetime, datetime]] | None = None,
    ) -> list[tuple[datetime, datetime]]:
        """Merged, disjoint time ranges already archived for this index.

        Mirrors the per-chunk dedup rule used during export: a chunk counts as
        covered when an archive exists for THIS index, or when any archive from a
        different index prefix covers it (cross-mode). Returned ranges let the
        exporter exclude that time at the QUERY level instead of fetching every
        document and discarding it.
        """
        # Count ONLY archives that hold the FULL data for their time range:
        #   * stream_id IS NULL  -> an API-mode export of ALL streams
        #   * stream_id = index  -> this very OpenSearch index
        # Everything else is a partial view and must NOT suppress an export:
        #   * a sister index of the same prefix (graylog_75 vs graylog_74) holds
        #     only its own slice of the hour,
        #   * a stream-FILTERED API archive (stream_id = a stream UUID) holds
        #     only that stream's messages.
        # The previous rule was `stream_id NOT LIKE '<prefix>%'`, which had two
        # defects: in SQL `NULL NOT LIKE 'x%'` is NULL (not true), so API-mode
        # archives — the main cross-mode case — were invisible and the same logs
        # got archived twice when switching modes; and it accepted partial,
        # stream-filtered archives as if they covered everything.
        if null_spans is not None:
            # Caller precomputed the (identical-for-every-index) NULL spans:
            # fetch only THIS index's rows — a direct seek on
            # idx_archives_srv_stream_time instead of a 70K-row scan.
            sql = ("SELECT time_from, time_to, overflow_ms FROM archives "
                   "WHERE server_name = ? AND status = 'completed' "
                   "AND stream_id = ?")
        else:
            sql = ("SELECT time_from, time_to, overflow_ms FROM archives "
                   "WHERE server_name = ? AND status = 'completed' "
                   "AND (stream_id IS NULL OR stream_id = ?)")
        params: list = [server_name, index_name]
        if time_to:
            sql += " AND time_from <= ?"
            params.append(_dt_to_str(time_to))
        if time_from:
            sql += " AND time_to >= ?"
            params.append(_dt_to_str(time_from))
        sql += " ORDER BY time_from"

        rows = self.conn.execute(sql, params).fetchall()
        own = self._merge_rows_with_holes(rows)
        if not null_spans:
            return own
        # merge the per-index spans with the precomputed NULL spans
        allspans = sorted(list(null_spans) + own)
        merged: list[list[datetime]] = [list(allspans[0])] if allspans else []
        for a, b in allspans[1:]:
            if a <= merged[-1][1]:
                if b > merged[-1][1]:
                    merged[-1][1] = b
            else:
                merged.append([a, b])
        return [(m[0], m[1]) for m in merged]

    def _merge_rows_with_holes(self, rows) -> list[tuple[datetime, datetime]]:
        """Merge (time_from, time_to, overflow_ms) rows into disjoint ranges,
        leaving a 1 ms HOLE at every overflow timestamp.

        An API-mode archive that hit Graylog's 10,000-per-query ceiling inside
        one millisecond is complete everywhere EXCEPT that millisecond. Counting
        it as full coverage meant the documented remedy — "re-run this window
        in OpenSearch Direct" — was de-duplicated away and fetched nothing; the
        only way to recover the records was to delete the whole hour's archive
        and re-export it. With the hole, an OpenSearch-direct run of the same
        window skips everything already archived and fetches exactly the
        missing millisecond. Both dedup rules (the query's must_not filter and
        the per-chunk skip) read this same list, so they cannot disagree.

        Rows without holes take the fast string-merge path unchanged; holed
        rows are rare (one per overflow) and are split with datetimes.
        """
        plain = [(a, b) for a, b, o in rows if not o]
        holed = [(a, b, o) for a, b, o in rows if o]
        spans: list[tuple[datetime, datetime]] = list(self._merge_span_rows(plain))
        for a, b, o in holed:
            fa, fb = _str_to_dt(a), _str_to_dt(b)
            if not fa or not fb or fb <= fa or o == self.SHORT_ARCHIVE:
                continue
            cuts = sorted(t for t in (_parse_ms_ts(x) for x in _load_json_list(o)) if t)
            cur = fa
            for t in cuts:
                if t < cur or t >= fb:
                    continue
                if t > cur:
                    spans.append((cur, t))
                cur = t + timedelta(milliseconds=1)
            if cur < fb:
                spans.append((cur, fb))
        if not spans:
            return []
        spans.sort()
        merged: list[list[datetime]] = [list(spans[0])]
        for a, b in spans[1:]:
            if a <= merged[-1][1]:
                if b > merged[-1][1]:
                    merged[-1][1] = b
            else:
                merged.append([a, b])
        return [(a, b) for a, b in merged]

    @staticmethod
    def _merge_span_rows(rows) -> list[tuple[datetime, datetime]]:
        """Merge sorted (time_from, time_to) rows into disjoint ranges.

        PERFORMANCE (measured at 200K archives / 74K matching rows): strptime
        on every row made this 1.05 s per call; the canonical storage format
        %Y-%m-%dT%H:%M:%SZ is fixed-width so its LEXICOGRAPHIC order equals
        its time order — merge on the raw strings (62 ms) and parse only the
        few merged spans. Any non-canonical row (pre-1.x data) falls back to
        the parse-everything path; correctness never depends on the fast path.
        """
        if not rows:
            return []
        if all(isinstance(a, str) and isinstance(b, str)
               and len(a) == 20 and len(b) == 20 and a[10] == "T" and b[10] == "T"
               for a, b in rows):
            sspans = sorted((a, b) for a, b in rows if b > a)
            if not sspans:
                return []
            sm: list[list[str]] = [list(sspans[0])]
            for a, b in sspans[1:]:
                if a <= sm[-1][1]:
                    if b > sm[-1][1]:
                        sm[-1][1] = b
                else:
                    sm.append([a, b])
            out = []
            for a, b in sm:
                da, db_ = _str_to_dt(a), _str_to_dt(b)
                if da and db_:
                    out.append((da, db_))
            return out
        spans = []
        for r in rows:
            a, b = _str_to_dt(r[0]), _str_to_dt(r[1])
            if a and b and b > a:
                spans.append((a, b))
        spans.sort()
        if not spans:
            return []
        merged: list[list[datetime]] = [list(spans[0])]
        for a, b in spans[1:]:
            if a <= merged[-1][1]:
                if b > merged[-1][1]:
                    merged[-1][1] = b
            else:
                merged.append([a, b])
        return [(m[0], m[1]) for m in merged]

    def count_archives(
        self,
        server: str | None = None,
        stream: str | None = None,
        time_from: datetime | None = None,
        time_to: datetime | None = None,
        status: ArchiveStatus | None = None,
    ) -> int:
        """COUNT(*) matching the same filters as list_archives (for pagination
        totals, without materializing the rows)."""
        query = "SELECT COUNT(*) FROM archives WHERE 1=1"
        params: list = []
        if server:
            query += " AND server_name = ?"
            params.append(server)
        if stream:
            query += " AND (stream_id = ? OR stream_name = ?)"
            params.extend([stream, stream])
        if time_from:
            query += " AND time_to >= ?"
            params.append(_dt_to_str(time_from))
        if time_to:
            query += " AND time_from <= ?"
            params.append(_dt_to_str(time_to))
        if status:
            query += " AND status = ?"
            params.append(status.value)
        else:
            query += " AND status != 'deleted'"
        row = self.conn.execute(query, params).fetchone()
        return int(row[0]) if row else 0

    def get_archives_older_than(self, days: int) -> list[ArchiveRecord]:
        cutoff = datetime.utcnow() - timedelta(days=days)
        rows = self.conn.execute(
            "SELECT * FROM archives WHERE time_to < ? AND status = 'completed'",
            (_dt_to_str(cutoff),),
        ).fetchall()
        return [self._row_to_archive(r) for r in rows]

    def dashboard_health(self, now: datetime | None = None) -> dict:
        """The four health cards of the dashboard (1.39): the newest export job and the newest
        archive, jobs of the last 24 hours by status, the last verify run and archives it found bad."""
        now = now or datetime.utcnow()
        q = self.conn.execute
        last = q("SELECT status, started_at, completed_at, error_message, source FROM jobs WHERE job_type = 'export' "
                 "ORDER BY created_at DESC LIMIT 1").fetchone()
        newest = q("SELECT MAX(created_at) FROM archives WHERE status = 'completed'").fetchone()[0]
        jobs = {r[0]: r[1] for r in q("SELECT status, COUNT(*) FROM jobs WHERE created_at >= ? GROUP BY status",
                                      (_dt_to_str(now - timedelta(hours=24)),)).fetchall()}
        ver = q("SELECT status, completed_at FROM jobs WHERE job_type = 'verify' AND completed_at IS NOT NULL "
                "ORDER BY completed_at DESC LIMIT 1").fetchone()
        bad = {r[0]: r[1] for r in q("SELECT status, COUNT(*) FROM archives WHERE status IN ('corrupted', 'missing', 'tampered') "
                                     "GROUP BY status").fetchall()}
        return {
            "last_export": dict(zip(("status", "started_at", "completed_at", "error", "source"), last)) if last else None,
            "newest_archive_at": newest,
            "jobs_24h": jobs,
            "last_verify": dict(zip(("status", "completed_at"), ver)) if ver else None,
            "bad_archives": bad,
        }

    def record_disk_sample(self, available_mb: float, day: str | None = None) -> None:
        """Today's free archive-disk space (local day; the dashboard and the daily disk check write it).
        Kept 120 days."""
        day = day or datetime.now().strftime("%Y-%m-%d")
        with self._lock:
            try:
                self.conn.execute("INSERT INTO disk_samples (day, available_mb) VALUES (?, ?) "
                                  "ON CONFLICT(day) DO UPDATE SET available_mb = excluded.available_mb",
                                  (day, float(available_mb)))
                self.conn.execute("DELETE FROM disk_samples WHERE day < date(?, '-120 days')", (day,))
                self.conn.commit()
            except Exception:
                self._rollback_safely()
                raise

    def dashboard_trends(self, now: datetime | None = None) -> dict:
        """Small trend lines for the health cards (1.39): free disk per day (30 days of samples),
        export minutes per day (30 days), jobs per hour of the last 24 hours (completed / failed),
        and the last 20 integrity checks (archives checked, failed or not)."""
        now = now or datetime.utcnow()
        q = self.conn.execute
        disk = [{"day": d, "count": v} for d, v in q(
            "SELECT day, available_mb FROM disk_samples WHERE day >= date('now', 'localtime', '-30 days') ORDER BY day").fetchall()]
        mins = [{"day": d, "count": round(m or 0, 1)} for d, m in q(
            "SELECT date(started_at, 'localtime'), SUM((julianday(completed_at) - julianday(started_at)) * 1440) FROM jobs "
            "WHERE job_type = 'export' AND status = 'completed' AND started_at IS NOT NULL AND completed_at IS NOT NULL "
            "AND started_at >= ? GROUP BY 1 ORDER BY 1", (_dt_to_str(now - timedelta(days=30)),)).fetchall() if d]
        start = now.replace(minute=0, second=0, microsecond=0) - timedelta(hours=23)
        by = {(h, s): n for h, s, n in q(
            "SELECT substr(created_at, 1, 13), status, COUNT(*) FROM jobs WHERE created_at >= ? GROUP BY 1, 2",
            (_dt_to_str(start),)).fetchall()}
        hours = []
        for i in range(24):
            h = start + timedelta(hours=i)
            keys = (h.strftime("%Y-%m-%dT%H"), h.strftime("%Y-%m-%d %H"))
            hours.append({"hour": h.strftime("%Y-%m-%dT%H:00:00Z"),
                          "ok": sum(n for (k, s), n in by.items() if k in keys and s == "completed"),
                          "failed": sum(n for (k, s), n in by.items() if k in keys and s == "failed")})
        ver = [{"at": a, "count": int(c or 0), "failed": s == "failed"} for a, c, s in reversed(q(
            "SELECT completed_at, messages_done, status FROM jobs WHERE job_type = 'verify' AND completed_at IS NOT NULL "
            "ORDER BY completed_at DESC LIMIT 20").fetchall())]
        return {"disk": disk, "export_minutes": mins, "jobs_hourly": hours, "verify_runs": ver}

    def get_archive_stats(self) -> dict:
        """Get summary statistics."""
        row = self.conn.execute(
            """SELECT
                COUNT(*) as total,
                COALESCE(SUM(file_size_bytes), 0) as total_bytes,
                COALESCE(SUM(original_size_bytes), 0) as total_original_bytes,
                COALESCE(SUM(message_count), 0) as total_messages,
                MIN(time_from) as earliest,
                MAX(CASE WHEN time_to <= ?1 THEN time_to END) as latest,
                COALESCE(SUM(time_to > ?1), 0) as future
               FROM archives WHERE status = 'completed'""", (self._not_future(),)
        ).fetchone()
        return dict(row) if row else {}

    @staticmethod
    def _not_future() -> str:
        """The latest end an archive can have when its records carry a plausible time.

        A device with a wrong clock or year sends records dated months ahead, and an OpenSearch
        export archives them under that time. Such an archive is kept, but it says nothing about
        how far archiving has come: taken as "the newest", it hides that archiving is behind and
        makes the disk look far roomier than it is."""
        return _dt_to_str(datetime.now(timezone.utc) + FUTURE_SLACK)

    def latest_archived_to(self, server_name: str) -> str | None:
        """End of the newest completed archive of one server (naive UTC text), None when none.
        Archives dated in the future do not count (see _not_future)."""
        row = self.conn.execute(
            "SELECT MAX(time_to) FROM archives WHERE status = 'completed' AND server_name = ? AND time_to <= ?",
            (server_name, self._not_future()),
        ).fetchone()
        return row[0] if row and row[0] else None

    def get_archive_day_coverage(self, max_ranges: int = 20) -> dict:
        """How many calendar days (host local time) the completed archives hold.

        The span MIN(time_from)..MAX(time_to) is not the answer: one stray old
        archive stretches it (.36 had one archive on 01-01 and nothing again
        until 02-11). So count the days that hold an archive and list the
        days in between that hold none.

        Days after today (records whose sender had a wrong clock or year) are
        counted apart: with them in the span, every day until then reads as missing.
        """
        w = "status = 'completed'"
        # time_to is exclusive: a 23:00-00:00 hour belongs to the day it starts.
        rows = self.conn.execute(
            f"""SELECT date(time_from, 'localtime') FROM archives WHERE {w}
                UNION
                SELECT date(time_to, '-1 second', 'localtime') FROM archives WHERE {w}"""  # nosec B608 - fixed literal
        ).fetchall()
        days = {r[0] for r in rows if r[0]}
        # An archive longer than a day also covers the days in between.
        for tf, tt in self.conn.execute(
            f"""SELECT date(time_from, 'localtime'), date(time_to, '-1 second', 'localtime')
                FROM archives WHERE {w} AND julianday(time_to) - julianday(time_from) > 1"""  # nosec B608 - fixed literal
        ):
            if not (tf and tt):
                continue
            d, end = datetime.fromisoformat(tf).date(), datetime.fromisoformat(tt).date()
            while d <= end:
                days.add(d.isoformat())
                d += timedelta(days=1)
        today = datetime.now().date().isoformat()
        ahead = {x for x in days if x > today}
        days -= ahead
        future = {"future_days": len(ahead), "future_last": max(ahead, default=None)}
        if not days:
            return {"days": 0, "first_day": None, "last_day": None,
                    "span_days": 0, "missing_days": 0, "missing_ranges": [],
                    "missing_ranges_total": 0, **future}
        first, last = min(days), max(days)
        d, end = datetime.fromisoformat(first).date(), datetime.fromisoformat(last).date()
        span = (end - d).days + 1
        ranges, run = [], None
        while d <= end:
            iso = d.isoformat()
            if iso not in days:
                run = [iso, iso] if run is None else [run[0], iso]
            elif run is not None:
                ranges.append(run)
                run = None
            d += timedelta(days=1)
        return {
            "days": len(days),
            "first_day": first,
            "last_day": last,
            "span_days": span,
            "missing_days": span - len(days),
            "missing_ranges": ranges[:max_ranges],
            "missing_ranges_total": len(ranges),
            **future,
        }

    # --- Jobs ---

    def create_job(self, job: JobRecord) -> None:
        from glogarch.utils.sanitize import sanitize
        with self._lock:
            try:
                self.conn.execute(
                    """INSERT INTO jobs (id, job_type, status, progress_pct, messages_done,
                       messages_total, config_json, error_message, started_at, completed_at, created_at, source)
                       VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                    (
                        job.id,
                        job.job_type.value,
                        job.status.value,
                        job.progress_pct,
                        job.messages_done,
                        job.messages_total,
                        job.config_json,
                        sanitize(job.error_message),
                        _dt_to_str(job.started_at),
                        _dt_to_str(job.completed_at),
                        _dt_to_str(job.created_at),
                        job.source,
                    ),
                )
                self.conn.commit()
            except Exception:
                self._rollback_safely()
                raise

    def update_job(self, job_id: str, **kwargs) -> None:
        from glogarch.utils.sanitize import sanitize
        ALLOWED_JOB_COLS = {"status", "progress_pct", "messages_done", "messages_total",
                            "config_json", "error_message", "started_at", "completed_at", "source",
                            "result_json"}
        sets = []
        vals = []
        for key, val in kwargs.items():
            if key not in ALLOWED_JOB_COLS:
                continue
            if key in ("status",) and hasattr(val, "value"):
                val = val.value
            if isinstance(val, datetime):
                val = _dt_to_str(val)
            # Strip credentials from any user-visible message column
            if key == "error_message" and val is not None:
                val = sanitize(val)
            sets.append(f"{key} = ?")
            vals.append(val)
        if not sets:
            return
        vals.append(job_id)
        with self._lock:
            try:
                self.conn.execute(f"UPDATE jobs SET {', '.join(sets)} WHERE id = ?", vals)  # nosec B608 - column names filtered by ALLOWED_JOB_COLS; values bound
                self.conn.commit()
            except Exception:
                self._rollback_safely()
                raise

    def get_job(self, job_id: str) -> JobRecord | None:
        row = self.conn.execute("SELECT * FROM jobs WHERE id = ?", (job_id,)).fetchone()
        return self._row_to_job(row) if row else None

    def list_jobs(self, limit: int = 50) -> list[JobRecord]:
        rows = self.conn.execute(
            "SELECT * FROM jobs ORDER BY created_at DESC LIMIT ?", (limit,)
        ).fetchall()
        return [self._row_to_job(r) for r in rows]

    def list_running_jobs(self) -> list:
        """All jobs currently `running`, ANY age. A scheduled export of a large
        historical backlog can run for weeks (throttled by the backpressure
        guard); its row keeps status='running' with advancing progress, so it
        would fall off `list_jobs(limit=50)` (newest-first) — this finds it
        regardless of age, indexed by idx_jobs_created only for the sort."""
        rows = self.conn.execute(
            "SELECT * FROM jobs WHERE status = 'running' ORDER BY started_at ASC"
        ).fetchall()
        return [self._row_to_job(r) for r in rows]

    def prune_jobs(self, keep_days: int) -> int:
        """Delete TERMINAL job rows older than keep_days. 0 disables.

        Job rows grow forever otherwise (every scheduled run adds one).
        Running/pending rows are never touched, whatever their age — pruning
        must not be able to erase a live job's state.
        """
        if not keep_days or keep_days <= 0:
            return 0
        cutoff = _dt_to_str(datetime.utcnow() - timedelta(days=keep_days))
        with self._lock:
            try:
                cur = self.conn.execute(
                    "DELETE FROM jobs WHERE created_at < ? "
                    "AND status IN ('completed','failed','cancelled')", (cutoff,))
                self.conn.commit()
                if cur.rowcount:
                    log.info("Pruned old job-history rows",
                             deleted=cur.rowcount, keep_days=keep_days)
                return cur.rowcount or 0
            except Exception as e:
                self._rollback_safely()
                log.warning("Job-history prune failed", error=str(e))
                return 0

    # --- Schedules ---

    def save_schedule(self, sched: ScheduleRecord) -> int:
        with self._lock:
            try:
                # Check if exists — if so, preserve last_run_at
                existing = self.conn.execute(
                    "SELECT last_run_at FROM schedules WHERE name = ?", (sched.name,)
                ).fetchone()
                if existing and sched.last_run_at is None:
                    sched.last_run_at = _str_to_dt(existing["last_run_at"])

                cur = self.conn.execute(
                    """INSERT OR REPLACE INTO schedules
                       (name, job_type, cron_expr, config_json, enabled, last_run_at, next_run_at)
                       VALUES (?, ?, ?, ?, ?, ?, ?)""",
                    (
                        sched.name,
                        sched.job_type,
                        sched.cron_expr,
                        sched.config_json,
                        1 if sched.enabled else 0,
                        _dt_to_str(sched.last_run_at),
                        _dt_to_str(sched.next_run_at),
                    ),
                )
                self.conn.commit()
            except Exception:
                self._rollback_safely()
                raise
            return cur.lastrowid  # type: ignore[return-value]

    def list_schedules(self) -> list[ScheduleRecord]:
        rows = self.conn.execute("SELECT * FROM schedules ORDER BY name").fetchall()
        return [self._row_to_schedule(r) for r in rows]

    def delete_schedule(self, name: str) -> None:
        with self._lock:
            try:
                self.conn.execute("DELETE FROM schedules WHERE name = ?", (name,))
                self.conn.commit()
            except Exception:
                self._rollback_safely()
                raise

    # --- Reports (beta) ---

    def save_report(self, name: str, config_json: str, enabled: bool = True) -> int:
        with self._lock:
            try:
                existing = self.conn.execute(
                    "SELECT last_run_at, created_at FROM reports WHERE name = ?", (name,)
                ).fetchone()
                created = existing["created_at"] if existing else _dt_to_str(datetime.utcnow())
                last_run = existing["last_run_at"] if existing else None
                cur = self.conn.execute(
                    """INSERT OR REPLACE INTO reports
                       (id, name, config_json, enabled, last_run_at, created_at)
                       VALUES ((SELECT id FROM reports WHERE name = ?), ?, ?, ?, ?, ?)""",
                    (name, name, config_json, 1 if enabled else 0, last_run, created),
                )
                self.conn.commit()
                return cur.lastrowid  # type: ignore[return-value]
            except Exception:
                self._rollback_safely()
                raise

    def list_reports(self) -> list[dict]:
        rows = self.conn.execute("SELECT * FROM reports ORDER BY name").fetchall()
        return [dict(r) for r in rows]

    def get_report(self, name: str) -> dict | None:
        r = self.conn.execute("SELECT * FROM reports WHERE name = ?", (name,)).fetchone()
        return dict(r) if r else None

    def get_report_by_id(self, report_id: int) -> dict | None:
        r = self.conn.execute("SELECT * FROM reports WHERE id = ?", (report_id,)).fetchone()
        return dict(r) if r else None

    def update_report(self, report_id: int, name: str, config_json: str,
                      enabled: bool = True) -> None:
        """Update an existing report by its stable id — supports renaming.
        Raises sqlite3.IntegrityError if the new name collides with another row."""
        with self._lock:
            try:
                self.conn.execute(
                    "UPDATE reports SET name = ?, config_json = ?, enabled = ? WHERE id = ?",
                    (name, config_json, 1 if enabled else 0, report_id),
                )
                self.conn.commit()
            except Exception:
                self._rollback_safely()
                raise

    def set_report_enabled(self, name: str, enabled: bool) -> bool:
        """Turn a report definition on or off (its schedule runs only when on)."""
        with self._lock:
            try:
                cur = self.conn.execute("UPDATE reports SET enabled = ? WHERE name = ?", (1 if enabled else 0, name))
                self.conn.commit()
                return cur.rowcount > 0
            except Exception:
                self._rollback_safely()
                raise

    def delete_report_by_id(self, report_id: int) -> None:
        with self._lock:
            try:
                self.conn.execute("DELETE FROM reports WHERE id = ?", (report_id,))
                self.conn.commit()
            except Exception:
                self._rollback_safely()
                raise

    def delete_report(self, name: str) -> None:
        with self._lock:
            try:
                self.conn.execute("DELETE FROM reports WHERE name = ?", (name,))
                self.conn.commit()
            except Exception:
                self._rollback_safely()
                raise

    def update_report_last_run(self, name: str, when: datetime | None = None) -> None:
        with self._lock:
            try:
                self.conn.execute("UPDATE reports SET last_run_at = ? WHERE name = ?",
                                  (_dt_to_str(when or datetime.utcnow()), name))
                self.conn.commit()
            except Exception:
                self._rollback_safely()
                raise

    def record_report_history(self, report_name: str, file_path: str, filename: str,
                              size_bytes: int, status: str = "completed",
                              error: str | None = None, triggered_by: str = "manual",
                              sha256: str = "", title: str = "") -> int:
        with self._lock:
            try:
                cur = self.conn.execute(
                    """INSERT INTO report_history
                       (report_name, file_path, filename, size_bytes, status, error, triggered_by, sha256, title,
                        created_at)
                       VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                    (report_name, file_path, filename, size_bytes, status, error, triggered_by, sha256,
                     (title or "")[:200], _dt_to_str(datetime.utcnow())),
                )
                self.conn.commit()
                return cur.lastrowid  # type: ignore[return-value]
            except Exception:
                self._rollback_safely()
                raise

    # --- Alerting change log ------------------------------------------------

    def add_alerting_change(self, batch_id: str, server: str, definition_id: str, title: str,
                            action: str, before: list, after: list, username: str,
                            undoes_batch: str | None = None) -> int:
        import json as _json
        with self._lock:
            try:
                cur = self.conn.execute(
                    """INSERT INTO alerting_changes (batch_id, server, definition_id, title, action,
                       before_notifications, after_notifications, status, username, undoes_batch,
                       created_at) VALUES (?, ?, ?, ?, ?, ?, ?, 'pending', ?, ?, ?)""",
                    (batch_id, server, definition_id, title, action, _json.dumps(before),
                     _json.dumps(after), username, undoes_batch, _dt_to_str(datetime.utcnow())))
                self.conn.commit()
                return cur.lastrowid  # type: ignore[return-value]
            except Exception:
                self._rollback_safely()
                raise

    def set_alerting_change(self, row_id: int, status: str, error: str | None = None) -> None:
        from glogarch.utils.sanitize import sanitize
        with self._lock:
            try:
                self.conn.execute(
                    "UPDATE alerting_changes SET status = ?, error = ?, updated_at = ? WHERE id = ?",
                    (status, sanitize(error) if error else None, _dt_to_str(datetime.utcnow()), row_id))
                self.conn.commit()
            except Exception:
                self._rollback_safely()
                raise

    def list_alerting_changes(self, batch_id: str) -> list[dict]:
        import json as _json
        rows = self.conn.execute(
            "SELECT * FROM alerting_changes WHERE batch_id = ? ORDER BY id", (batch_id,)).fetchall()
        out = []
        for r in rows:
            d = dict(r)
            d["before_notifications"] = _json.loads(d["before_notifications"] or "[]")
            d["after_notifications"] = _json.loads(d["after_notifications"] or "[]")
            out.append(d)
        return out

    def list_alerting_batches(self, server: str, limit: int = 50) -> list[dict]:
        rows = self.conn.execute(
            """SELECT batch_id, MIN(created_at) AS created_at, MAX(username) AS username,
                      MAX(action) AS action, MAX(undoes_batch) AS undoes_batch,
                      SUM(status = 'applied') AS applied, SUM(status = 'pending') AS pending,
                      SUM(status = 'failed') AS failed, SUM(status = 'restored') AS restored,
                      COUNT(*) AS total
               FROM alerting_changes WHERE server = ?
               GROUP BY batch_id ORDER BY MIN(id) DESC LIMIT ?""", (server, limit)).fetchall()
        return [dict(r) for r in rows]

    # --- Security incidents -------------------------------------------------

    def current_security_keys(self, server: str, now: datetime, reopen_hours: float) -> set[tuple[str, str]]:
        """(detector, entity) of the incidents the next run would continue, not open anew."""
        with self._lock:
            rows = self.conn.execute(
                "SELECT detector, entity FROM sec_incidents WHERE server = ? AND last_seen >= ? "
                "AND status IN ('open', 'acknowledged')",
                (server, _dt_to_str(now - timedelta(hours=reopen_hours)))).fetchall()
        return {(r["detector"], r["entity"]) for r in rows}

    def current_security_outcomes(self, server: str, now: datetime, reopen_hours: float) -> dict[tuple[str, str], dict]:
        """What came of the attack (security/outcome.py) so far, for the incidents of `current_security_keys`
        where it was looked up."""
        with self._lock:
            rows = self.conn.execute(
                "SELECT detector, entity, metrics FROM sec_incidents WHERE server = ? AND last_seen >= ? "
                "AND status IN ('open', 'acknowledged')",
                (server, _dt_to_str(now - timedelta(hours=reopen_hours)))).fetchall()
        return {(r["detector"], r["entity"]): o for r in rows if (o := self._metrics(r["metrics"]).get("outcome"))}

    @staticmethod
    def _metrics(stored: str | None) -> dict:
        try:
            m = json.loads(stored or "{}")
        except ValueError:
            return {}
        return m if isinstance(m, dict) else {}

    @staticmethod
    def _keep_context(old: dict, new: dict) -> dict:
        """A run that did not look up who and where (it does so for a limited number of findings)
        must not take away what an earlier run found."""
        ctx = old.get("context")
        if not ctx:
            return new
        now = new.get("context")
        if not now:
            return {**new, "context": ctx}
        # who inside contacted the target (security/inside.py): a firewall logs the start of a flow, so a
        # later run can find nothing. Kept as long as the alert names no target the earlier run did not
        from glogarch.security.inside import KEYS as INSIDE_KEYS
        inside = {k: ctx[k] for k in INSIDE_KEYS if ctx.get(k)}
        if not inside or any(k in now for k in INSIDE_KEYS):
            return new

        def targets(c):
            return {str(v[0]) for v in c.get("destination_ip") or []}
        if targets(now) and targets(now) <= targets(ctx):
            return {**new, "context": {**now, **inside}}
        return new

    def apply_security_findings(self, server: str, findings: list[dict], now: datetime, *,
                                reopen_hours: float, new_days: int,
                                learning: bool, quick: bool = False) -> list[dict]:
        """Merge one run's findings into sec_incidents, in ONE transaction.

        Returns one dict per finding: {id, change: new|escalated|ongoing,
        severity, notified_at, notified_severity}; an ongoing one also has `answered`: the
        attack got an answer or got in now and had not before (security/outcome.py). `learning` suppresses the NEW
        badge (the first day after the feature is enabled, when everything is
        "new"). `quick`: the findings cover a short window (security/fastlane.py), so an
        open incident keeps the numbers of the full run unless these are higher, and its
        level only rises."""
        import json as _json
        from glogarch.security.logins import kept_severity
        from glogarch.security.outcome import merge_run, turned
        now_s = _dt_to_str(now)
        reopen_s = _dt_to_str(now - timedelta(hours=reopen_hours))
        new_s = _dt_to_str(now - timedelta(days=new_days))
        rank = {"low": 0, "medium": 1, "high": 2}
        out: list[dict] = []
        with self._lock:
            try:
                for f in findings:
                    cnt = int((f.get("metrics") or {}).get("count") or 0)
                    ext = None if f.get("external") is None else int(bool(f["external"]))
                    row = self.conn.execute(
                        """SELECT * FROM sec_incidents WHERE server = ? AND detector = ? AND entity = ?
                           AND status IN ('open', 'acknowledged') AND last_seen >= ?
                           ORDER BY id DESC LIMIT 1""",
                        (server, f["detector"], f["entity"], reopen_s)).fetchone()
                    if row:
                        old = self._metrics(row["metrics"])
                        had = row["severity"] if quick else kept_severity(old, row["severity"], f.get("metrics") or {}, f["severity"])
                        sev = f["severity"] if rank.get(f["severity"], 0) > rank.get(had, 0) else had
                        change = "escalated" if rank.get(sev, 0) > rank.get(row["severity"], 0) else "ongoing"
                        met = self._keep_context(old, f.get("metrics") or {})
                        query, last, seen_again = f.get("query") or "", cnt, 1
                        if quick:
                            seen_again = 0          # `runs` counts full runs
                            if change == "ongoing" and cnt <= int(row["last_count"] or 0):
                                met = {**old, **{k: met[k] for k in ("context", "outcome") if met.get(k)}}
                                query, last = row["query"], int(row["last_count"] or 0)
                        if old.get("new_sources") and met.get("new_sources"):
                            # every source of the incident, not only the last run's (1.68)
                            met = {**met, "new_sources": list(dict.fromkeys([*met["new_sources"], *old["new_sources"]]))[:20]}
                            nets = met.pop("usual_networks", None)
                            if nets and old.get("usual_networks"):
                                met["usual_networks"] = sorted({*nets, *old["usual_networks"]})
                        answered = turned(old.get("outcome"), met.get("outcome"))
                        if old.get("outcome") or met.get("outcome"):
                            met = {**met, "outcome": merge_run(old.get("outcome"), met.get("outcome"))}
                        if met.get("login_kind") or old.get("login_level"):
                            met = {**met, "login_level": sev}
                        self.conn.execute(
                            """UPDATE sec_incidents SET severity = ?, last_seen = ?, runs = runs + ?,
                               peak_count = MAX(peak_count, ?), last_count = ?, metrics = ?, query = ?,
                               entity_field = ? WHERE id = ?""",
                            (sev, now_s, seen_again, cnt, last, _json.dumps(met),
                             query, f.get("entity_field") or "", row["id"]))
                        out.append({"id": row["id"], "change": change, "severity": sev, "answered": answered,
                                    "notified_at": row["notified_at"],
                                    "notified_severity": row["notified_severity"]})
                    else:
                        seen = self.conn.execute(
                            "SELECT last_seen FROM sec_seen WHERE server = ? AND detector = ? AND entity = ?",
                            (server, f["detector"], f["entity"])).fetchone()
                        is_new = int(not learning and (seen is None or seen["last_seen"] < new_s))
                        met = f.get("metrics") or {}
                        if met.get("login_kind"):
                            met = {**met, "login_level": f["severity"]}
                        cur = self.conn.execute(
                            """INSERT INTO sec_incidents (server, detector, entity, entity_field, severity,
                               status, is_new, external, first_seen, last_seen, runs, peak_count,
                               last_count, metrics, query)
                               VALUES (?, ?, ?, ?, ?, 'open', ?, ?, ?, ?, 1, ?, ?, ?, ?)""",
                            (server, f["detector"], f["entity"], f.get("entity_field") or "",
                             f["severity"], is_new, ext, now_s, now_s, cnt, cnt,
                             _json.dumps(met), f.get("query") or ""))
                        out.append({"id": cur.lastrowid, "change": "new", "severity": f["severity"],
                                    "notified_at": None, "notified_severity": None})
                    self.conn.execute(
                        """INSERT INTO sec_seen (server, detector, entity, first_seen, last_seen)
                           VALUES (?, ?, ?, ?, ?) ON CONFLICT (server, detector, entity)
                           DO UPDATE SET last_seen = excluded.last_seen""",
                        (server, f["detector"], f["entity"], now_s, now_s))
                self.conn.commit()
            except Exception:
                self._rollback_safely()
                raise
        return out

    def mark_security_notified(self, ids: list[int], severities: dict[int, str], now: datetime) -> None:
        if not ids:
            return
        with self._lock:
            try:
                for i in ids:
                    self.conn.execute(
                        "UPDATE sec_incidents SET notified_at = ?, notified_severity = ? WHERE id = ?",
                        (_dt_to_str(now), severities.get(i), i))
                self.conn.commit()
            except Exception:
                self._rollback_safely()
                raise

    def set_security_status(self, incident_id: int, status: str, username: str) -> bool:
        if status not in ("open", "acknowledged", "closed"):
            raise ValueError(f"unknown status {status!r}")
        with self._lock:
            try:
                cur = self.conn.execute(
                    "UPDATE sec_incidents SET status = ?, status_by = ?, status_at = ?, close_reason = '' WHERE id = ?",
                    (status, username, _dt_to_str(datetime.utcnow()), incident_id))
                self.conn.commit()
                return cur.rowcount > 0
            except Exception:
                self._rollback_safely()
                raise

    MAX_OPEN_READ = 20000

    def open_security_incidents(self, server: str | None = None) -> list[dict]:
        """Every incident that is not closed, the oldest first: for what has to see all of them
        (security/settle.py, security/campaign.py), which a list of the newest does not."""
        rows = self.conn.execute(
            "SELECT * FROM sec_incidents WHERE status IN ('open', 'acknowledged') AND (? = '' OR server = ?) "
            "ORDER BY last_seen, id LIMIT ?", (server or "", server or "", self.MAX_OPEN_READ)).fetchall()
        return [{**dict(r), "metrics": self._metrics(r["metrics"])} for r in rows]

    def settle_incidents(self, items: list[tuple[int, str, str]], username: str, now: datetime) -> list[int]:
        """Closes (id, reason, last_seen as it was judged) in one transaction. One that was seen again or
        that somebody changed in the meantime is left as it is. Returns the ids closed."""
        at, done = _dt_to_str(now), []
        with self._lock:
            try:
                for iid, reason, last_seen in items:
                    cur = self.conn.execute(
                        "UPDATE sec_incidents SET status = 'closed', status_by = ?, status_at = ?, close_reason = ? "
                        "WHERE id = ? AND status = 'open' AND last_seen = ?", (username, at, reason, iid, last_seen))
                    if cur.rowcount:
                        done.append(iid)
                self.conn.commit()
            except Exception:
                self._rollback_safely()
                raise
        return done

    def settled_batches(self, limit: int = 5) -> list[dict]:
        """The last times incidents were closed together (security/settle.py): at, by, how many still are."""
        return [dict(r) for r in self.conn.execute(
            "SELECT status_at AS at, status_by AS by, COUNT(*) AS count FROM sec_incidents "
            "WHERE status = 'closed' AND close_reason != '' GROUP BY status_at, status_by "
            "ORDER BY status_at DESC LIMIT ?", (int(limit),))]

    def unsettle_batch(self, at: str, username: str) -> int:
        """Opens what one settling closed, in that person's name: it is not closed by itself again."""
        with self._lock:
            try:
                n = self.conn.execute(
                    "UPDATE sec_incidents SET status = 'open', status_by = ?, status_at = ?, close_reason = '' "
                    "WHERE status = 'closed' AND close_reason != '' AND status_at = ?",
                    (username, _dt_to_str(datetime.utcnow()), at)).rowcount
                self.conn.commit()
                return n
            except Exception:
                self._rollback_safely()
                raise

    def settled_counts(self, since: datetime) -> dict[str, int]:
        """{who: how many} closed by security/settle.py since then; "auto" = by itself."""
        return {str(r[0] or ""): r[1] for r in self.conn.execute(
            "SELECT status_by, COUNT(*) FROM sec_incidents WHERE status = 'closed' AND close_reason != '' "
            "AND status_at >= ? GROUP BY status_by", (_dt_to_str(since),))}

    def sending_since(self, server: str, field: str, since: datetime) -> set[str]:
        """The hosts (or other keys of the message volume) counted with messages since then."""
        return {str(r[0]) for r in self.conn.execute(
            "SELECT DISTINCT key FROM sec_volumes WHERE server = ? AND field = ? AND hour >= ? AND rate > 0",
            (server, field, _dt_to_str(since)))}

    def set_security_outcome(self, incident_id: int, outcome: dict) -> bool:
        """metrics.outcome found after the run (security/campaign.py); the worst one is kept, with the
        time this look-up covered."""
        from glogarch.security.outcome import merge_lookup
        with self._lock:
            try:
                row = self.conn.execute("SELECT metrics FROM sec_incidents WHERE id = ?", (incident_id,)).fetchone()
                if not row:
                    return False
                m = self._metrics(row["metrics"])
                m["outcome"] = merge_lookup(m.get("outcome"), outcome)
                self.conn.execute("UPDATE sec_incidents SET metrics = ? WHERE id = ?", (json.dumps(m), incident_id))
                self.conn.commit()
                return True
            except Exception:
                self._rollback_safely()
                raise

    def list_security_incidents(self, *, server: str | None = None, status: str | None = None,
                                severity: str | None = None, detector: str | None = None,
                                limit: int = 100, offset: int = 0, q: str = "",
                                since: str | None = None, sort: str = "",
                                order: str = "desc", ai: str = "") -> tuple[list[dict], int]:
        """`q`: text in the entity, the detection or a Sigma rule's title (case-insensitive for
        ASCII, % and _ literal); `since`: last seen at or after this stored timestamp;
        `status` "auto": closed by itself (security/settle.py);
        `ai`: the AI's newest verdict, or "none" = not analysed yet;
        `sort`: a key of INCIDENT_SORT (else last seen), so the whole list is sorted before paging."""
        import json as _json
        where, args = [], []
        if status == "auto":
            status = "closed"
            where.append("status_by = 'auto' AND close_reason != ''")
        for col, val in (("server", server), ("status", status), ("severity", severity),
                         ("detector", detector)):
            if val:
                where.append(f"{col} = ?")
                args.append(val)
        q = (q or "").strip()[:200]
        if q:
            like = "%" + q.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_") + "%"
            where.append("(entity LIKE ? ESCAPE '\\' OR detector LIKE ? ESCAPE '\\' OR metrics LIKE ? ESCAPE '\\')")
            args += [like, like, like]
        if since:
            where.append("last_seen >= ?")
            args.append(since)
        if ai == "none":
            where.append("id NOT IN (SELECT incident_id FROM sec_ai_analyses WHERE verdict IS NOT NULL)")
        elif ai:
            # the newest successful analysis decides, as in latest_security_verdicts
            where.append("(SELECT a.verdict FROM sec_ai_analyses a WHERE a.incident_id = sec_incidents.id "
                         "AND a.verdict IS NOT NULL ORDER BY a.id DESC LIMIT 1) = ?")
            args.append(ai)
        w = (" WHERE " + " AND ".join(where)) if where else ""
        total = self.conn.execute(f"SELECT COUNT(*) FROM sec_incidents{w}", args).fetchone()[0]  # nosec B608 - fixed column names, bound values
        rows = self.conn.execute(
            f"SELECT * FROM sec_incidents{w} ORDER BY {_order_by(INCIDENT_SORT, sort, order)}last_seen DESC, id DESC LIMIT ? OFFSET ?",  # nosec B608 - fixed column names, sort from a fixed map, bound values
            (*args, int(limit), int(offset))).fetchall()
        out = []
        for r in rows:
            d = dict(r)
            d["metrics"] = _json.loads(d.get("metrics") or "{}")
            out.append(d)
        return out, total

    def security_incident_detectors(self) -> list[dict]:
        """Every detection that has incidents, with a Sigma rule's title, for the filter."""
        import json as _json

        from glogarch.security.detectors import rule_title
        out = []
        for det, n, m in self.conn.execute(
                "SELECT detector, COUNT(*), MAX(metrics) FROM sec_incidents GROUP BY detector ORDER BY COUNT(*) DESC"):
            title = ""
            try:
                title = rule_title(str(det), _json.loads(m or "{}") or {}, prefix=False)
            except ValueError:
                title = ""
            out.append({"detector": det, "count": n, "title": title})
        return out

    def get_security_incident(self, incident_id: int) -> dict | None:
        import json as _json
        r = self.conn.execute("SELECT * FROM sec_incidents WHERE id = ?", (incident_id,)).fetchone()
        if not r:
            return None
        d = dict(r)
        d["metrics"] = _json.loads(d.get("metrics") or "{}")
        return d

    def security_counts(self, since: datetime) -> dict:
        rows = self.conn.execute(
            """SELECT severity, status, COUNT(*) AS n FROM sec_incidents
               WHERE last_seen >= ? GROUP BY severity, status""", (_dt_to_str(since),)).fetchall()
        return {f"{r['severity']}:{r['status']}": r["n"] for r in rows}

    def start_security_run(self, server: str, window_from: datetime, window_to: datetime) -> int:
        with self._lock:
            try:
                cur = self.conn.execute(
                    """INSERT INTO sec_runs (server, started_at, window_from, window_to, status)
                       VALUES (?, ?, ?, ?, 'running')""",
                    (server, _dt_to_str(datetime.utcnow()), _dt_to_str(window_from),
                     _dt_to_str(window_to)))
                self.conn.commit()
                return cur.lastrowid  # type: ignore[return-value]
            except Exception:
                self._rollback_safely()
                raise

    def finish_security_run(self, run_id: int, *, status: str, queries: int = 0, findings: int = 0,
                            opened: int = 0, coverage: list | None = None,
                            errors: list | None = None, note: str | None = None) -> None:
        import json as _json
        from glogarch.utils.sanitize import sanitize
        with self._lock:
            try:
                self.conn.execute(
                    """UPDATE sec_runs SET finished_at = ?, status = ?, queries = ?, findings = ?,
                       opened = ?, coverage = ?, errors = ?, note = ? WHERE id = ?""",
                    (_dt_to_str(datetime.utcnow()), status, queries, findings, opened,
                     _json.dumps(coverage or []),
                     _json.dumps([sanitize(str(e)) for e in (errors or [])]),
                     sanitize(note) if note else None, run_id))
                self.conn.commit()
            except Exception:
                self._rollback_safely()
                raise

    FAST_RUN_DAYS = 3

    def add_fast_run(self, row: dict) -> None:
        from glogarch.utils.sanitize import sanitize
        with self._lock:
            try:
                self.conn.execute(
                    "INSERT INTO sec_fast_runs (server, started_at, status, ms, queries, findings, opened, note) "
                    "VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                    (row["server"], _dt_to_str(row["started_at"]), row["status"], int(row.get("ms") or 0),
                     int(row.get("queries") or 0), int(row.get("findings") or 0), int(row.get("opened") or 0),
                     sanitize(str(row.get("note") or ""))[:500]))
                self.conn.execute("DELETE FROM sec_fast_runs WHERE started_at < ?",
                                  (_dt_to_str(row["started_at"] - timedelta(days=self.FAST_RUN_DAYS)),))
                self.conn.commit()
            except Exception:
                self._rollback_safely()
                raise

    def fast_run_stats(self, since: datetime) -> dict:
        """The newest quick check, and how many of each result since `since`."""
        r = self.conn.execute("SELECT * FROM sec_fast_runs ORDER BY id DESC LIMIT 1").fetchone()
        rows = self.conn.execute("SELECT status, COUNT(*) AS n, SUM(opened) AS opened, MAX(ms) AS ms FROM sec_fast_runs "
                                 "WHERE started_at >= ? GROUP BY status", (_dt_to_str(since),)).fetchall()
        return {"last": dict(r) if r else None, "by_status": {x["status"]: x["n"] for x in rows},
                "opened": sum(int(x["opened"] or 0) for x in rows), "max_ms": max((int(x["ms"] or 0) for x in rows), default=0)}

    def list_security_runs(self, server: str | None = None, limit: int = 20) -> list[dict]:
        import json as _json
        if server:
            rows = self.conn.execute(
                "SELECT * FROM sec_runs WHERE server = ? ORDER BY id DESC LIMIT ?",
                (server, limit)).fetchall()
        else:
            rows = self.conn.execute("SELECT * FROM sec_runs ORDER BY id DESC LIMIT ?",
                                     (limit,)).fetchall()
        out = []
        for r in rows:
            d = dict(r)
            d["coverage"] = _json.loads(d.get("coverage") or "[]")
            d["errors"] = _json.loads(d.get("errors") or "[]")
            out.append(d)
        return out

    def first_security_run_at(self) -> str | None:
        r = self.conn.execute("SELECT MIN(started_at) FROM sec_runs").fetchone()
        return r[0] if r else None

    def prune_security(self, incident_days: int, run_days: int = 30, seen_days: int = 400,
                       volume_days: int = 16) -> int:
        now = datetime.utcnow()
        with self._lock:
            try:
                # an incident in a case is evidence of that investigation: kept (added 1.24)
                n = self.conn.execute("DELETE FROM sec_incidents WHERE last_seen < ? AND id NOT IN "
                                      "(SELECT incident_id FROM sec_case_incidents)",
                                      (_dt_to_str(now - timedelta(days=incident_days)),)).rowcount
                self.conn.execute("DELETE FROM sec_ai_analyses WHERE incident_id NOT IN "
                                  "(SELECT id FROM sec_incidents)")
                self.conn.execute("DELETE FROM sec_runs WHERE started_at < ?",
                                  (_dt_to_str(now - timedelta(days=run_days)),))
                self.conn.execute("DELETE FROM sec_seen WHERE last_seen < ?",
                                  (_dt_to_str(now - timedelta(days=seen_days)),))
                self.conn.execute("DELETE FROM sec_observed WHERE last_seen < ?",
                                  (_dt_to_str(now - timedelta(days=min(incident_days, 90))),))
                # a rule reads at most two windows (2 days) and one catch-up day back
                self.conn.execute("DELETE FROM sec_corr_state WHERE updated_at < ?",
                                  (_dt_to_str(now - timedelta(days=7)),))
                self.conn.execute("DELETE FROM sec_pairs WHERE last_seen < ?",
                                  (_dt_to_str(now - timedelta(days=seen_days)),))
                # networks the site contacts (1.71): many, and known for 30 days only (beacon.MEMORY_DAYS)
                self.conn.execute("DELETE FROM sec_baseline_pairs WHERE kind = 'contact' AND a <> '' AND last_seen < ?",
                                  (_dt_to_str(datetime.utcnow() - timedelta(days=31)),))
                self.conn.execute("DELETE FROM sec_baseline_pairs WHERE last_seen < ?",
                                  (_dt_to_str(now - timedelta(days=seen_days)),))
                self.conn.execute("DELETE FROM sec_account_days WHERE day < ?",
                                  ((now - timedelta(days=self.ACCOUNT_DAYS)).strftime("%Y-%m-%d"),))
                self.conn.execute("DELETE FROM sec_volumes WHERE hour < ?",
                                  (_dt_to_str(now - timedelta(days=volume_days)),))
                # a host that was removed is never reported as solved
                self.conn.execute("DELETE FROM sec_host_vulns WHERE last_seen < ?",
                                  (_dt_to_str(now - timedelta(days=self.VULN_DAYS)),))
                self.conn.execute("DELETE FROM sec_risk_daily WHERE day < ?",
                                  ((now - timedelta(days=self.RISK_DAILY_DAYS)).strftime("%Y-%m-%d"),))
                # a block that ended, or a proposal nobody answered, stays as long as the incidents do
                old = _dt_to_str(now - timedelta(days=incident_days))
                self.conn.execute("DELETE FROM sec_blocks WHERE COALESCE(closed_at, expires_at, created_at) < ?", (old,))
                self.conn.execute("DELETE FROM sec_block_reads WHERE last_at < ?", (old,))
                # an expired suppression stays listed for 90 days, then goes
                self.conn.execute("DELETE FROM sec_suppressions WHERE expires_at IS NOT NULL AND expires_at < ?",
                                  (_dt_to_str(now - timedelta(days=90)),))
                self.conn.commit()
                return n
            except Exception:
                self._rollback_safely()
                raise

    # --- login pairs (1.29) -------------------------------------------------------

    def pair_history(self, server: str, accounts: list[str]) -> tuple[dict, dict]:
        """({(account, source): last_seen}, {account: first_seen}) for the given accounts."""
        known, first = {}, {}
        for i in range(0, len(accounts), 500):
            chunk = accounts[i:i + 500]
            marks = ",".join("?" * len(chunk))
            for r in self.conn.execute(f"SELECT account, source, first_seen, last_seen FROM sec_pairs "  # nosec B608 - placeholders only
                                       f"WHERE server = ? AND account IN ({marks})", (server, *chunk)):
                known[(r[0], r[1])] = r[3]
                if r[0] not in first or r[2] < first[r[0]]:
                    first[r[0]] = r[2]
        return known, first

    def account_sources(self, server: str, account: str) -> list[tuple[str, str, str]]:
        """(source, first_seen, last_seen) of every successful login of one account."""
        return [tuple(r) for r in self.conn.execute(
            "SELECT source, first_seen, last_seen FROM sec_pairs WHERE server = ? AND account = ?", (server, account))]

    def record_pairs(self, server: str, pairs: list[tuple[str, str]], when: datetime) -> None:
        now = _dt_to_str(when)
        with self._lock:
            try:
                self.conn.executemany(
                    "INSERT INTO sec_pairs (server, account, source, first_seen, last_seen) VALUES (?, ?, ?, ?, ?) "
                    "ON CONFLICT (server, account, source) DO UPDATE SET last_seen = excluded.last_seen",
                    [(server, a, b, now, now) for a, b in pairs])
                self.conn.commit()
            except Exception:
                self._rollback_safely()
                raise

    # --- behaviour baselines (1.52) -------------------------------------------------

    ACCOUNT_DAYS = 40

    def baseline_history(self, server: str, kind: str, keys: list[str]) -> tuple[dict, dict]:
        """({(a, b): (first_seen, last_seen)}, {a: first_seen}) for the given `a` values."""
        known: dict[tuple[str, str], tuple[datetime, datetime]] = {}
        first: dict[str, datetime] = {}
        for i in range(0, len(keys), 500):
            chunk = keys[i:i + 500]
            marks = ",".join("?" * len(chunk))
            for a, b, f, s in self.conn.execute(
                    f"SELECT a, b, first_seen, last_seen FROM sec_baseline_pairs "  # nosec B608 - placeholders only
                    f"WHERE server = ? AND kind = ? AND a IN ({marks})", (server, kind, *chunk)):
                fd, sd = _str_to_dt(f), _str_to_dt(s)
                known[(a, b)] = (fd, sd)
                if a not in first or fd < first[a]:
                    first[a] = fd
        return known, first

    def baseline_first_b(self, server: str, kind: str, values: list[str]) -> dict[str, datetime]:
        """{b: when anyone was first seen with it}."""
        out: dict[str, datetime] = {}
        for i in range(0, len(values), 500):
            chunk = values[i:i + 500]
            marks = ",".join("?" * len(chunk))
            for b, f in self.conn.execute(
                    f"SELECT b, MIN(first_seen) FROM sec_baseline_pairs "  # nosec B608 - placeholders only
                    f"WHERE server = ? AND kind = ? AND b IN ({marks}) GROUP BY b", (server, kind, *chunk)):
                out[b] = _str_to_dt(f)
        return out

    def record_baseline(self, server: str, kind: str, pairs: list[tuple[str, str]], when: datetime) -> None:
        now = _dt_to_str(when)
        with self._lock:
            try:
                self.conn.executemany(
                    "INSERT INTO sec_baseline_pairs (server, kind, a, b, first_seen, last_seen) "
                    "VALUES (?, ?, ?, ?, ?, ?) "
                    "ON CONFLICT (server, kind, a, b) DO UPDATE SET last_seen = excluded.last_seen",
                    [(server, kind, a, b, now, now) for a, b in pairs])
                self.conn.commit()
            except Exception:
                self._rollback_safely()
                raise

    def reset_baseline(self, server: str, kind: str, a: str, b: str, when: datetime) -> None:
        """Start the history of one pair again (both dates = `when`)."""
        now = _dt_to_str(when)
        with self._lock:
            try:
                self.conn.execute(
                    "INSERT INTO sec_baseline_pairs (server, kind, a, b, first_seen, last_seen) "
                    "VALUES (?, ?, ?, ?, ?, ?) ON CONFLICT (server, kind, a, b) DO UPDATE "
                    "SET first_seen = excluded.first_seen, last_seen = excluded.last_seen",
                    (server, kind, a, b, now, now))
                self.conn.commit()
            except Exception:
                self._rollback_safely()
                raise

    def account_days(self, server: str, accounts: list[str], since: datetime) -> dict[str, dict[str, int]]:
        """{account: {local day: hour bits}} since a local day."""
        out: dict[str, dict[str, int]] = {}
        for i in range(0, len(accounts), 500):
            chunk = accounts[i:i + 500]
            marks = ",".join("?" * len(chunk))
            for a, d, h in self.conn.execute(
                    f"SELECT account, day, hours FROM sec_account_days "  # nosec B608 - placeholders only
                    f"WHERE server = ? AND day >= ? AND account IN ({marks})",
                    (server, since.strftime("%Y-%m-%d"), *chunk)):
                out.setdefault(a, {})[d] = h
        return out

    def account_observed_days(self, server: str, since: datetime) -> int:
        """Days since a local day on which any login was read."""
        return self.conn.execute("SELECT COUNT(DISTINCT day) FROM sec_account_days WHERE server = ? AND day >= ?",
                                 (server, since.strftime("%Y-%m-%d"))).fetchone()[0]

    def account_weekend_days(self, server: str, since: datetime) -> int:
        """Of those days, how many were a Saturday or Sunday."""
        return self.conn.execute(
            "SELECT COUNT(DISTINCT day) FROM sec_account_days WHERE server = ? AND day >= ? "
            "AND strftime('%w', day) IN ('0', '6')", (server, since.strftime("%Y-%m-%d"))).fetchone()[0]

    def record_account_hours(self, server: str, accounts: list[str], hours: list[tuple[str, int]]) -> None:
        bits: dict[str, int] = {}
        for day, h in hours:
            bits[day] = bits.get(day, 0) | 1 << h
        with self._lock:
            try:
                self.conn.executemany(
                    "INSERT INTO sec_account_days (server, account, day, hours) VALUES (?, ?, ?, ?) "
                    "ON CONFLICT (server, account, day) DO UPDATE SET hours = hours | excluded.hours",
                    [(server, a, d, m) for a in accounts for d, m in bits.items()])
                self.conn.commit()
            except Exception:
                self._rollback_safely()
                raise

    VULN_DAYS = 365

    def vuln_state(self, server: str) -> dict | None:
        r = self.conn.execute("SELECT cursor, since, behind, read_at FROM sec_vuln_state WHERE server = ?",
                              (server,)).fetchone()
        return dict(r) if r else None

    def apply_vulns(self, server: str, steps: list[dict], *, cursor: str, behind: bool, since: str, now: datetime) -> None:
        """Vulnerability events in order (vulns.changes) and how far they were read, in one transaction."""
        with self._lock:
            try:
                for s in steps:
                    at = _dt_to_str(s["at"])
                    if s["gone"]:
                        # an event without a package name solves the CVE on that host
                        self.conn.execute("DELETE FROM sec_host_vulns WHERE server = ? AND host = ? AND cve = ? "
                                          "AND (package = ? OR ? = '')",
                                          (server, s["host"], s["cve"], s["package"], s["package"]))
                        continue
                    self.conn.execute(
                        "INSERT INTO sec_host_vulns (server, host, ip, cve, package, severity, first_seen, last_seen) "
                        "VALUES (?, ?, ?, ?, ?, ?, ?, ?) ON CONFLICT(server, host, cve, package) DO UPDATE SET "
                        "ip = CASE WHEN excluded.ip != '' THEN excluded.ip ELSE ip END, severity = excluded.severity, "
                        "last_seen = MAX(last_seen, excluded.last_seen)",
                        (server, s["host"], s["ip"], s["cve"], s["package"], s["severity"], at, at))
                self.conn.execute("INSERT OR REPLACE INTO sec_vuln_state (server, cursor, since, behind, read_at) "
                                  "VALUES (?, ?, ?, ?, ?)", (server, cursor, since, int(behind), _dt_to_str(now)))
                self.conn.commit()
            except Exception:
                self._rollback_safely()
                raise

    def vuln_hosts(self, server: str) -> list[dict]:
        """[{host, ip, critical, high}]: different CVEs, whatever number of packages they are in."""
        rows = self.conn.execute(
            "SELECT host, MAX(ip) AS ip, COUNT(DISTINCT CASE WHEN severity = 'critical' THEN cve END) AS critical, "
            "COUNT(DISTINCT CASE WHEN severity = 'high' THEN cve END) AS high FROM sec_host_vulns "
            "WHERE server = ? GROUP BY host", (server,)).fetchall()
        return [dict(r) for r in rows]

    def host_vuln_list(self, server: str, host: str, limit: int = 50) -> list[dict]:
        rows = self.conn.execute(
            "SELECT cve, severity, GROUP_CONCAT(DISTINCT package) AS packages, MIN(first_seen) AS first_seen "
            "FROM sec_host_vulns WHERE server = ? AND host = ? GROUP BY cve, severity "
            "ORDER BY severity, first_seen DESC LIMIT ?", (server, host, limit)).fetchall()
        return [dict(r) for r in rows]

    def save_blind_check(self, server: str, by: str, result: dict) -> None:
        with self._lock:
            try:
                self.conn.execute("INSERT OR REPLACE INTO sec_blind_checks (server, ran_by, ran_at, result) "
                                  "VALUES (?, ?, ?, ?)",
                                  (server, by, _dt_to_str(datetime.utcnow()), json.dumps(result, ensure_ascii=False)))
                self.conn.commit()
            except Exception:
                self._rollback_safely()
                raise

    def get_blind_check(self, server: str) -> dict | None:
        r = self.conn.execute("SELECT * FROM sec_blind_checks WHERE server = ?", (server,)).fetchone()
        return {**dict(r), "result": json.loads(r["result"])} if r else None

    KEEP_RETRO = 20

    def save_retro(self, mode: str, by: str, asked: str, result: dict) -> int:
        with self._lock:
            try:
                cur = self.conn.execute(
                    "INSERT INTO sec_retro (mode, ran_by, ran_at, asked, found, result) VALUES (?, ?, ?, ?, ?, ?)",
                    (mode, by, _dt_to_str(datetime.utcnow()), asked, len(result["values"]),
                     json.dumps(result, ensure_ascii=False)))
                # per kind: twenty questions of a person must not push out the last list check, which
                # remembers what was already reported
                self.conn.execute("DELETE FROM sec_retro WHERE mode = ? AND id NOT IN "
                                  "(SELECT id FROM sec_retro WHERE mode = ? ORDER BY id DESC LIMIT ?)",
                                  (mode, mode, self.KEEP_RETRO))
                self.conn.commit()
                return cur.lastrowid
            except Exception:
                self._rollback_safely()
                raise

    def list_retro(self) -> list[dict]:
        return [dict(r) for r in self.conn.execute(
            "SELECT id, mode, ran_by, ran_at, asked, found FROM sec_retro ORDER BY id DESC")]

    def get_retro(self, rid: int) -> dict | None:
        r = self.conn.execute("SELECT * FROM sec_retro WHERE id = ?", (rid,)).fetchone()
        return {**dict(r), "result": json.loads(r["result"])} if r else None

    def last_retro(self, mode: str) -> dict | None:
        r = self.conn.execute("SELECT id FROM sec_retro WHERE mode = ? ORDER BY id DESC LIMIT 1", (mode,)).fetchone()
        return self.get_retro(r["id"]) if r else None

    KEEP_HUNTS = 90

    # --- block list (added 1.56) ---------------------------------------------------------
    KEEP_BLOCK_READERS = 50

    def add_block(self, row: dict, max_active: int = 0) -> int | None:
        """A proposal or an approved entry. None when an active entry is refused: the address is on the
        list already, or the list is full (checked under the lock)."""
        now = _dt_to_str(row["created_at"])
        by = "" if row["origin"] == "auto" else row["created_by"]       # nobody approved an automatic one
        with self._lock:
            try:
                if row["status"] == "active" and not self._block_room(row["value"], now, max_active):
                    return None
                active = row["status"] == "active"
                cur = self.conn.execute(
                    "INSERT INTO sec_blocks (value, status, origin, reason, incident_id, created_at, created_by, "
                    "approved_at, approved_by, expires_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                    (row["value"], row["status"], row["origin"], row["reason"], row.get("incident_id"), now,
                     row["created_by"], now if active else None, by if active else "",
                     _dt_to_str(row["expires_at"]) if row.get("expires_at") else None))
                if active:      # decided: an open proposal for the same address is answered with it
                    self.conn.execute("UPDATE sec_blocks SET status = 'merged', closed_at = ?, closed_by = ? "
                                      "WHERE status = 'proposed' AND value = ?", (now, by, row["value"]))
                self.conn.commit()
                return cur.lastrowid
            except Exception:
                self._rollback_safely()
                raise

    def _block_room(self, value: str, now: str, max_active: int) -> bool:
        have = self.conn.execute("SELECT COUNT(*), COALESCE(SUM(value = ?), 0) FROM sec_blocks "
                                 "WHERE status = 'active' AND expires_at > ?", (value, now)).fetchone()
        return not have[1] and (not max_active or have[0] < max_active)

    def get_block(self, bid: int) -> dict | None:
        r = self.conn.execute("SELECT * FROM sec_blocks WHERE id = ?", (int(bid),)).fetchone()
        return dict(r) if r else None

    def list_blocks(self, status: str = "", limit: int = 5000) -> list[dict]:
        w, a = (" WHERE status = ?", (status,)) if status else ("", ())
        return [dict(r) for r in self.conn.execute(
            f"SELECT * FROM sec_blocks{w} ORDER BY id DESC LIMIT ?", (*a, int(limit)))]  # nosec B608 - fixed text, bound values

    def active_blocks(self, now: datetime) -> list[dict]:
        return [dict(r) for r in self.conn.execute(
            "SELECT * FROM sec_blocks WHERE status = 'active' AND expires_at > ? ORDER BY expires_at", (_dt_to_str(now),))]

    def block_known(self, value: str, now: datetime, proposed_since: datetime, closed_since: datetime) -> bool:
        """Whether this address is blocked, proposed and waiting, or was turned down or released by a person lately."""
        return self.conn.execute(
            "SELECT 1 FROM sec_blocks WHERE value = ? AND ((status = 'active' AND expires_at > ?) OR "
            "(status = 'proposed' AND created_at > ?) OR (status IN ('rejected', 'released') AND closed_at > ?)) LIMIT 1",
            (value, _dt_to_str(now), _dt_to_str(proposed_since), _dt_to_str(closed_since))).fetchone() is not None

    def block_answered(self, value: str, now: datetime, closed_since: datetime, observed: bool = False) -> bool:
        """Whether this address is blocked (`observed`: or noted as one that would be), or a person turned it
        down or released it lately. Unlike block_known, a proposal nobody answered yet does not count."""
        states = "('active', 'observed')" if observed else "('active')"
        return self.conn.execute(
            f"SELECT 1 FROM sec_blocks WHERE value = ? AND ((status IN {states} AND expires_at > ?) OR "  # nosec B608 - one of two fixed texts
            "(status IN ('rejected', 'released') AND closed_at > ?)) LIMIT 1",
            (value, _dt_to_str(now), _dt_to_str(closed_since))).fetchone() is not None

    def auto_blocks(self, since: datetime, value: str = "", status: str = "") -> list[dict]:
        """The entries made without a person since `since`, newest first."""
        return [dict(r) for r in self.conn.execute(
            "SELECT * FROM sec_blocks WHERE origin = 'auto' AND created_at >= ? AND (? = '' OR value = ?) "
            "AND (? = '' OR status = ?) ORDER BY id DESC LIMIT 1000", (_dt_to_str(since), value, value, status, status))]

    def signed_in_from(self, since: datetime) -> list[str]:
        """Addresses people signed in to jt-glogarch from."""
        return [r[0] for r in self.conn.execute(
            "SELECT DISTINCT ip_address FROM audit_log WHERE timestamp >= ? AND action = 'login_success' "
            "AND COALESCE(ip_address, '') != '' LIMIT 2000", (_dt_to_str(since),))]

    def approve_block(self, bid: int, by: str, now: datetime, expires: datetime, proposed_since: datetime,
                      max_active: int = 0) -> bool:
        with self._lock:
            try:
                r = self.conn.execute("SELECT value FROM sec_blocks WHERE id = ? AND status = 'proposed' AND created_at > ?",
                                      (int(bid), _dt_to_str(proposed_since))).fetchone()
                if r is None or not self._block_room(r["value"], _dt_to_str(now), max_active):
                    return False
                self.conn.execute("UPDATE sec_blocks SET status = 'active', approved_at = ?, approved_by = ?, "
                                  "expires_at = ? WHERE id = ?", (_dt_to_str(now), by, _dt_to_str(expires), int(bid)))
                self.conn.commit()
                return True
            except Exception:
                self._rollback_safely()
                raise

    def close_block(self, bid: int, by: str, now: datetime, reason: str = "") -> str:
        """A proposal is rejected, an entry on the list released; "" when it had ended already."""
        with self._lock:
            try:
                for was, to in (("proposed", "rejected"), ("active", "released")):
                    if self.conn.execute("UPDATE sec_blocks SET status = ?, closed_at = ?, closed_by = ?, close_reason = ? "
                                         "WHERE id = ? AND status = ? AND (status = 'proposed' OR expires_at > ?)",
                                         (to, _dt_to_str(now), by, reason, int(bid), was, _dt_to_str(now))).rowcount:
                        self.conn.commit()
                        return to
                return ""
            except Exception:
                self._rollback_safely()
                raise

    def move_block_end(self, bid: int, now: datetime, expires: datetime) -> bool:
        with self._lock:
            try:
                n = self.conn.execute("UPDATE sec_blocks SET expires_at = ? WHERE id = ? AND status = 'active' "
                                      "AND expires_at > ?", (_dt_to_str(expires), int(bid), _dt_to_str(now))).rowcount
                self.conn.commit()
                return n > 0
            except Exception:
                self._rollback_safely()
                raise

    def note_block_read(self, ip: str, reads: int, entries: int, now: datetime) -> None:
        with self._lock:
            try:
                at = _dt_to_str(now)
                self.conn.execute(
                    "INSERT INTO sec_block_reads (ip, first_at, last_at, reads, entries) VALUES (?, ?, ?, ?, ?) "
                    "ON CONFLICT(ip) DO UPDATE SET last_at = excluded.last_at, reads = reads + excluded.reads, "
                    "entries = excluded.entries", (ip, at, at, reads, entries))
                self.conn.execute("DELETE FROM sec_block_reads WHERE ip NOT IN (SELECT ip FROM sec_block_reads "
                                  "ORDER BY last_at DESC LIMIT ?)", (self.KEEP_BLOCK_READERS,))
                self.conn.commit()
            except Exception:
                self._rollback_safely()
                raise

    def block_reads(self) -> list[dict]:
        return [dict(r) for r in self.conn.execute("SELECT * FROM sec_block_reads ORDER BY last_at DESC")]

    def add_hunt(self, row: dict, result: dict) -> int:
        with self._lock:
            try:
                cur = self.conn.execute(
                    "INSERT INTO sec_hunts (server, ran_by, ran_at, trigger, status, model, tokens, elapsed_ms, error, "
                    "leads, findings, result) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                    (row["server"], row["ran_by"], _dt_to_str(row["ran_at"]), row["trigger"], row["status"], row["model"],
                     row["tokens"], row["elapsed_ms"], row["error"], len(result["leads"]), len(result["findings"]),
                     json.dumps(result, ensure_ascii=False)))
                self.conn.execute("DELETE FROM sec_hunts WHERE id NOT IN "
                                  "(SELECT id FROM sec_hunts ORDER BY id DESC LIMIT ?)", (self.KEEP_HUNTS,))
                self.conn.commit()
                return cur.lastrowid
            except Exception:
                self._rollback_safely()
                raise

    def list_hunts(self, limit: int = 30) -> list[dict]:
        rows = self.conn.execute(
            "SELECT id, server, ran_by, ran_at, trigger, status, model, tokens, elapsed_ms, error, leads, findings, marks "
            "FROM sec_hunts ORDER BY id DESC LIMIT ?", (int(limit),))
        return [{**dict(r), "marked": len(json.loads(r["marks"] or "{}"))} for r in rows]

    def get_hunt(self, hid: int) -> dict | None:
        r = self.conn.execute("SELECT * FROM sec_hunts WHERE id = ?", (int(hid),)).fetchone()
        return {**dict(r), "result": json.loads(r["result"]), "marks": json.loads(r["marks"] or "{}")} if r else None

    def mark_hunt(self, hid: int, n: int, mark: dict | None) -> bool:
        """A person's answer to finding `n`; None takes it back."""
        with self._lock:
            h = self.get_hunt(hid)
            if h is None or not 0 <= n < len(h["result"]["findings"]):
                return False
            h["marks"].pop(str(n), None)
            if mark:
                h["marks"][str(n)] = mark
            try:
                self.conn.execute("UPDATE sec_hunts SET marks = ? WHERE id = ?",
                                  (json.dumps(h["marks"], ensure_ascii=False), int(hid)))
                self.conn.commit()
                return True
            except Exception:
                self._rollback_safely()
                raise

    def hunt_marks(self, since: datetime) -> list[dict]:
        """People's answers since then, newest first: {subject, title, said, note, day}."""
        out = []
        for r in self.conn.execute("SELECT ran_at, result, marks FROM sec_hunts WHERE ran_at >= ? AND marks != '{}' "
                                   "ORDER BY id DESC", (_dt_to_str(since),)):
            fs = json.loads(r["result"])["findings"]
            for n, m in json.loads(r["marks"]).items():
                f = fs[int(n)]
                out.append({"subject": f["subject"], "title": f["title"], "said": m["mark"], "note": m.get("note", ""),
                            "day": str(r["ran_at"])[:10]})
        return out

    def rule_last_hits(self) -> dict[str, str]:
        """{"sigma:3" / "corr:1": when it last matched}, from its incidents and its observed matches."""
        out: dict[str, str] = {}
        for table in ("sec_incidents", "sec_observed"):
            for det, last in self.conn.execute(
                    f"SELECT detector, MAX(last_seen) FROM {table} "  # nosec B608 - fixed names
                    "WHERE detector LIKE 'sigma:%' OR detector LIKE 'corr:%' GROUP BY detector"):
                out[det] = max(out.get(det, ""), last or "")
        return out

    def rule_upkeep(self, since: datetime) -> dict[str, dict]:
        """{detector: incidents opened or seen since `since`, how many are open, how many a person judged and
        how many of those they called harmless, the entries that ignore it, when it last matched}."""
        s = _dt_to_str(since)
        out: dict[str, dict] = {}

        def row(d):
            return out.setdefault(d, {"incidents": 0, "open": 0, "judged": 0, "harmless": 0, "ignored": 0,
                                      "observed": 0, "last_hit": ""})
        for d, n, op in self.conn.execute(
                "SELECT detector, COUNT(*), SUM(status = 'open') FROM sec_incidents WHERE last_seen >= ? GROUP BY detector", (s,)):
            row(d).update(incidents=n, open=op or 0)
        # one judgement per incident: the newest analysis a person answered
        for d, n, ok in self.conn.execute(
                "SELECT i.detector, COUNT(*), SUM(CASE a.feedback WHEN 'wrong' THEN a.feedback_verdict ELSE a.verdict END = 'benign') "
                "FROM sec_ai_analyses a JOIN sec_incidents i ON i.id = a.incident_id WHERE i.last_seen >= ? AND a.id IN "
                "(SELECT MAX(id) FROM sec_ai_analyses WHERE feedback IN ('right', 'wrong') GROUP BY incident_id) "
                "GROUP BY i.detector", (s,)):
            row(d).update(judged=n, harmless=ok or 0)
        for d, n in self.conn.execute("SELECT detector, COUNT(*) FROM sec_suppressions GROUP BY detector"):
            row(d)["ignored"] = n
        for d, n in self.conn.execute("SELECT detector, COUNT(*) FROM sec_observed WHERE last_seen >= ? GROUP BY detector", (s,)):
            row(d)["observed"] = n
        for table in ("sec_incidents", "sec_observed"):
            for d, last in self.conn.execute(
                    f"SELECT detector, MAX(last_seen) FROM {table} GROUP BY detector"):  # nosec B608 - fixed names
                x = row(d)
                x["last_hit"] = max(x["last_hit"], last or "")
        return out

    # --- message volume history (1.30) --------------------------------------------

    def volume_history(self, server: str, field: str, keys: list[str],
                       since: datetime) -> tuple[dict, set, dict]:
        """({key: {hour: rate}}, {hours with any row for this field}, {key: first hour})
        since `since`, for the given keys."""
        lo = _dt_to_str(since)
        samples: dict[str, dict[str, float]] = {}
        first: dict[str, str] = {}
        for i in range(0, len(keys), 500):
            chunk = keys[i:i + 500]
            marks = ",".join("?" * len(chunk))
            for k, h, r in self.conn.execute(
                    f"SELECT key, hour, rate FROM sec_volumes WHERE server = ? AND field = ? "  # nosec B608 - placeholders only
                    f"AND hour >= ? AND key IN ({marks})", (server, field, lo, *chunk)):
                samples.setdefault(k, {})[h] = r
                if k not in first or h < first[k]:
                    first[k] = h
        observed = {h for (h,) in self.conn.execute(
            "SELECT DISTINCT hour FROM sec_volumes WHERE server = ? AND field = ? AND hour >= ?",
            (server, field, lo))}
        return samples, observed, first

    def record_volumes(self, server: str, rows: list[tuple[str, str, float]], hour: datetime) -> None:
        h = _dt_to_str(hour)
        with self._lock:
            try:
                self.conn.executemany(
                    "INSERT INTO sec_volumes (server, field, key, hour, rate) VALUES (?, ?, ?, ?, ?) "
                    "ON CONFLICT (server, field, key, hour) DO UPDATE SET rate = excluded.rate",
                    [(server, f, k, h, float(r)) for f, k, r in rows])
                self.conn.commit()
            except Exception:
                self._rollback_safely()
                raise

    # --- suppressions (1.31) -----------------------------------------------------

    def list_suppressions(self) -> list[dict]:
        return [dict(r) for r in self.conn.execute(
            "SELECT * FROM sec_suppressions ORDER BY id DESC")]

    def add_suppression(self, *, server: str, detector: str, entity: str, reason: str,
                        username: str, expires_at: datetime | None, condition: str = "") -> tuple[int, bool]:
        """(id, created). The same server/detection/entity again replaces the
        reason, expiry and condition, and keeps the counters."""
        now = _dt_to_str(datetime.utcnow())
        exp = _dt_to_str(expires_at) if expires_at else None
        with self._lock:
            try:
                row = self.conn.execute("SELECT id FROM sec_suppressions WHERE server = ? AND detector = ? "
                                        "AND entity = ?", (server, detector, entity)).fetchone()
                if row:
                    self.conn.execute("UPDATE sec_suppressions SET reason = ?, expires_at = ?, created_by = ?, "
                                      "created_at = ?, condition = ? WHERE id = ?",
                                      (reason, exp, username, now, condition, row[0]))
                    self.conn.commit()
                    return row[0], False
                cur = self.conn.execute(
                    "INSERT INTO sec_suppressions (server, detector, entity, reason, created_by, created_at, "
                    "expires_at, condition) VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                    (server, detector, entity, reason, username, now, exp, condition))
                self.conn.commit()
                return cur.lastrowid, True
            except Exception:
                self._rollback_safely()
                raise

    def delete_suppression(self, sid: int) -> dict | None:
        with self._lock:
            try:
                row = self.conn.execute("SELECT * FROM sec_suppressions WHERE id = ?", (sid,)).fetchone()
                if not row:
                    return None
                self.conn.execute("DELETE FROM sec_suppressions WHERE id = ?", (sid,))
                self.conn.commit()
                return dict(row)
            except Exception:
                self._rollback_safely()
                raise

    def record_suppression_hits(self, hits: dict[int, int], when: datetime) -> None:
        if not hits:
            return
        w = _dt_to_str(when)
        with self._lock:
            try:
                self.conn.executemany("UPDATE sec_suppressions SET hits = hits + ?, last_hit_at = ? WHERE id = ?",
                                      [(n, w, sid) for sid, n in hits.items()])
                self.conn.commit()
            except Exception:
                self._rollback_safely()
                raise

    # --- threat-intel lists (1.28) ------------------------------------------------

    def _clear_ti_rows(self, feed: str) -> None:
        for sql in ("DELETE FROM sec_ti_entries WHERE feed = ?", "DELETE FROM sec_ti_refs WHERE feed = ?",
                    "DELETE FROM sec_ti_events WHERE feed = ?"):
            self.conn.execute(sql, (feed,))

    def clear_ti_feed(self, feed: str) -> None:
        """Forgets a feed: its entries and when it was read."""
        with self._lock:
            try:
                self._clear_ti_rows(feed)
                self.conn.execute("DELETE FROM sec_ti_feeds WHERE feed = ?", (feed,))
                self.conn.commit()
            except Exception:
                self._rollback_safely()
                raise

    def ti_events(self, feed: str, values: list[str]) -> list[dict]:
        """The events that name one of these values, newest first."""
        if not values:
            return []
        marks = ",".join("?" * len(values))
        rows = self.conn.execute(
            "SELECT DISTINCT e.event, e.title, e.date FROM sec_ti_refs r JOIN sec_ti_events e "
            f"ON e.feed = r.feed AND e.event = r.event WHERE r.feed = ? AND r.value IN ({marks}) "  # nosec B608 - placeholders only
            "ORDER BY CAST(e.event AS INTEGER) DESC", (feed, *values)).fetchall()
        return [{"id": r[0], "title": r[1], "date": r[2]} for r in rows]

    def replace_ti_feed(self, feed: str, entries: list[str], refs: dict[str, list[str]] | None = None,
                        events: dict[str, tuple[str, str]] | None = None) -> None:
        """`refs` = value -> event ids, `events` = event id -> (title, date): MISP only."""
        now = _dt_to_str(datetime.utcnow())
        with self._lock:
            try:
                self._clear_ti_rows(feed)
                self.conn.executemany("INSERT OR IGNORE INTO sec_ti_refs (feed, value, event) VALUES (?, ?, ?)",
                                      ((feed, v, e) for v, ids in (refs or {}).items() for e in ids))
                self.conn.executemany("INSERT OR IGNORE INTO sec_ti_events (feed, event, title, date) VALUES (?, ?, ?, ?)",
                                      ((feed, e, t, d) for e, (t, d) in (events or {}).items()))
                self.conn.executemany("INSERT OR IGNORE INTO sec_ti_entries (feed, value) VALUES (?, ?)",
                                      [(feed, v) for v in entries])
                self.conn.execute(
                    "INSERT INTO sec_ti_feeds (feed, refreshed_at, count, error, tried_at) VALUES (?, ?, ?, '', ?) "
                    "ON CONFLICT (feed) DO UPDATE SET refreshed_at = excluded.refreshed_at, count = excluded.count, "
                    "error = '', tried_at = excluded.tried_at", (feed, now, len(entries), now))
                self.conn.commit()
            except Exception:
                self._rollback_safely()
                raise

    def record_ti_error(self, feed: str, error: str) -> None:
        now = _dt_to_str(datetime.utcnow())
        with self._lock:
            try:
                self.conn.execute(
                    "INSERT INTO sec_ti_feeds (feed, error, tried_at) VALUES (?, ?, ?) "
                    "ON CONFLICT (feed) DO UPDATE SET error = excluded.error, tried_at = excluded.tried_at",
                    (feed, error[:500], now))
                self.conn.commit()
            except Exception:
                self._rollback_safely()
                raise

    def ti_status(self) -> dict[str, dict]:
        return {r["feed"]: dict(r) for r in self.conn.execute("SELECT * FROM sec_ti_feeds").fetchall()}

    def ti_entries(self, feeds: list[str]) -> dict[str, list[str]]:
        out: dict[str, list[str]] = {f: [] for f in feeds}
        if not feeds:
            return out
        marks = ",".join("?" * len(feeds))
        for r in self.conn.execute(f"SELECT feed, value FROM sec_ti_entries WHERE feed IN ({marks})", feeds):  # nosec B608 - placeholders only
            out[r[0]].append(r[1])
        return out

    # --- Sigma rules (1.27) -------------------------------------------------------

    SIGMA_FIELDS = ("title", "level", "tags", "yaml", "query", "error", "note", "group_by", "threshold", "enabled",
                    "sigma_id", "mode")

    @staticmethod
    def _sigma_row(r) -> dict:
        import json as _json
        d = dict(r)
        d["tags"] = _json.loads(d.get("tags") or "[]")
        d["enabled"] = bool(d["enabled"])
        return d

    def add_sigma_rule(self, data: dict, username: str) -> int:
        import json as _json
        now = _dt_to_str(datetime.utcnow())
        with self._lock:
            try:
                cur = self.conn.execute(
                    "INSERT INTO sec_sigma_rules (sigma_id, title, level, tags, yaml, query, error, group_by, threshold, "
                    "enabled, created_by, created_at, updated_at, origin, note) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, 0, ?, ?, ?, ?, ?)",
                    (data.get("sigma_id", ""), data["title"], data["level"], _json.dumps(data.get("tags") or []),
                     data["yaml"], data.get("query", ""), data.get("error", ""), data.get("group_by") or "source",
                     int(data.get("threshold") or 1), username, now, now, data.get("origin", ""), data.get("note", "")))
                self.conn.commit()
                return cur.lastrowid  # type: ignore[return-value]
            except Exception:
                self._rollback_safely()
                raise

    def update_sigma_rule(self, rule_id: int, changes: dict) -> bool:
        import json as _json
        sets, args = [], []
        for k in self.SIGMA_FIELDS:
            if k in changes:
                v = changes[k]
                if k == "tags":
                    v = _json.dumps(v or [])
                elif k == "enabled":
                    v = 1 if v else 0
                sets.append(f"{k} = ?")
                args.append(v)
        if not sets:
            return bool(self.get_sigma_rule(rule_id))
        sets.append("updated_at = ?")
        args.append(_dt_to_str(datetime.utcnow()))
        with self._lock:
            try:
                cur = self.conn.execute(f"UPDATE sec_sigma_rules SET {', '.join(sets)} WHERE id = ?",  # nosec B608 - names from SIGMA_FIELDS
                                        (*args, rule_id))
                self.conn.commit()
                return cur.rowcount > 0
            except Exception:
                self._rollback_safely()
                raise

    # --- Sigma rule library (added 1.33) ---

    LIBRARY_COLS = ("sigma_id", "path", "title", "status", "level", "author", "modified", "product",
                    "category", "service", "tags", "yaml", "query", "error", "note", "fields")

    @staticmethod
    def _library_row(r) -> dict:
        import json as _json
        d = dict(r)
        d["tags"] = _json.loads(d.get("tags") or "[]")
        d["fields"] = _json.loads(d.get("fields") or "[]")
        return d

    def replace_sigma_library(self, entries: list[dict]) -> None:
        import json as _json
        rows = [tuple(_json.dumps(e.get(c) or []) if c in ("tags", "fields") else str(e.get(c) or "")
                      for c in self.LIBRARY_COLS) for e in entries]
        with self._lock:
            try:
                self.conn.execute("DELETE FROM sec_sigma_library")
                self.conn.executemany(
                    f"INSERT OR IGNORE INTO sec_sigma_library ({', '.join(self.LIBRARY_COLS)}) "  # nosec B608 - fixed column names
                    f"VALUES ({', '.join('?' for _ in self.LIBRARY_COLS)})", rows)
                self.conn.commit()
            except Exception:
                self._rollback_safely()
                raise

    def update_sigma_library_conversions(self, rows: list[tuple[str, str, str, str, str]]) -> None:
        """(query, error, note, fields_json, sigma_id) after the field map changed."""
        with self._lock:
            try:
                self.conn.executemany("UPDATE sec_sigma_library SET query = ?, error = ?, note = ?, fields = ? WHERE sigma_id = ?", rows)
                self.conn.commit()
            except Exception:
                self._rollback_safely()
                raise

    def list_sigma_library(self, with_yaml: bool = False) -> list[dict]:
        cols = self.LIBRARY_COLS if with_yaml else tuple(c for c in self.LIBRARY_COLS if c != "yaml")
        return [self._library_row(r) for r in self.conn.execute(
            f"SELECT {', '.join(cols)} FROM sec_sigma_library ORDER BY title").fetchall()]  # nosec B608 - fixed column names

    def get_sigma_library_entry(self, sigma_id: str) -> dict | None:
        r = self.conn.execute("SELECT * FROM sec_sigma_library WHERE sigma_id = ?", (sigma_id,)).fetchone()
        return self._library_row(r) if r else None

    def sigma_library_meta(self) -> dict[str, str]:
        return {r["k"]: r["v"] for r in self.conn.execute("SELECT k, v FROM sec_sigma_library_meta").fetchall()}

    def set_sigma_library_meta(self, values: dict[str, str]) -> None:
        with self._lock:
            try:
                self.conn.executemany(
                    "INSERT INTO sec_sigma_library_meta (k, v) VALUES (?, ?) ON CONFLICT (k) DO UPDATE SET v = excluded.v",
                    [(k, str(v)) for k, v in values.items()])
                self.conn.commit()
            except Exception:
                self._rollback_safely()
                raise

    def record_sigma_result(self, rule_id: int, count: int | None, error: str, ms: int | None = None) -> None:
        with self._lock:
            try:
                now = _dt_to_str(datetime.utcnow())
                self.conn.execute("UPDATE sec_sigma_rules SET last_run_at = ?, last_count = ?, last_error = ?, last_ms = ?, "
                                  "last_hit_at = CASE WHEN ? > 0 THEN ? ELSE last_hit_at END WHERE id = ?",
                                  (now, count, error[:500], ms, count or 0, now, rule_id))
                self.conn.commit()
            except Exception:
                self._rollback_safely()
                raise

    def get_sigma_rule(self, rule_id: int) -> dict | None:
        r = self.conn.execute("SELECT * FROM sec_sigma_rules WHERE id = ?", (rule_id,)).fetchone()
        return self._sigma_row(r) if r else None

    def list_sigma_rules(self, enabled_only: bool = False) -> list[dict]:
        w = " WHERE enabled = 1 AND query != ''" if enabled_only else ""
        return [self._sigma_row(r) for r in self.conn.execute(
            f"SELECT * FROM sec_sigma_rules{w} ORDER BY enabled DESC, id").fetchall()]  # nosec B608 - fixed fragment

    def delete_sigma_rule(self, rule_id: int) -> dict | None:
        with self._lock:
            try:
                r = self.conn.execute("SELECT * FROM sec_sigma_rules WHERE id = ?", (rule_id,)).fetchone()
                if not r:
                    return None
                self.conn.execute("DELETE FROM sec_sigma_rules WHERE id = ?", (rule_id,))
                self._forget_rule(f"sigma:{rule_id}")
                self.conn.commit()
                return self._sigma_row(r)
            except Exception:
                self._rollback_safely()
                raise

    # --- correlation rules, observe mode, backtests (1.49) -------------------------

    CORR_KEEP_VERSIONS = 50

    def _forget_rule(self, detector: str) -> None:
        """Inside a transaction: what only the rule itself needed. Its incidents stay."""
        self.conn.execute("DELETE FROM sec_observed WHERE detector = ?", (detector,))
        self.conn.execute("DELETE FROM sec_backtests WHERE detector = ?", (detector,))

    @staticmethod
    def _corr_row(r) -> dict:
        import json as _json
        d = dict(r)
        d["enabled"] = bool(d["enabled"])
        d["rule"] = _json.loads(d.pop("definition"))
        return d

    def list_corr_rules(self, enabled_only: bool = False) -> list[dict]:
        w = " WHERE enabled = 1" if enabled_only else ""
        return [self._corr_row(r) for r in self.conn.execute(
            f"SELECT * FROM sec_corr_rules{w} ORDER BY enabled DESC, id").fetchall()]  # nosec B608 - fixed fragment

    def get_corr_rule(self, rule_id: int) -> dict | None:
        r = self.conn.execute("SELECT * FROM sec_corr_rules WHERE id = ?", (rule_id,)).fetchone()
        return self._corr_row(r) if r else None

    def add_corr_rule(self, rule: dict, mode: str, username: str) -> int:
        import json as _json
        now, body = _dt_to_str(datetime.utcnow()), _json.dumps(rule, ensure_ascii=False)
        with self._lock:
            try:
                rid = self.conn.execute(
                    "INSERT INTO sec_corr_rules (title, severity, mode, definition, created_by, created_at, updated_by, "
                    "updated_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                    (rule["title"], rule["severity"], mode, body, username, now, username, now)).lastrowid
                self.conn.execute("INSERT INTO sec_corr_versions (rule_id, version, definition, saved_by, saved_at) "
                                  "VALUES (?, 1, ?, ?, ?)", (rid, body, username, now))
                self.conn.commit()
                return rid  # type: ignore[return-value]
            except Exception:
                self._rollback_safely()
                raise

    def save_corr_definition(self, rule_id: int, rule: dict, username: str, note: str = "") -> int | None:
        """A new version of the rule (unchanged = the version it has). The changed rule
        starts with the next analysis window; what the old one already reported is not reported again."""
        import json as _json
        now, body = _dt_to_str(datetime.utcnow()), _json.dumps(rule, ensure_ascii=False)
        with self._lock:
            try:
                cur = self.conn.execute("SELECT version, definition FROM sec_corr_rules WHERE id = ?", (rule_id,)).fetchone()
                if not cur:
                    return None
                if _json.loads(cur["definition"]) == rule:
                    return cur["version"]
                v = self.conn.execute("SELECT MAX(version) FROM sec_corr_versions WHERE rule_id = ?",
                                      (rule_id,)).fetchone()[0] or cur["version"]
                v += 1
                self.conn.execute(
                    "UPDATE sec_corr_rules SET title = ?, severity = ?, definition = ?, version = ?, updated_by = ?, "
                    "updated_at = ?, last_until = NULL, last_error = '', last_note = '' WHERE id = ?",
                    (rule["title"], rule["severity"], body, v, username, now, rule_id))
                self.conn.execute("INSERT INTO sec_corr_versions (rule_id, version, definition, saved_by, saved_at, note) "
                                  "VALUES (?, ?, ?, ?, ?, ?)", (rule_id, v, body, username, now, note))
                self.conn.execute("DELETE FROM sec_corr_versions WHERE rule_id = ? AND version <= ?",
                                  (rule_id, v - self.CORR_KEEP_VERSIONS))
                self.conn.commit()
                return v
            except Exception:
                self._rollback_safely()
                raise

    def set_corr_rule(self, rule_id: int, *, enabled: bool | None = None, mode: str | None = None) -> None:
        with self._lock:
            try:
                if enabled is not None:
                    # switched on again: from now on, not everything since it was switched off
                    self.conn.execute("UPDATE sec_corr_rules SET last_until = CASE WHEN enabled = ? THEN last_until END, "
                                      "enabled = ? WHERE id = ?", (int(enabled), int(enabled), rule_id))
                if mode is not None:
                    self.conn.execute("UPDATE sec_corr_rules SET mode = ? WHERE id = ?", (mode, rule_id))
                self.conn.commit()
            except Exception:
                self._rollback_safely()
                raise

    def delete_corr_rule(self, rule_id: int) -> dict | None:
        with self._lock:
            try:
                r = self.conn.execute("SELECT * FROM sec_corr_rules WHERE id = ?", (rule_id,)).fetchone()
                if not r:
                    return None
                self.conn.execute("DELETE FROM sec_corr_rules WHERE id = ?", (rule_id,))
                self.conn.execute("DELETE FROM sec_corr_versions WHERE rule_id = ?", (rule_id,))
                self.conn.execute("DELETE FROM sec_corr_state WHERE rule_id = ?", (rule_id,))
                self._forget_rule(f"corr:{rule_id}")
                self.conn.commit()
                return self._corr_row(r)
            except Exception:
                self._rollback_safely()
                raise

    def list_corr_versions(self, rule_id: int) -> list[dict]:
        import json as _json
        out = []
        for r in self.conn.execute("SELECT * FROM sec_corr_versions WHERE rule_id = ? ORDER BY version DESC", (rule_id,)):
            d = dict(r)
            d["rule"] = _json.loads(d.pop("definition"))
            out.append(d)
        return out

    def corr_state(self, rule_id: int, server: str) -> dict[str, int]:
        return {r["entity"]: r["used_until"] for r in self.conn.execute(
            "SELECT entity, used_until FROM sec_corr_state WHERE rule_id = ? AND server = ?", (rule_id, server))}

    def save_corr_state(self, rule_id: int, server: str, used: dict[str, int], now: datetime) -> None:
        if not used:
            return
        with self._lock:
            try:
                self.conn.executemany(
                    "INSERT INTO sec_corr_state (rule_id, server, entity, used_until, updated_at) VALUES (?, ?, ?, ?, ?) "
                    "ON CONFLICT (rule_id, server, entity) DO UPDATE SET used_until = excluded.used_until, "
                    "updated_at = excluded.updated_at",
                    [(rule_id, server, e, int(t), _dt_to_str(now)) for e, t in used.items()])
                self.conn.commit()
            except Exception:
                self._rollback_safely()
                raise

    def record_corr_result(self, rule_id: int, res: dict) -> None:
        """`res`: count (None = not evaluated), error, note, until, ms, queries."""
        now = _dt_to_str(datetime.utcnow())
        with self._lock:
            try:
                self.conn.execute(
                    "UPDATE sec_corr_rules SET last_run_at = ?, last_until = COALESCE(?, last_until), last_count = ?, "
                    "last_error = ?, last_note = ?, last_ms = ?, last_queries = ?, "
                    "last_hit_at = CASE WHEN ? > 0 THEN ? ELSE last_hit_at END WHERE id = ?",
                    (now, res.get("until"), res.get("count"), (res.get("error") or "")[:500], (res.get("note") or "")[:500],
                     res.get("ms"), res.get("queries"), res.get("count") or 0, now, rule_id))
                self.conn.commit()
            except Exception:
                self._rollback_safely()
                raise

    def record_observed(self, server: str, findings: list[dict], now: datetime) -> None:
        import json as _json
        if not findings:
            return
        n = _dt_to_str(now)
        with self._lock:
            try:
                self.conn.executemany(
                    "INSERT INTO sec_observed (server, detector, entity, entity_field, severity, first_seen, last_seen, "
                    "metrics, query) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?) ON CONFLICT (server, detector, entity) DO UPDATE SET "
                    "severity = excluded.severity, last_seen = excluded.last_seen, runs = runs + 1, "
                    "metrics = excluded.metrics, query = excluded.query, entity_field = excluded.entity_field",
                    [(server, f["detector"], f["entity"], f.get("entity_field") or "", f["severity"], n, n,
                      _json.dumps(f.get("metrics") or {}), f.get("query") or "") for f in findings])
                self.conn.commit()
            except Exception:
                self._rollback_safely()
                raise

    def list_observed(self, detector: str, limit: int = 200) -> list[dict]:
        import json as _json
        out = []
        for r in self.conn.execute("SELECT * FROM sec_observed WHERE detector = ? ORDER BY last_seen DESC, entity LIMIT ?",
                                   (detector, limit)):
            d = dict(r)
            d["metrics"] = _json.loads(d.get("metrics") or "{}")
            out.append(d)
        return out

    def observed_counts(self) -> dict[str, int]:
        return {r[0]: r[1] for r in self.conn.execute("SELECT detector, COUNT(*) FROM sec_observed GROUP BY detector")}

    def save_backtest(self, detector: str, days: int, version: int | None, username: str, result: dict) -> None:
        import json as _json
        with self._lock:
            try:
                self.conn.execute(
                    "INSERT INTO sec_backtests (detector, days, version, ran_by, ran_at, result) VALUES (?, ?, ?, ?, ?, ?) "
                    "ON CONFLICT (detector) DO UPDATE SET days = excluded.days, version = excluded.version, "
                    "ran_by = excluded.ran_by, ran_at = excluded.ran_at, result = excluded.result",
                    (detector, days, version, username, _dt_to_str(datetime.utcnow()), _json.dumps(result, ensure_ascii=False)))
                self.conn.commit()
            except Exception:
                self._rollback_safely()
                raise

    def get_backtest(self, detector: str) -> dict | None:
        import json as _json
        r = self.conn.execute("SELECT * FROM sec_backtests WHERE detector = ?", (detector,)).fetchone()
        if not r:
            return None
        d = dict(r)
        d["result"] = _json.loads(d["result"])
        return d

    # --- assets (1.25) ----------------------------------------------------------

    def list_security_assets(self) -> list[dict]:
        return [dict(r) for r in self.conn.execute(
            "SELECT * FROM sec_assets ORDER BY CASE criticality WHEN 'critical' THEN 0 WHEN 'high' THEN 1 "
            "WHEN 'medium' THEN 2 ELSE 3 END, kind, value").fetchall()]

    def upsert_security_asset(self, kind: str, value: str, name: str, criticality: str, owner: str,
                              notes: str, asset_id: int | None = None) -> int | None:
        """Insert, or update by id / by (kind, value). None = id not found."""
        now = _dt_to_str(datetime.utcnow())
        with self._lock:
            try:
                if asset_id:
                    cur = self.conn.execute(
                        "UPDATE sec_assets SET kind = ?, value = ?, name = ?, criticality = ?, owner = ?, notes = ?, "
                        "updated_at = ? WHERE id = ?", (kind, value, name, criticality, owner, notes, now, asset_id))
                    self.conn.commit()
                    return asset_id if cur.rowcount else None
                self.conn.execute(
                    "INSERT INTO sec_assets (kind, value, name, criticality, owner, notes, created_at, updated_at) "
                    "VALUES (?, ?, ?, ?, ?, ?, ?, ?) ON CONFLICT (kind, value) DO UPDATE SET name = excluded.name, "
                    "criticality = excluded.criticality, owner = excluded.owner, notes = excluded.notes, "
                    "updated_at = excluded.updated_at", (kind, value, name, criticality, owner, notes, now, now))
                rid = self.conn.execute("SELECT id FROM sec_assets WHERE kind = ? AND value = ?",
                                        (kind, value)).fetchone()[0]
                self.conn.commit()
                return rid
            except Exception:
                self._rollback_safely()
                raise

    def delete_security_asset(self, asset_id: int) -> dict | None:
        with self._lock:
            try:
                row = self.conn.execute("SELECT * FROM sec_assets WHERE id = ?", (asset_id,)).fetchone()
                if not row:
                    return None
                self.conn.execute("DELETE FROM sec_assets WHERE id = ?", (asset_id,))
                self.conn.commit()
                return dict(row)
            except Exception:
                self._rollback_safely()
                raise

    def open_security_counts(self) -> dict[str, int]:
        rows = self.conn.execute("SELECT severity, COUNT(*) FROM sec_incidents WHERE status = 'open' GROUP BY severity")
        return {r[0]: r[1] for r in rows}

    def security_incidents_since(self, since: datetime, limit: int = 5000) -> list[dict]:
        import json as _json
        rows = self.conn.execute("SELECT * FROM sec_incidents WHERE last_seen >= ? ORDER BY last_seen DESC LIMIT ?",
                                 (_dt_to_str(since), limit)).fetchall()
        return [{**dict(r), "metrics": _json.loads(r["metrics"] or "{}")} for r in rows]

    def first_security_run(self) -> str | None:
        """When the oldest analysis run on record started."""
        r = self.conn.execute("SELECT MIN(started_at) AS t FROM sec_runs").fetchone()
        return r["t"] if r else None

    # --- risk by day, one entity (1.50) -----------------------------------------

    RISK_DAILY_DAYS = 180

    def record_risk_day(self, day: str, total: float, rows: list[dict]) -> None:
        """Replaces the record of `day` (the last analysis of a day wins)."""
        with self._lock:
            try:
                self.conn.execute("DELETE FROM sec_risk_daily WHERE day = ?", (day,))
                self.conn.executemany(
                    "INSERT OR REPLACE INTO sec_risk_daily (day, entity, entity_field, score, incidents) "
                    "VALUES (?, ?, ?, ?, ?)",
                    [(day, "", "", float(total), sum(int(r["incidents"]) for r in rows))]
                    + [(day, r["entity"], r.get("entity_field") or "", float(r["score"]), int(r["incidents"]))
                       for r in rows if r["entity"]])
                self.conn.commit()
            except Exception:
                self._rollback_safely()
                raise

    def risk_days(self, entities: list[str], since_day: str) -> tuple[list[str], dict[str, dict[str, float]]]:
        """(days recorded since `since_day`, {entity: {day: score}}); entity '' = the total."""
        days = [r[0] for r in self.conn.execute(
            "SELECT day FROM sec_risk_daily WHERE entity = '' AND day >= ? ORDER BY day", (since_day,))]
        out: dict[str, dict[str, float]] = {}
        for i in range(0, len(entities), 500):
            chunk = entities[i:i + 500]
            marks = ",".join("?" * len(chunk))
            for e, d, s in self.conn.execute(
                    f"SELECT entity, day, score FROM sec_risk_daily "  # nosec B608 - placeholders only
                    f"WHERE day >= ? AND entity IN ({marks})", (since_day, *chunk)):
                out.setdefault(e, {})[d] = s
        return days, out

    def entity_incidents(self, value: str, since: datetime, limit: int = 200) -> list[dict]:
        """Incidents whose source / subject is `value` (letter case ignored), newest first."""
        rows = self.conn.execute(
            "SELECT * FROM sec_incidents WHERE entity = ? COLLATE NOCASE AND last_seen >= ? "
            "ORDER BY last_seen DESC LIMIT ?", (value, _dt_to_str(since), limit)).fetchall()
        return [{**dict(r), "metrics": json.loads(r["metrics"] or "{}")} for r in rows]

    def entity_mentions(self, value: str, since: datetime, limit: int = 20) -> list[dict]:
        """Incidents of OTHER entities whose recorded figures name `value` as a whole value."""
        needle = json.dumps(value).replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
        rows = self.conn.execute(
            "SELECT * FROM sec_incidents WHERE last_seen >= ? AND metrics LIKE ? ESCAPE '\\' "
            "AND entity != ? COLLATE NOCASE ORDER BY last_seen DESC LIMIT ?",
            (_dt_to_str(since), f"%{needle}%", value, limit)).fetchall()
        return [{**dict(r), "metrics": json.loads(r["metrics"] or "{}")} for r in rows]

    def entity_logins(self, value: str, limit: int = 100) -> tuple[list[dict], list[dict]]:
        """(sources this account logged in from, accounts that logged in from this source)."""
        q = ("SELECT server, account, source, first_seen, last_seen FROM sec_pairs "
             "WHERE {} = ? COLLATE NOCASE ORDER BY last_seen DESC LIMIT ?")
        return ([dict(r) for r in self.conn.execute(q.format("account"), (value, limit))],
                [dict(r) for r in self.conn.execute(q.format("source"), (value, limit))])

    def entity_observed(self, value: str) -> list[dict]:
        return [dict(r) for r in self.conn.execute(
            "SELECT server, detector, entity_field, severity, first_seen, last_seen, runs FROM sec_observed "
            "WHERE entity = ? COLLATE NOCASE ORDER BY last_seen DESC LIMIT 50", (value,))]

    # --- investigations / cases (1.24) ----------------------------------------

    CASE_STATUSES = ("open", "in_progress", "closed")
    CASE_FIELDS = ("title", "status", "severity", "assignee", "description", "resolution")

    def _case_event(self, case_id: int, username: str, kind: str, body: str, now: str) -> None:
        """Caller holds the lock and commits."""
        self.conn.execute("INSERT INTO sec_case_notes (case_id, created_at, username, kind, body) "
                          "VALUES (?, ?, ?, ?, ?)", (case_id, now, username, kind, body[:4000]))

    def create_security_case(self, title: str, severity: str, description: str, username: str,
                             incident_ids: list[int] | None = None) -> int:
        now = _dt_to_str(datetime.utcnow())
        with self._lock:
            try:
                cur = self.conn.execute(
                    "INSERT INTO sec_cases (title, severity, description, created_by, created_at, updated_at) "
                    "VALUES (?, ?, ?, ?, ?, ?)", (title[:200], severity, description[:8000], username, now, now))
                cid = cur.lastrowid
                self._case_event(cid, username, "created", title[:200], now)
                for iid in dict.fromkeys(int(i) for i in (incident_ids or [])):
                    if self.conn.execute("SELECT 1 FROM sec_incidents WHERE id = ?", (iid,)).fetchone():
                        self.conn.execute("INSERT OR IGNORE INTO sec_case_incidents (case_id, incident_id, added_by, "
                                          "added_at) VALUES (?, ?, ?, ?)", (cid, iid, username, now))
                        self._case_event(cid, username, "incident_added", str(iid), now)
                self.conn.commit()
                return cid  # type: ignore[return-value]
            except Exception:
                self._rollback_safely()
                raise

    def update_security_case(self, case_id: int, changes: dict, username: str) -> list[str] | None:
        """Applies whitelisted fields; returns the names that changed (None = no such case)."""
        now = _dt_to_str(datetime.utcnow())
        with self._lock:
            try:
                row = self.conn.execute("SELECT * FROM sec_cases WHERE id = ?", (case_id,)).fetchone()
                if not row:
                    return None
                changed = []
                for k in self.CASE_FIELDS:
                    if k in changes and str(changes[k]) != str(row[k]):
                        self.conn.execute(f"UPDATE sec_cases SET {k} = ? WHERE id = ?",  # nosec B608 - k from CASE_FIELDS
                                          (changes[k], case_id))
                        changed.append(k)
                        long = k in ("description", "resolution")
                        self._case_event(case_id, username, f"{k}_changed",
                                         "" if long else f"{row[k]} -> {changes[k]}", now)
                if "status" in changed:
                    self.conn.execute("UPDATE sec_cases SET closed_at = ? WHERE id = ?",
                                      (now if changes["status"] == "closed" else None, case_id))
                if changed:
                    self.conn.execute("UPDATE sec_cases SET updated_at = ? WHERE id = ?", (now, case_id))
                self.conn.commit()
                return changed
            except Exception:
                self._rollback_safely()
                raise

    def add_security_case_note(self, case_id: int, body: str, username: str) -> int | None:
        now = _dt_to_str(datetime.utcnow())
        with self._lock:
            try:
                if not self.conn.execute("SELECT 1 FROM sec_cases WHERE id = ?", (case_id,)).fetchone():
                    return None
                cur = self.conn.execute("INSERT INTO sec_case_notes (case_id, created_at, username, kind, body) "
                                        "VALUES (?, ?, ?, 'note', ?)", (case_id, now, username, body[:8000]))
                self.conn.execute("UPDATE sec_cases SET updated_at = ? WHERE id = ?", (now, case_id))
                self.conn.commit()
                return cur.lastrowid
            except Exception:
                self._rollback_safely()
                raise

    def link_security_case_incidents(self, case_id: int, incident_ids: list[int], username: str,
                                     remove: bool = False) -> list[int] | None:
        """Adds (or removes) incidents; returns the ids actually changed."""
        now = _dt_to_str(datetime.utcnow())
        with self._lock:
            try:
                if not self.conn.execute("SELECT 1 FROM sec_cases WHERE id = ?", (case_id,)).fetchone():
                    return None
                done = []
                for iid in dict.fromkeys(int(i) for i in incident_ids):
                    if remove:
                        cur = self.conn.execute("DELETE FROM sec_case_incidents WHERE case_id = ? AND incident_id = ?",
                                                (case_id, iid))
                    elif self.conn.execute("SELECT 1 FROM sec_incidents WHERE id = ?", (iid,)).fetchone():
                        cur = self.conn.execute("INSERT OR IGNORE INTO sec_case_incidents (case_id, incident_id, "
                                                "added_by, added_at) VALUES (?, ?, ?, ?)", (case_id, iid, username, now))
                    else:
                        continue
                    if cur.rowcount:
                        done.append(iid)
                        self._case_event(case_id, username, "incident_removed" if remove else "incident_added",
                                         str(iid), now)
                if done:
                    self.conn.execute("UPDATE sec_cases SET updated_at = ? WHERE id = ?", (now, case_id))
                self.conn.commit()
                return done
            except Exception:
                self._rollback_safely()
                raise

    # --- case evidence: written here only ----------------------------------

    CASE_ART_COLS = ("id", "case_id", "kind", "title", "meta", "state", "file_name", "sha256", "size_bytes",
                     "conversation_id", "message_id", "created_by", "created_at", "updated_at")
    CASE_ART_UPDATE = ("title", "meta", "state", "file_name", "sha256", "size_bytes")

    def add_case_artifacts(self, case_id: int, items: list[dict], username: str, event: str = "") -> list[int] | None:
        """Adds evidence items to a case in one transaction, with one timeline event (`event`,
        a short JSON body). None = no such case."""
        import json as _json
        now = _dt_to_str(datetime.utcnow())
        with self._lock:
            try:
                if not self.conn.execute("SELECT 1 FROM sec_cases WHERE id = ?", (case_id,)).fetchone():
                    return None
                ids = []
                for it in items:
                    cur = self.conn.execute(
                        """INSERT INTO sec_case_artifacts (case_id, kind, title, content, meta, state, file_name, sha256,
                           size_bytes, conversation_id, message_id, created_by, created_at, updated_at)
                           VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                        (case_id, str(it["kind"])[:40], str(it.get("title") or "")[:300], it.get("content"),
                         _json.dumps(it.get("meta") or {}, ensure_ascii=False), it.get("state") or "done",
                         it.get("file_name"), it.get("sha256"), it.get("size_bytes"), it.get("conversation_id"),
                         it.get("message_id"), username, now, now))
                    ids.append(cur.lastrowid)
                if event:
                    self._case_event(case_id, username, "evidence_added", event, now)
                self.conn.execute("UPDATE sec_cases SET updated_at = ? WHERE id = ?", (now, case_id))
                self.conn.commit()
                return ids
            except Exception:
                self._rollback_safely()
                raise

    def update_case_artifact(self, artifact_id: int, **changes) -> None:
        import json as _json
        sets, vals = [], []
        for k in self.CASE_ART_UPDATE:
            if k in changes:
                v = changes[k]
                sets.append(f"{k} = ?")
                vals.append(_json.dumps(v, ensure_ascii=False) if k == "meta" else v)
        if not sets:
            return
        with self._lock:
            try:
                self.conn.execute(f"UPDATE sec_case_artifacts SET {', '.join(sets)}, updated_at = ? WHERE id = ?",  # nosec B608 - names from CASE_ART_UPDATE
                                  (*vals, _dt_to_str(datetime.utcnow()), artifact_id))
                self.conn.commit()
            except Exception:
                self._rollback_safely()
                raise

    def list_case_artifacts(self, case_id: int) -> list[dict]:
        import json as _json
        rows = self.conn.execute(
            f"SELECT {', '.join(self.CASE_ART_COLS)} FROM sec_case_artifacts WHERE case_id = ? ORDER BY id",  # nosec B608 - fixed column list
            (case_id,)).fetchall()
        return [{**dict(r), "meta": _json.loads(r["meta"] or "{}")} for r in rows]

    def get_case_artifact(self, case_id: int, artifact_id: int) -> dict | None:
        import json as _json
        r = self.conn.execute(
            f"SELECT {', '.join(self.CASE_ART_COLS)}, content FROM sec_case_artifacts WHERE case_id = ? AND id = ?",  # nosec B608 - fixed column list
            (case_id, artifact_id)).fetchone()
        return {**dict(r), "meta": _json.loads(r["meta"] or "{}")} if r else None

    def case_of_conversation(self, conversation_id: int) -> int | None:
        """The newest case an AI chat conversation was saved as."""
        r = self.conn.execute("SELECT a.case_id FROM sec_case_artifacts a JOIN sec_cases c ON c.id = a.case_id "
                              "WHERE a.conversation_id = ? ORDER BY a.case_id DESC LIMIT 1", (int(conversation_id),)).fetchone()
        return int(r[0]) if r else None

    def list_security_cases(self, status: str | None = None, limit: int = 200) -> list[dict]:
        w, args = ("WHERE c.status = ?", [status]) if status else ("", [])
        rows = self.conn.execute(
            f"""SELECT c.*, (SELECT COUNT(*) FROM sec_case_incidents ci WHERE ci.case_id = c.id) AS incidents,
                       (SELECT COUNT(*) FROM sec_case_notes n WHERE n.case_id = c.id AND n.kind = 'note') AS notes
                FROM sec_cases c {w} ORDER BY (c.status = 'closed'), c.updated_at DESC, c.id DESC LIMIT ?""",  # nosec B608 - fixed fragment, bound values
            [*args, limit]).fetchall()
        return [dict(r) for r in rows]

    def get_security_case(self, case_id: int) -> dict | None:
        import json as _json
        r = self.conn.execute("SELECT * FROM sec_cases WHERE id = ?", (case_id,)).fetchone()
        if not r:
            return None
        d = dict(r)
        incs = self.conn.execute(
            """SELECT i.*, ci.added_by, ci.added_at FROM sec_case_incidents ci
               JOIN sec_incidents i ON i.id = ci.incident_id WHERE ci.case_id = ? ORDER BY i.last_seen DESC""",
            (case_id,)).fetchall()
        d["incidents"] = [{**dict(x), "metrics": _json.loads(x["metrics"] or "{}")} for x in incs]
        d["timeline"] = [dict(x) for x in self.conn.execute(
            "SELECT id, created_at, username, kind, body FROM sec_case_notes WHERE case_id = ? ORDER BY id",
            (case_id,)).fetchall()]
        return d

    def cases_for_incidents(self, incident_ids: list[int]) -> dict[int, list[dict]]:
        ids = [int(i) for i in incident_ids]
        if len(ids) > 1000:
            many: dict[int, list[dict]] = {}
            for k in range(0, len(ids), 1000):
                many.update(self.cases_for_incidents(ids[k:k + 1000]))
            return many
        if not ids:
            return {}
        marks = ",".join("?" * len(ids))
        rows = self.conn.execute(
            f"""SELECT ci.incident_id, c.id, c.title, c.status FROM sec_case_incidents ci
                JOIN sec_cases c ON c.id = ci.case_id WHERE ci.incident_id IN ({marks})""", ids).fetchall()  # nosec B608 - placeholders only
        out: dict[int, list[dict]] = {}
        for r in rows:
            out.setdefault(r["incident_id"], []).append({"id": r["id"], "title": r["title"], "status": r["status"]})
        return out

    # --- AI analysis of incidents (1.22) --------------------------------------

    def add_security_analysis(self, row: dict) -> int:
        import json as _json
        with self._lock:
            try:
                cur = self.conn.execute(
                    """INSERT INTO sec_ai_analyses (incident_id, created_at, trigger, username, lang, model,
                       verdict, confidence, result, evidence, unverified, tokens, elapsed_ms, error)
                       VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                    (int(row["incident_id"]), _dt_to_str(datetime.utcnow()), row.get("trigger") or "manual",
                     row.get("username") or "", row.get("lang") or "en", row.get("model") or "",
                     row.get("verdict"), row.get("confidence"),
                     _json.dumps(row["result"], ensure_ascii=False) if row.get("result") is not None else None,
                     _json.dumps(row["evidence"], ensure_ascii=False, default=str) if row.get("evidence") is not None else None,
                     _json.dumps(row.get("unverified") or []), int(row.get("tokens") or 0),
                     int(row.get("elapsed_ms") or 0), row.get("error") or ""))
                self.conn.commit()
                return cur.lastrowid  # type: ignore[return-value]
            except Exception:
                self._rollback_safely()
                raise

    def set_analysis_feedback(self, analysis_id: int, *, feedback: str, verdict: str, note: str,
                              username: str) -> bool:
        """An administrator's judgement of an analysis: '' (withdrawn) | right | wrong, with the
        verdict it should have been when wrong."""
        with self._lock:
            try:
                cur = self.conn.execute(
                    "UPDATE sec_ai_analyses SET feedback = ?, feedback_verdict = ?, feedback_note = ?, "
                    "feedback_by = ?, feedback_at = ? WHERE id = ? AND verdict IS NOT NULL",
                    (feedback, verdict, note, username if feedback else "",
                     _dt_to_str(datetime.utcnow()) if feedback else None, int(analysis_id)))
                self.conn.commit()
                return cur.rowcount > 0
            except Exception:
                self._rollback_safely()
                raise

    def ai_quality(self, since: datetime) -> dict:
        """Numbers about the analyses since `since`: per verdict, failures, cost, and what people said."""
        s = _dt_to_str(since)
        r = self.conn.execute(
            "SELECT COUNT(*) AS n, SUM(verdict IS NULL) AS failed, SUM(tokens) AS tokens, "
            "SUM(trigger = 'auto') AS auto, AVG(CASE WHEN verdict IS NOT NULL THEN elapsed_ms END) AS ms, "
            "SUM(feedback = 'right') AS n_right, SUM(feedback = 'wrong') AS n_wrong, "
            "SUM(verdict IS NOT NULL AND unverified != '[]') AS unverified "
            "FROM sec_ai_analyses WHERE created_at >= ?", (s,)).fetchone()
        out = {"total": r["n"], "failed": r["failed"] or 0, "auto": r["auto"] or 0, "tokens": r["tokens"] or 0,
               "avg_ms": int(r["ms"] or 0), "right": r["n_right"] or 0, "wrong": r["n_wrong"] or 0,
               "unverified": r["unverified"] or 0}
        out["verdicts"] = {x["verdict"]: {"n": x["n"], "right": x["n_right"] or 0, "wrong": x["n_wrong"] or 0}
                           for x in self.conn.execute(
            "SELECT verdict, COUNT(*) AS n, SUM(feedback = 'right') AS n_right, SUM(feedback = 'wrong') AS n_wrong "
            "FROM sec_ai_analyses WHERE created_at >= ? AND verdict IS NOT NULL GROUP BY verdict", (s,))}
        out["corrections"] = [dict(x) for x in self.conn.execute(
            "SELECT a.id, a.incident_id, a.created_at, a.model, a.verdict, a.feedback_verdict, a.feedback_note, "
            "a.feedback_by, a.feedback_at, i.entity, i.detector, i.metrics FROM sec_ai_analyses a "
            "LEFT JOIN sec_incidents i ON i.id = a.incident_id "
            "WHERE a.created_at >= ? AND a.feedback = 'wrong' ORDER BY a.id DESC LIMIT 50", (s,))]
        out["models"] = [dict(x) for x in self.conn.execute(
            "SELECT model, COUNT(*) AS n, SUM(verdict IS NULL) AS failed, SUM(feedback = 'right') AS n_right, "
            "SUM(feedback = 'wrong') AS n_wrong, SUM(tokens) AS tokens, "
            "AVG(CASE WHEN verdict IS NOT NULL THEN elapsed_ms END) AS ms "
            "FROM sec_ai_analyses WHERE created_at >= ? GROUP BY model ORDER BY n DESC LIMIT 20", (s,))]
        return out

    # --- site knowledge (1.51) ----------------------------------------------------

    def list_knowledge(self, status: str | None = None) -> list[dict]:
        w, a = (" WHERE status = ?", (status,)) if status else ("", ())
        return [dict(r) for r in self.conn.execute(
            f"SELECT * FROM sec_knowledge{w} ORDER BY id DESC", a)]  # nosec B608 - fixed text, bound value

    def get_knowledge(self, kid: int) -> dict | None:
        r = self.conn.execute("SELECT * FROM sec_knowledge WHERE id = ?", (int(kid),)).fetchone()
        return dict(r) if r else None

    def add_knowledge(self, *, subject: str, text: str, source: str, status: str, created_by: str,
                      starts_at: datetime | None = None, expires_at: datetime | None = None,
                      incident_id: int | None = None) -> int:
        now = _dt_to_str(datetime.utcnow())
        decided = status == "approved"
        with self._lock:
            try:
                cur = self.conn.execute(
                    "INSERT INTO sec_knowledge (subject, text, source, status, created_by, created_at, decided_by, "
                    "decided_at, starts_at, expires_at, incident_id) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                    (subject, text, source, status, created_by, now, created_by if decided else "",
                     now if decided else None, _dt_to_str(starts_at) if starts_at else None,
                     _dt_to_str(expires_at) if expires_at else None, incident_id))
                self.conn.commit()
                return cur.lastrowid  # type: ignore[return-value]
            except Exception:
                self._rollback_safely()
                raise

    def update_knowledge(self, kid: int, *, subject: str, text: str, status: str, username: str,
                         starts_at: datetime | None, expires_at: datetime | None) -> bool:
        """Saved by a person: the saved text is what that person stands for (decided_by)."""
        with self._lock:
            try:
                cur = self.conn.execute(
                    "UPDATE sec_knowledge SET subject = ?, text = ?, status = ?, decided_by = ?, decided_at = ?, "
                    "starts_at = ?, expires_at = ? WHERE id = ?",
                    (subject, text, status, username, _dt_to_str(datetime.utcnow()),
                     _dt_to_str(starts_at) if starts_at else None,
                     _dt_to_str(expires_at) if expires_at else None, int(kid)))
                self.conn.commit()
                return cur.rowcount > 0
            except Exception:
                self._rollback_safely()
                raise

    def delete_knowledge(self, kid: int) -> bool:
        with self._lock:
            try:
                cur = self.conn.execute("DELETE FROM sec_knowledge WHERE id = ?", (int(kid),))
                self.conn.commit()
                return cur.rowcount > 0
            except Exception:
                self._rollback_safely()
                raise

    def incidents_of_entities(self, server: str, entities: list[str], exclude_id: int,
                              limit: int = 20) -> list[dict]:
        """Other incidents on any of these entities (one server), newest first."""
        ents = list(dict.fromkeys(str(e) for e in entities))[:50]
        if not ents:
            return []
        marks = ",".join("?" * len(ents))
        return [dict(r) for r in self.conn.execute(
            f"SELECT id, detector, entity, severity, status, first_seen, last_seen, metrics FROM sec_incidents "  # nosec B608 - placeholders only, bound values
            f"WHERE server = ? AND id != ? AND entity IN ({marks}) ORDER BY last_seen DESC, id DESC LIMIT ?",
            (server, int(exclude_id), *ents, int(limit)))]

    @staticmethod
    def _analysis_row(r) -> dict:
        import json as _json
        d = dict(r)
        for k, empty in (("result", None), ("evidence", None), ("unverified", [])):
            d[k] = _json.loads(d[k]) if d.get(k) else empty
        return d

    def get_security_analysis(self, analysis_id: int) -> dict | None:
        r = self.conn.execute("SELECT * FROM sec_ai_analyses WHERE id = ?", (analysis_id,)).fetchone()
        return self._analysis_row(r) if r else None

    def list_security_analyses(self, incident_id: int, limit: int = 10) -> list[dict]:
        rows = self.conn.execute(
            "SELECT * FROM sec_ai_analyses WHERE incident_id = ? ORDER BY id DESC LIMIT ?",
            (incident_id, limit)).fetchall()
        return [self._analysis_row(r) for r in rows]

    def latest_security_verdicts(self, incident_ids: list[int]) -> dict[int, dict]:
        """{incident_id: {verdict, confidence, created_at}} of the newest successful analysis."""
        ids = [int(i) for i in incident_ids]
        if len(ids) > 1000:     # the risk ranking reads up to 20,000 incidents: none may be left out
            out: dict[int, dict] = {}
            for k in range(0, len(ids), 1000):
                out.update(self.latest_security_verdicts(ids[k:k + 1000]))
            return out
        if not ids:
            return {}
        marks = ",".join("?" * len(ids))
        rows = self.conn.execute(
            f"""SELECT incident_id, verdict, confidence, created_at, evidence, result FROM sec_ai_analyses
                WHERE id IN (SELECT MAX(id) FROM sec_ai_analyses
                             WHERE incident_id IN ({marks}) AND verdict IS NOT NULL
                             GROUP BY incident_id)""", ids).fetchall()  # nosec B608 - placeholders only, bound values

        def complete(raw) -> bool:
            # every fixed evidence query answered (risk.ai_trusted): no evidence or unreadable = not complete
            try:
                ev = json.loads(raw) if raw else None
            except (TypeError, ValueError):
                return False
            return isinstance(ev, dict) and not ev.get("errors")

        def outcome(raw) -> str:                # how far it got, in the model's words (1.66)
            try:
                return str((json.loads(raw) or {}).get("outcome") or "") if raw else ""
            except (TypeError, ValueError, AttributeError):
                return ""
        return {r["incident_id"]: {"verdict": r["verdict"], "confidence": r["confidence"],
                                   "created_at": r["created_at"], "evidence_complete": complete(r["evidence"]), "outcome": outcome(r["result"])}
                for r in rows}

    def security_entity_history(self, server: str, detector: str, entity: str, exclude_id: int) -> dict:
        rows = self.conn.execute(
            """SELECT id, detector, severity, status, first_seen, last_seen FROM sec_incidents
               WHERE entity = ? AND id != ? ORDER BY last_seen DESC LIMIT 10""",
            (entity, exclude_id)).fetchall()
        seen = self.conn.execute(
            "SELECT first_seen FROM sec_seen WHERE server = ? AND detector = ? AND entity = ?",
            (server, detector, entity)).fetchone()
        return {"first_seen_by_this_detector": seen[0] if seen else None,
                "other_incidents_for_this_entity": [dict(r) for r in rows]}

    # --- AI chat ------------------------------------------------------------

    def ai_create_conversation(self, username: str, server: str, title: str) -> int:
        now = _dt_to_str(datetime.utcnow())
        with self._lock:
            try:
                cur = self.conn.execute(
                    "INSERT INTO ai_conversations (username, server, title, created_at, updated_at) "
                    "VALUES (?, ?, ?, ?, ?)", (username, server, title[:200], now, now))
                self.conn.commit()
                return cur.lastrowid  # type: ignore[return-value]
            except Exception:
                self._rollback_safely()
                raise

    def ai_add_message(self, conversation_id: int, role: str, content: str, *, model: str = "",
                       tools: list | None = None, tokens: int = 0, elapsed_ms: int = 0,
                       truncated: bool = False, calls: list | None = None,
                       followups: list | None = None, llm: str = "",
                       chart_ideas: list | None = None, checks: dict | None = None) -> int:
        import json as _json
        now = _dt_to_str(datetime.utcnow())
        with self._lock:
            try:
                cur = self.conn.execute(
                    "INSERT INTO ai_messages (conversation_id, role, content, model, tools, tokens, "
                    "elapsed_ms, created_at, truncated, calls, followups, llm, chart_ideas, checks) "
                    "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                    (conversation_id, role, content, model, _json.dumps(tools or []), int(tokens),
                     int(elapsed_ms), now, 1 if truncated else 0,
                     _json.dumps(calls or [], ensure_ascii=False, default=str),
                     _json.dumps([str(q) for q in (followups or [])], ensure_ascii=False), str(llm or ""),
                     _json.dumps([str(q) for q in (chart_ideas or [])], ensure_ascii=False),
                     _json.dumps(checks or {}, ensure_ascii=False, default=str)))
                self.conn.execute("UPDATE ai_conversations SET updated_at = ? WHERE id = ?",
                                  (now, conversation_id))
                self.conn.commit()
                return cur.lastrowid  # type: ignore[return-value]
            except Exception:
                self._rollback_safely()
                raise

    def ai_get_conversation(self, conversation_id: int, username: str) -> dict | None:
        """Only the owner's: another user's id reads as not found."""
        import json as _json
        r = self.conn.execute("SELECT * FROM ai_conversations WHERE id = ? AND username = ?",
                              (conversation_id, username)).fetchone()
        if not r:
            return None
        d = dict(r)
        msgs = self.conn.execute(
            "SELECT id, role, content, model, tools, tokens, elapsed_ms, created_at, truncated, calls, "
            "followups, chart_ideas, llm, stopped_at, checks FROM ai_messages WHERE conversation_id = ? ORDER BY id",
            (conversation_id,)).fetchall()

        def obj(raw):
            try:
                v = _json.loads(raw or "{}")
            except ValueError:
                return {}
            return v if isinstance(v, dict) else {}
        d["messages"] = [{**dict(m), "tools": _json.loads(m["tools"] or "[]"),
                          "calls": _json.loads(m["calls"] or "[]"),
                          "followups": _json.loads(m["followups"] or "[]"),
                          "chart_ideas": _json.loads(m["chart_ideas"] or "[]"),
                          "checks": obj(m["checks"])} for m in msgs]
        return d

    def ai_set_summary(self, conversation_id: int, text: str, upto: int, ipam: bool) -> None:
        """What the messages up to `upto` say (ai/compact.py). The messages themselves stay."""
        with self._lock:
            try:
                self.conn.execute("UPDATE ai_conversations SET summary = ?, summary_upto = ?, summary_ipam = ? WHERE id = ?",
                                  (text, int(upto), 1 if ipam else 0, int(conversation_id)))
                self.conn.commit()
            except Exception:
                self._rollback_safely()
                raise

    def ai_mark_stopped(self, message_id: int) -> None:
        """The user stopped this question before an answer came (shown as stopped)."""
        with self._lock:
            try:
                self.conn.execute("UPDATE ai_messages SET stopped_at = ? WHERE id = ? AND role = 'user'",
                                  (_dt_to_str(datetime.utcnow()), int(message_id)))
                self.conn.commit()
            except Exception:
                self._rollback_safely()
                raise

    def ai_get_message(self, message_id: int, username: str) -> dict | None:
        """One message, only when its conversation is the user's."""
        import json as _json
        r = self.conn.execute(
            "SELECT m.id, m.role, m.content, m.conversation_id, m.calls, c.server FROM ai_messages m "
            "JOIN ai_conversations c ON c.id = m.conversation_id WHERE m.id = ? AND c.username = ?",
            (message_id, username)).fetchone()
        if not r:
            return None
        d = dict(r)
        try:
            d["calls"] = _json.loads(d.get("calls") or "[]")
        except ValueError:
            d["calls"] = []
        return d

    def ai_list_conversations(self, username: str, limit: int = 50, q: str = "") -> list[dict]:
        """Newest first. `q` matches the title or any message, case-insensitive
        for ASCII (SQLite LIKE); % and _ in it are literal."""
        sql = ("SELECT id, server, title, created_at, updated_at, pinned_at FROM ai_conversations c "
               "WHERE username = ?")
        params: list = [username]
        q = (q or "").strip()[:200]
        if q:
            like = "%" + q.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_") + "%"
            sql += (" AND (title LIKE ? ESCAPE '\\' OR EXISTS (SELECT 1 FROM ai_messages m "
                    "WHERE m.conversation_id = c.id AND m.content LIKE ? ESCAPE '\\'))")
            params += [like, like]
        # pinned first (newest pin on top), then the rest newest first; a pinned one is
        # listed even when it is older than the newest `limit`
        rows = self.conn.execute(sql + " ORDER BY (pinned_at IS NULL), pinned_at DESC, updated_at DESC, id DESC "
                                 "LIMIT ?", (*params, limit + AI_MAX_PINNED)).fetchall()
        out = [dict(r) for r in rows]
        pinned = [r for r in out if r.get("pinned_at")]
        return pinned + [r for r in out if not r.get("pinned_at")][:limit]

    def ai_pin_conversation(self, conversation_id: int, username: str, pinned: bool) -> str:
        """'ok', 'not_found' or 'full' (already AI_MAX_PINNED pinned)."""
        now = _dt_to_str(datetime.utcnow())
        with self._lock:
            try:
                row = self.conn.execute("SELECT pinned_at FROM ai_conversations WHERE id = ? AND username = ?",
                                        (conversation_id, username)).fetchone()
                if not row:
                    return "not_found"
                if pinned and not row[0]:
                    n = self.conn.execute("SELECT COUNT(*) FROM ai_conversations WHERE username = ? "
                                          "AND pinned_at IS NOT NULL", (username,)).fetchone()[0]
                    if n >= AI_MAX_PINNED:
                        return "full"
                if bool(row[0]) != pinned:
                    self.conn.execute("UPDATE ai_conversations SET pinned_at = ? WHERE id = ? AND username = ?",
                                      (now if pinned else None, conversation_id, username))
                    self.conn.commit()
                return "ok"
            except Exception:
                self._rollback_safely()
                raise

    def ai_rename_conversation(self, conversation_id: int, username: str, title: str) -> bool:
        with self._lock:
            try:
                cur = self.conn.execute("UPDATE ai_conversations SET title = ? WHERE id = ? AND username = ?",
                                        (title[:200], conversation_id, username))
                self.conn.commit()
                return cur.rowcount > 0
            except Exception:
                self._rollback_safely()
                raise

    def ai_delete_conversation(self, conversation_id: int, username: str) -> bool:
        with self._lock:
            try:
                cur = self.conn.execute("DELETE FROM ai_conversations WHERE id = ? AND username = ?",
                                        (conversation_id, username))
                if cur.rowcount:
                    self.conn.execute("DELETE FROM ai_messages WHERE conversation_id = ?",
                                      (conversation_id,))
                self.conn.commit()
                return cur.rowcount > 0
            except Exception:
                self._rollback_safely()
                raise

    def ai_prune(self, days: int) -> int:
        if days <= 0:
            return 0
        cutoff = _dt_to_str(datetime.utcnow() - timedelta(days=days))
        with self._lock:
            try:
                # a pinned conversation is kept: the user marked it as one to keep
                ids = [r[0] for r in self.conn.execute(
                    "SELECT id FROM ai_conversations WHERE updated_at < ? AND pinned_at IS NULL",
                    (cutoff,)).fetchall()]
                for i in ids:
                    self.conn.execute("DELETE FROM ai_messages WHERE conversation_id = ?", (i,))
                    self.conn.execute("DELETE FROM ai_conversations WHERE id = ?", (i,))
                self.conn.commit()
                return len(ids)
            except Exception:
                self._rollback_safely()
                raise

    # --- scheduled questions (1.39) ---------------------------------------------------
    AI_SCHEDULE_FIELDS = ("name", "username", "server", "llm", "lang", "question", "cron", "recipients",
                          "notify", "pdf", "enabled")

    def ai_schedules(self) -> list[dict]:
        rows = self.conn.execute("SELECT * FROM ai_schedules ORDER BY id").fetchall()
        return [dict(r) for r in rows]

    def ai_schedule(self, sid: int) -> dict | None:
        r = self.conn.execute("SELECT * FROM ai_schedules WHERE id = ?", (int(sid),)).fetchone()
        return dict(r) if r else None

    def ai_schedule_save(self, values: dict, sid: int | None = None) -> int:
        """Insert (sid None) or update the given AI_SCHEDULE_FIELDS; returns the id."""
        vals = {k: values[k] for k in self.AI_SCHEDULE_FIELDS if k in values}
        now = _dt_to_str(datetime.utcnow())
        with self._lock:
            try:
                if sid is None:
                    cols = list(vals) + ["created_at", "updated_at"]
                    cur = self.conn.execute(
                        f"INSERT INTO ai_schedules ({', '.join(cols)}) VALUES ({', '.join('?' * len(cols))})",  # nosec B608 - whitelisted column names, bound values
                        [*vals.values(), now, now])
                    sid = cur.lastrowid
                else:
                    sets = ", ".join(f"{k} = ?" for k in vals)
                    self.conn.execute(f"UPDATE ai_schedules SET {sets}, updated_at = ? WHERE id = ?",  # nosec B608 - whitelisted column names, bound values
                                      [*vals.values(), now, int(sid)])
                self.conn.commit()
            except Exception:
                self._rollback_safely()
                raise
        return int(sid)

    def ai_schedule_delete(self, sid: int) -> bool:
        with self._lock:
            try:
                n = self.conn.execute("DELETE FROM ai_schedules WHERE id = ?", (int(sid),)).rowcount
                self.conn.commit()
            except Exception:
                self._rollback_safely()
                raise
        return n > 0

    def ai_schedule_ran(self, sid: int, status: str, error: str = "", conversation_id: int | None = None) -> None:
        from glogarch.utils.sanitize import sanitize
        with self._lock:
            try:
                self.conn.execute(
                    "UPDATE ai_schedules SET last_run_at = ?, last_status = ?, last_error = ?, "
                    "last_conversation_id = COALESCE(?, last_conversation_id) WHERE id = ?",
                    (_dt_to_str(datetime.utcnow()), str(status)[:20], sanitize(str(error or ""))[:500],
                     conversation_id, int(sid)))
                self.conn.commit()
            except Exception:
                self._rollback_safely()
                raise

    def ai_add_usage(self, tokens: int, when: datetime | None = None, *, llm: str = "",
                     username: str = "") -> None:
        day = (when or datetime.utcnow()).strftime("%Y-%m-%d")
        with self._lock:
            try:
                self.conn.execute(
                    "INSERT INTO ai_usage (day, tokens, calls) VALUES (?, ?, 1) ON CONFLICT (day) "
                    "DO UPDATE SET tokens = tokens + excluded.tokens, calls = calls + 1", (day, int(tokens)))
                self.conn.execute(
                    "INSERT INTO ai_usage_detail (day, llm, username, tokens, calls) VALUES (?, ?, ?, ?, 1) "
                    "ON CONFLICT (day, llm, username) DO UPDATE SET tokens = tokens + excluded.tokens, "
                    "calls = calls + 1", (day, str(llm or ""), str(username or ""), int(tokens)))
                self.conn.commit()
            except Exception:
                self._rollback_safely()
                raise

    def ai_usage(self, when: datetime | None = None, *, llm: str | None = None,
                 username: str | None = None) -> dict:
        """Tokens today and this month (UTC): the site total, or one LLM server's /
        one user's (counted from 1.36 on) when `llm` / `username` is given."""
        now = when or datetime.utcnow()
        day = now.strftime("%Y-%m-%d")
        month = now.strftime("%Y-%m")
        if llm is None and username is None:
            d = self.conn.execute("SELECT COALESCE(SUM(tokens), 0) FROM ai_usage WHERE day = ?", (day,)).fetchone()[0]
            m = self.conn.execute("SELECT COALESCE(SUM(tokens), 0) FROM ai_usage WHERE day LIKE ?",
                                  (month + "-%",)).fetchone()[0]
            return {"day": int(d), "month": int(m)}
        cond, args = [], []
        if llm is not None:
            cond.append("llm = ?")
            args.append(llm)
        if username is not None:
            cond.append("username = ?")
            args.append(username)
        where = " AND ".join(cond)
        d = self.conn.execute(f"SELECT COALESCE(SUM(tokens), 0) FROM ai_usage_detail WHERE day = ? AND {where}",  # nosec B608 - fixed column names, bound values
                              (day, *args)).fetchone()[0]
        m = self.conn.execute(f"SELECT COALESCE(SUM(tokens), 0) FROM ai_usage_detail WHERE day LIKE ? AND {where}",  # nosec B608 - fixed column names, bound values
                              (month + "-%", *args)).fetchone()[0]
        return {"day": int(d), "month": int(m)}

    def list_report_history(self, limit: int = 50) -> list[dict]:
        rows = self.conn.execute(
            "SELECT * FROM report_history ORDER BY id DESC LIMIT ?", (limit,)
        ).fetchall()
        return [dict(r) for r in rows]

    def get_report_history_entry(self, hist_id: int) -> dict | None:
        r = self.conn.execute("SELECT * FROM report_history WHERE id = ?", (hist_id,)).fetchone()
        return dict(r) if r else None

    def prune_report_history(self, days: int = 180) -> list[str]:
        """Delete report_history rows older than `days` and return the file paths
        that were removed (so the caller can unlink the PDFs + sidecars)."""
        cutoff = _dt_to_str(datetime.utcnow() - timedelta(days=days))
        with self._lock:
            try:
                rows = self.conn.execute(
                    "SELECT file_path FROM report_history WHERE created_at < ?", (cutoff,)
                ).fetchall()
                paths = [r["file_path"] for r in rows if r["file_path"]]
                self.conn.execute("DELETE FROM report_history WHERE created_at < ?", (cutoff,))
                self.conn.commit()
                return paths
            except Exception:
                self._rollback_safely()
                raise

    def update_schedule_last_run(
        self, name: str, when: datetime | None = None
    ) -> None:
        """Update schedules.last_run_at for the named schedule.

        Locked because callers used to do `db.conn.execute(UPDATE ...); db.conn.commit()`
        directly. With long-running exports calling self.update_job() every batch
        from a worker thread, and other unlocked writers from the asyncio loop,
        the shared sqlite3.Connection's transaction-state tracker raced and
        Python auto-issued BEGIN while a tx was already open, yielding
        OperationalError("cannot start a transaction within a transaction") —
        which then aborted a whole index in the OpenSearch exporter.
        """
        when = when or datetime.utcnow()
        with self._lock:
            try:
                self.conn.execute(
                    "UPDATE schedules SET last_run_at = ? WHERE name = ?",
                    (_dt_to_str(when), name),
                )
                self.conn.commit()
            except Exception:
                self._rollback_safely()
                raise

    def recover_stuck_importing(self) -> int:
        """Flip any archive stuck in IMPORTING back to COMPLETED. Called at
        service startup: an archive flips to IMPORTING while an import reads it,
        and the importer's finally block flips it back — but if the process was
        killed (-9 / OOM / crash / a restart mid-import, e.g. during an upgrade),
        the row stays IMPORTING and the per-archive lock makes it un-importable
        forever. On startup no import can be running, so any IMPORTING row is
        stale. Returns the number of rows recovered.
        """
        with self._lock:
            try:
                n = self.conn.execute(
                    "UPDATE archives SET status = 'completed' WHERE status = 'importing'"
                ).rowcount
                self.conn.commit()
                if n:
                    import logging
                    logging.getLogger("glogarch.db").warning(
                        "Recovered %d archive(s) stuck in IMPORTING state on startup", n
                    )
                return n
            except Exception:
                self._rollback_safely()
                raise

    def cleanup_stale_running_jobs(self) -> int:
        """Mark all jobs.status='running' as failed. Called at service startup —
        any 'running' rows are from a previous process that died (restart, OOM,
        crash), so they can never finish. Returns the number of rows updated.
        """
        now = _dt_to_str(datetime.utcnow())
        with self._lock:
            try:
                rows = self.conn.execute(
                    "SELECT id, messages_done, messages_total FROM jobs WHERE status='running'"
                ).fetchall()
                for row in rows:
                    job_id, done, total = row[0], row[1] or 0, row[2] or 0
                    if done > 0:
                        msg = (f"Interrupted by service restart "
                               f"({done:,} / {total:,} processed, partial files cleaned up)")
                    else:
                        msg = "Interrupted by service restart"
                    self.conn.execute(
                        "UPDATE jobs SET status='failed', error_message=?, completed_at=? WHERE id=?",
                        (msg, now, job_id),
                    )
                self.conn.commit()
                return len(rows)
            except Exception:
                self._rollback_safely()
                raise

    # --- Import History ---

    def record_import(self, record: ImportHistoryRecord) -> int:
        with self._lock:
            try:
                cur = self.conn.execute(
                    """INSERT INTO import_history (archive_id, target_server, messages_sent, imported_at, job_id)
                       VALUES (?, ?, ?, ?, ?)""",
                    (
                        record.archive_id,
                        record.target_server,
                        record.messages_sent,
                        _dt_to_str(record.imported_at),
                        record.job_id,
                    ),
                )
                self.conn.commit()
                return cur.lastrowid  # type: ignore[return-value]
            except Exception:
                self._rollback_safely()
                raise

    # --- Audit Log ---

    # one line per tool call of an AI answer, and what people search for: in the audit log only
    AUDIT_NOT_LOGGED = frozenset({"ai_tool_call", "search_started"})
    AUDIT_WARN = frozenset({"login_failed", "login_limited", "login_code_paused", "two_step_reset", "archive_deleted"})

    def audit(self, action: str, detail: str = "", username: str = "", ip_address: str = "") -> None:
        """Record an audit log entry, and write the same entry to the system log."""
        from glogarch.utils.sanitize import sanitize
        if action not in self.AUDIT_NOT_LOGGED:
            write = log.warning if action in self.AUDIT_WARN or action.endswith("_failed") else log.info
            write("Audit", action=action, user=username or "-", ip=ip_address or "-",
                  detail=(sanitize(detail) or "")[:300])
        with self._lock:
            try:
                self.conn.execute(
                    "INSERT INTO audit_log (timestamp, username, action, detail, ip_address) VALUES (?, ?, ?, ?, ?)",
                    (_dt_to_str(datetime.utcnow()), username, action, (sanitize(detail) or "")[:500], ip_address),
                )
                self.conn.commit()
            except Exception:
                self._rollback_safely()
                raise

    # --- two-step sign-in (1.69, web/two_step.py) ---

    def two_step(self, account: str) -> dict | None:
        r = self.conn.execute("SELECT * FROM two_step WHERE account = ?", (account,)).fetchone()
        if (r["created_at"] if r else None) != self.two_step_since().get(account):
            self._two_step_since = None     # changed by the command line, another process
        return dict(r) if r else None

    def two_step_since(self) -> dict[str, str]:
        """{account: when it was turned on}. From memory, because every request asks (authz.second_step_done).
        What the command line turns off is noticed when that account signs in: every sign-in reads two_step()."""
        since = self._two_step_since        # once: another thread may forget it in between
        if since is None:
            since = self._two_step_since = {r["account"]: r["created_at"] for r in
                                            self.conn.execute("SELECT account, created_at FROM two_step").fetchall()}
        return since

    def two_step_accounts(self) -> list[dict]:
        """Every account with two-step sign-in, without the secret."""
        return [{"account": r["account"], "created_at": r["created_at"], "used_at": r["used_at"],
                 "recovery_left": len(json.loads(r["recovery"]))}
                for r in self.conn.execute("SELECT * FROM two_step ORDER BY account").fetchall()]

    def two_step_on(self, account: str, secret: str, last_step: int, recovery: list[str]) -> bool:
        """False when the account has it already (two browsers setting it up at once)."""
        now = _dt_to_str(datetime.utcnow())
        with self._lock:
            try:
                c = self.conn.execute(
                    "INSERT OR IGNORE INTO two_step (account, secret, last_step, recovery, created_at, used_at) "
                    "VALUES (?, ?, ?, ?, ?, ?)", (account, secret, last_step, json.dumps(recovery), now, now))
                self.conn.commit()
                self._two_step_since = None
                return c.rowcount == 1
            except Exception:
                self._rollback_safely()
                raise

    def two_step_off(self, account: str) -> bool:
        with self._lock:
            try:
                c = self.conn.execute("DELETE FROM two_step WHERE account = ?", (account,))
                self.conn.commit()
                self._two_step_since = None
                return c.rowcount == 1
            except Exception:
                self._rollback_safely()
                raise

    def two_step_recovery(self, account: str, recovery: list[str]) -> None:
        with self._lock:
            try:
                self.conn.execute("UPDATE two_step SET recovery = ? WHERE account = ?", (json.dumps(recovery), account))
                self.conn.commit()
            except Exception:
                self._rollback_safely()
                raise

    def two_step_use(self, account: str, decide):
        """Reads the row, lets `decide(row)` say what changes, and writes that, all under the lock: many
        requests sent at once cannot use one code twice or get past the count of wrong ones."""
        with self._lock:
            try:
                row = self.two_step(account)
                if row is None:
                    return None
                change, result = decide(row)
                if change:
                    if not change.get("fails"):
                        change["used_at"] = _dt_to_str(datetime.utcnow())
                    cols = [c for c in ("last_step", "recovery", "fails", "wait_until", "used_at") if c in change]
                    self.conn.execute("UPDATE two_step SET " + ", ".join(f"{c} = ?" for c in cols)  # nosec B608 - fixed column names
                                      + " WHERE account = ?", [change[c] for c in cols] + [account])
                    self.conn.commit()
                return result
            except Exception:
                self._rollback_safely()
                raise

    def audit_knows_user(self, username: str) -> bool:
        """Whether this name has signed in here before (the session user of any audit entry)."""
        return bool(username) and self.conn.execute(
            "SELECT 1 FROM audit_log WHERE username = ? COLLATE NOCASE LIMIT 1", (username,)).fetchone() is not None

    def list_audit(self, limit: int = 200) -> list[dict]:
        """Get recent audit log entries."""
        rows = self.conn.execute(
            "SELECT * FROM audit_log ORDER BY id DESC LIMIT ?", (limit,)
        ).fetchall()
        return [dict(r) for r in rows]

    def query_audit(self, username: str | None = None, action: str | None = None,
                    time_from: str | None = None, time_to: str | None = None,
                    limit: int = 100, offset: int = 0) -> tuple[list[dict], int]:
        """Filtered, paged view of jt-glogarch's OWN operation log.

        Separate from `api_audit`, which records what happened on Graylog via
        the nginx syslog feed. This table answers "who did what in THIS tool" —
        who deleted archives, changed settings, ran a search. It was written
        from day one and had no interface at all, so the only way to read it
        was to open the database by hand.
        """
        where, params = [], []
        if username:
            where.append("username LIKE ?")
            params.append(f"%{username}%")
        if action:
            where.append("action LIKE ?")
            params.append(f"%{action}%")
        if time_from:
            where.append("timestamp >= ?")
            params.append(time_from)
        if time_to:
            where.append("timestamp <= ?")
            params.append(time_to)
        w = (" WHERE " + " AND ".join(where)) if where else ""
        total = self.conn.execute(
            f"SELECT COUNT(*) FROM audit_log{w}", params  # nosec B608 - fixed literal fragments; values bound
        ).fetchone()[0]
        rows = self.conn.execute(
            f"SELECT * FROM audit_log{w} ORDER BY id DESC LIMIT ? OFFSET ?",  # nosec B608 - same
            params + [max(1, min(int(limit), 500)), max(0, int(offset))],
        ).fetchall()
        return [dict(r) for r in rows], total

    def distinct_audit_actions(self) -> list[str]:
        """Action names actually present, for the filter dropdown."""
        return [r[0] for r in self.conn.execute(
            "SELECT DISTINCT action FROM audit_log ORDER BY action") if r[0]]

    # --- API Audit ---

    def backfill_audit_usernames(
        self,
        ip_user_pairs: list[tuple[str, str]],
        default_user: str = "",
    ) -> int:
        """Fill in missing api_audit.username values.

        Strategy:
          1. For each (ip, user) pair, set username=user where remote_addr=ip
             and username is currently blank ('' or '-').
          2. Then, if default_user is non-empty, fill any remaining blanks.
        Returns total rows updated.

        Locked because the audit listener runs this periodically from the
        asyncio event-loop thread, while exporters/importers run in worker
        threads and write via update_job() every batch. Bypassing _lock here
        produced a race on the shared sqlite3.Connection's transaction-state
        tracker that surfaced as
        OperationalError("cannot start a transaction within a transaction")
        on a random concurrent write — causing one OpenSearch export index
        to be skipped in a long-running scheduled run.
        """
        if not ip_user_pairs and not default_user:
            return 0
        total = 0
        with self._lock:
            try:
                for ip, user in ip_user_pairs:
                    if not ip or not user:
                        continue
                    cnt = self.conn.execute(
                        "UPDATE api_audit SET username = ? "
                        "WHERE remote_addr = ? AND (username = '' OR username = '-')",
                        (user, ip),
                    ).rowcount
                    total += cnt
                if default_user:
                    cnt = self.conn.execute(
                        "UPDATE api_audit SET username = ? "
                        "WHERE username = '' OR username = '-'",
                        (default_user,),
                    ).rowcount
                    total += cnt
                if total:
                    self.conn.commit()
                return total
            except Exception:
                self._rollback_safely()
                raise

    def api_audit_rows_to_name(self, ops: list[str], days: int = 400) -> list[dict]:
        """Audit rows a resource name may be missing from: creates of `ops`, and rows whose
        target is a "<label>:<id>..." placeholder (audit.names.fill_stored decides)."""
        since = _dt_to_str(datetime.utcnow() - timedelta(days=days))
        marks = ",".join("?" * len(ops)) or "''"
        cur = self.conn.execute(
            f"SELECT id, timestamp, operation, status_code, request_time_ms, request_body, target_name "  # nosec B608 - placeholders only
            f"FROM api_audit WHERE created_at >= ? AND (operation IN ({marks}) OR target_name LIKE '%...')",
            (since, *ops))
        cols = [d[0] for d in cur.description]
        return [dict(zip(cols, r)) for r in cur.fetchall()]

    def set_api_audit_target_names(self, pairs: list[tuple[int, str]]) -> int:
        """Give audit rows the resource name found for them (id, name)."""
        if not pairs:
            return 0
        with self._lock:
            try:
                n = 0
                for rid, name in pairs:
                    n += self.conn.execute("UPDATE api_audit SET target_name = ? WHERE id = ?",
                                           (name, rid)).rowcount
                self.conn.commit()
                return n
            except Exception:
                self._rollback_safely()
                raise

    def insert_api_audit_batch(self, entries: list[dict]) -> int:
        """Batch insert parsed API audit entries."""
        if not entries:
            return 0
        with self._lock:
            try:
                self.conn.executemany(
                    """INSERT INTO api_audit
                       (server_name, timestamp, remote_addr, username, method, uri,
                        query_string, status_code, request_body, user_agent,
                        request_time_ms, operation, is_sensitive, target_name, created_at)
                       VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
                    [
                        (
                            e.get("server_name", ""),
                            e.get("timestamp", ""),
                            e.get("remote_addr", ""),
                            e.get("username", ""),
                            e.get("method", ""),
                            e.get("uri", ""),
                            e.get("query_string", ""),
                            e.get("status_code", 0),
                            e.get("request_body"),
                            e.get("user_agent", ""),
                            e.get("request_time_ms", 0.0),
                            e.get("operation", ""),
                            1 if e.get("is_sensitive") else 0,
                            e.get("target_name", ""),
                            _dt_to_str(datetime.utcnow()),
                        )
                        for e in entries
                    ],
                )
                self.conn.commit()
                return len(entries)
            except Exception:
                self._rollback_safely()
                raise

    def list_api_audit(
        self, limit: int = 100, offset: int = 0,
        username: str = "", method: str = "", uri: str = "",
        status_code: str = "", sensitive_only: bool = False,
        time_from: str = "", time_to: str = "", sort: str = "", order: str = "desc",
    ) -> tuple[list[dict], int]:
        """Paginated API audit listing with filters. Returns (items, total).
        `sort`: a key of AUDIT_SORT (else newest first), applied before paging."""
        where = ["1=1"]
        params: list = []
        if username:
            where.append("username LIKE ?")
            params.append(f"%{username}%")
        if method:
            where.append("method = ?")
            params.append(method)
        if uri:
            where.append("uri LIKE ?")
            params.append(f"%{uri}%")
        if status_code:
            if status_code.endswith("xx"):
                base = int(status_code[0]) * 100
                where.append("status_code >= ? AND status_code < ?")
                params.extend([base, base + 100])
            else:
                where.append("status_code = ?")
                params.append(int(status_code))
        if sensitive_only:
            where.append("is_sensitive = 1")
        if time_from:
            where.append("timestamp >= ?")
            params.append(time_from)
        if time_to:
            where.append("timestamp <= ?")
            params.append(time_to)

        w = " AND ".join(where)
        total = self.conn.execute(f"SELECT COUNT(*) FROM api_audit WHERE {w}", params).fetchone()[0]  # nosec B608 - w joins fixed literal fragments; every user value is bound in params
        rows = self.conn.execute(
            f"SELECT * FROM api_audit WHERE {w} ORDER BY {_order_by(AUDIT_SORT, sort, order)}id DESC LIMIT ? OFFSET ?",  # nosec B608 - w joins fixed literal fragments, sort from a fixed map; every user value is bound in params
            params + [limit, offset],
        ).fetchall()
        return [dict(r) for r in rows], total

    def get_api_audit_entry(self, entry_id: int) -> dict | None:
        row = self.conn.execute("SELECT * FROM api_audit WHERE id = ?", (entry_id,)).fetchone()
        return dict(row) if row else None

    def get_api_audit_stats(self, hours: int = 24) -> dict:
        if hours > 0:
            cutoff = _dt_to_str(datetime.utcnow() - timedelta(hours=hours))
            where, params = "WHERE timestamp >= ?", (cutoff,)
        else:
            where, params = "", ()
        total = self.conn.execute(
            f"SELECT COUNT(*) FROM api_audit {where}", params  # nosec B608 - where is one of two fixed literals; cutoff bound in params
        ).fetchone()[0]
        users = self.conn.execute(
            f"SELECT COUNT(DISTINCT username) FROM api_audit {where}", params  # nosec B608 - where is one of two fixed literals; cutoff bound in params
        ).fetchone()[0]
        login_failures = self.conn.execute(
            f"SELECT COUNT(*) FROM api_audit {where + (' AND' if where else 'WHERE')} operation = 'auth.login' AND status_code >= 400", params  # nosec B608 - where is one of two fixed literals; cutoff bound in params
        ).fetchone()[0]
        sensitive = self.conn.execute(
            f"SELECT COUNT(*) FROM api_audit {where + (' AND' if where else 'WHERE')} is_sensitive = 1", params  # nosec B608 - where is one of two fixed literals; cutoff bound in params
        ).fetchone()[0]
        # Hourly sparkline data (last 24 hours)
        sparkline = {"ops": [], "login_failures": [], "sensitive": []}
        try:
            now = datetime.utcnow()
            for i in range(23, -1, -1):
                h_start = _dt_to_str(now - timedelta(hours=i + 1))
                h_end = _dt_to_str(now - timedelta(hours=i))
                hour_label = (now - timedelta(hours=i)).strftime("%H:00")
                ops = self.conn.execute(
                    "SELECT COUNT(*) FROM api_audit WHERE timestamp >= ? AND timestamp < ?",
                    (h_start, h_end)
                ).fetchone()[0]
                errs = self.conn.execute(
                    "SELECT COUNT(*) FROM api_audit WHERE timestamp >= ? AND timestamp < ? AND operation = 'auth.login' AND status_code >= 400",
                    (h_start, h_end)
                ).fetchone()[0]
                sens = self.conn.execute(
                    "SELECT COUNT(*) FROM api_audit WHERE timestamp >= ? AND timestamp < ? AND is_sensitive = 1",
                    (h_start, h_end)
                ).fetchone()[0]
                sparkline["ops"].append({"day": hour_label, "count": ops})
                sparkline["login_failures"].append({"day": hour_label, "count": errs})
                sparkline["sensitive"].append({"day": hour_label, "count": sens})
        except Exception as e:
            log.warning("Audit sparkline query failed - the audit dashboard will show empty charts", error=str(e))

        return {
            "total": total,
            "unique_users": users,
            "login_failures": login_failures,
            "sensitive": sensitive,
            "sparkline": sparkline,
        }

    # actions in jt-glogarch's own log that change or remove something (the "important" tile)
    APP_AUDIT_IMPORTANT = ("%delete%", "%remove%", "%clear%", "%password%", "%uninstall%", "%disconnect%",
                           "%_saved", "%toggle%", "%restore%")

    def identity_get(self, server: str, key: str) -> tuple[dict | None, str | None]:
        row = self.conn.execute("SELECT v, updated_at FROM identity_cache WHERE server = ? AND k = ?",
                                (server, key)).fetchone()
        if not row:
            return None, None
        try:
            return json.loads(row[0]), row[1]
        except ValueError:
            log.warning("Identity cache entry unreadable", server=server, key=key)
            return None, row[1]

    def identity_set(self, server: str, key: str, value) -> None:
        with self._lock:
            try:
                self.conn.execute(
                    "INSERT INTO identity_cache (server, k, v, updated_at) VALUES (?, ?, ?, ?) "
                    "ON CONFLICT(server, k) DO UPDATE SET v = excluded.v, updated_at = excluded.updated_at",
                    (server, key, json.dumps(value, ensure_ascii=False), _dt_to_str(datetime.utcnow())))
                self.conn.commit()
            except Exception:
                self._rollback_safely()
                raise

    # ---- Cluster Ops (1.42) -------------------------------------------------- #

    def ops_get(self, server: str, key: str):
        """(value, updated_at) of one Cluster Ops state entry, (None, None) when absent."""
        row = self.conn.execute("SELECT v, updated_at FROM ops_state WHERE server = ? AND k = ?",
                                (server, key)).fetchone()
        if not row:
            return None, None
        try:
            return json.loads(row[0]), row[1]
        except ValueError:
            log.warning("Cluster Ops state entry unreadable", server=server, key=key)
            return None, row[1]

    def ops_set(self, server: str, key: str, value) -> None:
        with self._lock:
            try:
                self.conn.execute(
                    "INSERT INTO ops_state (server, k, v, updated_at) VALUES (?, ?, ?, ?) "
                    "ON CONFLICT(server, k) DO UPDATE SET v = excluded.v, updated_at = excluded.updated_at",
                    (server, key, json.dumps(value, ensure_ascii=False), _dt_to_str(datetime.utcnow())))
                self.conn.commit()
            except Exception:
                self._rollback_safely()
                raise

    # --- off-site copies and restore drills (1.65) ----------------------------------------------

    _OFFSITE_JOIN = ("FROM archives a LEFT JOIN offsite_copies c ON c.target = ? AND c.file_path = a.file_path "
                     "AND c.db_sha = a.checksum_sha256 WHERE a.status = 'completed'")

    def offsite_pending(self, target: str, run_start: datetime, bad_since: datetime, limit: int = 200) -> list[dict]:
        """Archives without a good copy on this target, newest first. Left out: what this run already
        tried, and archives whose own file was missing or damaged when looked at after `bad_since`."""
        rows = self.conn.execute(
            f"""SELECT a.file_path, a.checksum_sha256, a.file_size_bytes, c.attempts {self._OFFSITE_JOIN}
                AND (c.status IS NULL OR (c.status = 'failed' AND c.tried_at < ?)
                     OR (c.status = 'bad_local' AND c.tried_at < ?))
                ORDER BY a.time_from DESC, a.id DESC LIMIT ?""",  # nosec B608 - fixed SQL fragment, values are bound
            (target, _dt_to_str(run_start), _dt_to_str(bad_since), limit)).fetchall()
        return [dict(r) for r in rows]

    def offsite_counts(self, target: str) -> dict:
        r = self.conn.execute(
            f"""SELECT COUNT(*) AS archives, COALESCE(SUM(a.file_size_bytes), 0) AS bytes,
                       COALESCE(SUM(c.status = 'ok'), 0) AS copied,
                       COALESCE(SUM(CASE WHEN c.status = 'ok' THEN a.file_size_bytes ELSE 0 END), 0) AS copied_bytes,
                       COALESCE(SUM(c.status IN ('failed', 'bad_local')), 0) AS failed,
                       MIN(CASE WHEN c.status IS NULL OR c.status <> 'ok' THEN a.time_from END) AS oldest_pending,
                       MAX(c.copied_at) AS last_copied_at {self._OFFSITE_JOIN}""",  # nosec B608 - fixed SQL fragment
            (target,)).fetchone()
        return dict(r)

    def offsite_problems(self, target: str, limit: int = 50) -> list[dict]:
        rows = self.conn.execute(
            f"""SELECT a.file_path, c.status, c.error, c.attempts, c.tried_at {self._OFFSITE_JOIN}
                AND c.status IN ('failed', 'bad_local') ORDER BY c.tried_at DESC LIMIT ?""",  # nosec B608 - as above
            (target, limit)).fetchall()
        return [dict(r) for r in rows]

    def offsite_record(self, target: str, file_path: str, *, db_sha: str, status: str, sha256: str = "",
                       size: int = 0, key: str = "", error: str | None = None) -> None:
        now = _dt_to_str(datetime.utcnow())
        with self._lock:
            try:
                self.conn.execute(
                    """INSERT INTO offsite_copies (target, file_path, db_sha, sha256, size, key, status, error,
                                                   attempts, tried_at, copied_at)
                       VALUES (?, ?, ?, ?, ?, ?, ?, ?, 1, ?, ?)
                       ON CONFLICT(target, file_path) DO UPDATE SET db_sha = excluded.db_sha, sha256 = excluded.sha256,
                           size = excluded.size, key = excluded.key, status = excluded.status, error = excluded.error,
                           attempts = offsite_copies.attempts + 1, tried_at = excluded.tried_at,
                           copied_at = excluded.copied_at""",
                    (target, file_path, db_sha, sha256, size, key, status, error, now, now if status == "ok" else None))
                self.conn.commit()
            except Exception:
                self._rollback_safely()
                raise

    def drill_candidates(self, max_messages: int, target: str = "", limit: int = 20) -> list[dict]:
        """Random archives to restore: with records, not over the limit, not one of the last 50 tried.
        With `target`, only archives that have a good copy there (its name and hash come along)."""
        join = ("JOIN offsite_copies c ON c.target = ? AND c.file_path = a.file_path AND c.db_sha = a.checksum_sha256 "
                "AND c.status = 'ok'") if target else ""
        cols = ", c.key AS copy_key, c.sha256 AS copy_sha" if target else ""
        rows = self.conn.execute(
            f"""SELECT a.file_path, a.checksum_sha256, a.file_size_bytes, a.message_count, a.server_name,
                       a.stream_name, a.time_from, a.time_to{cols}
                FROM archives a {join} WHERE a.status = 'completed' AND a.message_count BETWEEN 1 AND ?
                ORDER BY a.file_path IN (SELECT file_path FROM restore_drills ORDER BY id DESC LIMIT 50), RANDOM()
                LIMIT ?""",  # nosec B608 - fixed SQL fragments, values are bound
            ((target, max_messages, limit) if target else (max_messages, limit))).fetchall()
        return [dict(r) for r in rows]

    def drill_add(self, row: dict) -> int:
        cols = ("started_at", "finished_at", "started_by", "source", "status", "file_path", "server_name", "stream_name",
                "time_from", "time_to", "expected", "read_count", "indexed", "sampled", "sha256", "target", "seconds",
                "error", "job_id")
        vals = [_dt_to_str(v) if isinstance(v := row.get(c), datetime) else v for c in cols]
        with self._lock:
            try:
                cur = self.conn.execute(
                    f"INSERT INTO restore_drills ({', '.join(cols)}) VALUES ({', '.join('?' * len(cols))})",  # nosec B608 - fixed column names
                    [("" if v is None and c not in ("finished_at", "stream_name", "time_from", "time_to", "error", "job_id")
                      else v) for c, v in zip(cols, vals)])
                self.conn.commit()
                return int(cur.lastrowid)
            except Exception:
                self._rollback_safely()
                raise

    def drill_list(self, limit: int = 100) -> list[dict]:
        return [dict(r) for r in self.conn.execute(
            "SELECT * FROM restore_drills ORDER BY id DESC LIMIT ?", (limit,)).fetchall()]

    def perf_add(self, server: str, at: float, sample: dict) -> None:
        with self._lock:
            try:
                self.conn.execute("INSERT OR REPLACE INTO ops_perf (server, at, v) VALUES (?, ?, ?)",
                                  (server, float(at), json.dumps(sample, ensure_ascii=False, separators=(",", ":"))))
                self.conn.commit()
            except Exception:
                self._rollback_safely()
                raise

    def perf_rows(self, server: str, since: float, limit: int = 0, every: int = 1) -> list[dict]:
        """Performance samples from `since` on, oldest first; `limit` = only the newest that many,
        `every` = only each n-th sample (a week of them for a chart)."""
        rows = self.conn.execute(
            "SELECT v FROM (SELECT v, at, ROW_NUMBER() OVER (ORDER BY at DESC) AS n FROM ops_perf "
            "WHERE server = ? AND at >= ?) WHERE (n - 1) % ? = 0 ORDER BY at DESC LIMIT ?",
            (server, float(since), max(1, int(every)), int(limit) if limit else -1)).fetchall()
        out = []
        for r in reversed(rows):
            try:
                out.append(json.loads(r[0]))
            except ValueError:
                log.warning("Performance sample unreadable", server=server)
        return out

    def perf_last(self, server: str) -> dict | None:
        rows = self.perf_rows(server, 0, limit=1)
        return rows[0] if rows else None

    def perf_prune(self, server: str, days: int) -> int:
        with self._lock:
            try:
                n = self.conn.execute("DELETE FROM ops_perf WHERE server = ? AND at < ?",
                                      (server, time.time() - max(1, int(days)) * 86400)).rowcount
                self.conn.commit()
                return n
            except Exception:
                self._rollback_safely()
                raise

    def ops_add_failures(self, server: str, groups: list[dict]) -> None:
        """Add counted failures: each group {day, kind, field, ftype, index_set, count, first_at,
        last_at, last_index, samples}; samples merged (distinct, at most 5)."""
        if not groups:
            return
        with self._lock:
            try:
                for g in groups:
                    key = (server, g["day"], g["kind"], g.get("field", ""), g.get("ftype", ""), g.get("index_set", ""))
                    row = self.conn.execute(
                        "SELECT count, first_at, last_at, samples FROM ops_failures WHERE server=? AND day=? "
                        "AND kind=? AND field=? AND ftype=? AND index_set=?", key).fetchone()
                    if row:
                        try:
                            old = json.loads(row[3] or "[]")
                        except ValueError:
                            old = []
                        samples = list(dict.fromkeys(old + list(g.get("samples") or [])))[:5]
                        self.conn.execute(
                            "UPDATE ops_failures SET count = count + ?, first_at = MIN(first_at, ?), "
                            "last_at = MAX(last_at, ?), last_index = CASE WHEN ? >= last_at THEN ? ELSE last_index END, "
                            "samples = ? WHERE server=? AND day=? AND kind=? AND field=? AND ftype=? AND index_set=?",
                            (int(g["count"]), g["first_at"], g["last_at"], g["last_at"], g.get("last_index", ""),
                             json.dumps(samples, ensure_ascii=False)) + key)
                    else:
                        self.conn.execute(
                            "INSERT INTO ops_failures (server, day, kind, field, ftype, index_set, count, first_at, "
                            "last_at, last_index, samples) VALUES (?,?,?,?,?,?,?,?,?,?,?)",
                            key + (int(g["count"]), g["first_at"], g["last_at"], g.get("last_index", ""),
                                   json.dumps(list(g.get("samples") or [])[:5], ensure_ascii=False)))
                self.conn.commit()
            except Exception:
                self._rollback_safely()
                raise

    def ops_failures_since(self, server: str, day_from: str) -> list[dict]:
        cols = ("day", "kind", "field", "ftype", "index_set", "count", "first_at", "last_at", "last_index", "samples")
        rows = self.conn.execute(
            "SELECT day, kind, field, ftype, index_set, count, first_at, last_at, last_index, samples "
            "FROM ops_failures WHERE server = ? AND day >= ? ORDER BY day", (server, day_from)).fetchall()
        out = []
        for r in rows:
            d = dict(zip(cols, r))
            try:
                d["samples"] = json.loads(d["samples"] or "[]")
            except ValueError:
                d["samples"] = []
            out.append(d)
        return out

    def ops_source_get(self, server: str, field: str) -> dict | None:
        row = self.conn.execute("SELECT result, inferred_at, notified FROM ops_sources WHERE server=? AND field=?",
                                (server, field)).fetchone()
        if not row:
            return None
        try:
            return {"result": json.loads(row[0]), "inferred_at": row[1], "notified": json.loads(row[2] or "[]")}
        except ValueError:
            return None

    def ops_source_set(self, server: str, field: str, result: dict, notified: list) -> None:
        with self._lock:
            try:
                self.conn.execute(
                    "INSERT INTO ops_sources (server, field, result, inferred_at, notified) VALUES (?,?,?,?,?) "
                    "ON CONFLICT(server, field) DO UPDATE SET result = excluded.result, "
                    "inferred_at = excluded.inferred_at, notified = excluded.notified",
                    (server, field, json.dumps(result, ensure_ascii=False), _dt_to_str(datetime.utcnow()),
                     json.dumps(notified, ensure_ascii=False)))
                self.conn.commit()
            except Exception:
                self._rollback_safely()
                raise

    def ops_prune(self, days: int = 90) -> int:
        cut = (datetime.utcnow() - timedelta(days=max(7, int(days)))).strftime("%Y-%m-%d")
        with self._lock:
            try:
                n = self.conn.execute("DELETE FROM ops_failures WHERE day < ?", (cut,)).rowcount
                self.conn.commit()
                return n
            except Exception:
                self._rollback_safely()
                raise

    # ---- packet-capture agents (1.44) ---------------------------------------- #

    _AGENT_COLS = ("id", "server", "host", "token_hash", "created_by", "created_at", "seen_at", "status")
    _CAUGHT_COLS = ("id", "server", "host", "ts", "src", "port", "proto", "field", "ftype", "value", "index_name",
                    "failed_at", "named", "total", "refused", "bytes", "stored_at", "sent_at", "confirmed")

    def _ops_write(self, sql: str, args=()) -> sqlite3.Cursor:
        with self._lock:
            try:
                cur = self.conn.execute(sql, args)
                self.conn.commit()
                return cur
            except Exception:
                self._rollback_safely()
                raise

    def _agent_row(self, r) -> dict:
        d = dict(zip(self._AGENT_COLS, r))
        try:
            d["status"] = json.loads(d["status"] or "{}")
        except ValueError:
            d["status"] = {}
        return d

    def ops_agent_add(self, server: str, host: str, token_hash: str, user: str) -> None:
        """A new agent; the same host installed again gets the new token and loses the old one."""
        self._ops_write(
            "INSERT INTO ops_agents (server, host, token_hash, created_by, created_at) VALUES (?,?,?,?,?) "
            "ON CONFLICT(server, host) DO UPDATE SET token_hash = excluded.token_hash, "
            "created_by = excluded.created_by, created_at = excluded.created_at, seen_at = 0, status = '{}'",
            (server, host, token_hash, user, _dt_to_str(datetime.utcnow())))

    def ops_agent_by_hash(self, token_hash: str) -> dict | None:
        r = self.conn.execute("SELECT id, server, host, token_hash, created_by, created_at, seen_at, status "
                              "FROM ops_agents WHERE token_hash = ?", (token_hash,)).fetchone()
        return self._agent_row(r) if r else None

    def ops_agents(self, server: str) -> list[dict]:
        return [self._agent_row(r) for r in self.conn.execute(
            "SELECT id, server, host, token_hash, created_by, created_at, seen_at, status "
            "FROM ops_agents WHERE server = ? ORDER BY host", (server,)).fetchall()]

    def ops_agent_seen(self, agent_id: int, status: dict) -> None:
        self._ops_write("UPDATE ops_agents SET seen_at = ?, status = ? WHERE id = ?",
                        (time.time(), json.dumps(status, ensure_ascii=False), agent_id))

    def ops_agent_delete(self, server: str, agent_id: int) -> bool:
        return self._ops_write("DELETE FROM ops_agents WHERE server = ? AND id = ?", (server, agent_id)).rowcount > 0

    def ops_caught_today(self, server: str) -> tuple[int, int]:
        """(messages, bytes) stored in the last 24 hours."""
        r = self.conn.execute("SELECT COUNT(*), COALESCE(SUM(LENGTH(raw)), 0) FROM ops_caught "
                              "WHERE server = ? AND stored_at > ?", (server, time.time() - 86400)).fetchone()
        return int(r[0]), int(r[1])

    def ops_caught_add(self, row: dict) -> int | None:
        """The new row's id, or None when this message is already stored."""
        digest = hashlib.sha256(b"%.0f|%s|" % (row["ts"], row["src"].encode()) + row["raw"]).hexdigest()
        cols = ("server", "host", "ts", "src", "port", "proto", "field", "ftype", "value", "index_name", "failed_at",
                "named", "total", "refused", "bytes", "raw")
        cur = self._ops_write(
            "INSERT OR IGNORE INTO ops_caught (server, host, ts, src, port, proto, field, ftype, value, index_name, "
            "failed_at, named, total, refused, bytes, raw, digest, stored_at) "
            "VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
            tuple(row[c] for c in cols) + (digest, time.time()))
        return cur.lastrowid if cur.rowcount > 0 else None

    def ops_caught_list(self, server: str, since: float, limit: int = 200) -> list[dict]:
        rows = self.conn.execute(
            "SELECT id, server, host, ts, src, port, proto, field, ftype, value, index_name, failed_at, named, total, "
            "refused, bytes, stored_at, sent_at, confirmed FROM ops_caught WHERE server = ? AND stored_at > ? "
            "ORDER BY ts DESC LIMIT ?", (server, since, limit)).fetchall()
        return [dict(zip(self._CAUGHT_COLS, r)) for r in rows]

    def ops_caught_get(self, server: str, ids: list[int]) -> list[dict]:
        """Rows with their raw bytes."""
        out = []
        for i in ids:
            r = self.conn.execute(
                "SELECT id, server, host, ts, src, port, proto, field, ftype, value, index_name, failed_at, named, "
                "total, refused, bytes, stored_at, sent_at, confirmed, raw FROM ops_caught WHERE server = ? AND id = ?",
                (server, i)).fetchone()
            if r:
                out.append(dict(zip(self._CAUGHT_COLS + ("raw",), r)))
        return out

    def ops_caught_unsent(self, server: str, since: float, limit: int = 200) -> list[int]:
        """Those that name the refused field: a message that only holds the value may be another one."""
        return [r[0] for r in self.conn.execute(
            "SELECT id FROM ops_caught WHERE server = ? AND named = 1 AND sent_at = 0 AND stored_at > ? ORDER BY id LIMIT ?",
            (server, since, limit)).fetchall()]

    def ops_caught_unconfirmed(self, server: str, since: float, limit: int = 200) -> list[dict]:
        return [{"id": r[0], "stored_at": r[1]} for r in self.conn.execute(
            "SELECT id, stored_at FROM ops_caught WHERE server = ? AND sent_at > ? AND confirmed = 0 ORDER BY id DESC LIMIT ?",
            (server, since, limit)).fetchall()]

    def ops_caught_mark(self, server: str, ids: list[int], sent_at: float | None = None, confirmed: bool = False) -> None:
        for i in ids:
            if confirmed:
                self._ops_write("UPDATE ops_caught SET confirmed = 1 WHERE server = ? AND id = ?", (server, i))
            else:
                self._ops_write("UPDATE ops_caught SET sent_at = ? WHERE server = ? AND id = ?", (sent_at or 0, server, i))

    def ops_caught_prune(self, server: str, days: int, keep: int) -> int:
        n = self._ops_write("DELETE FROM ops_caught WHERE server = ? AND stored_at < ?",
                            (server, time.time() - max(1, int(days)) * 86400)).rowcount
        n += self._ops_write("DELETE FROM ops_caught WHERE server = ? AND id NOT IN "
                             "(SELECT id FROM ops_caught WHERE server = ? ORDER BY id DESC LIMIT ?)",
                             (server, server, keep)).rowcount
        return n

    def ipam_get(self, key: str) -> tuple[dict | list | None, str | None]:
        """(value, updated_at) of one jt-ipam cache entry, (None, None) when absent."""
        row = self.conn.execute("SELECT v, updated_at FROM ipam_cache WHERE k = ?", (key,)).fetchone()
        if not row:
            return None, None
        try:
            return json.loads(row[0]), row[1]
        except ValueError:
            log.warning("jt-ipam cache entry unreadable", key=key)
            return None, row[1]

    def ipam_set(self, key: str, value) -> None:
        with self._lock:
            try:
                self.conn.execute(
                    "INSERT INTO ipam_cache (k, v, updated_at) VALUES (?, ?, ?) "
                    "ON CONFLICT(k) DO UPDATE SET v = excluded.v, updated_at = excluded.updated_at",
                    (key, json.dumps(value, ensure_ascii=False), _dt_to_str(datetime.utcnow())))
                self.conn.commit()
            except Exception:
                self._rollback_safely()
                raise

    def app_audit_timeline(self, days: int = 30, now: datetime | None = None) -> dict:
        """jt-glogarch's own operations per LOCAL day over the last `days` days (oldest first, every
        day present): all actions and failed logins. Counted per UTC hour in SQL, then each hour is
        put on the local day it falls on."""
        days = max(1, min(int(days), 366))
        now = now or datetime.utcnow()
        local_now = now.replace(tzinfo=timezone.utc).astimezone()
        first_day = (local_now - timedelta(days=days - 1)).date()
        start_local = datetime.combine(first_day, datetime.min.time()).replace(tzinfo=local_now.tzinfo)
        cutoff = _dt_to_str(start_local.astimezone(timezone.utc).replace(tzinfo=None) - timedelta(hours=1))
        rows = self.conn.execute(
            "SELECT substr(timestamp, 1, 13) AS h, COUNT(*), SUM(action = 'login_failed') "
            "FROM audit_log WHERE timestamp >= ? GROUP BY h", (cutoff,)).fetchall()
        out = {(first_day + timedelta(days=i)).isoformat(): [0, 0] for i in range(days)}
        for h, n, failed in rows:
            if not _HOUR_KEY.fullmatch(h or ""):
                log.debug("Audit row with an unexpected timestamp left out of the chart", hour_key=h)
                continue
            hour = datetime.strptime(h.replace("T", " "), "%Y-%m-%d %H").replace(tzinfo=timezone.utc)
            day = hour.astimezone(local_now.tzinfo).date().isoformat()
            if day in out:
                out[day][0] += n or 0
                out[day][1] += failed or 0
        items = [{"day": d, "count": v[0], "failed": v[1]} for d, v in out.items()]
        return {"days": items, "total": sum(i["count"] for i in items), "failed": sum(i["failed"] for i in items)}

    def get_app_audit_stats(self, hours: int = 24) -> dict:
        """The four tiles above jt-glogarch's own operations (the same tiles the Graylog
        tab has): actions, users, failed logins, important changes, each with an
        hourly trend over the last 24 hours."""
        imp = " OR ".join(["action LIKE ?"] * len(self.APP_AUDIT_IMPORTANT))
        now = datetime.utcnow()
        cutoff = _dt_to_str(now - timedelta(hours=hours))
        q = self.conn.execute
        total = q("SELECT COUNT(*) FROM audit_log WHERE timestamp >= ?", (cutoff,)).fetchone()[0]
        users = q("SELECT COUNT(DISTINCT username) FROM audit_log WHERE timestamp >= ? AND username IS NOT NULL AND username != ''",
                  (cutoff,)).fetchone()[0]
        fails = q("SELECT COUNT(*) FROM audit_log WHERE timestamp >= ? AND action = 'login_failed'", (cutoff,)).fetchone()[0]
        important = q(f"SELECT COUNT(*) FROM audit_log WHERE timestamp >= ? AND ({imp})",  # nosec B608 - imp is a fixed run of 'action LIKE ?'; values bound
                      (cutoff, *self.APP_AUDIT_IMPORTANT)).fetchone()[0]
        spark = {"ops": [], "users": [], "login_failures": [], "important": []}
        for i in range(23, -1, -1):
            a, b = _dt_to_str(now - timedelta(hours=i + 1)), _dt_to_str(now - timedelta(hours=i))
            label = (now - timedelta(hours=i)).strftime("%H:00")
            row = q(f"SELECT COUNT(*), COUNT(DISTINCT NULLIF(username, '')), SUM(action = 'login_failed'), SUM({imp}) "  # nosec B608 - imp fixed; values bound
                    "FROM audit_log WHERE timestamp >= ? AND timestamp < ?", (*self.APP_AUDIT_IMPORTANT, a, b)).fetchone()
            spark["ops"].append({"day": label, "count": row[0] or 0})
            spark["users"].append({"day": label, "count": row[1] or 0})
            spark["login_failures"].append({"day": label, "count": row[2] or 0})
            spark["important"].append({"day": label, "count": row[3] or 0})
        return {"total": total, "unique_users": users, "login_failures": fails, "important": important, "sparkline": spark}

    def cleanup_api_audit(self, retention_days: int) -> int:
        cutoff = _dt_to_str(datetime.utcnow() - timedelta(days=retention_days))
        with self._lock:
            try:
                count = self.conn.execute(
                    "DELETE FROM api_audit WHERE timestamp < ?", (cutoff,)
                ).rowcount
                self.conn.commit()
                return count
            except Exception:
                self._rollback_safely()
                raise

    # --- Helpers ---

    @staticmethod
    def _row_to_archive(row: sqlite3.Row) -> ArchiveRecord:
        return ArchiveRecord(
            id=row["id"],
            server_name=row["server_name"],
            stream_id=row["stream_id"],
            stream_name=row["stream_name"],
            time_from=_str_to_dt(row["time_from"]),  # type: ignore
            time_to=_str_to_dt(row["time_to"]),  # type: ignore
            file_path=row["file_path"],
            file_size_bytes=row["file_size_bytes"],
            original_size_bytes=row["original_size_bytes"] if "original_size_bytes" in row.keys() else 0,
            message_count=row["message_count"],
            part_number=row["part_number"],
            total_parts=row["total_parts"],
            checksum_sha256=row["checksum_sha256"],
            hmac_sha256=(row["hmac_sha256"] if "hmac_sha256" in row.keys() else None),
            overflow_ms=(row["overflow_ms"] if "overflow_ms" in row.keys() else None),
            status=ArchiveStatus(row["status"]),
            created_at=_str_to_dt(row["created_at"]),  # type: ignore
            deleted_at=_str_to_dt(row["deleted_at"]),
        )

    @staticmethod
    def _row_to_job(row: sqlite3.Row) -> JobRecord:
        return JobRecord(
            id=row["id"],
            job_type=row["job_type"],
            status=JobStatus(row["status"]),
            progress_pct=row["progress_pct"],
            messages_done=row["messages_done"],
            messages_total=row["messages_total"],
            config_json=row["config_json"],
            error_message=row["error_message"],
            started_at=_str_to_dt(row["started_at"]),
            completed_at=_str_to_dt(row["completed_at"]),
            source=row["source"] if "source" in row.keys() else "",
            result_json=row["result_json"] if "result_json" in row.keys() else None,
            created_at=_str_to_dt(row["created_at"]),  # type: ignore
        )

    @staticmethod
    def _row_to_schedule(row: sqlite3.Row) -> ScheduleRecord:
        return ScheduleRecord(
            id=row["id"],
            name=row["name"],
            job_type=row["job_type"],
            cron_expr=row["cron_expr"],
            config_json=row["config_json"],
            enabled=bool(row["enabled"]),
            last_run_at=_str_to_dt(row["last_run_at"]),
            next_run_at=_str_to_dt(row["next_run_at"]),
        )
