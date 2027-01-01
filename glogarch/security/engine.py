# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright (C) 2026 Jason Cheng (Jason Tools)
"""Runs the detectors against one Graylog and returns findings.

Pure with respect to I/O: the caller passes `fetch`, an async function that
performs ONE aggregation and returns its rows. The scheduler passes a Graylog
scripting-API fetcher; tests pass a fake.
"""
from __future__ import annotations

import ipaddress
import re
import time
from dataclasses import dataclass, field, replace
from datetime import datetime, timedelta
from typing import Awaitable, Callable

from glogarch.security.detectors import (
    BASELINE_DETECTORS,
    BASELINE_HOURS, DETECTORS, SILENT_HOURS, STATIC_FILES, USAGE_DETECTORS, Detector, Probe,
)
from glogarch.security import decoys as lures
from glogarch.security import logins
from glogarch.security.fieldmap import FieldMap
from glogarch.security.netset import NetSet, as_netset

EMPTY = "(Empty Value)"
MAX_SUCCESS_CANDIDATES = 50
MAX_WAF_CANDIDATES = 200      # every peer the scan detection can bring up

# fetch(query, group_field, metrics, time_from, time_to, limit) -> list[dict]
# Each row: {"entity": str, "count": int, "card:user_name": int, ...}
Fetch = Callable[[str, str, tuple, datetime, datetime, int], Awaitable[list[dict]]]


@dataclass
class Finding:
    detector: str
    entity: str
    entity_field: str
    severity: str
    metrics: dict
    external: bool | None
    query: str  # a Graylog search query that shows the events


@dataclass
class Coverage:
    probe: str
    field: str
    events: int = 0
    missing: int = 0     # events in the "(Empty Value)" bucket
    truncated: bool = False  # the group limit was reached
    error: str = ""
    ms: int | None = None    # how long Graylog took to answer (1.60); None = nothing was asked


class Clock:
    """Adds up the time spent waiting for Graylog, whichever fetcher was used."""

    def __init__(self):
        self.total = 0.0

    def wrap(self, fn):
        if fn is None:
            return None

        async def timed(*a, **kw):
            t0 = time.monotonic()
            try:
                return await fn(*a, **kw)
            finally:
                self.total += time.monotonic() - t0
        return timed

    def since(self, mark: float) -> int:
        return round((self.total - mark) * 1000)


@dataclass
class RunResult:
    findings: list[Finding] = field(default_factory=list)
    coverage: list[Coverage] = field(default_factory=list)
    errors: list[str] = field(default_factory=list)
    queries: int = 0
    sigma: dict = field(default_factory=dict)   # rule id -> {"count": int|None, "error": str}
    pairs: list = field(default_factory=list)   # (account, source, count) of successful logins
    # volume_anomaly: (field, key, count) of the window and the effective
    # min_count/exclude (the runner decides; it has the history).
    volumes: list = field(default_factory=list)
    volume_settings: dict | None = None
    # behaviour baselines (1.52): detector -> {"rows": [((values), count)], "min_count", "exclude"};
    # baseline.decide_and_record compares them with the history
    groups: dict = field(default_factory=dict)
    groups_cache: dict = field(default_factory=dict)      # two detections read the same rows
    # amounts to compare with the usual (1.58): detector -> {"rows": [(key, amount, {metrics})],
    # "min_count", "exclude"}, see security/usage.py
    usage: dict = field(default_factory=dict)
    # regular contacts (1.71): {"rows", "min_count", "exclude"}; beacon.find reads the times and decides
    contacts: dict | None = None
    clock: Clock = field(default_factory=Clock)


def metric_key(fn: str, fld: str | None) -> str:
    return fn if fld is None else f"{fn}:{fld}"


class InternalSpace(NetSet):
    """The site's own networks (a list of ip_network) and its internal DNS domains (`.domains`)."""
    def __init__(self, nets=None, domains=None):
        super().__init__(nets or [])
        self.domains = [str(d).strip().lower().strip(".") for d in (domains or []) if str(d).strip(" .")]


_HOST_LABEL = re.compile(r"[A-Za-z0-9][A-Za-z0-9\-]{0,62}")


