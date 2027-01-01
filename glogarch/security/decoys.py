# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright (C) 2027 Jason Cheng (Jason Tools)
"""Decoys (1.71): names that exist only to be touched.

An account nobody uses, an address nothing runs on, a page no link leads to, a file nobody opens, a made-up
key placed in a document. Real work never touches one, so a single record that names a decoy is worth an
incident, and there is no threshold to guess. It also holds against an attacker that works at machine speed or
stays below every threshold: a tool that reads everything it finds reads the decoys too.

The names are the site's own (`security.decoys`, five lists); none are set at first and then nothing is asked
of Graylog. Two detections:

  decoy_path   somebody asked a web site for a decoy path. The entity is the address that asked, so the
               incident can be blocked like any other web attack. Runs through the engine like the rest.
  decoy_used   an account, an address, a file or a text of the lists appears in a record. The entity is the
               decoy; who touched it is in the details (`context`).

What is asked of Graylog always names its field and is built here only, from escaped names. Account and file
names are compared whatever their case (keyword fields keep the case a product wrote).
"""
from __future__ import annotations

import ipaddress
import re
import unicodedata
from datetime import datetime

from glogarch.utils.logging import get_logger

log = get_logger("security.decoys")

KINDS = ("account", "address", "path", "file", "text")
USED, PATH = "decoy_used", "decoy_path"
MAX_PER_KIND = 20
MAX_LEN = {"account": 64, "address": 45, "path": 200, "file": 120, "text": 120}
MIN_TEXT = 8            # a short text is found in ordinary records
MIN_PATH = 4            # "/a" would match half a site
MAX_ROWS = 200
TOP = 3
CHECK_DAYS = 30
CHECK_LIMIT = 90        # seconds for the whole check
EMPTY = "(Empty Value)"


class DecoyError(ValueError):
    """One sentence for the person who typed it (translated by the web page)."""


def _address(v: str) -> str:
    try:
        ip = ipaddress.ip_address(v)
    except ValueError:
        raise DecoyError(f"{v[:60]} is not an IP address") from None
    if ip.is_unspecified or ip.is_loopback or ip.is_multicast:
        raise DecoyError(f"{v[:60]} cannot be a decoy address")
    return str(ip)


def _one(kind: str, raw) -> str:
    v = unicodedata.normalize("NFC", str(raw if raw is not None else "")).strip()
    if not v:
        return ""
    if any(unicodedata.category(c) in ("Cc", "Cf", "Zl", "Zp") for c in v):
        raise DecoyError("A decoy contains a control character")
    if len(v) > MAX_LEN[kind]:
        raise DecoyError(f"A decoy is longer than {MAX_LEN[kind]} characters")
    if kind == "address":
        return _address(v)
    if not any(c.isalnum() for c in v):
        raise DecoyError(f"{v[:60]} would match ordinary records")
    if kind == "account" and ("\\" in v or "@" in v):
        raise DecoyError(f"{v[:60]}: write the account name only, without a domain")
    if kind == "path":
        if not v.startswith("/") or any(c.isspace() for c in v):
            raise DecoyError(f"{v[:60]}: a decoy path starts with / and has no spaces")
        if len(v) < MIN_PATH:
            raise DecoyError(f"{v[:60]} would match ordinary records")
    if kind == "file":
        v = v.replace("\\", "/").strip("/")
        if len(v) < MIN_PATH:
            raise DecoyError(f"{v[:60]} would match ordinary records")
    if kind == "text" and sum(c.isalnum() for c in v) < MIN_TEXT:
        raise DecoyError(f"{v[:60]}: a decoy text needs at least {MIN_TEXT} letters or digits")
    return v


