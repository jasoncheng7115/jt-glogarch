# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright (C) 2026 Jason Cheng (Jason Tools)
"""An amount far above the usual amount at this time of day (see detectors.ANOMALY_*).

* `volume_anomaly` (1.32): messages per host and per event category.
* `mass_file_access` (1.58): distinct files an account opened.
* `dns_volume` (1.58): DNS queries of a host.
* `outbound_volume` (1.58): MB a host sent to external addresses.

Every run stores its amounts, per hour, in `sec_volumes`; the usual amount is the median of the
last days at the same time of day. Called BEFORE this run's amounts are recorded.
"""
from __future__ import annotations

from datetime import datetime, timedelta

from glogarch.core.database import ArchiveDB, _dt_to_str
from glogarch.security.detectors import (
    ANOMALY_FACTOR, ANOMALY_HISTORY_DAYS, ANOMALY_LEARN_DAYS, ANOMALY_MEDIUM_FACTOR, ANOMALY_MIN_DAYS, ANOMALY_Z,
)
from glogarch.security.engine import build_query, is_external, lucene_quote

# sec_volumes.field of the 1.58 detections; "@" first, so it is never a site's own field name
SERIES = {"mass_file_access": "@files", "dns_volume": "@dns", "outbound_volume": "@outbound_mb"}
# someone who never opened a file here, or a host that never sent anything out, is the case to
# report, not one to learn first; a new host asking DNS a lot is normal
NEW_KEYS = ("mass_file_access", "outbound_volume")


def _median(vals: list[float]) -> float:
    v = sorted(vals)
    n = len(v)
    return v[n // 2] if n % 2 else (v[n // 2 - 1] + v[n // 2]) / 2


def usual_rate(samples: dict[str, float], observed: set[str], now: datetime) -> tuple[float, float, int] | None:
    """(median, robust sigma, days) of the rate at this time of day: for each of the
    last ANOMALY_HISTORY_DAYS days, the mean of the hours now-24h*k -1h..+1h. An hour
    in which the analysis ran (`observed`) but this key had no row counts as 0; a day
    on which the analysis did not run at that time is left out. None when fewer than
    ANOMALY_MIN_DAYS days remain."""
    base = now.replace(minute=0, second=0, microsecond=0)
    days = []
    for k in range(1, ANOMALY_HISTORY_DAYS + 1):
        hours = [_dt_to_str(base - timedelta(days=k) + timedelta(hours=d)) for d in (-1, 0, 1)]
        seen = [h for h in hours if h in observed]
        if not seen:
            continue
        days.append(sum(samples.get(h, 0.0) for h in seen) / len(seen))
    if len(days) < ANOMALY_MIN_DAYS:
        return None
    med = _median(days)
    mad = _median([abs(x - med) for x in days]) * 1.4826
    return med, max(mad, 0.1 * med, 1.0), len(days)


def unusual(db: ArchiveDB, server: str, fld: str, rows: list[tuple[str, float]], now: datetime,
            window_minutes: int, min_rate: float, *, new_keys: bool = False):
    """(key, amount, {rate, usual, ratio, days}, severity) of every row far above its usual amount.
    `new_keys`: a key without history counts as usually 0, once the series itself has been
    recorded for ANOMALY_LEARN_DAYS days."""
    from glogarch.security.runner import parse_db_ts
    per_hour = 60.0 / max(1, window_minutes)
    rows = [(k, n) for k, n in rows if n * per_hour >= min_rate]
    if not rows:
        return
    learned = now - timedelta(days=ANOMALY_LEARN_DAYS)
    samples, observed, first = db.volume_history(server, fld, [k for k, _ in rows],
                                                 now - timedelta(days=ANOMALY_HISTORY_DAYS + 1))
    began = parse_db_ts(min(observed)) if observed else None
    for key, n in rows:
        f = parse_db_ts(first.get(key))
        if f is None and new_keys:
            f = began
        if f is None or f > learned:
            continue                       # history too young: still learning
        usual = usual_rate(samples.get(key, {}), observed, now)
        if usual is None:
            continue
        med, sigma, days = usual
        rate = n * per_hour
        if rate < ANOMALY_FACTOR * max(med, 1.0) or (rate - med) / sigma < ANOMALY_Z:
            continue
        ratio = rate / max(med, 1.0)
        yield (key, n, {"rate": round(rate), "usual": round(med), "ratio": round(ratio, 1), "days": days},
               "medium" if ratio >= ANOMALY_MEDIUM_FACTOR else "low")


def volume_findings(db: ArchiveDB, server: str, volumes: list[tuple[str, str, int]], now: datetime,
                    window_minutes: int, *, min_count: int, exclude: str = "", global_exclude: str = "",
                    host_field: str = "source") -> list[dict]:
    """A host or event category sending far more messages than usual."""
    out = []
    for fld in sorted({f for f, _, _ in volumes}):
        rows = [(k, n) for f, k, n in volumes if f == fld]
        for key, n, m, sev in unusual(db, server, fld, rows, now, window_minutes, min_count):
            out.append({"detector": "volume_anomaly", "entity": key, "entity_field": fld, "severity": sev,
                        "metrics": {"count": n, **m},
                        "external": is_external(key) if fld == host_field else None,
                        "query": build_query(f"{fld}:{lucene_quote(key)}", exclude, global_exclude)})
    return out


def usage_findings(db: ArchiveDB, server: str, usage: dict, now: datetime, window_minutes: int, *, fm,
                   global_exclude: str = "", nets=None) -> list[dict]:
    """`usage` = RunResult.usage."""
    where = {"mass_file_access": (fm.q_file, fm.account), "dns_volume": (fm.q_dns, fm.dns_client),
             "outbound_volume": (fm.q_traffic, fm.net_src)}
    # the metric names say what is counted: files, queries or MB per hour
    names = {"mass_file_access": "files", "dns_volume": "dns", "outbound_volume": "out"}
    out = []
    for det, u in usage.items():
        more = {k: m for k, _, m in u["rows"]}
        query, fld = where[det]
        for key, _, m, sev in unusual(db, server, SERIES[det], [(k, n) for k, n, _ in u["rows"]], now,
                                      window_minutes, u["min_count"], new_keys=det in NEW_KEYS):
            p = names[det]
            m = {f"{p}_now": m["rate"], f"{p}_usual": m["usual"], "ratio": m["ratio"], "days": m["days"]}
            q = f"({query}) AND {fld}:{lucene_quote(key)}"
            to = more[key].get("destinations")
            if to:
                q += f" AND {fm.net_dst}:({' OR '.join(lucene_quote(x) for x in to)})"
            out.append({"detector": det, "entity": key, "entity_field": fld, "severity": sev,
                        "metrics": {**m, **more[key]},
                        "external": None if det == "mass_file_access" else is_external(key, nets),
                        "query": build_query(q, u["exclude"], global_exclude)})
    return out


def record_usage(db: ArchiveDB, server: str, usage: dict, now: datetime, window_minutes: int) -> None:
    per_hour = 60.0 / max(1, window_minutes)
    db.record_volumes(server, [(SERIES[det], k, n * per_hour) for det, u in usage.items() for k, n, _ in u["rows"]],
                      now.replace(minute=0, second=0))
