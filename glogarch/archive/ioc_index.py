# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright (C) 2026 Jason Cheng (Jason Tools)
"""A small index of what the archives mention (added 1.53): addresses, names, file hashes.

It answers one question without opening the files: which archives contain this address or name? The
archive format does not change. The index is a separate SQLite file beside the database; it can be
deleted at any time and is built again.

Per archive it keeps the DISTINCT values only, no text and no counts:
  4   every IPv4 address (fields and message text)      sorted, stored as differences, compressed
  4d  the ones seen in a destination field
  6   every IPv6 address in a field                     16 bytes each, compressed
  t   8-byte hash of each account, host, domain and file hash in a field with such a name
A hash can only say "probably here"; the lookup reads the archive before it says so.
"""
from __future__ import annotations

import hashlib
import re
import sqlite3
import socket
import threading
import time
import zlib
from array import array
from itertools import accumulate
from pathlib import Path

from glogarch.archive.storage import ArchiveIterator
from glogarch.utils.logging import get_logger

log = get_logger("archive.index")

VERSION = 1                 # raised when the extraction changes: the index is then built again
MAX_V4 = 300_000            # distinct values per archive; past it the archive is marked incomplete
MAX_V6 = 50_000
MAX_TOKENS = 100_000
SEEN_MAX = 200_000          # strings remembered to skip repeated parsing
TEXT_FIELDS = ("message", "full_message", "short_message")
SKIP_FIELDS = {"_id", "timestamp", "streams", "gl2_message_id", "gl2_accounted_message_size", "gl2_processing_timestamp",
               "gl2_receive_timestamp", "gl2_source_input", "gl2_source_node", "gl2_processing_duration_ms"}

_DST = re.compile(r"(?:^|_)(?:dst|dest|destination)(?:_|$|ip|addr)", re.I)
_ACCOUNT = re.compile(r"user|account|login", re.I)
_HOST = re.compile(r"host|domain|dns|query_name|url|uri|sni|server_name|referer|^source$", re.I)
_HASH = re.compile(r"hash|md5|sha1|sha256|imphash", re.I)
_V4_TEXT = re.compile(r"(?<![\d.])(?:\d{1,3}\.){3}\d{1,3}(?![\d.]*\d)")
_HEX = re.compile(r"(?<![0-9a-fA-F])(?:[0-9a-fA-F]{64}|[0-9a-fA-F]{40}|[0-9a-fA-F]{32})(?![0-9a-fA-F])")
_NAME = re.compile(r"^(?=.{1,253}$)[a-z0-9_](?:[a-z0-9_-]*[a-z0-9_])?(?:\.[a-z0-9_](?:[a-z0-9_-]*[a-z0-9_])?)*$")


def v4(text: str) -> int | None:
    """An IPv4 address as a number; None for anything else, loopback and 0.x."""
    try:
        n = int.from_bytes(socket.inet_pton(socket.AF_INET, text), "big")
    except (OSError, ValueError):
        return None
    return None if n >> 24 in (0, 127) else n


def v6(text: str) -> bytes | None:
    try:
        b = socket.inet_pton(socket.AF_INET6, text)
    except (OSError, ValueError):
        return None
    return None if b in (b"\0" * 16, b"\0" * 15 + b"\1") else b


def token(value: str) -> int:
    return int.from_bytes(hashlib.blake2b(value.encode("utf-8", "replace"), digest_size=8).digest(), "big")


def host_of(value: str) -> str:
    """The host name in a host, URL or `name:port`; '' when there is none."""
    s = value.strip().lower()
    if "://" in s:
        s = s.split("://", 1)[1]
    s = re.split(r"[/?#\s]", s, maxsplit=1)[0].rsplit("@", 1)[-1]
    if s.count(":") == 1:
        s = s.split(":", 1)[0]
    s = s.rstrip(".")
    return s if s and _NAME.match(s) and not s.replace(".", "").isdigit() else ""


def names_of(value: str) -> list[str]:
    """A host name and the domains above it: a lookup of evil.example also finds a.evil.example."""
    h = host_of(value)
    if not h:
        return []
    parts = h.split(".")
    return [h] + [".".join(parts[i:]) for i in range(1, len(parts) - 1)]


def role_of(field: str) -> str:
    """What a field's name says about its values: skip, text, dst, hash, account, host or plain."""
    if field in SKIP_FIELDS:
        return "skip"
    if field in TEXT_FIELDS:
        return "text"
    if _DST.search(field):
        return "dst"
    if _HASH.search(field):
        return "hash"
    if _ACCOUNT.search(field):
        return "account"
    return "host" if _HOST.search(field) else "plain"


