# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright (C) 2026 Jason Cheng (Jason Tools)
"""Dashboard warnings about archiving that has stopped or fallen behind.

Three questions, each answered from data the site already has:

* Is archiving blocked by the archive disk? The SAME rule the exporters apply at the start of a
  run (free space below ``export.min_disk_space_mb``), so the banner and the refusal agree.
* Would anybody hear about it? An alert reaches people only through an enabled notification
  channel with error notifications on (disk warnings and failed runs go out as errors).
* When does Graylog start deleting logs that were never archived? Graylog deletes whole indices,
  oldest first. The index that holds the end of the newest archive goes when every older index
  of its index set has gone, so the time left is about the age difference between that index and
  the oldest one, assuming the set keeps covering about the same span it covers now (an estimate:
  a set rotated by size or count follows its volume).

Pure functions; the route reads Graylog and the database and passes the values in.
"""
from __future__ import annotations

import re
from datetime import datetime, timezone

# Graylog shows the active write index with an epoch range until its range is recalculated.
_EPOCH_YEAR = 1971
# Archiving that is this far behind is reported (a nightly run plus a retry window).
LAG_HOURS = 36
_JT_CREATED = "Created by jt-glogarch"
_NOOP = ("NoopRetentionStrategy",)


def _utc(v) -> datetime | None:
    """A datetime or ISO text (with or without Z / offset) -> aware UTC, None when unreadable."""
    if v is None or v == "":
        return None
    if isinstance(v, datetime):
        d = v
    else:
        s = str(v).strip().replace(" ", "T")
        if s.endswith("Z"):
            s = s[:-1] + "+00:00"
        try:
            d = datetime.fromisoformat(s)
        except ValueError:
            return None
    return d.replace(tzinfo=timezone.utc) if d.tzinfo is None else d.astimezone(timezone.utc)


def disk_blocked(free_mb: float, min_mb: float) -> bool:
    """True when the next export would be refused at its start (exporters' own rule)."""
    return bool(min_mb) and free_mb < min_mb


def receivers(notify) -> dict:
    """Who would hear a disk warning or a failed run: enabled channels, and whether error
    notifications are on at all."""
    names = [n for n in ("telegram", "discord", "slack", "teams", "nextcloud_talk", "zulip",
                         "webhook", "email") if getattr(getattr(notify, n, None), "enabled", False)]
    on_error = bool(getattr(notify, "on_error", True))
    return {"channels": names, "on_error": on_error, "anyone": bool(names) and on_error}


def _set_of(index_name: str, prefixes: list[str]) -> str | None:
    """The index set prefix an index belongs to (`<prefix>_<n>`; longest prefix wins)."""
    best = None
    for p in prefixes:
        if re.fullmatch(re.escape(p) + r"_\d+", index_name) and (best is None or len(p) > len(best)):
            best = p
    return best


def log_index_sets(index_sets: list[dict], is_internal) -> list[dict]:
    """Index sets that hold ingested logs AND delete old indices: not Graylog's own event sets,
    not the sets jt-glogarch created for restored archives, not a set that never deletes."""
    out = []
    for s in index_sets or []:
        prefix = s.get("index_prefix") or ""
        if not prefix or is_internal(prefix):
            continue
        if str(s.get("description") or "").startswith(_JT_CREATED):
            continue
        cls = str(s.get("retention_strategy_class") or "")
        if cls.endswith(_NOOP) and not s.get("data_tiering"):
            continue
        out.append({"prefix": prefix, "title": s.get("title") or prefix})
    return out


def deletion_horizon(sets: list[dict], ranges: list[dict], archived_to, now: datetime) -> dict | None:
    """When Graylog starts deleting logs newer than `archived_to` (the end of the newest archive).

    Returns the index set that reaches it first: {set, title, oldest, holder_begin, days_left,
    span_days} (days_left <= 0 = already deleting: `lost_from`..`lost_to` are gone), or None when
    archiving is not behind, nothing can be judged, or no set deletes."""
    end = _utc(archived_to)
    now = _utc(now)
    if end is None or now is None or (now - end).total_seconds() < LAG_HOURS * 3600:
        return None
    prefixes = [s["prefix"] for s in sets]
    begins: dict[str, list[datetime]] = {}
    for r in ranges or []:
        b = _utc(r.get("begin"))
        p = _set_of(str(r.get("index_name") or ""), prefixes)
        if p is None or b is None or b.year < _EPOCH_YEAR:
            continue
        begins.setdefault(p, []).append(b)
    worst = None
    for s in sets:
        bs = sorted(begins.get(s["prefix"]) or [])
        if not bs:
            continue
        oldest = bs[0]
        older = [b for b in bs if b <= end]
        if older:
            holder = older[-1]                      # the index holding the archive's end
            days = (holder - oldest).total_seconds() / 86400
            row = {"days_left": round(days, 1)}
        else:                                       # Graylog already deleted past it
            row = {"days_left": round((end - oldest).total_seconds() / 86400, 1),
                   "lost_from": end.isoformat().replace("+00:00", "Z"),
                   "lost_to": oldest.isoformat().replace("+00:00", "Z")}
        row.update({"set": s["prefix"], "title": s["title"],
                    "oldest": oldest.isoformat().replace("+00:00", "Z"),
                    "span_days": round((now - oldest).total_seconds() / 86400, 1)})
        if worst is None or row["days_left"] < worst["days_left"]:
            worst = row
    if worst is not None:
        worst["archived_to"] = end.isoformat().replace("+00:00", "Z")
        worst["lag_hours"] = round((now - end).total_seconds() / 3600, 1)
    return worst
