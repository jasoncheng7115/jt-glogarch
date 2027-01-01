# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright (C) 2026 Jason Cheng (Jason Tools)
"""Verify orchestrator — checks archive file integrity and DB consistency."""

from __future__ import annotations

from pathlib import Path
from typing import Callable

from glogarch.archive.integrity import verify_file
from glogarch.archive.storage import ArchiveStorage
from glogarch.core.config import ExportConfig
from glogarch.core.database import ArchiveDB
from glogarch.core.models import ArchiveStatus
from glogarch.utils.logging import get_logger

log = get_logger("verify")


class VerifyResult:
    def __init__(self):
        self.total_checked: int = 0
        self.valid: int = 0
        self.corrupted: list[str] = []
        self.tampered: list[str] = []          # HMAC (keyed) mismatch — anti-tamper
        self.missing_files: list[str] = []   # DB record exists, file missing
        self.orphan_files: list[str] = []     # File exists, no DB record
        self.errors: list[str] = []

    def audit_text(self, server: str | None = None) -> str:
        """The audit entry of a run started by a person; report/evidence.py reads it back."""
        return (f"server={server or 'all'} checked={self.total_checked} valid={self.valid} "
                f"corrupted={len(self.corrupted)} tampered={len(self.tampered)} missing={len(self.missing_files)}")