def is_external(value: str, nets=None) -> bool | None:
    """True for a public address, False for private/loopback/link-local or an address inside
    `nets` (the site's own networks, e.g. jt-ipam's subnets, which may be public ranges),
    None when the entity is not an address. With internal domains set (InternalSpace.domains), a
    host name under one of them, or a single-label host name, is internal (False)."""
    try:
        ip = ipaddress.ip_address(value.strip())
    except ValueError:
        doms = getattr(nets, "domains", None)
        v = str(value or "").strip().lower().rstrip(".")
        if doms and v:
            if any(v == d or v.endswith("." + d) for d in doms):
                return False
            if _HOST_LABEL.fullmatch(v) and not v.isdigit():
                return False
        return None
    if nets and as_netset(nets).has(ip):
        return False
    return not (ip.is_private or ip.is_loopback or ip.is_link_local
                or ip.is_reserved or ip.is_multicast or ip.is_unspecified)


def lucene_quote(value: str) -> str:
    return '"' + value.replace("\\", "\\\\").replace('"', '\\"') + '"'


def build_query(base: str, *excludes: str) -> str:
    q = f"({base})"
    for ex in excludes:
        ex = (ex or "").strip()
        if ex:
            q += f" AND NOT ({ex})"
    return q


def severity_for(det: Detector, row: dict, external: bool | None) -> str | None:
    card = row.get(metric_key("card", det.min_card[0])) if det.min_card else None
    min_sev = row.get("min:alert_severity")
    for rule in det.severity:
        if "count" in rule and row.get("count", 0) < rule["count"]:
            continue
        if "card" in rule and (card is None or card < rule["card"]):
            continue
        if rule.get("external") and external is not True:
            continue
        if "max_sev" in rule and (min_sev is None or min_sev > rule["max_sev"]):
            continue
        return rule["sev"]
    return None


def canon_rows(probe: Probe, rows: list[dict]) -> list[dict]:
    """Metric keys back to their GIM names (`card:user` -> `card:user_name`)."""
    if not probe.canon or probe.canon == probe.metrics:
        return rows
    ren = {metric_key(*m): metric_key(*c) for m, c in zip(probe.metrics, probe.canon)}
    return [{ren.get(k, k): v for k, v in r.items()} for r in rows]


def qualifies(det: Detector, row: dict) -> bool:
    if row.get("count", 0) < det.min_count:
        return False
    if det.min_card:
        fld, n = det.min_card
        if (row.get(metric_key("card", fld)) or 0) < n:
            return False
    return True


# IDS severity written as text (FortiGate: critical/high/medium/low/info) or as digits in a text
# field (any key=value extractor). 1 = most severe, like Suricata's and Snort's numbers.
SEVERITY_WORDS = {1: ("critical", "high", "1"), 2: ("medium", "2")}
_NOT_NUMERIC = "not supported for aggregation [min]"


def severity_level_query(fld: str, level: int) -> str:
    words = [w for x in SEVERITY_WORDS[level] for w in dict.fromkeys((x, x.capitalize(), x.upper()))]
    return f"{fld}:(" + " OR ".join(words) + ")"


async def _text_severity(fetch, probe: Probe, q: str, fld: str, time_from, time_to) -> tuple[list[dict], int]:
    """The probe's rows when its severity field holds text, which OpenSearch refuses to take a
    minimum of: the rows without it, then which groups have an event of each level."""
    sev = next(f for fn, f in probe.metrics if fn == "min")
    plain = tuple(m for m in probe.metrics if m[0] != "min")
    rows = await fetch(q, fld, plain, time_from, time_to, probe.limit)
    if not rows:
        return rows, 1
    level: dict[str, int] = {}
    for n in sorted(SEVERITY_WORDS):
        for r in await fetch(f"({q}) AND {severity_level_query(sev, n)}", fld, (("count", None),),
                             time_from, time_to, probe.limit):
            level.setdefault(str(r.get("entity")), n)
    return ([{**r, metric_key("min", sev): level.get(str(r.get("entity")))} for r in rows],
            1 + len(SEVERITY_WORDS))


