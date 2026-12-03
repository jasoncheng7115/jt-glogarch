# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright (C) 2026 Jason Cheng (Jason Tools)
"""Name links read from a Graylog's own pipeline rules: a field set from a lookup of another field
is another name of the same person (measured on log4: `let x = lookup_value("nextcloud_users",
$message.user, ...); set_field("user_lookup", x);` - user holds a UUID, user_lookup the display
name). Both the inline form and the `let` form are read; nothing is guessed from field names."""
from __future__ import annotations

import re

_LOOKUP = re.compile(r"lookup(?:_value|_string_list|_all)?\s*\(\s*(?:lookup_table\s*:\s*)?\"([^\"]+)\"\s*,\s*([^;]*?)\)", re.S)
_LET = re.compile(r"let\s+(\w+)\s*=\s*([^;]*lookup[^;]*);", re.S)
_SET = re.compile(r"set_field\s*\(\s*(?:field\s*:\s*)?\"([^\"]+)\"\s*,\s*(?:value\s*:\s*)?([^;]*?)\)\s*;", re.S)
_MSG_FIELD = re.compile(r"\$message\.([A-Za-z0-9_]+)|\$message\[\s*\"([^\"]+)\"\s*\]")


def _fields(expr: str) -> list[str]:
    return sorted({a or b for a, b in _MSG_FIELD.findall(expr or "")})


def lookup_links(rules: list[dict]) -> list[dict]:
    """[{from: source field, to: set field, table, rule}] for every set_field of a lookup result."""
    out, seen = [], set()
    for r in rules or []:
        src = str((r or {}).get("source") or "")
        if "lookup" not in src or "set_field" not in src:
            continue
        lets = {}
        for name, expr in _LET.findall(src):
            m = _LOOKUP.search(expr)
            if m:
                key_expr = m.group(2).split(",")[0]
                lets[name] = (m.group(1), _fields(key_expr))
        for target, expr in _SET.findall(src):
            expr = expr.strip()
            table, froms = None, []
            m = _LOOKUP.search(expr)
            if m:
                table, froms = m.group(1), _fields(m.group(2).split(",")[0])
            elif re.fullmatch(r"\w+", expr) and expr in lets:
                table, froms = lets[expr]
            for f in froms:
                if f == target:
                    continue
                key = (f, target)
                if key not in seen:
                    seen.add(key)
                    out.append({"from": f, "to": target, "table": table, "rule": str(r.get("title") or "")[:100]})
    return out