class Extractor:
    """Collects the distinct values of one archive. Bounded: a full set stops growing and says so."""

    def __init__(self):
        self.v4: set[int] = set()
        self.v4d: set[int] = set()
        self.v6: set[bytes] = set()
        self.tokens: set[int] = set()
        self.messages = 0
        self.full = False
        self._roles: dict[str, str] = {}
        self._seen: dict[str, set[str]] = {}

    def _add(self, into: set, v, cap: int) -> None:
        if len(into) < cap:
            into.add(v)
        elif v not in into:
            self.full = True

    def add(self, msg: dict) -> None:
        self.messages += 1
        for k, v in msg.items():
            role = self._roles.get(k)
            if role is None:
                role = role_of(k)
                if len(self._roles) < 20_000:
                    self._roles[k] = role
            if role == "skip" or not v:
                continue
            if isinstance(v, str):
                self._value(role, v)
            elif isinstance(v, list):
                for x in v[:200]:
                    if isinstance(x, str) and x:
                        self._value(role, x)

    def _value(self, role: str, v: str) -> None:
        if role == "text":
            for m in _V4_TEXT.findall(v):
                n = v4(m)
                if n is not None:
                    self._add(self.v4, n, MAX_V4)
            return
        if role == "plain" and not (7 <= len(v) <= 45):
            return
        seen = self._seen.setdefault(role, set())
        if v in seen:
            return
        if len(seen) >= SEEN_MAX:
            seen.clear()
        if len(v) <= 300:
            seen.add(v)
        if 3 <= len(v) <= 45:
            if v.count(".") == 3 and v[0].isdigit():
                n = v4(v)
                if n is not None:
                    self._add(self.v4, n, MAX_V4)
                    if role == "dst":
                        self._add(self.v4d, n, MAX_V4)
                    return
            elif ":" in v:
                b = v6(v)
                if b is not None:
                    self._add(self.v6, b, MAX_V6)
                    return
        if role == "hash":
            for h in _HEX.findall(v):
                self._add(self.tokens, token(h.lower()), MAX_TOKENS)
        elif role == "account":
            if len(v) <= 255:
                self._add(self.tokens, token(v.strip().lower()), MAX_TOKENS)
        elif role in ("host", "dst"):
            for n in names_of(v[:2048]):
                self._add(self.tokens, token(n), MAX_TOKENS)

    def sets(self) -> dict[str, bytes]:
        out = {"4": pack_ints(self.v4), "4d": pack_ints(self.v4d),
               "6": zlib.compress(b"".join(sorted(self.v6)), 6) if self.v6 else b"",
               "t": array("Q", sorted(self.tokens)).tobytes() if self.tokens else b""}
        return {k: v for k, v in out.items() if v}


def pack_ints(values) -> bytes:
    if not values:
        return b""
    prev, d = 0, array("I")
    for n in sorted(values):
        d.append(n - prev)
        prev = n
    return zlib.compress(d.tobytes(), 6)


def unpack_ints(blob: bytes) -> list[int]:
    """Sorted, as they were stored."""
    a = array("I")
    a.frombytes(zlib.decompress(blob))
    return list(accumulate(a))


def unpack_v6(blob: bytes) -> list[bytes]:
    b = zlib.decompress(blob)
    return [b[i:i + 16] for i in range(0, len(b), 16)]


def unpack_tokens(blob: bytes) -> array:
    a = array("Q")
    a.frombytes(blob)
    return a


def extract(path: str | Path) -> Extractor:
    """Reads one archive as a stream."""
    ex = Extractor()
    for batch in ArchiveIterator(Path(path), batch_size=500):
        for m in batch:
            if isinstance(m, dict):
                ex.add(m)
    return ex


_SCHEMA = """
CREATE TABLE IF NOT EXISTS meta (key TEXT PRIMARY KEY, value TEXT);
CREATE TABLE IF NOT EXISTS files (
    archive_id INTEGER PRIMARY KEY, checksum TEXT NOT NULL DEFAULT '', messages INTEGER NOT NULL DEFAULT 0,
    incomplete INTEGER NOT NULL DEFAULT 0, error TEXT NOT NULL DEFAULT '', bytes INTEGER NOT NULL DEFAULT 0,
    seconds REAL NOT NULL DEFAULT 0, indexed_at REAL NOT NULL);
CREATE TABLE IF NOT EXISTS sets (archive_id INTEGER NOT NULL, kind TEXT NOT NULL, data BLOB NOT NULL,
    PRIMARY KEY (archive_id, kind));
"""