async def run_detectors(fetch: Fetch, time_from: datetime, time_to: datetime, *,
                        settings: dict | None = None,
                        global_exclude: str = "",
                        sigma_rules: list[dict] | None = None,
                        fetch_pairs=None,
                        field_map: dict | None = None,
                        internal_nets=None,
                        fetch_groups=None, critical_sources: list[str] | None = None,
                        fetch_sums=None, service_accounts: list[str] | None = None,
                        decoys: dict[str, list[str]] | None = None) -> RunResult:
    """`settings` maps detector id -> {"enabled": bool, "min_count": int,
    "exclude": str}; missing keys fall back to the detector's defaults.
    `field_map` = security.field_map (fieldmap.py): where this site keeps what.
    `internal_nets`: the site's own networks (jt-ipam), internal even when public.
    `critical_sources`: the addresses rated critical or high (new_destination asks only for them).
    `service_accounts`: names of security.service_accounts (service_interactive reports only those).
    `decoys`: security.decoys; the two decoy detections ask nothing without any."""
    settings = settings or {}
    fm = FieldMap.from_config(field_map)
    PROBES = fm.probes()
    traps = lures.usable(decoys)
    if traps.get("path"):
        PROBES["decoy_paths"] = replace(PROBES["decoy_paths"], query=lures.path_query(fm.uri, traps["path"]))
    res = RunResult()
    fetch, fetch_pairs, fetch_groups, fetch_sums = map(res.clock.wrap, (fetch, fetch_pairs, fetch_groups, fetch_sums))
    active: list[tuple[Detector, int, str]] = []
    for det in DETECTORS:
        s = settings.get(det.id) or {}
        if not s.get("enabled", det.default_enabled):
            continue
        min_count = int(s.get("min_count") or det.min_count)
        exclude = s["exclude"] if "exclude" in s else fm.exclude_default(det.exclude, det.id)
        blocked_min = int(s.get("blocked_min_count") or det.blocked_min_count) if det.blocked_min_count else 0
        active.append((replace(det, blocked_min_count=blocked_min), min_count, exclude))

    # One aggregation per (probe, field, exclusion): detectors sharing a probe
    # share its rows.
    cache: dict[tuple[str, str, str], list[dict] | None] = {}

    async def rows_for(probe: Probe, fld: str, exclude: str) -> list[dict] | None:
        key = (probe.id, fld, exclude)
        if key in cache:
            return cache[key]
        q = build_query(probe.query, exclude, global_exclude)
        cov, mark = Coverage(probe.id, fld), res.clock.total
        try:
            res.queries += 1
            try:
                rows = await fetch(q, fld, probe.metrics, time_from, time_to, probe.limit)
            except Exception as e:
                if _NOT_NUMERIC not in str(e):
                    raise
                rows, extra = await _text_severity(fetch, probe, q, fld, time_from, time_to)
                res.queries += extra
            rows = canon_rows(probe, rows)
        except Exception as e:  # recorded per probe; the other probes still run
            cov.error, cov.ms = str(e)[:300], res.clock.since(mark)
            res.errors.append(f"{probe.id}/{fld}: {cov.error}")
            res.coverage.append(cov)
            cache[key] = None
            return None
        cov.ms = res.clock.since(mark)
        for r in rows:
            cov.events += int(r.get("count") or 0)
            if r.get("entity") == EMPTY:
                cov.missing += int(r.get("count") or 0)
        cov.truncated = len(rows) >= probe.limit
        res.coverage.append(cov)
        cache[key] = rows
        return rows

    for det, min_count, exclude in active:
        if det.id == "multi_attack":
            continue            # from the other findings, after the run (security/campaign.py)
        if det.id == lures.USED:
            await lures.find(fetch_groups, res, traps, fm, time_from, time_to, (exclude, global_exclude), internal_nets)
            continue
        if det.id == lures.PATH and not traps.get("path"):
            continue
        if det.id == "account_new_source":
            await _pairs(fetch_pairs, res, PROBES[det.probe], build_query(PROBES[det.probe].query, exclude, global_exclude),
                         time_from, time_to)
            continue
        if det.id in BASELINE_DETECTORS:
            await _baseline(fetch_groups, res, det, PROBES[det.probe], min_count, exclude, global_exclude,
                            time_from, time_to, fm, critical_sources or [], service_accounts or [])
            continue
        if det.id == "outbound_volume":
            await _outbound(fetch_sums, res, PROBES[det.probe], min_count, exclude, global_exclude,
                            time_from, time_to, internal_nets)
            continue
        if det.id in USAGE_DETECTORS:
            probe = PROBES[det.probe]
            rows = await rows_for(probe, probe.fields[0], exclude)
            if rows is not None:
                res.usage[det.id] = {"rows": _usage_rows(det.id, rows), "min_count": min_count, "exclude": exclude}
            continue
        if det.id == "beaconing":
            rows = await rows_for(PROBES[det.probe], PROBES[det.probe].fields[0], exclude)
            if rows is not None:
                res.contacts = {"rows": rows, "min_count": min_count, "exclude": exclude}
            continue
        if det.id == "volume_anomaly":
            await _volume(fetch, res, PROBES[det.probe], build_query("*", exclude, global_exclude), time_from, time_to)
            res.volume_settings = {"min_count": min_count, "exclude": exclude}
            continue
        if det.id == "source_silent":
            await _silent(fetch, res, PROBES[det.probe], min_count, build_query("*", exclude, global_exclude), time_to)
            continue
        probe = PROBES[det.probe]
        eff = replace(det, min_count=min_count)
        for fld in probe.fields:
            rows = await rows_for(probe, fld, exclude)
            if not rows:
                continue
            hits = [r for r in rows if r.get("entity") not in (None, "", EMPTY) and qualifies(eff, r)]
            if det.skip_ordinary:
                hits = await _without_ordinary(fetch, res, eff, probe, rows, hits, fld, time_from, time_to, fm,
                                               exclude, global_exclude)
            if det.id == "auth_success_after_fail":
                hits = await _with_success(fetch, res, hits, fld, time_from, time_to,
                                           build_query(fm.q_auth_success, global_exclude))
                hits = await _judge_logins(fetch, res, hits, fld, fm, build_query(probe.query, exclude, global_exclude),
                                           build_query(fm.q_auth_success, global_exclude), time_from, time_to)
            if det.blocked_min_count:
                hits = await _with_blocked(fetch, res, hits, fld, time_from, time_to,
                                           build_query(f"({probe.query}) AND ({fm.q_waf_blocked})",
                                                       exclude, global_exclude))
            for r in hits:
                ent = str(r["entity"])
                ext = is_external(ent, internal_nets)
                judged = r.pop("_judged", r)     # what is left without ordinary requests
                sev = severity_for(eff, judged, ext)
                if sev is None:
                    continue
                if r.get("ordinary") and not qualifies(eff, judged):
                    sev = "low"   # too little besides ordinary requests: recorded, not shouted
                elif blocked_only(eff, r) and int(judged.get("count") or 0) < det.blocked_min_count:
                    sev = "low"   # refused by the WAF and not a flood: recorded, not shouted
                if det.id == "auth_success_after_fail":
                    sev = logins.severity(r, ext, sev)
                res.findings.append(Finding(
                    detector=det.id, entity=ent, entity_field=fld, severity=sev,
                    metrics={k: v for k, v in r.items() if k != "entity"},
                    external=ext,
                    query=build_query(f"{probe.query} AND {fld}:{lucene_quote(ent)}",
                                      exclude, global_exclude),
                ))
    for rule in sigma_rules or []:
        await _sigma(fetch, res, rule, time_from, time_to, global_exclude, internal_nets)
    return res


