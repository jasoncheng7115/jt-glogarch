# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright (C) 2026 Jason Cheng (Jason Tools)
"""Pure helpers for Graylog indexer failures (no I/O).

Graylog Open keeps, per failure, only `timestamp`, `letter_id`, `index`, `type` and OpenSearch's
error `message` (measured 7.2.2): no input, no source, no document. What the message does carry
for a field-type rejection is the field, the type the index gave it, and a preview of the value:

  failed to parse field [predecoder_timestamp] of type [date] in document with id '...'.
  Preview of field's value: 'Dec 17 14:47:09'

A rejected message never reaches the index, so who sent it can only be inferred from the
messages that DID get in with the same field (earlier indices, where the first value of that
field gave it another type). `infer()` does that from one aggregation per field.
"""
from __future__ import annotations

import ipaddress
import re

from glogarch.opensearch import clause_limit

_FIELD_TYPE = re.compile(r"failed to parse field \[([^\]]{1,300})\] of type \[([a-z_]{1,40})\]")
_PREVIEW = re.compile(r"Preview of field's value: '(.{0,300}?)'\]")
_PREVIEW_LOOSE = re.compile(r"Preview of field's value: '([^']{0,300})")
# the first documents of a new index give one field two types at the same moment: one loses
_TYPE_CHANGE = re.compile(r"mapper \[([^\]]{1,300})\] cannot be changed from type \[([a-z_]{1,40})\] to \[([a-z_]{1,40})\]")
_TOO_LONG = re.compile(r"immense term in field=\\?\"([^\"\\]{1,300})\\?\"")
_WRAP = re.compile(r"^(?:\w*Exception\[)?(?:OpenSearch|Elasticsearch) exception \[type=([a-z_]+), reason=", re.I)
_DOC_ID = re.compile(r" in document with id '[^']{0,200}'")

# kinds of failure; everything we cannot read is "other"
FIELD_TYPE = "field_type"
FIELD_LIMIT = "field_limit"
NODE = "node_unavailable"
TYPE_CHANGE = "type_change"
TOO_LONG = "too_long"
OTHER = "other"
NUMERIC = {"long", "integer", "short", "byte", "double", "float", "half_float", "scaled_float"}
PIN_TYPES = ("string", "double")       # Graylog's names of the custom field types offered here
REASON_MAX = 300

_RESERVED = {"_id", "_index", "_source", "message", "full_message", "source", "timestamp", "streams",
             "gl2_message_id", "gl2_source_input", "gl2_source_node", "gl2_remote_ip", "gl2_remote_port",
             "gl2_accounted_message_size", "gl2_processing_timestamp", "gl2_receive_timestamp",
             "gl2_processing_error", "gl2_source_collector", "gl2_source_radio", "gl2_source_radio_input"}
FIELD_NAME = re.compile(r"^[A-Za-z0-9_@][A-Za-z0-9_.@\-]{0,199}$")


def parse(msg: str) -> dict:
    """{kind, field, type, value} from one failure's error text. Unknown text -> kind other."""
    s = str(msg or "")
    m = _FIELD_TYPE.search(s)
    if m:
        p = _PREVIEW.search(s) or _PREVIEW_LOOSE.search(s)
        return {"kind": FIELD_TYPE, "field": m.group(1), "type": m.group(2),
                "value": p.group(1) if p else ""}
    m = _TYPE_CHANGE.search(s)
    if m:              # stored as one row per field, whichever of the two values came first
        return {"kind": TYPE_CHANGE, "field": m.group(1), "type": " / ".join(sorted(m.group(2, 3))), "value": ""}
    m = _TOO_LONG.search(s)
    if m:
        return {"kind": TOO_LONG, "field": m.group(1), "type": "", "value": ""}
    if "Limit of total fields" in s:
        return {"kind": FIELD_LIMIT, "field": "", "type": "", "value": ""}
    if "node_not_connected" in s or "NoNodeAvailable" in s or "cluster_block_exception" in s:
        return {"kind": NODE, "field": "", "type": "", "value": ""}
    return {"kind": OTHER, "field": "", "type": "", "value": "", "reason": reason(s)}


def reason(msg: str) -> str:
    """A failure text this module has no kind for, short enough to show: the exception's type and
    reason without the wrapper, the document id and anything after the first nested cause."""
    s = str(msg or "").strip()
    m = _WRAP.match(s)
    if m:
        s = f"{m.group(1)}: {s[m.end():]}".split("]]; nested:")[0].rstrip("]")
        s += "]" * max(0, s.count("[") - s.count("]"))
    s = " ".join(_DOC_ID.sub("", s).split())
    return s if len(s) <= REASON_MAX else s[:REASON_MAX - 1] + "…"


def pin_type(types) -> str:
    """The type that takes every value of a field seen with `types` (a list or "a / b"): whole numbers
    and decimals fit in `double`; anything else only fits in `string`."""
    parts = [x.strip() for x in (types.split("/") if isinstance(types, str) else types or []) if x and x.strip()]
    return "double" if len(parts) > 1 and all(p in NUMERIC for p in parts) else "string"


_SYSLOG_TS = re.compile(r"^[A-Z][a-z]{2} +\d{1,2} \d{2}:\d{2}:\d{2}$")
_ISO = re.compile(r"^\d{4}-\d{2}-\d{2}([T ]\d{2}:\d{2}(:\d{2}(\.\d{1,9})?)?)?(Z|[+-]\d{2}:?\d{2})?$")
_UUID = re.compile(r"^[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}$")
_INT = re.compile(r"^-?\d{1,19}$")
_FLOAT = re.compile(r"^-?(\d+\.\d*|\.\d+|\d+)([eE][-+]?\d+)?$")