def normalize(value) -> dict[str, list[str]]:
    """The stored form of the five lists, without repeats. Raises DecoyError for what cannot work."""
    if value in (None, ""):
        return {}
    if not isinstance(value, dict):
        raise DecoyError("The decoys are not in the expected form")
    unknown = [k for k in value if k not in KINDS]
    if unknown:
        raise DecoyError(f"Unknown kind of decoy: {str(unknown[0])[:40]}")
    out: dict[str, list[str]] = {}
    for kind in KINDS:
        rows = value.get(kind) or []
        if isinstance(rows, str):
            rows = rows.splitlines()
        if not isinstance(rows, (list, tuple)):
            raise DecoyError("The decoys are not in the expected form")
        seen: dict[str, str] = {}
        for raw in rows:
            v = _one(kind, raw)
            if v:
                # web servers and searches tell paths and texts apart by case, people and Windows do not
                seen.setdefault(v if kind == "path" else v.casefold(), v)
        if len(seen) > MAX_PER_KIND:
            raise DecoyError(f"At most {MAX_PER_KIND} decoys of each kind")
        if seen:
            out[kind] = list(seen.values())
    return out


def usable(value) -> dict[str, list[str]]:
    """The lists as the detections read them. A hand-edited config.yaml with one bad name must not stop the
    analysis: what cannot be used is left out."""
    if not isinstance(value, dict):
        return {}
    out: dict[str, list[str]] = {}
    for kind in KINDS:
        rows = value.get(kind) or []
        for raw in rows if isinstance(rows, (list, tuple)) else [rows]:
            try:
                v = _one(kind, raw)
            except DecoyError as e:
                log.debug("A decoy of the configuration file cannot be used", kind=kind, reason=str(e))
                continue
            if v and v not in out.get(kind, []) and len(out.get(kind, [])) < MAX_PER_KIND:
                out.setdefault(kind, []).append(v)
    return out


# ---- queries ------------------------------------------------------------------------------------

def _regex(text: str) -> str:
    """`text` for a Lucene regular expression, whatever the case of its letters. `$` in a class: two of
    them in one query would read as a Graylog parameter."""
    out = []
    for c in text:
        lo, up = c.lower(), c.upper()
        if lo != up and len(lo) == len(up) == 1:
            out.append(f"[{lo}{up}]")
        elif c.isalnum() or c == "_":
            out.append(c)
        elif c == "$":
            out.append("[$]")
        else:
            out.append("\\" + c)
    return "".join(out)


def _quote(v: str) -> str:
    return '"' + re.sub(r'(["\\$])', r"\\\1", v) + '"'


def account_query(fld: str, name: str) -> str:
    """`name`, `DOMAIN\\name` and `name@domain`."""
    return f"{fld}:/(.*\\\\)?{_regex(name)}(\\@.*)?/"


def file_query(fld: str, name: str) -> str:
    """A file (or folder/file) at the end of a path, with either separator."""
    return f"{fld}:/(.*[\\/\\\\])?" + r"[\/\\]".join(_regex(p) for p in name.split("/") if p) + "/"


def path_query(fld: str, paths: list[str]) -> str:
    """The paths and everything below or behind them (`/old-admin` also finds `/old-admin/login?x=1`)."""
    esc = [re.sub(r"([^A-Za-z0-9_])", r"\\\1", p) + "*" for p in paths]
    return f"{fld}:({' OR '.join(esc)})"


def _ors(parts: list[str]) -> str:
    return parts[0] if len(parts) == 1 else "(" + " OR ".join(parts) + ")"


def query_for(kind: str, names: list[str], fm) -> str:
    """The records that name one of `names`."""
    if kind == "account":
        return (f"(({fm.q_auth_failure}) OR ({fm.q_auth_success})) AND "
                + _ors([account_query(fm.account, n) for n in names]))
    if kind == "address":
        return f"({fm.q_traffic}) AND {fm.net_dst}:{_ors([_quote(n) for n in names])}"
    if kind == "file":
        return f"({fm.q_file}) AND " + _ors([file_query(fm.file_path, n) for n in names])
    if kind == "path":
        return path_query(fm.uri, names)
    return f"message:{_ors([_quote(n) for n in names])}"


