# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright (C) 2026 Jason Cheng (Jason Tools)
"""Pydantic models for glogarch."""

from __future__ import annotations

from datetime import datetime
from enum import Enum

from pydantic import BaseModel, Field


class ArchiveStatus(str, Enum):
    RUNNING = "running"
    COMPLETED = "completed"
    FAILED = "failed"
    DELETED = "deleted"
    IMPORTING = "importing"
    CORRUPTED = "corrupted"
    MISSING = "missing"
    TAMPERED = "tampered"   # HMAC (keyed) mismatch — integrity/anti-tamper check


class JobType(str, Enum):
    EXPORT = "export"
    IMPORT = "import"
    CLEANUP = "cleanup"
    VERIFY = "verify"
    REPORT = "report"
    ALERTING = "alerting"
    OFFSITE = "offsite"      # copying archives to the off-site target
    DRILL = "drill"          # restoring one archive into a throwaway index


class JobStatus(str, Enum):
    PENDING = "pending"
    RUNNING = "running"
    COMPLETED = "completed"
    FAILED = "failed"
    CANCELLED = "cancelled"


class ArchiveRecord(BaseModel):
    id: int | None = None
    server_name: str
    stream_id: str | None = None
    stream_name: str | None = None
    time_from: datetime
    time_to: datetime
    file_path: str
    file_size_bytes: int = 0
    original_size_bytes: int = 0
    message_count: int = 0
    part_number: int = 1
    total_parts: int = 1
    checksum_sha256: str = ""
    # Optional keyed HMAC-SHA256 (tamper-evidence). None unless integrity sealing
    # is enabled. Verified with the secret key — an attacker who edits the file
    # and the DB checksum still can't forge this without the key.
    hmac_sha256: str | None = None
    status: ArchiveStatus = ArchiveStatus.COMPLETED
    created_at: datetime = Field(default_factory=datetime.utcnow)
    deleted_at: datetime | None = None
    # JSON: {field_name: ["numeric", "string", "other"]} — value-type observations
    # accumulated while writing this archive. Used by import preflight to set the
    # target Graylog's custom field mappings to "string" (keyword) for any field
    # whose archive contains string values, eliminating mapping conflicts before
    # any GELF send. Compliance requirement: zero indexer failures.
    field_schema: str | None = None
    # JSON list of UTC millisecond timestamps ("2026-09-09T08:25:02.000Z") at
    # which this archive is KNOWINGLY incomplete: an API-mode export hit
    # Graylog's 10,000-per-query ceiling inside a single millisecond and could
    # not read past it. `covered_ranges()` leaves a 1 ms hole at each, so an
    # OpenSearch-direct re-run of the same window fetches exactly the missing
    # records instead of being de-duplicated away by this archive.
    overflow_ms: str | None = None


class JobRecord(BaseModel):
    id: str
    job_type: JobType
    status: JobStatus = JobStatus.PENDING
    progress_pct: float = 0.0
    messages_done: int = 0
    messages_total: int | None = None
    config_json: str | None = None
    error_message: str | None = None
    started_at: datetime | None = None
    completed_at: datetime | None = None
    source: str = ""  # "manual", "scheduled", ""
    result_json: str | None = None  # structured post-completion result (e.g. index-set coverage)
    created_at: datetime = Field(default_factory=datetime.utcnow)


class ScheduleRecord(BaseModel):
    id: int | None = None
    name: str
    job_type: str
    cron_expr: str
    config_json: str | None = None
    enabled: bool = True
    last_run_at: datetime | None = None
    next_run_at: datetime | None = None


class ImportHistoryRecord(BaseModel):
    id: int | None = None
    archive_id: int
    target_server: str
    messages_sent: int = 0
    imported_at: datetime = Field(default_factory=datetime.utcnow)
    job_id: str | None = None


class ArchiveMetadata(BaseModel):
    """Metadata stored inside each .json.gz archive file.

    The archive format preserves `gl2_message_id` (used as a dedup key by
    the OpenSearch bulk import path); other `gl2_*` Graylog internal fields
    are stripped because they reference source-cluster nodes/inputs that
    don't exist in the target.
    """

    version: str = "1.0"
    server: str
    stream_id: str | None = None
    stream_name: str | None = None
    time_from: str
    time_to: str
    query: str = "*"
    message_count: int = 0
    part: int = 1
    total_parts: int = 1
    checksum_sha256: str = ""
    exported_at: str = ""
    glogarch_version: str = ""