SIGMA_LEVELS = {"informational": "low", "low": "low", "medium": "medium", "high": "high", "critical": "high"}


async def _sigma(fetch, res: RunResult, rule: dict, time_from, time_to, global_exclude: str,
                 internal_nets=None) -> None:
    """One enabled Sigma rule: its converted query, counted per `group_by` (a host
    by default); every group at or above the rule's threshold is a finding."""
    fld = rule.get("group_by") or "source"
    q, mark = build_query(rule["query"], global_exclude), res.clock.total
    try:
        res.queries += 1
        rows = await fetch(q, fld, (("count", None),), time_from, time_to, 100)
    except Exception as e:
        err = str(e)[:300]
        res.errors.append(f"sigma {rule['id']}: {err}")
        res.sigma[rule["id"]] = {"count": None, "error": err, "ms": res.clock.since(mark)}
        return
    res.sigma[rule["id"]] = {"count": sum(int(r.get("count") or 0) for r in rows), "error": "",
                              "ms": res.clock.since(mark)}
    for r in rows:
        ent = str(r.get("entity") or "")
        n = int(r.get("count") or 0)
        if not ent or ent == EMPTY or n < max(1, int(rule.get("threshold") or 1)):
            continue
        res.findings.append(Finding(
            detector=f"sigma:{rule['id']}", entity=ent, entity_field=fld,
            severity=SIGMA_LEVELS.get(rule.get("level"), "medium"),
            metrics={"count": n, "sigma_title": rule["title"], "sigma_tags": list(rule.get("tags") or [])},
            external=is_external(ent, internal_nets),
            query=build_query(f"({rule['query']}) AND {fld}:{lucene_quote(ent)}", global_exclude)))