def base_query(kind: str, fm) -> str:
    """What has to arrive for a decoy of this kind to be seen at all."""
    return {"account": f"({fm.q_auth_failure}) OR ({fm.q_auth_success})", "address": fm.q_traffic,
            "file": fm.q_file, "path": f"_exists_:{fm.uri}"}.get(kind, "*")


def shown_query(detector: str, decoys: dict[str, list[str]], fm) -> str:
    """What a decoy detection asks for with the current lists (settings page); "" = nothing."""
    kinds = {PATH: ("path",), USED: ("account", "address", "file", "text")}.get(detector, ())
    return " OR ".join(f"({query_for(k, decoys[k], fm)})" for k in kinds if decoys.get(k))


def _which(kind: str, value: str, names: list[str]) -> str | None:
    """The decoy a grouped value stands for."""
    v = str(value or "").strip()
    if kind == "account":
        v = v.rsplit("\\", 1)[-1].casefold()
        return next((n for n in names if v == n.casefold() or v.startswith(n.casefold() + "@")), None)
    if kind == "address":
        try:
            v = str(ipaddress.ip_address(v))
        except ValueError:
            return None
        return v if v in names else None
    v = "/" + v.replace("\\", "/").casefold()
    return next((n for n in names if v.endswith("/" + n.casefold())), None)


# ---- the detection ------------------------------------------------------------------------------

def _groups(kind: str, fm) -> list[tuple[tuple[str, ...], tuple[str, ...]]]:
    """(fields to group by, what each of them is) per question."""
    if kind == "account":
        return [((fm.account, p, fm.host), ("decoy", "source_ip", "source")) for p in fm.peer]
    if kind == "address":
        return [((fm.net_dst, fm.net_src, fm.host), ("decoy", "source_ip", "source"))]
    return [((fm.file_path, fm.account, fm.host), ("decoy", "user_name", "source"))]


def _add(ctx: dict, what: str, value, n: int) -> None:
    if value not in (None, "", EMPTY):
        d = ctx.setdefault(what, {})
        d[str(value)] = d.get(str(value), 0) + n


def _severity(kind: str, hit: dict, decoy: str, nets) -> str | None:
    from glogarch.security.engine import is_external
    who = [is_external(v, nets) for v in hit["ctx"].get("source_ip", {})]
    outside = bool(who) and all(x is True for x in who)
    if kind == "account" and not hit["success"] and outside:
        return "medium"     # a guess from the Internet: the name got around, nobody is inside
    if kind == "address" and outside:
        # an address anybody can reach is scanned all day; a private one was let in by a rule
        return None if ipaddress.ip_address(decoy).is_global else "medium"
    return "high"


def count_for(det_id: str, decoys: dict[str, list[str]]) -> int | None:
    """How many names a decoy detection watches, None for the other detections."""
    if det_id == PATH:
        return len(decoys.get("path") or [])
    return sum(len(v) for k, v in decoys.items() if k != "path") if det_id == USED else None