class Verifier:
    """Verifies archive file integrity and DB consistency."""

    def __init__(self, export_config: ExportConfig, db: ArchiveDB, integrity=None):
        self.storage = ArchiveStorage(export_config)
        self.db = db
        self.integrity = integrity   # IntegrityConfig or None (optional HMAC check)

    def verify_all(
        self,
        server: str | None = None,
        progress_callback: Callable[[dict], None] | None = None,
        workers: int = 1,
    ) -> VerifyResult:
        """Verify all archives (or filter by server).

        Checks:
        1. SHA256 of each file matches DB record
        2. Files referenced in DB exist on disk
        3. Files on disk have DB records (orphan check)
        """
        result = VerifyResult()

        archives = self.db.list_archives(server=server, status=ArchiveStatus.COMPLETED)
        total = len(archives)

        log.info("Verification started", total_archives=total)

        # Step 1: Check each DB record. Optionally parallelise SHA256 hashing
        # across N worker threads — disk I/O bound, so threads work fine.
        def _check_one(archive):
            file_path = Path(archive.file_path)
            if not file_path.exists():
                return ("missing", archive, "")
            is_valid, actual = verify_file(file_path, archive.checksum_sha256)
            # Keyed HMAC tamper check (only when the archive is sealed AND a key
            # is available). A 'tampered' verdict outranks a SHA256 result: an
            # attacker who also rewrote the DB checksum passes SHA256 but the
            # keyed HMAC still fails.
            if archive.hmac_sha256:
                try:
                    from glogarch.integrity import verify_archive_integrity
                    verdict, _ = verify_archive_integrity(self.integrity, archive)
                    if verdict == "tampered":
                        return ("tampered", archive, actual)
                except Exception as e:
                    log.warning("HMAC tamper check errored — archive reported by SHA256 only, NOT tamper-verified", error=str(e))
            return ("valid" if is_valid else "corrupted", archive, actual)

        if workers > 1:
            from concurrent.futures import ThreadPoolExecutor, as_completed
            with ThreadPoolExecutor(max_workers=workers) as ex:
                futures = {ex.submit(_check_one, a): a for a in archives}
                done = 0
                for fut in as_completed(futures):
                    done += 1
                    archive = futures[fut]
                    if progress_callback:
                        progress_callback({
                            "phase": "verifying",
                            "current": done,
                            "total": total,
                            "file_path": archive.file_path,
                        })
                    result.total_checked += 1
                    status, _arc, actual = fut.result()
                    if status == "missing":
                        result.missing_files.append(archive.file_path)
                        log.warning("Missing file", archive_id=archive.id, path=archive.file_path)
                        self.db.update_archive_status(archive.id, ArchiveStatus.MISSING)
                    elif status == "valid":
                        result.valid += 1
                    elif status == "tampered":
                        result.tampered.append(archive.file_path)
                        log.error("TAMPERED archive (HMAC mismatch)", archive_id=archive.id, path=archive.file_path)
                        self.db.update_archive_status(archive.id, ArchiveStatus.TAMPERED)
                    else:
                        result.corrupted.append(archive.file_path)
                        log.error("Corrupted file", archive_id=archive.id, path=archive.file_path,
                                  expected=archive.checksum_sha256, actual=actual)
                        self.db.update_archive_status(archive.id, ArchiveStatus.CORRUPTED)
        else:
            for idx, archive in enumerate(archives):
                if progress_callback:
                    progress_callback({
                        "phase": "verifying",
                        "current": idx + 1,
                        "total": total,
                        "file_path": archive.file_path,
                    })
                result.total_checked += 1
                status, _arc, actual = _check_one(archive)
                if status == "missing":
                    result.missing_files.append(archive.file_path)
                    log.warning("Missing file", archive_id=archive.id, path=archive.file_path)
                    self.db.update_archive_status(archive.id, ArchiveStatus.MISSING)
                elif status == "valid":
                    result.valid += 1
                elif status == "tampered":
                    result.tampered.append(archive.file_path)
                    log.error("TAMPERED archive (HMAC mismatch)", archive_id=archive.id, path=archive.file_path)
                    self.db.update_archive_status(archive.id, ArchiveStatus.TAMPERED)
                else:
                    result.corrupted.append(archive.file_path)
                    log.error("Corrupted file", archive_id=archive.id, path=archive.file_path,
                              expected=archive.checksum_sha256, actual=actual)
                    self.db.update_archive_status(archive.id, ArchiveStatus.CORRUPTED)

        # Step 2: Orphan check — find files on disk not in DB
        # Every row counts, not only the ones checked above: a damaged archive and
        # those of the other servers have a record too.
        db_paths = self.db.known_archive_paths()
        if self.storage.base_path.exists():
            for gz_file in self.storage.base_path.rglob("*.json.gz"):
                if str(gz_file) not in db_paths:
                    result.orphan_files.append(str(gz_file))
                    log.warning("Orphan file (no DB record)", path=str(gz_file))

        log.info("Verification completed",
                 total=result.total_checked,
                 valid=result.valid,
                 corrupted=len(result.corrupted),
                 tampered=len(result.tampered),
                 missing=len(result.missing_files),
                 orphans=len(result.orphan_files))

        if result.corrupted or result.missing_files or result.tampered:
            try:
                import asyncio
                from glogarch.notify.sender import notify_verify_failed
                # Tampered archives are an integrity/security event — reported as
                # their OWN category (not lumped in with "corrupted").
                try:
                    loop = asyncio.get_running_loop()
                    loop.create_task(notify_verify_failed(
                        result.corrupted, result.missing_files, tampered=result.tampered))
                except RuntimeError:
                    asyncio.run(notify_verify_failed(
                        result.corrupted, result.missing_files, tampered=result.tampered))
            except Exception as e:
                log.warning("Verify-failure notification failed - corrupted archives were NOT reported to any channel", error=str(e))

        return result

    def verify_single(self, archive_id: int) -> tuple[bool, str]:
        """Verify a single archive by ID. Returns (is_valid, message)."""
        archive = self.db.get_archive(archive_id)
        if not archive:
            return False, f"Archive {archive_id} not found"

        if not Path(archive.file_path).exists():
            return False, f"File missing: {archive.file_path}"

        is_valid, actual = verify_file(archive.file_path, archive.checksum_sha256)
        # Keyed HMAC tamper check (sealed archives only).
        if archive.hmac_sha256:
            try:
                from glogarch.integrity import verify_archive_integrity
                verdict, _ = verify_archive_integrity(self.integrity, archive)
                if verdict == "tampered":
                    self.db.update_archive_status(archive.id, ArchiveStatus.TAMPERED)
                    return False, "TAMPERED: keyed HMAC mismatch (file and/or DB checksum was altered)"
            except Exception as e:
                log.warning("HMAC tamper check errored — archive reported by SHA256 only, NOT tamper-verified", error=str(e))
        if is_valid:
            return True, f"OK (SHA256: {actual[:16]}...)"
        return False, f"Corrupted: expected {archive.checksum_sha256[:16]}... got {actual[:16]}..."