async def _pairs(fetch_pairs, res: RunResult, probe: Probe, query: str, time_from, time_to) -> None:
    """Collects (account, source) pairs; the runner decides which are new (it has the history)."""
    cov, mark = Coverage(probe.id, "+".join(probe.fields)), res.clock.total
    if fetch_pairs is None:
        cov.error = "no pair aggregation available"
        res.coverage.append(cov)
        return
    try:
        res.queries += 1
        rows = await fetch_pairs(query, probe.fields, time_from, time_to, probe.limit)
    except Exception as e:
        cov.error, cov.ms = str(e)[:300], res.clock.since(mark)
        res.errors.append(f"{probe.id}: {cov.error}")
        res.coverage.append(cov)
        return
    cov.ms = res.clock.since(mark)
    for r in rows:
        n = int(r.get("count") or 0)
        cov.events += n
        a, b = str(r.get("a") or ""), str(r.get("b") or "")
        if a in ("", EMPTY) or b in ("", EMPTY):
            cov.missing += n
            continue
        res.pairs.append((a, b, n))
    cov.truncated = len(rows) >= probe.limit
    res.coverage.append(cov)


async def _baseline(fetch_groups, res: RunResult, det: Detector, probe: Probe, min_count: int, exclude: str,
                    global_exclude: str, time_from, time_to, fm: FieldMap, sources: list[str], services: list[str]) -> None:
    """The rows a behaviour baseline compares with its history (security/baseline.py). A
    detection that cannot work here (window too long, no address rated critical) says so in
    the coverage instead of looking quiet."""
    from glogarch.security.baseline import MAX_WINDOW_MINUTES
    fld = "+".join(probe.fields)
    q = probe.query
    limits = [probe.limit] * len(probe.fields)
    if len(limits) > 1:
        limits[1:] = [min(300, probe.limit)] * (len(limits) - 1)      # per account or server
    problem = ""
    if fetch_groups is None:
        problem = "no group aggregation available"
    elif det.id == "account_off_hours" and (time_to - time_from).total_seconds() > MAX_WINDOW_MINUTES * 60:
        problem = (f"Unusual login time needs an analysis window of {MAX_WINDOW_MINUTES} minutes or less, "
                   "so it did not run")
    elif det.id == "new_destination":
        if not sources:
            problem = "No address in the asset list is rated critical or high, so there is nothing to watch"
        q = f"({q}) AND {fm.net_src}:({' OR '.join(lucene_quote(s) for s in sources)})"
        limits = [max(1, len(sources)), probe.limit]
    elif det.id == "service_interactive" and not services:
        problem = "No service account is listed in the settings, so there is nothing to watch"
    if problem:
        res.coverage.append(Coverage(probe.id, fld, error=problem))
        return
    q = build_query(q, exclude, global_exclude)
    key = (probe.id, q)
    done = res.groups_cache.get(key)
    if done is None:
        cov, mark = Coverage(probe.id, fld), res.clock.total
        try:
            res.queries += 1
            raw = await fetch_groups(q, probe.fields, time_from, time_to, limits)
        except Exception as e:      # recorded; the other detections still run
            cov.error, cov.ms = str(e)[:300], res.clock.since(mark)
            res.errors.append(f"{probe.id}: {cov.error}")
            res.coverage.append(cov)
            return
        cov.ms = res.clock.since(mark)
        done = []
        for vals, n in raw:
            cov.events += n
            if any(str(v) in ("", EMPTY) for v in vals[:2]):
                cov.missing += n
                continue
            done.append((tuple("" if str(v) == EMPTY else str(v) for v in vals), n))
        cov.truncated = len({v[0] for v, _ in raw}) >= limits[0] and det.id != "new_destination"
        res.coverage.append(cov)
        res.groups_cache[key] = done
    res.groups[det.id] = {"rows": done, "min_count": min_count, "exclude": exclude}


