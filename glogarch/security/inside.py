# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright (C) 2026 Jason Cheng (Jason Tools)
"""An IDS alert whose source is the site's own public address: which inside host is behind it (1.64).

An IDS that watches the outside of a NAT firewall names the firewall's address as the source, so the
alert says what was sent and to where, but not by whom. Other records of the same minutes know it:
the firewall's own traffic log (inside address -> the same destination) and the endpoint's Sysmon or
Wazuh network events (program -> the same destination). This looks for the destinations of the alert
in both, inside the finding's window, and adds what it finds to `metrics.context`:

  inside_host     inside addresses that contacted the same destination
  inside_program  the programs that did, with the host that recorded them
  outside_name    the name the firewall knows for the destination
  *_other         the same two, for another port of that destination; looked for only when nothing is
                  found on the alert's own port (a firewall logs the start of a flow, and one that has
                  been open for hours is not logged again)

It is the same destination in the same period, not proof that one connection is the other: every text
that shows it says "contacted the same destination".

With several destinations each line says which one it belongs to.

Pure with respect to I/O: `fetch_groups` is the engine's aggregation function. Every query names its
field; at most MAX_FINDINGS findings of medium severity or higher per run, 3 + 2 * len(PROGRAMS) +
len(NAME_FIELDS) queries each, less for the fields this Graylog does not have, and an identical query
is sent once.
"""
from __future__ import annotations

import ipaddress
from datetime import datetime

from glogarch.security.engine import is_external, lucene_quote
from glogarch.security.fieldmap import FieldMap
from glogarch.utils.logging import get_logger

log = get_logger("security.inside")

DETECTOR = "ids_alert_passed"
KEYS = ("inside_host", "inside_program", "inside_host_other", "inside_program_other", "outside_name")
# added to metrics.context; not fields of the alert
MAX_FINDINGS = 5        # per run
MAX_DESTS = 5           # destinations of one alert that are looked up
MAX_PORTS = 5
TOP = 3
_SEV = {"high": 3, "medium": 2, "low": 1}

# the port beside a destination address, by the name of the address field; other names: no port is used
PORT_OF = {"destination_ip": "destination_port", "dstip": "dstport", "dst_ip": "dst_port"}
# (destination address, its port, program, host) as endpoint records name them
PROGRAMS = (
    ("DestinationIp", "DestinationPort", "Image", "source"),                # Sysmon through NXLog
    ("winlogbeat_winlog_event_data_DestinationIp", "winlogbeat_winlog_event_data_DestinationPort",
     "winlogbeat_winlog_event_data_Image", "source"),
    ("data_win_eventdata_destinationIp", "data_win_eventdata_destinationPort",
     "data_win_eventdata_image", "agent_name"),                             # Sysmon through Wazuh
    ("destination_ip", "destination_port", "process_name", "source"),       # GIM
)
NAME_FIELDS = ("destination_hostname", "vendor_zenarmor_dst_hostname", "destination_ip_hostname")


def _addr(v):
    try:
        return ipaddress.ip_address(str(v or "").strip())
    except ValueError:
        return None


def _named(v) -> str:
    s = str(v or "").strip()
    return "" if s in ("", "-", "(Empty Value)") else s


def _or(field: str, values) -> str:
    return f"{field}:({' OR '.join(lucene_quote(str(v)) for v in values)})"


def _same(dst: str, port: str | None, dests: dict[str, set]) -> str:
    """The query for records that went to the alert's destinations, each on the alert's ports for it."""
    if port is None or not all(dests.values()):
        return _or(dst, dests)
    return "(" + " OR ".join(f"({_or(dst, [d])} AND {_or(port, sorted(p))})" for d, p in dests.items()) + ")"


def _program(path: str) -> str:
    """The file name of a path: the folder often holds the user's name."""
    return path.replace("\\", "/").rstrip("/").rsplit("/", 1)[-1] or path


def wants(f: dict, own) -> bool:
    """An IDS finding that names one of the site's own public addresses as a source."""
    if f.get("detector") != DETECTOR or not f.get("query") or not own:
        return False
    rows = ((f.get("metrics") or {}).get("context") or {}).get("source_ip") or []
    return any((a := _addr(v)) is not None and own.has(a) for v, _ in rows)


