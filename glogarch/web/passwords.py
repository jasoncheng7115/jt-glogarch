# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright (C) 2026 Jason Cheng (Jason Tools)
"""The localadmin password hash.

New hashes are salted scrypt, from Python's standard library (nothing to install, so an OS or
Python upgrade cannot take it away):

    scrypt$<n>$<r>$<p>$<salt, base64>$<hash, base64>

Versions before 1.47 stored a bare SHA-256 (64 hex digits, no salt). That form still signs in, and
the login page stores the new form after a successful sign-in (`needs_rehash`). A version before
1.47 cannot read the new form.
"""

from __future__ import annotations

import base64
import hashlib
import hmac
import re
import secrets
import threading

from glogarch.utils.logging import get_logger

log = get_logger("web.passwords")

N, R, P = 2 ** 14, 8, 1            # 16 MB of memory for one check
_MAXMEM = 64 * 1024 * 1024
_LEGACY = re.compile(r"^[0-9a-fA-F]{64}$")
# a burst of sign-ins must not take 16 MB each on a small host
_slots = threading.BoundedSemaphore(2)


def _scrypt(password: str, salt: bytes, n: int, r: int, p: int, size: int = 32) -> bytes:
    with _slots:
        return hashlib.scrypt(password.encode(), salt=salt, n=n, r=r, p=p, maxmem=_MAXMEM, dklen=size)


def hash_password(password: str) -> str:
    salt = secrets.token_bytes(16)
    dk = _scrypt(password, salt, N, R, P)
    return f"scrypt${N}${R}${P}${base64.b64encode(salt).decode()}${base64.b64encode(dk).decode()}"


def is_legacy(stored: str) -> bool:
    return bool(_LEGACY.match((stored or "").strip()))


def verify_password(password: str, stored: str) -> bool:
    """Whether `password` matches the stored hash, in the new or the old form."""
    stored = (stored or "").strip()
    if not stored:
        return False
    if is_legacy(stored):
        # only reads what an earlier version stored; hash_password never writes this form
        got = hashlib.sha256(password.encode()).hexdigest()
        return hmac.compare_digest(got, stored.lower())
    try:
        kind, n, r, p, salt, want = stored.split("$")
        if kind != "scrypt":
            raise ValueError("unknown kind")
        want_b = base64.b64decode(want, validate=True)
        got_b = _scrypt(password, base64.b64decode(salt, validate=True), int(n), int(r), int(p), len(want_b))
    except (ValueError, MemoryError) as e:
        log.warning("web.localadmin_password_hash cannot be read; set a new password with "
                    "'glogarch hash-password'", error=type(e).__name__)
        return False
    return hmac.compare_digest(got_b, want_b)


def needs_rehash(stored: str) -> bool:
    return is_legacy(stored)
