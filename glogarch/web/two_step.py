# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright (C) 2026 Jason Cheng (Jason Tools)
"""Two-step sign-in (1.69): a six-digit code from an authenticator app after the password (TOTP, RFC 6238).

Each account turns it on for itself; `web.two_step_required` makes everybody set it up at the next sign-in.
An account is the name Graylog gives for a login (`localadmin` for the local one), lower case, without the
server: the same name on another Graylog server is asked for the code as well.

Between the password and the code the browser is NOT signed in. What the password step found out is kept in
this process's memory for a few minutes under a random handle; the session cookie holds only the handle,
because that cookie is signed but not encrypted. A restart in between means starting again.

Scheduled archiving never signs in here, so nothing in this file can stop it.
"""
from __future__ import annotations

import base64
import hashlib
import hmac
import json
import secrets
import struct
import threading
import time
from dataclasses import dataclass, field
from urllib.parse import quote

STEP_S = 30
DIGITS = 6
SKEW_STEPS = 1                  # the phone's clock may be one step off
CLOCK_SEARCH_STEPS = 40         # when setting up: how far to look for a clock that is wrong (20 minutes)
PENDING_S = 5 * 60              # to enter the code after the password
SETUP_S = 15 * 60               # to scan and confirm
RECOVERY_CODES = 10
_RECOVERY_ALPHABET = "23456789abcdefghjkmnpqrstuvwxyz"       # nothing that looks like something else

FREE_TRIES = 5                                   # wrong codes before a pause, and between two pauses
PAUSES_S = (60, 300, 900, 3600)                  # the last one repeats


# --- the code -------------------------------------------------------------------------------------

def new_secret() -> str:
    return base64.b32encode(secrets.token_bytes(20)).decode()


def code_at(secret: str, step: int) -> str:
    key = base64.b32decode(secret)
    h = hmac.new(key, struct.pack(">Q", step), hashlib.sha1).digest()     # RFC 6238; what the apps support
    at = h[-1] & 15
    return str((struct.unpack(">I", h[at:at + 4])[0] & 0x7FFFFFFF) % 10 ** DIGITS).zfill(DIGITS)


def clean_code(typed) -> str:
    """What was typed without the blanks and dashes the apps show."""
    return "".join(c for c in str(typed or "")[:64] if c not in " -\t　").lower()