def _usage_rows(det_id: str, rows: list[dict]) -> list[tuple[str, float, dict]]:
    """mass_file_access counts distinct files, dns_volume queries; the other number goes along."""
    card = "card:file_path" if det_id == "mass_file_access" else "card:vendor_dns_query"
    out = []
    for r in rows:
        ent, n, c = str(r.get("entity") or ""), int(r.get("count") or 0), int(r.get(card) or 0)
        if ent in ("", EMPTY):
            continue
        if det_id == "mass_file_access":
            out.append((ent, c, {"count": n}))
        else:
            out.append((ent, n, {"count": n, "dns_names": c} if c else {"count": n}))
    return out


OUTBOUND_DESTS = 50          # largest destinations asked for per source
MB = 1_000_000


async def _outbound(fetch_sums, res: RunResult, probe: Probe, min_count: int, exclude: str,
                    global_exclude: str, time_from, time_to, nets) -> None:
    """MB each source sent to external addresses. A source that only talked to internal ones is
    kept with 0: that is its usual amount."""
    src, dst = probe.fields
    byt = probe.metrics[0][1]
    cov, mark = Coverage(probe.id, f"{src}+{dst}"), res.clock.total
    res.coverage.append(cov)
    if fetch_sums is None:
        cov.error = "no group aggregation available"
        return
    try:
        res.queries += 1
        raw = await fetch_sums(build_query(probe.query, exclude, global_exclude), probe.fields, byt,
                               time_from, time_to, (probe.limit, OUTBOUND_DESTS))
    except Exception as e:          # recorded; the other detections still run
        cov.error = str(e)[:300]
        if "not supported for aggregation [sum]" in str(e):
            cov.error = f"The field {byt} is stored as text, so its bytes cannot be added up"
        res.errors.append(f"{probe.id}: {cov.error}")
        return
    finally:
        cov.ms = res.clock.since(mark)
    by_src: dict[str, dict] = {}
    for (s, d), total, n in raw:
        cov.events += n
        if str(s) in ("", EMPTY) or str(d) in ("", EMPTY):
            cov.missing += n
            continue
        row = by_src.setdefault(str(s), {"bytes": 0, "count": 0, "to": []})
        if total and is_external(str(d), nets):
            row["bytes"] += total
            row["count"] += n
            row["to"].append((total, str(d)))
    if cov.events and not any(total for _, total, _ in raw):
        cov.error = f"The connection events have no number of bytes in the field {byt}"
        return
    cov.truncated = len(by_src) >= probe.limit
    rows = [(s, r["bytes"] / MB, {"count": r["count"],
                                  "destinations": [d for _, d in sorted(r["to"], reverse=True)[:5]]})
            for s, r in by_src.items()]
    res.usage["outbound_volume"] = {"rows": rows, "min_count": min_count, "exclude": exclude}


async def _volume(fetch, res: RunResult, probe: Probe, query: str, time_from, time_to) -> None:
    """Counts of the window per host and per event category; the runner compares
    them with their history (it has it)."""
    for fld in probe.fields:
        cov, mark = Coverage(probe.id, fld), res.clock.total
        try:
            res.queries += 1
            rows = await fetch(query, fld, probe.metrics, time_from, time_to, probe.limit)
        except Exception as e:
            cov.error, cov.ms = str(e)[:300], res.clock.since(mark)
            res.errors.append(f"{probe.id}/{fld}: {cov.error}")
            res.coverage.append(cov)
            continue
        cov.ms = res.clock.since(mark)
        for r in rows:
            n = int(r.get("count") or 0)
            cov.events += n
            ent = str(r.get("entity") or "")
            if ent in ("", EMPTY):
                cov.missing += n
                continue
            res.volumes.append((fld, ent, n))
        cov.truncated = len(rows) >= probe.limit
        res.coverage.append(cov)