def shape(value) -> str:
    """What a value looks like: int, float, bool, iso_date, syslog_date, uuid, ip, empty, text."""
    if isinstance(value, bool):
        return "bool"
    if isinstance(value, int):
        return "int"
    if isinstance(value, float):
        return "int" if value.is_integer() and abs(value) < 2 ** 63 else "float"
    s = str(value if value is not None else "").strip()
    if not s:
        return "empty"
    if s.lower() in ("true", "false"):
        return "bool"
    if _INT.match(s):
        return "int"
    if _FLOAT.match(s):
        return "float"
    if _ISO.match(s):
        return "iso_date"
    if _SYSLOG_TS.match(s):
        return "syslog_date"
    if _UUID.match(s):
        return "uuid"
    return "ip" if _is_ip(s) else "text"


def _is_ip(s: str) -> bool:
    try:
        ipaddress.ip_address(s)
    except ValueError:
        return False
    return True


_FITS = {
    "long": {"int"}, "integer": {"int"}, "short": {"int"}, "byte": {"int"},
    "double": {"int", "float"}, "float": {"int", "float"}, "half_float": {"int", "float"},
    "scaled_float": {"int", "float"},
    "date": {"iso_date", "int"},          # strict_date_optional_time || epoch_millis
    "boolean": {"bool"},
    "ip": {"ip"},
}


def fits(shp: str, os_type: str) -> bool:
    """Would OpenSearch accept a value of this shape in a field of this type?"""
    allowed = _FITS.get(str(os_type or "").lower())
    return True if allowed is None else shp in allowed   # keyword/text take anything


def can_pin_string(field: str) -> bool:
    """A field the page may offer to pin as string (never Graylog's own fields)."""
    f = str(field or "")
    return bool(FIELD_NAME.match(f)) and f not in _RESERVED and not f.startswith("gl2_")


def index_set_for(index: str, sets: list[dict]) -> dict | None:
    """The index set an index belongs to: `<prefix>_<number>`, longest prefix wins."""
    name = str(index or "")
    best = None
    for s in sets or []:
        p = str(s.get("index_prefix") or "")
        if p and re.fullmatch(re.escape(p) + r"_\d+", name):
            if best is None or len(p) > len(best.get("index_prefix") or ""):
                best = s
    return best


CERTAIN, LIKELY, UNKNOWN = "certain", "likely", "unknown"


def infer(values: list, os_type: str, rows: list[dict]) -> dict:
    """Who most likely sent the rejected values.

    `values`: rejected value previews; `os_type`: the type the index gave the field;
    `rows`: [{input, source, count, sample}] = senders of messages that DID get in with the field
    (sample = Graylog's `latest(field)` of that sender).

    certain: a sender's sample equals a rejected value.
    likely:  the only sender of the field, or senders whose sample looks like a rejected value
             (same shape) and not like the index's type, or, when no sample tells more, the few
             (at most 3) sources that send the field at all (one whose every message was refused is not seen).
    unknown: none of that.
    `setters` = senders whose sample fits the index's type (they are why the field got it)."""
    vals = [str(v) for v in values if str(v or "") != ""]
    bad_shapes = {shape(v) for v in vals}
    rows = [r for r in rows or [] if r.get("source") not in (None, "", "(Empty Value)")]
    out = []
    exact = [r for r in rows if str(r.get("sample", "")) in vals]
    if exact:
        out = [dict(r, confidence=CERTAIN, why="same_value") for r in exact]
    else:
        alike = [r for r in rows if shape(r.get("sample")) in bad_shapes
                 and not fits(shape(r.get("sample")), os_type)]
        if alike:
            out = [dict(r, confidence=LIKELY, why="same_shape") for r in alike]
        elif len(rows) == 1:
            out = [dict(rows[0], confidence=LIKELY, why="only_sender")]
        elif 1 < len(rows) <= 3:
            out = [dict(r, confidence=LIKELY, why="one_of_few") for r in rows]
    setters = [{"input": r.get("input"), "source": r.get("source"), "sample": r.get("sample")}
               for r in rows if fits(shape(r.get("sample")), os_type) and r not in exact][:5]
    out.sort(key=lambda r: (r["confidence"] != CERTAIN, -int(r.get("count") or 0)))
    return {"confidence": out[0]["confidence"] if out else UNKNOWN, "sources": out[:10],
            "setters": setters, "senders": len(rows), "shapes": sorted(bad_shapes)}


def compound_types(fields: list[dict]) -> list[dict]:
    """Fields Graylog types as `compound(a,b)`: different types in different indices of the
    searched range (`POST /api/views/fields`, measured 7.2.2). They drop messages whenever a new
    index happens to get the other type first."""
    out = []
    for f in fields or []:
        t = ((f.get("type") or {}).get("type") or "") if isinstance(f.get("type"), dict) else str(f.get("type") or "")
        m = re.fullmatch(r"compound\((.+)\)", t)
        if m and f.get("name"):
            out.append({"field": f["name"], "types": [x.strip() for x in m.group(1).split(",") if x.strip()]})
    return sorted(out, key=lambda x: x["field"])


def field_level(count: int, limit: int) -> str:
    """ok / near / over against the cluster's own limit (`opensearch.clause_limit`): above it a
    search without a field name is refused."""
    return clause_limit.level(count, limit)
