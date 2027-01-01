# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright (C) 2026 Jason Cheng (Jason Tools)
"""Reconstruct the SQLite metadata DB by scanning the archive directory.

The .json.gz files are the source of truth — each one carries an
``ArchiveMetadata`` block plus a sibling ``.sha256`` sidecar. If the SQLite
DB is lost or corrupted, this module walks the archive root and re-inserts
one row per file.
"""

from __future__ import annotations

import os
from datetime import datetime
from pathlib import Path

from glogarch.archive.integrity import compute_sha256
from glogarch.archive.storage import ArchiveIterator
from glogarch.core.database import ArchiveDB
from glogarch.core.models import ArchiveMetadata, ArchiveRecord, ArchiveStatus
from glogarch.utils.logging import get_logger

log = get_logger("db_rebuild")


def _uncompressed_size(path: Path, chars_read: int) -> int:
    """Size of the content of a gzip file, from its last four bytes (the size modulo 4 GiB).

    At least one byte per character read: that says how often 4 GiB fit in before.
    """
    with open(path, "rb") as f:
        f.seek(-4, os.SEEK_END)
        size = int.from_bytes(f.read(4), "little")
    if size < chars_read:
        size += -((size - chars_read) // 2**32) * 2**32
    return size


def _read_archive(path: Path) -> tuple[ArchiveMetadata, int, int] | None:
    """The metadata block of an archive, the number of records in it and their uncompressed size.

    The records are counted one batch at a time: the block is written before the
    first record, so its own count is 0, and an archive does not fit in memory as
    a whole. None for a file that cannot be read to its end, such as one that an
    export is still writing or that a stopped export left behind.
    """
    try:
        it = ArchiveIterator(path, batch_size=1000)
        meta = it.read_metadata()
        if not meta.server:
            log.warning("No metadata in this file", path=str(path))
            return None
        count = sum(len(batch) for batch in it)
        if not it.complete:
            log.warning("This archive is cut off", path=str(path), records_read=count)
            return None
        return meta, count, _uncompressed_size(path, it.chars_read)
    except Exception as e:
        log.warning("Cannot read this archive", path=str(path), error=f"{type(e).__name__}: {e}")
        return None


def _read_sidecar_sha(path: Path) -> str:
    """Read the SHA256 from ``<archive>.sha256`` if present."""
    side = path.with_suffix(path.suffix + ".sha256")
    if not side.exists():
        return ""
    try:
        return side.read_text().strip().split()[0]
    except Exception:
        return ""


def _parse_dt(s: str | None) -> datetime | None:
    if not s:
        return None
    try:
        return datetime.fromisoformat(s.replace("Z", "+00:00")).replace(tzinfo=None)
    except Exception:
        return None


def _refresh_row(db: ArchiveDB, path: Path, row: ArchiveRecord, dry_run: bool) -> str:
    """Bring the row of a file that is there up to date; the name of the counter to raise."""
    if row.status in (ArchiveStatus.MISSING, ArchiveStatus.CORRUPTED):
        if not row.checksum_sha256 or compute_sha256(path) != row.checksum_sha256:
            log.warning("This file does not match the recorded checksum, its state stays as it is",
                        path=str(path), status=row.status.value)
            return "skipped_existing"
        if not dry_run:
            db.update_archive_status(row.id, ArchiveStatus.COMPLETED)
        return "restored"
    if row.status == ArchiveStatus.COMPLETED and not row.message_count:
        read = _read_archive(path)
        if read and read[1]:
            if not dry_run:
                db.update_archive_status(row.id, ArchiveStatus.COMPLETED, message_count=read[1],
                                         original_size_bytes=read[2])
            return "recounted"
    return "skipped_existing"


def rebuild(
    db: ArchiveDB,
    archive_root: Path,
    dry_run: bool = False,
) -> dict:
    """Walk ``archive_root`` and insert one DB row per .json.gz found.

    A file that already has a row keeps it. Two kinds are brought up to date: a row
    marked missing or damaged whose file is back and matches the recorded checksum
    is available again, and a row without a record count (rebuilt by an earlier
    version) gets one.

    Returns a summary dict.
    """
    if not archive_root.exists():
        raise FileNotFoundError(f"Archive root not found: {archive_root}")

    summary = {
        "scanned": 0,
        "inserted": 0,
        "restored": 0,
        "recounted": 0,
        "skipped_existing": 0,
        "errors": 0,
    }

    existing = {r.file_path: r for r in db.list_archives()}

    for path in sorted(archive_root.rglob("*.json.gz")):
        summary["scanned"] += 1
        rel = str(path)
        row = existing.get(rel)
        if row is not None:
            try:
                summary[_refresh_row(db, path, row, dry_run)] += 1
            except Exception as e:
                log.error("Failed to update", path=rel, error=str(e))
                summary["errors"] += 1
            continue

        read = _read_archive(path)
        if read is None:
            summary["errors"] += 1
            continue
        meta, count, original = read

        try:
            stat = path.stat()
            # Without a checksum the next integrity check would call the file damaged.
            sha = _read_sidecar_sha(path) or meta.checksum_sha256 or compute_sha256(path)
        except OSError as e:
            log.warning("Cannot read this archive", path=rel, error=str(e))
            summary["errors"] += 1
            continue

        rec = ArchiveRecord(
            server_name=meta.server,
            stream_id=meta.stream_id,
            stream_name=meta.stream_name,
            time_from=_parse_dt(meta.time_from) or datetime.utcnow(),
            time_to=_parse_dt(meta.time_to) or datetime.utcnow(),
            file_path=rel,
            file_size_bytes=stat.st_size,
            original_size_bytes=original,
            message_count=count,
            part_number=meta.part,
            total_parts=meta.total_parts,
            checksum_sha256=sha,
            status=ArchiveStatus.COMPLETED,
            created_at=datetime.utcfromtimestamp(stat.st_mtime),
        )
        if dry_run:
            log.info("Would insert", path=rel,
                     server=meta.server, time_from=meta.time_from)
            summary["inserted"] += 1
            continue

        try:
            db.record_archive(rec)
            summary["inserted"] += 1
        except Exception as e:
            log.error("Failed to insert", path=rel, error=str(e))
            summary["errors"] += 1

    return summary


def backup_db(db_path: Path, dest_dir: Path) -> Path:
    """Hot-copy the SQLite DB (and -wal / -shm sidecars) to ``dest_dir``.

    Uses SQLite ``.backup`` API for a consistent snapshot — safe even while
    the live DB is being written. Only the account that runs this can read the
    copy, and the group of ``dest_dir``: it holds the secrets of two-step sign-in,
    conversations and incidents.
    """
    import sqlite3
    if not db_path.exists():
        raise FileNotFoundError(f"DB not found: {db_path}")
    dest_dir.mkdir(mode=0o750, parents=True, exist_ok=True)
    for old in dest_dir.glob(f"{db_path.stem}-*.db"):       # written readable by everybody before 1.70
        try:
            mode = old.stat().st_mode & 0o777
            if mode & 0o007:
                old.chmod(mode & 0o770)
        except OSError as e:
            log.warning("Other accounts of this host can read an earlier backup; its mode could not be changed",
                        file=str(old), error=str(e))
    ts = datetime.utcnow().strftime("%Y%m%dT%H%M%SZ")
    dest = dest_dir / f"{db_path.stem}-{ts}.db"
    fd = os.open(dest, os.O_WRONLY | os.O_CREAT | os.O_NOFOLLOW, 0o640)     # before SQLite writes into it
    os.fchmod(fd, 0o640)
    os.close(fd)
    src = sqlite3.connect(str(db_path))
    try:
        dst = sqlite3.connect(str(dest))
        try:
            with dst:
                src.backup(dst)
        finally:
            dst.close()
    except Exception:
        dest.unlink(missing_ok=True)        # half a backup would count as the newest one
        raise
    finally:
        src.close()
    return dest


def prune_backups(dest_dir: Path, keep: int = 14) -> int:
    """Keep the newest ``keep`` backups, delete the rest. Returns # deleted."""
    if not dest_dir.exists():
        return 0
    files = sorted(dest_dir.glob("*.db"), key=lambda p: p.stat().st_mtime, reverse=True)
    to_delete = files[keep:]
    deleted = 0
    for f in to_delete:
        try:
            f.unlink()
            deleted += 1
        except OSError as e:
            # Counting a failed delete as deleted reported success while the
            # disk kept filling — the count must reflect what actually landed.
            log.warning("Backup prune could not delete file", file=str(f), error=str(e))
    return deleted