async def _silent(fetch, res: RunResult, probe: Probe, min_count: int, query: str, time_to: datetime) -> None:
    """Sources with >= min_count messages in the baseline window and none in the
    last SILENT_HOURS. Two aggregations; if the recent list is truncated (1000+
    sources still sending) nothing can be concluded, so nothing is reported."""
    recent_from = time_to - timedelta(hours=SILENT_HOURS)
    base_from = recent_from - timedelta(hours=BASELINE_HOURS)
    host = probe.fields[0]
    cov, mark = Coverage(probe.id, host), res.clock.total
    try:
        res.queries += 2
        base = await fetch(query, host, probe.metrics, base_from, recent_from, probe.limit)
        recent = await fetch(query, host, probe.metrics, recent_from, time_to, probe.limit)
    except Exception as e:
        cov.error, cov.ms = str(e)[:300], res.clock.since(mark)
        res.errors.append(f"{probe.id}/{host}: {cov.error}")
        res.coverage.append(cov)
        return
    cov.ms = res.clock.since(mark)
    for r in base:
        cov.events += int(r.get("count") or 0)
        if r.get("entity") == EMPTY:
            cov.missing += int(r.get("count") or 0)
    cov.truncated = len(base) >= probe.limit
    res.coverage.append(cov)
    if len(recent) >= probe.limit:
        res.errors.append(f"{probe.id}/{host}: {probe.limit}+ sources in the last {SILENT_HOURS} h; "
                          "silence cannot be judged")
        return
    still = {str(r.get("entity")) for r in recent}
    for r in base:
        ent = str(r.get("entity") or "")
        n = int(r.get("count") or 0)
        if not ent or ent == EMPTY or ent in still or n < min_count:
            continue
        res.findings.append(Finding(
            detector="source_silent", entity=ent, entity_field=host, severity="medium",
            metrics={"baseline": n, "silent_hours": SILENT_HOURS},
            external=None, query=f"{host}:{lucene_quote(ent)}"))


def blocked_only(det: Detector, row: dict) -> bool:
    """The WAF refused (almost) all of it: what got through is below the
    detection's own minimum. Unknown (no `blocked` count) = not blocked.
    Ordinary requests the WAF let through are not part of the question."""
    return "blocked" in row and int(row.get("passed") or 0) - int(row.get("ordinary") or 0) < det.min_count


def ordinary_exclude(fm, static_only: bool = False) -> str:
    """What says nothing about an attack: static files, and requests the WAF itself calls ordinary.
    A request the WAF refused always counts, and so does a static file a numbered WAF rule matched
    (unless the WAF calls it ordinary all the same)."""
    static = f"({fm.uri}:{STATIC_FILES} AND NOT (_exists_:rule_id AND NOT ({fm.q_waf_normal})))"
    what = static if static_only else f"(({fm.q_waf_normal}) OR {static})"
    return f"{what} AND NOT ({fm.q_waf_blocked})"