async def add_inside(fetch_groups, findings: list[dict], fm: FieldMap, own, nets,
                     time_from: datetime, time_to: datetime, errors: list[str] | None = None,
                     known: set[tuple[str, str]] | None = None, known_fields=None, *, most: int = MAX_FINDINGS) -> int:
    """Adds KEYS to the context of up to `most` findings: those without an incident yet (`known`, as in
    add_context) first, then by severity and events. Runs after
    `add_context` (it reads the sources found there). A failed query is noted and left out.
    `known_fields`: returns every field name this Graylog has; asked once, only when there is work.
    Returns the number of queries sent."""
    done: dict[tuple, list] = {}

    async def ask(query, fields, limits):
        k = (query, tuple(fields))
        if k not in done:
            done[k] = []        # a failed one is not sent again for the next finding
            try:
                done[k] = await fetch_groups(query, fields, time_from, time_to, limits)
            except Exception as e:
                if errors is not None:
                    errors.append(f"inside/{fields[0]}: {str(e)[:200]}")
        return done[k]

    todo = [f for f in findings if _SEV.get(f.get("severity"), 0) >= 2 and wants(f, own)]
    known = known or set()
    todo.sort(key=lambda f: ((f["detector"], f.get("entity")) in known, -_SEV[f["severity"]], -int((f.get("metrics") or {}).get("count") or 0)))
    port = PORT_OF.get(fm.net_dst)
    have = None
    if todo and known_fields is not None:
        try:
            have = set(await known_fields())
        except Exception as e:      # every shape is tried then
            log.info("Field list not read", error=str(e)[:200])

    def there(*names):
        return not have or all(n in have for n in names)
    programs = [p for p in PROGRAMS if there(p[0], p[2])]
    for f in todo[:most]:
        ctx = f["metrics"]["context"]
        mine = [str(v) for v, _ in ctx["source_ip"] if (a := _addr(v)) is not None and own.has(a)]
        # only the destinations the site's own address went to: the alert may also hold other sources
        rows = await ask(f"({f['query']}) AND {_or(fm.ids_peer, mine)}", [fm.net_dst] + ([port] if port else []),
                         [MAX_DESTS] + ([MAX_PORTS] if port else []))
        dests: dict[str, set] = {}
        for key, _ in rows:
            a = _addr(key[0])
            if a is None or is_external(str(a), nets) is not True:
                continue
            ports = dests.setdefault(str(a), set())
            if port and str(key[1]).isdigit():
                ports.add(str(key[1]))
        if not dests:
            continue

        def to(dst):            # which destination a line belongs to, when there are several
            return f" → {dst}" if len(dests) > 1 else ""

        found: dict[str, dict[str, int]] = {k: {} for k in KEYS}

        def add(key, text, n):
            found[key][text] = found[key].get(text, 0) + int(n)

        any_port = {d: set() for d in dests}
        for tail, where in (("", dests), ("_other", any_port)):
            if tail and (port is None or not all(dests.values())):
                break           # the first pass did not look at ports
            for (src, dst), n in await ask(_same(fm.net_dst, port, where), [fm.net_src, fm.net_dst], [20, MAX_DESTS]):
                a = _addr(src)
                if not (a is None or a.is_unspecified or a.is_loopback or a.is_multicast or own.has(a)
                        or is_external(str(a), nets) is not False):
                    add("inside_host" + tail, f"{a}{to(dst)}", n)
            for p_dst, p_port, prog, host in programs:
                for (h, p, dst), n in await ask(f"{_same(p_dst, p_port if there(p_port) else None, where)} AND _exists_:{prog}",
                                                [host, prog, p_dst], [5, 5, MAX_DESTS]):
                    if _named(p):
                        add("inside_program" + tail, _program(_named(p)) + (f" ({_named(h)})" if _named(h) else "") + to(dst), n)
                if found["inside_program" + tail]:
                    break
            if found["inside_host" + tail] or found["inside_program" + tail]:
                break
        if not any(found.values()):
            continue
        for fld in NAME_FIELDS:
            if not there(fld):
                continue
            for (name, dst), n in await ask(f"{_or(fm.net_dst, dests)} AND _exists_:{fld}", [fld, fm.net_dst],
                                            [TOP + 1, MAX_DESTS]):
                if _named(name) and _addr(name) is None:
                    add("outside_name", _named(name).rstrip(".") + (f" ({dst})" if len(dests) > 1 else ""), n)
            if found["outside_name"]:
                break
        for key, vals in found.items():
            if vals:
                ctx[key] = [[k, n] for k, n in sorted(vals.items(), key=lambda x: (-x[1], x[0]))[:TOP]]
    return len(done)