def find_step(secret: str, code: str, now: float | None = None, last_step: int = 0, skew: int = SKEW_STEPS) -> int:
    """The time step this code belongs to, newer than `last_step`, or 0. A code is good once: whoever
    saw it being typed cannot use it again."""
    step = int((time.time() if now is None else now) // STEP_S)
    if len(code) != DIGITS or not (code.isascii() and code.isdigit()):
        return 0
    if last_step > step + skew:     # this server's clock was ahead when the last code was used
        last_step = 0
    hit = 0
    for s in range(step - skew, step + skew + 1):       # no early exit
        if hmac.compare_digest(code_at(secret, s), code) and s > last_step and (not hit or abs(s - step) < abs(hit - step)):
            hit = s
    return hit


def clock_off_minutes(secret: str, code: str, now: float | None = None) -> int:
    """How many minutes the two clocks are apart when a code is right for another time, else 0."""
    now = time.time() if now is None else now
    s = find_step(secret, code, now, skew=CLOCK_SEARCH_STEPS)
    return max(1, round(abs(s - now // STEP_S) * STEP_S / 60)) if s else 0


def address(secret: str, account: str, host: str) -> str:
    """The otpauth:// address of the QR code. Cut so that it fits."""
    issuer, tail = "jt-glogarch", "@" + quote(host[:30], safe="") if host else ""
    name = account[:60]
    while len(quote(name, safe="")) + len(tail) > 90:        # whole characters: half an escape is no address
        name = name[:-1]
    return f"otpauth://totp/{issuer}:{quote(name, safe='')}{tail}?secret={secret}&issuer={issuer}"


def new_recovery_codes() -> list[str]:
    def one():
        s = "".join(secrets.choice(_RECOVERY_ALPHABET) for _ in range(10))
        return s[:5] + "-" + s[5:]
    return [one() for _ in range(RECOVERY_CODES)]


def hash_recovery(code: str) -> str:
    return hashlib.sha256(clean_code(code).encode()).hexdigest()    # 49 random bits: no slow hash needed


def account_key(name: str) -> str:
    return str(name or "").strip().lower()[:200]


def graylog_account(name: str) -> str:
    """The account of a name Graylog gave. A Graylog user may be called LocalAdmin: that is somebody else
    than the local admin here."""
    key = account_key(name)
    return "graylog:" + key if key == "localadmin" else key


def pause_after(fails: int) -> int:
    """Seconds to wait after this many wrong codes in a row, 0 = none."""
    if fails <= 0 or fails % FREE_TRIES:
        return 0
    return PAUSES_S[min(fails // FREE_TRIES, len(PAUSES_S)) - 1]


def check(db, account: str, typed, now: float | None = None) -> tuple[str, int]:
    """("code" | "recovery", 0) when the typed text is good (and is used up now), ("wrong", 0), ("paused",
    seconds) when this wrong one starts a pause, ("wait", seconds) during one (only a recovery code is
    accepted then, nothing is counted), ("off", 0) when the account has no two-step sign-in."""
    now = time.time() if now is None else now
    code = clean_code(typed)

    def decide(row: dict) -> tuple[dict, tuple[str, int]]:
        # too long to guess, so good during a pause as well: somebody else who enters wrong codes must not
        # keep the owner out
        left, h = json.loads(row["recovery"]), hash_recovery(code)
        if len(code) == 10 and h in left:
            left.remove(h)
            return {"recovery": json.dumps(left), "fails": 0, "wait_until": 0}, ("recovery", 0)
        # further away than any pause: the clock of this server was ahead and has been set right
        if now < row["wait_until"] <= now + max(PAUSES_S) + 1:
            return {}, ("wait", int(row["wait_until"] - now) + 1)
        step = find_step(row["secret"], code, now, row["last_step"])
        if step:
            return {"last_step": step, "fails": 0, "wait_until": 0}, ("code", 0)
        fails = row["fails"] + 1
        pause = pause_after(fails)
        return {"fails": fails, "wait_until": now + pause if pause else 0}, ("paused", pause) if pause else ("wrong", 0)

    return db.two_step_use(account_key(account), decide) or ("off", 0)


# --- what is kept in memory between two requests ----------------------------------------------------

@dataclass
class Pending:
    """A sign-in whose password was right and whose code is still to come."""
    account: str
    username: str                       # as shown
    access: str
    roles: list = field(default_factory=list)
    server: str = ""
    emergency: bool = False
    next: str = "/"
    audit: str = ""


class Box:
    """Handle -> value, for a while. Bounded."""

    def __init__(self, ttl: int, most: int = 2000):
        self._d: dict[str, tuple[float, object]] = {}
        self._ttl, self._most, self._lock = ttl, most, threading.Lock()

    def put(self, value) -> str:
        h, now = secrets.token_urlsafe(24), time.time()
        with self._lock:
            for k in [k for k, (until, _) in self._d.items() if until <= now]:
                del self._d[k]
            while len(self._d) >= self._most:
                del self._d[next(iter(self._d))]
            self._d[h] = (now + self._ttl, value)
        return h

    def get(self, handle):
        with self._lock:
            until, value = self._d.get(str(handle or ""), (0, None))
        return value if until > time.time() else None

    def pop(self, handle):
        value = self.get(handle)
        with self._lock:
            return value if self._d.pop(str(handle or ""), None) else None

    def clear(self) -> None:
        with self._lock:
            self._d.clear()


pending = Box(PENDING_S)
setup = Box(SETUP_S)            # (account, secret)
PENDING_KEY, SETUP_KEY = "two_step", "two_step_setup"


def passed(session, db) -> None:
    """This session passed the second step (authz.second_step_done)."""
    session["second"] = db.two_step_since().get(account_of(session), "")


def account_of(session) -> str:
    return str(session.get("account") or "")