async def _without_ordinary(fetch, res, det, probe, rows, hits, fld, time_from, time_to, fm, *excludes):
    """The same peers without their ordinary requests (1.61). A product that logs every request
    made anyone who opened a few pages of a single-page website look like a scanner.

    One more aggregation; a second one only for peers that no longer qualify, and then without
    static files alone: whoever still asked for many different pages is kept (as `low`), a visit
    that was mostly pictures and scripts is no finding. A failed query leaves things as they were.
    """
    if not hits and len(rows) < probe.limit:
        return hits

    async def again(static_only: bool, ids: list[str]) -> dict[str, dict] | None:
        q = build_query(probe.query, *excludes, ordinary_exclude(fm, static_only))
        if ids:
            q += f" AND {fld}:({' OR '.join(map(lucene_quote, ids))})"
        try:
            res.queries += 1
            got = canon_rows(probe, await fetch(q, fld, probe.metrics, time_from, time_to, probe.limit))
        except Exception as e:
            res.errors.append(f"waf_ordinary/{fld}: {str(e)[:300]}")
            return None
        return {str(r["entity"]): r for r in got if r.get("entity") not in (None, "", EMPTY)}

    left = await again(False, [])
    if left is None:
        return hits
    listed = {str(r["entity"]) for r in rows}
    # a full list ends at its smallest count: a peer missing from it may still have that many
    floor = min((int(r.get("count") or 0) for r in left.values()), default=0) if len(left) >= probe.limit - 1 else 0
    out, unsure = [], []
    for r in hits:
        ent = str(r["entity"])
        if ent not in left and floor >= det.min_count:
            out.append(r)
            continue
        judged = left.get(ent) or {"entity": ent, "count": 0}
        r = {**r, "ordinary": max(0, int(r.get("count") or 0) - int(judged.get("count") or 0)), "_judged": judged}
        (out if qualifies(det, judged) else unsure).append(r)
    if unsure:
        pages = await again(True, [str(r["entity"]) for r in unsure])
        out += [r for r in unsure if pages is None or qualifies(det, pages.get(str(r["entity"])) or {})]
    # whom many ordinary visitors had pushed out of the first list
    out += [r for ent, r in left.items() if ent not in listed and qualifies(det, r)]
    return out


async def _with_blocked(fetch, res, hits, fld, time_from, time_to, blocked_query):
    """`blocked` / `passed` per peer: one more aggregation of the same events
    that the WAF refused. A failure leaves the hits as they were (counted as
    let through, the pre-1.35 behaviour), never drops them."""
    if not hits:
        return hits
    top = sorted(hits, key=lambda r: -int(r.get("count") or 0))[:MAX_WAF_CANDIDATES]
    ids = " OR ".join(lucene_quote(str(r["entity"])) for r in top)
    try:
        res.queries += 1
        rows = await fetch(f"{blocked_query} AND {fld}:({ids})", fld,
                           (("count", None),), time_from, time_to, len(top))
    except Exception as e:
        res.errors.append(f"waf_blocked/{fld}: {str(e)[:300]}")
        return hits
    got = {str(r["entity"]): int(r.get("count") or 0) for r in rows
           if r.get("entity") not in (None, "", EMPTY)}
    known = {str(r["entity"]) for r in top}
    out = []
    for r in hits:
        ent = str(r["entity"])
        if ent in known:
            n = min(got.get(ent, 0), int(r.get("count") or 0))
            r = {**r, "blocked": n, "passed": int(r.get("count") or 0) - n}
        out.append(r)
    return out


async def _with_success(fetch, res, hits, fld, time_from, time_to, ok_query):
    """Keep only the failing peers that also logged in successfully."""
    if not hits:
        return []
    hits = sorted(hits, key=lambda r: -int(r.get("count") or 0))[:MAX_SUCCESS_CANDIDATES]
    ids = " OR ".join(lucene_quote(str(r["entity"])) for r in hits)
    try:
        res.queries += 1
        ok_rows = await fetch(f"{ok_query} AND {fld}:({ids})", fld,
                              (("count", None),), time_from, time_to, len(hits))
    except Exception as e:
        res.errors.append(f"auth_success/{fld}: {str(e)[:300]}")
        return []
    ok = {str(r["entity"]): int(r.get("count") or 0) for r in ok_rows
          if r.get("entity") not in (None, "", EMPTY)}
    out = []
    for r in hits:
        n = ok.get(str(r["entity"]))
        if n:
            out.append({**r, "success": n})
    return out


async def _judge_logins(fetch, res, hits, fld, fm: FieldMap, fail_query, ok_query, time_from, time_to):
    """Who failed, who got in, and in which order (security/logins.py). What cannot be read keeps
    its place in the list as it was before 1.63."""
    out = []
    for i, r in enumerate(hits):
        if i >= logins.MAX_JUDGED:
            out.append(r)
            continue
        peer = f"{fld}:{lucene_quote(str(r['entity']))}"
        try:
            found, n = await logins.judge(fetch, f"{fail_query} AND {peer}", f"{ok_query} AND {peer}", fm.account,
                                          time_from, time_to)
        except Exception as e:
            res.errors.append(f"login order/{fld}: {str(e)[:300]}")
            out.append(r)
            continue
        res.queries += n
        if found is not None:
            out.append({**r, **found})
    return out
