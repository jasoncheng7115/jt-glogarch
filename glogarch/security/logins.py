# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright (C) 2026 Jason Cheng (Jason Tools)
"""Failed and successful logins from one address: a guessed password, or ordinary use? (1.63)

The detection used to count both in the same window and stop there. A
scheduled job with an old password next to a user who works all day looked the same as a password
that was guessed. This reads who failed, who succeeded and in which order, and says which it is:

  guessed   one account failed GUESS_RUN times or more before its first success, and had no success
            from this address in the LOOK_DAYS before
  usual     the same, but the account did log in from this address in the days before
  spray     several accounts failed here, and one of them got in afterwards
  mixed     the same account fails and succeeds all the time: a stored old password, usually
  other     the accounts that failed are not the ones that got in
  ""        the records do not name the accounts, so nothing can be said

Only a success that comes after the first failure counts at all.

Pure with respect to I/O: `fetch` is the engine's aggregation function. `min`/`max` of `timestamp`
come back as milliseconds (measured on 7.1.5, 2026-12-29).
"""
from __future__ import annotations

from datetime import datetime, timedelta, timezone

GUESS_RUN = 5          # failures of one account in a row before its first success
SPRAY_ACCOUNTS = 5     # accounts that failed from one address, as in auth_spray
LOOK_DAYS = 3          # a login from this address on Friday explains Monday's
MAX_JUDGED = 15        # addresses looked at per run, the ones with the most failures first
MAX_ACCOUNTS = 100
TOP = 3
_SPAN = (("count", None), ("min", "timestamp"), ("max", "timestamp"))
_EMPTY = "(Empty Value)"

# What each kind is worth for an address of the site's own network. An address outside it stays high:
# there, a success next to failures is a reason to look whatever else happened.
INTERNAL = {"guessed": "high", "usual": "medium", "spray": "medium", "mixed": "low", "other": "medium"}
# The title and the ATT&CK techniques of a guessed password do not fit these.
NOT_A_GUESS = ("mixed", "other")


def account_key(name: str) -> str:
    """`DOMAIN\\Alice`, `alice@example.com` and `alice` are one account here."""
    s = str(name).strip().lower().rsplit("\\", 1)[-1]
    return s.split("@", 1)[0] or s


def _accounts(rows: list[dict]) -> dict[str, dict]:
    """key -> {name, names, count, first, last}, one entry per account."""
    out: dict[str, dict] = {}
    for r in rows:
        name, n = r.get("entity"), int(r.get("count") or 0)
        if name in (None, "", _EMPTY) or not n:
            continue
        a, b = r.get("min:timestamp"), r.get("max:timestamp")
        k = account_key(name)
        e = out.get(k)
        if e is None:
            out[k] = {"name": str(name), "names": [str(name)], "count": n, "first": a, "last": b}
            continue
        e["names"].append(str(name))
        e["count"] += n
        e["first"] = min((x for x in (e["first"], a) if x is not None), default=None)
        e["last"] = max((x for x in (e["last"], b) if x is not None), default=None)
    return out


def _top(accts: dict[str, dict]) -> list[list]:
    return [[e["name"], e["count"]] for e in sorted(accts.values(), key=lambda e: (-e["count"], e["name"]))[:TOP]]


def _iso(ms) -> str:
    return datetime.fromtimestamp(ms / 1000, timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


async def judge(fetch, fail_q: str, ok_q: str, account_field: str, time_from: datetime, time_to: datetime) -> tuple[dict | None, int]:
    """(metrics to add, queries sent) for one address; both queries are already narrowed to it.
    None instead of metrics: every success came before the first failure, so there is nothing to report."""
    from glogarch.security.engine import lucene_quote
    fail_rows = await fetch(fail_q, account_field, _SPAN, time_from, time_to, MAX_ACCOUNTS)
    ok_rows = await fetch(ok_q, account_field, _SPAN, time_from, time_to, MAX_ACCOUNTS)
    sent = 2
    first_fail = min((r["min:timestamp"] for r in fail_rows if r.get("min:timestamp") is not None), default=None)
    last_ok = max((r["max:timestamp"] for r in ok_rows if r.get("max:timestamp") is not None), default=None)
    whole = len(fail_rows) < MAX_ACCOUNTS and len(ok_rows) < MAX_ACCOUNTS
    if whole and first_fail is not None and last_ok is not None and last_ok < first_fail:
        return None, sent
    F, O = _accounts(fail_rows), _accounts(ok_rows)
    if first_fail is None or last_ok is None or not F or not O:
        return {"login_kind": ""}, sent
    out = {"login_failed": _top(F), "login_ok": _top(O)}
    both = sorted((k for k in F if k in O), key=lambda k: (-F[k]["count"], k))

    def names(k):
        return account_field + ":(" + " OR ".join(lucene_quote(n) for n in dict.fromkeys(F[k]["names"] + O[k]["names"])) + ")"

    def result(kind, k=None, **extra):
        if k is not None:
            out.update(login_account=O[k]["name"], login_ok_at=_iso(O[k]["first"]))
        return {**out, "login_kind": kind, **extra}, sent

    after = [k for k in both if O[k]["first"] > F[k]["first"]]     # it failed before it ever got in
    best, run = None, 0
    for k in [k for k in after if F[k]["count"] >= GUESS_RUN][:TOP]:
        n = F[k]["count"]
        if F[k]["last"] > O[k]["first"]:       # failures on both sides: count those before
            sent += 1
            # to the end of that second: Graylog's range is sent in whole seconds
            until = datetime.fromtimestamp(int(O[k]["first"] // 1000) + 1, timezone.utc)
            rows = await fetch(f"{fail_q} AND {names(k)}", account_field, (("count", None),), time_from, until, MAX_ACCOUNTS)
            n = sum(int(r.get("count") or 0) for r in rows)
        if n >= GUESS_RUN and n > run:
            best, run = k, n
    if best is not None:
        sent += 1
        rows = await fetch(f"{ok_q} AND {names(best)}", account_field, (("count", None),),
                           time_from - timedelta(days=LOOK_DAYS), time_from, MAX_ACCOUNTS)
        seen = sum(int(r.get("count") or 0) for r in rows)
        return result("usual" if seen else "guessed", best, login_run=run)
    if after and len(F) >= SPRAY_ACCOUNTS:
        return result("spray", after[0])
    if both:
        k = both[0]
        return result("mixed", k, login_more_failures=F[k]["count"] > O[k]["count"])
    if not whole or any(r.get("entity") in (None, "", _EMPTY) for r in fail_rows + ok_rows):
        return result("")          # an account that is not named could be the same one
    return result("other")


def severity(metrics: dict, external: bool | None, default: str) -> str:
    """The level of what `judge` found. Unknown accounts, or an address outside the site, keep the detection's own."""
    kind = metrics.get("login_kind")
    if external or not kind:
        return default
    if kind == "mixed" and metrics.get("login_more_failures"):
        return "medium"
    return INTERNAL.get(kind, default)