class ArchiveIndex:
    """The index file. Every call opens it for itself, so threads never share a connection."""

    def __init__(self, path: str | Path):
        self.path = Path(path)
        self._lock = threading.Lock()
        self._ready = False

    @classmethod
    def for_db(cls, database_path: str | Path) -> "ArchiveIndex":
        p = Path(database_path)
        return cls(p.with_name(p.stem + "-archive-index.db"))

    def _open(self) -> sqlite3.Connection:
        c = sqlite3.connect(self.path, timeout=30)
        if not self._ready:
            with self._lock:
                try:
                    c.execute("PRAGMA journal_mode=WAL")
                    c.executescript(_SCHEMA)
                    row = c.execute("SELECT value FROM meta WHERE key='version'").fetchone()
                    if row is None or row[0] != str(VERSION):
                        c.execute("DELETE FROM files")
                        c.execute("DELETE FROM sets")
                        c.execute("INSERT OR REPLACE INTO meta VALUES ('version', ?)", (str(VERSION),))
                        c.commit()
                    self._ready = True
                except sqlite3.DatabaseError as e:
                    # a damaged index holds nothing that cannot be built again
                    c.close()
                    if isinstance(e, sqlite3.OperationalError):
                        raise
                    log.warning("The archive index is damaged and is built again", error=str(e))
                    for suffix in ("", "-wal", "-shm"):
                        Path(str(self.path) + suffix).unlink(missing_ok=True)
                    c = sqlite3.connect(self.path, timeout=30)
                    c.execute("PRAGMA journal_mode=WAL")
                    c.executescript(_SCHEMA)
                    c.execute("INSERT OR REPLACE INTO meta VALUES ('version', ?)", (str(VERSION),))
                    c.commit()
                    self._ready = True
        return c

    def exists(self) -> bool:
        return self.path.exists()

    def files(self) -> dict[int, dict]:
        c = self._open()
        try:
            c.row_factory = sqlite3.Row
            return {r["archive_id"]: dict(r) for r in c.execute("SELECT * FROM files")}
        finally:
            c.close()

    def store(self, archive_id: int, checksum: str, ex: Extractor | None, seconds: float, error: str = "") -> int:
        sets = ex.sets() if ex else {}
        size = sum(map(len, sets.values()))
        c = self._open()
        try:
            with c:
                c.execute("DELETE FROM sets WHERE archive_id = ?", (archive_id,))
                c.executemany("INSERT INTO sets VALUES (?, ?, ?)", [(archive_id, k, v) for k, v in sets.items()])
                c.execute("INSERT OR REPLACE INTO files VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                          (archive_id, checksum, ex.messages if ex else 0, int(bool(ex and ex.full)), error[:300], size,
                           seconds, time.time()))
        finally:
            c.close()
        return size

    def forget(self, archive_ids) -> int:
        ids = [(int(i),) for i in archive_ids]
        if not ids:
            return 0
        c = self._open()
        try:
            with c:
                c.executemany("DELETE FROM sets WHERE archive_id = ?", ids)
                c.executemany("DELETE FROM files WHERE archive_id = ?", ids)
        finally:
            c.close()
        return len(ids)

    def clear(self) -> None:
        with self._lock:
            for suffix in ("", "-wal", "-shm"):
                Path(str(self.path) + suffix).unlink(missing_ok=True)
            self._ready = False

    def each(self, kinds: tuple[str, ...]):
        """(archive_id, {kind: blob}) one archive at a time."""
        c = self._open()
        try:
            marks = ",".join("?" * len(kinds))
            cur = c.execute(f"SELECT archive_id, kind, data FROM sets WHERE kind IN ({marks}) ORDER BY archive_id", kinds)  # nosec B608 - placeholders only
            now, acc = None, {}
            for aid, kind, data in cur:
                if aid != now:
                    if acc:
                        yield now, acc
                    now, acc = aid, {}
                acc[kind] = data
            if acc:
                yield now, acc
        finally:
            c.close()

    def size_bytes(self) -> int:
        return sum(p.stat().st_size for s in ("", "-wal") if (p := Path(str(self.path) + s)).exists())


RETRY_FAILED_S = 86_400     # an archive that could not be read (storage away for a while) is tried again daily


def missing(archives, have: dict[int, dict]) -> list:
    """Archives the index does not hold yet (or holds from another file content), the newest first."""
    old = time.time() - RETRY_FAILED_S
    out = [a for a in archives if (h := have.get(a.id)) is None or h["checksum"] != (a.checksum_sha256 or "")
           or (h["error"] and h["indexed_at"] < old)]
    return sorted(out, key=lambda a: (str(a.time_from), a.id), reverse=True)


def _worker(index_path: str) -> int:
    """The separate low-priority process: one JSON line in per archive, one line out when it is done.
    A process of its own, so reading archives never holds the interpreter the web pages and exports use."""
    import json
    import os
    import sys
    try:
        os.nice(15)
    except OSError as e:
        print(json.dumps({"note": str(e)}), flush=True)
    ix = ArchiveIndex(index_path)
    for line in sys.stdin:
        job = json.loads(line)
        t, err, ex = time.monotonic(), "", None
        try:
            if not Path(job["path"]).is_file():
                raise FileNotFoundError("The archive file is missing")
            ex = extract(job["path"])
            # the reader ends quietly at a cut file: an archive shorter than its record is not covered
            if job["messages"] and ex.messages < job["messages"]:
                err, ex = f"The archive ended after {ex.messages} of {job['messages']} messages", None
        except Exception as e:
            err = str(e) or type(e).__name__
        size = ix.store(job["id"], job["checksum"], ex, round(time.monotonic() - t, 2), err)
        print(json.dumps({"id": job["id"], "bytes": size, "error": err}), flush=True)
    return 0


if __name__ == "__main__":
    import sys
    raise SystemExit(_worker(sys.argv[1]))