async def find(fetch_groups, res, decoys: dict[str, list[str]], fm, time_from: datetime, time_to: datetime,
               excludes: tuple[str, ...] = (), nets=None, probe: str = "decoys") -> None:
    """Adds one finding per touched decoy to `res`. One question per kind (two for accounts when a site
    keeps the address in two fields), and no more unless something was touched."""
    from glogarch.security.engine import Coverage, Finding, build_query

    async def ask(kind, query, fields):
        cov, mark = Coverage(probe, fields[0]), res.clock.total
        try:
            res.queries += 1
            rows = await fetch_groups(query, fields, time_from, time_to, [MAX_ROWS] + [20] * (len(fields) - 1))
        except Exception as e:      # recorded; the other kinds are still asked
            cov.error, cov.ms = str(e)[:300], res.clock.since(mark)
            res.errors.append(f"{probe}/{kind}: {cov.error}")
            res.coverage.append(cov)
            return []
        cov.ms, cov.events = res.clock.since(mark), sum(n for _, n in rows)
        cov.truncated = len(rows) >= MAX_ROWS
        res.coverage.append(cov)
        return rows

    def emit(kind, decoy, fld, hit, query):
        sev = _severity(kind, hit, decoy, nets)
        if sev is None:
            return
        ctx = {k: sorted(([v, n] for v, n in d.items()), key=lambda x: -x[1])[:TOP]
               for k, d in hit["ctx"].items() if d}
        m = {"count": hit["count"], "decoy": kind}
        if kind == "account":
            m["success"] = hit["success"]
        if ctx:
            m["context"] = ctx
        res.findings.append(Finding(USED, decoy, fld, sev, m, None, query))

    for kind in ("account", "address", "file"):
        names = decoys.get(kind) or []
        if not names or fetch_groups is None:
            continue
        hits: dict[str, dict] = {}
        fld = ""
        for i, (fields, roles) in enumerate(_groups(kind, fm)):
            fld = fld or fields[0]
            counts: dict[str, int] = {}
            for values, n in await ask(kind, build_query(query_for(kind, names, fm), *excludes), fields):
                decoy = _which(kind, values[0], names)
                if decoy is None:
                    continue
                h = hits.setdefault(decoy, {"count": 0, "success": 0, "ctx": {}})
                counts[decoy] = counts.get(decoy, 0) + n
                for role, v in zip(roles[1:], values[1:]):
                    if role == "source_ip" or not i:     # the reporting host is the same in both questions
                        _add(h["ctx"], role, v, n)
            for decoy, n in counts.items():             # the same records asked by another address field
                hits[decoy]["count"] = max(hits[decoy]["count"], n)
        if kind == "account" and hits:
            q = f"({fm.q_auth_success}) AND " + _ors([account_query(fm.account, n) for n in names])
            for values, n in await ask(kind, build_query(q, *excludes), (fm.account,)):
                if (decoy := _which(kind, values[0], names)) in hits:
                    hits[decoy]["success"] += n
        for decoy, h in hits.items():
            emit(kind, decoy, fld, h, build_query(query_for(kind, [decoy], fm), *excludes))

    texts = decoys.get("text") or []
    if texts and fetch_groups is not None:
        found = await ask("text", build_query(query_for("text", texts, fm), *excludes), (fm.host,))
        for text in texts if found else []:
            q = build_query(query_for("text", [text], fm), *excludes)
            rows = found if len(texts) == 1 else await ask("text", q, (fm.host,))
            if rows:
                h = {"count": sum(n for _, n in rows), "success": 0, "ctx": {}}
                for values, n in rows:
                    _add(h["ctx"], "source", values[0], n)
                emit("text", text, "message", h, q)


# ---- the check before they are saved -------------------------------------------------------------

async def check(fetch, decoys: dict[str, list[str]], fm, time_from: datetime, day_ago: datetime, time_to: datetime,
                exclude: str = "") -> list[dict]:
    """How often each name was seen since `time_from` (0 is what a decoy needs), and per kind whether the
    records it depends on arrived in the last day. One failed count does not hide the others."""
    from glogarch.security.engine import build_query

    async def count(q, t0):
        rows = await fetch(q, fm.host, (("count", None),), t0, time_to, 100)
        return sum(int(r.get("count") or 0) for r in rows)
    out = []
    for kind in KINDS:
        names = decoys.get(kind) or []
        if not names:
            continue
        row: dict = {"kind": kind, "records": None, "error": "", "decoys": []}
        try:
            row["records"] = await count(base_query(kind, fm), day_ago)
            for n in names:
                row["decoys"].append({"name": n, "count": await count(
                    build_query(query_for(kind, [n], fm), exclude), time_from)})
        except Exception as e:
            row["error"] = str(e)[:300]
        out.append(row)
    return out
