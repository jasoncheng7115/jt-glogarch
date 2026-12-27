# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright (C) 2026 Jason Cheng (Jason Tools)
"""Pictures an answer already holds, for the summary PDF (1.37).

Sequence diagrams, timelines and dashboards in an answer go into the report as
pictures too, not only the widget chart types. Kinds:
* ```html (a dashboard page), ```svg and ```mermaid blocks: drawn exactly as the chat's
  preview draws them (same document builder), in a headless Chromium context that is
  OFFLINE with every request refused, then captured as PNG and cut between widgets for
  the pages. Model-written content never reaches the network or jt-glogarch.
* a Markdown table whose cells are times (a start, and an end when there is one): drawn
  here as a timeline SVG, the same rules as the chat page's Timeline button
  (web/static/js/ai_export.js).
Nothing is asked again: these are the answer's own content.
"""

from __future__ import annotations

import html
import re
from datetime import datetime, timedelta, timezone

MAX_DIAGRAMS = 12
MERMAID_MAX = 20000          # characters of one diagram
TIMELINE_MAX_ROWS = 60

_BLOCK = re.compile(r"```[ \t]*(html|mermaid|svg)[ \t]*\n(.*?)\n```", re.S | re.I)
BLOCK_MAX = 400000           # characters of one page / drawing
CAPTURE_MAX_WIDTH = 1600      # a page that cannot be drawn narrower is captured up to this wide (else its right edge is cut)
CAPTURE_WIDTH = 900          # CSS px the page is drawn at (scaled to the PDF's ~650 px: 1100 made its text too small)
CAPTURE_MAX_HEIGHT = 9000    # CSS px; a longer page is cut there
PDF_WIDTH = 640              # CSS px a picture is shown at in the PDF card
# a flowchart wider than this is also drawn the other way round and the narrower drawing kept: squeezed
# into the card its text would be too small to read (left to right chains, and wide top-down trees)
WIDE_FLOW = 900
# CSS px of picture on the first page of a card (about half a page, so a card can start under what came
# before it instead of leaving that page blank) and on each next page
PAGE_FIRST, PAGE_REST = 520, 960
# a tall diagram is cut into pieces of at most this high (PDF CSS px), between its boxes, that flow in one
# card: a page ends after any piece, so the card fills a page whether it starts at the top or half way
# down. About one row of boxes: at 300 a page could end with up to 300 px left blank
PIECE_H = 170
_DIR = re.compile(r"^(\s*(?:flowchart|graph)\s+)(LR|RL|TD|TB|BT)\b", re.M | re.I)


def turned(src: str) -> str | None:
    """The mermaid flowchart drawn the other way (left/right <-> top/bottom), or None when it is not a
    flowchart with a direction."""
    out, n = _DIR.subn(lambda m: m.group(1) + ("TD" if m.group(2).upper() in ("LR", "RL") else "LR"), src, count=1)
    return out if n else None


def cut_points(height: float, boxes: list, first: float, rest: float, stretch: float | None = None) -> list[float]:
    """Where to cut a drawing `height` high into pieces of at most first, then rest: between the boxes
    ([top, bottom] of each node, measured on the drawing), as low as fits. With no gap in reach, the next
    gap up to `stretch` (a box taller than a piece stays whole); through a box only past that."""
    busy = sorted([max(0.0, float(a)), min(height, float(b))] for a, b in boxes if b > a)
    free, y = [], 0.0               # midpoints of the gaps between boxes
    for a, b in busy:
        if a > y:
            free.append((y + a) / 2)
        y = max(y, b)
    cuts, start, limit = [], 0.0, first
    while height - start > limit:
        fit = [c for c in free if start + limit * 0.3 < c <= start + limit]
        far = [c for c in free if start + limit < c <= start + (stretch or limit)] if not fit else []
        if not fit and not far and height <= start + (stretch or limit):
            break                   # the rest is one box to the bottom: one last, taller piece
        c = max(fit) if fit else (min(far) if far else start + limit)
        cuts.append(c)
        start, limit = c, rest
    return cuts


def page_slices(png: bytes, shown_w: float, drawn_w: float, boxes: list | None = None) -> list[str]:
    """A tall drawing (drawn drawn_w CSS px wide, shown shown_w wide in the PDF) cut into PIECE_H pieces
    between its boxes (they flow in one card); without boxes, into page-high slices at blank rows."""
    from io import BytesIO
    from glogarch.report.graylog_data import png_to_data_uri, slice_tall_png
    w = max(1.0, float(shown_w))
    if not boxes:
        return slice_tall_png(png, first_ratio=PAGE_FIRST / w, rest_ratio=PAGE_REST / w)
    from PIL import Image
    im = Image.open(BytesIO(png))
    k = im.size[0] / max(1.0, float(drawn_w))          # png px per CSS px of the drawing
    per = float(drawn_w) / w                           # drawing CSS px per PDF CSS px
    cuts = cut_points(im.size[1] / k, boxes, PIECE_H * per, PIECE_H * per, PAGE_REST * per)
    out, top = [], 0
    for y in [round(c * k) for c in cuts] + [im.size[1]]:
        if y - top < 2:
            continue
        buf = BytesIO()
        im.crop((0, top, im.size[0], y)).save(buf, format="PNG")
        out.append(png_to_data_uri(buf.getvalue()))
        top = y
    return out or [png_to_data_uri(png)]
_FENCE_ANY = re.compile(r"```.*?```", re.S)
_HEADING = re.compile(r"^\s{0,3}#{1,6}\s+(.+?)\s*#*\s*$")


def _title_before(text: str, pos: int) -> str:
    """The nearest heading above a block, else the last short line before it."""
    lines = text[:pos].rstrip().splitlines()
    near = [ln for ln in lines[-3:] if ln.strip()]
    if near:     # a heading or a bold label right above wins over an older heading further up
        m = _HEADING.match(near[-1])
        if m:
            return _plain(m.group(1))
        if re.fullmatch(r"\s*\*\*[^*]{1,80}\*\*[：:]?\s*", near[-1]):
            return _plain(near[-1]).rstrip("：:")
    for ln in reversed(lines[-12:]):
        m = _HEADING.match(ln)
        if m:
            return _plain(m.group(1))
    for ln in reversed(lines[-3:]):
        s = _plain(ln)
        if s and len(s) <= 80 and not s.startswith("|"):
            return s.rstrip("：:")
    return ""


def _plain(s: str) -> str:
    s = re.sub(r"[*_`]+", "", s or "").strip()
    return s[:120]


# --- time cells -----------------------------------------------------------------

_T_FULL = re.compile(r"^(\d{4})[-/](\d{2})[-/](\d{2})[T ](\d{2}):(\d{2})(?::(\d{2})(?:[.,](\d{1,6}))?)?\s*(Z|[+-]\d{2}:?\d{2})?$")
_T_MD = re.compile(r"^(\d{1,2})[-/](\d{1,2})\s+(\d{1,2}):(\d{2})(?::(\d{2}))?$")
_T_HM = re.compile(r"^(\d{1,2}):(\d{2})(?::(\d{2})(?:[.,]\d+)?)?$")
_DAY0 = datetime(2000, 1, 1, tzinfo=timezone.utc)


def parse_time(s: str) -> datetime | None:
    """2026-11-27 10:00:00(.mmm)(Z|+08:00), 11/27 10:00(:00), 10:00(:00); None otherwise.
    A time without a zone is read as this host's local time (as the chat page reads the
    reader's); a time of day alone is on a fixed day, for order and length only."""
    s = str(s or "").strip()
    m = _T_FULL.match(s)
    if m:
        y, mo, d, h, mi, sec, frac, tz = m.groups()
        try:
            dt = datetime(int(y), int(mo), int(d), int(h), int(mi), int(sec or 0),
                          int((frac or "0")[:6].ljust(6, "0")))
        except ValueError:
            return None
        if tz:
            off = 0 if tz == "Z" else (1 if tz[0] == "+" else -1) * (int(tz[1:3]) * 60 + int(tz[-2:]))
            return dt.replace(tzinfo=timezone(timedelta(minutes=off)))
        return dt.astimezone()
    m = _T_MD.match(s)
    if m:
        mo, d, h, mi, sec = m.groups()
        try:
            return datetime(2000, int(mo), int(d), int(h), int(mi), int(sec or 0)).astimezone()
        except ValueError:
            return None
    m = _T_HM.match(s)
    if m and int(m.group(1)) < 24 and int(m.group(2)) < 60:
        return _DAY0.replace(hour=int(m.group(1)), minute=int(m.group(2)), second=int(m.group(3) or 0))
    return None


def _cells(line: str) -> list[str]:
    from glogarch.ai.mdpreview import split_row
    return [_plain(c) for c in split_row(line)]


def _tables(text: str):
    """(position, header, rows) of each Markdown table outside code blocks."""
    masked = _FENCE_ANY.sub(lambda m: " " * len(m.group(0)), text)
    lines = masked.splitlines(keepends=True)
    pos, i = 0, 0
    starts = []
    for ln in lines:
        starts.append(pos)
        pos += len(ln)
    while i < len(lines) - 1:
        if lines[i].strip().startswith("|") and re.match(r"^\s*\|?\s*:?-{2,}", lines[i + 1]):
            head = _cells(lines[i])
            rows, j = [], i + 2
            while j < len(lines) and lines[j].strip().startswith("|"):
                rows.append(_cells(lines[j]))
                j += 1
            yield starts[i], head, rows
            i = j
        else:
            i += 1


def timeline_of(head: list[str], rows: list[list[str]]) -> dict | None:
    """The same test as the page: a column is a time when >= 80% of its cells parse."""
    if len(rows) < 2 or not head:
        return None
    tcols = []
    for k in range(len(head)):
        vals = [r[k] for r in rows if k < len(r) and r[k]]
        if len(vals) >= 2 and sum(parse_time(v) is not None for v in vals) / len(vals) >= 0.8:
            tcols.append(k)
    if not tcols:
        return None
    a = tcols[0]
    b = tcols[1] if len(tcols) > 1 else None
    label_col = next((k for k in range(len(head)) if k not in tcols), None)
    out = []
    for r in rows[:TIMELINE_MAX_ROWS]:
        st = parse_time(r[a]) if a < len(r) else None
        if st is None:
            continue
        en = parse_time(r[b]) if b is not None and b < len(r) else None
        if en is not None and en < st and _T_HM.match(r[b] or "") and (st - en) < timedelta(days=1):
            en += timedelta(days=1)     # a time of day past midnight
        out.append({"label": r[label_col] if label_col is not None and label_col < len(r) else "",
                    "start": st, "end": en if en is not None and en >= st else None,
                    "start_text": r[a], "end_text": r[b] if b is not None and b < len(r) else ""})
    if len(out) < 2:
        return None
    # what kind of picture fits (start-only rows drawn as dots would read as a scatter
    # plot): from-to rows are bars; a number per time is a series (columns); named events with a
    # time are a real timeline, in time order
    kind = "span" if any(r["end"] is not None for r in out) else "events"
    if kind == "events":
        nums = [_number(r["label"]) for r in out]
        if sum(n is not None for n in nums) / len(nums) >= 0.8:
            kind = "series"
            for r, n in zip(out, nums):
                r["value"] = n or 0.0
        else:
            extra = [k for k in range(len(head)) if k not in tcols and k != label_col][:2]
            src = [r for r in rows[:TIMELINE_MAX_ROWS] if a < len(r) and parse_time(r[a]) is not None]
            for r, raw in zip(out, src):
                r["note"] = " · ".join(f"{head[k]} {raw[k]}" for k in extra if k < len(raw) and raw[k])
    return {"rows": out, "kind": kind, "start_name": head[a], "end_name": head[b] if b is not None else "",
            "label_name": head[label_col] if label_col is not None else "",
            "more": max(0, len(rows) - TIMELINE_MAX_ROWS)}


def _number(v: str):
    v = (v or "").strip().replace(",", "")
    try:
        return float(v) if re.fullmatch(r"-?\d+(\.\d+)?", v) else None
    except ValueError:
        return None


def extract(message_id, text: str) -> list[dict]:
    """Diagram specs of one answer, in the order they appear."""
    found = []
    for m in _BLOCK.finditer(text or ""):
        kind, src = m.group(1).lower(), m.group(2).strip()
        if src:
            found.append((m.start(), {"kind": kind, "src": src[:MERMAID_MAX if kind == "mermaid" else BLOCK_MAX],
                                      "title": _title_before(text, m.start())}))
    for pos, head, rows in _tables(text or ""):
        tl = timeline_of(head, rows)
        if tl:
            found.append((pos, {"kind": "timeline", "timeline": tl, "title": _title_before(text, pos)}))
    found.sort(key=lambda x: x[0])
    out = []
    for n, (_, d) in enumerate(found[:MAX_DIAGRAMS]):
        d.update(id=f"m{message_id}-d{n}", message=message_id, query="", group_by=[], metrics=[])
        out.append(d)
    return out


# --- timeline SVG for the PDF ------------------------------------------------------

_STEPS_MIN = (1, 5, 10, 15, 30, 60, 120, 180, 360, 720, 1440, 2880, 10080)


def _fmt(dt: datetime, span_s: float, time_only: bool) -> str:
    d = dt if time_only else dt.astimezone()
    hm = d.strftime("%H:%M") + (d.strftime(":%S") if span_s < 3600 else "")
    return d.strftime("%m-%d ") + hm if span_s > 86400 and not time_only else hm


def _bars_too_short(tl: dict) -> bool:
    """From-to rows whose durations are invisible on the whole span (nine connections of a few
    seconds over three hours drew as dots): read better as events with their duration."""
    rows = tl["rows"]
    lo = min(r["start"] for r in rows)
    hi = max(r["end"] or r["start"] for r in rows)
    span = max((hi - lo).total_seconds(), 1.0)
    durs = [(r["end"] - r["start"]).total_seconds() for r in rows if r["end"] is not None]
    return bool(durs) and sum(d / span < 0.01 for d in durs) / len(durs) >= 0.6


def _dur(sec: float) -> str:
    sec = int(round(sec))
    return f"{sec}s" if sec < 60 else f"{sec // 60}m{sec % 60:02d}s" if sec < 3600 else f"{sec // 3600}h{sec % 3600 // 60:02d}m"


def _events_view(tl: dict) -> dict:
    """From-to rows too short to see on the whole span read as events with their duration."""
    kind = tl.get("kind") or ("span" if any(r["end"] is not None for r in tl["rows"]) else "events")
    if kind == "span" and _bars_too_short(tl):
        rows = []
        for r in tl["rows"]:
            note = f'{r["start_text"]} → {r["end_text"]}' + (f' ({_dur((r["end"] - r["start"]).total_seconds())})' if r["end"] else "")
            rows.append(dict(r, note=(r.get("note") + " · " if r.get("note") else "") + note))
        return dict(tl, rows=rows, kind="events")
    return dict(tl, kind=kind)


def _timeline_kind(tl: dict) -> str:
    return _events_view(tl)["kind"]


def timeline_svg(tl: dict, accent: str = "#6c63ff") -> str:
    tl = _events_view(tl)
    kind = tl["kind"]
    if kind == "events":
        return _events_svg(tl, accent)
    if kind == "series":
        return _series_svg(tl, accent)
    return _span_svg(tl, accent)


def _events_svg(tl: dict, accent: str) -> str:
    """A real timeline: events in time order down a line, the time on the left, what happened on the right."""
    return "".join(events_row_svgs(tl, accent))


def events_row_svgs(tl: dict, accent: str = "#6c63ff") -> list[str]:
    """The same timeline as one small drawing per event, so a PDF page can end after any event: one tall
    drawing cannot be split, so it moved whole to the next page and left its title alone on a blank page.
    Each piece draws its stretch of the line, so the pieces read as one line."""
    rows = sorted(tl["rows"], key=lambda r: r["start"])
    span = max((rows[-1]["start"] - rows[0]["start"]).total_seconds(), 1.0)
    time_only = rows[0]["start"].tzinfo is timezone.utc and rows[0]["start"].date() == _DAY0.date()
    esc = lambda v: html.escape(str(v), quote=True)
    W, TX, LX, NX = 760, 150, 172, 192
    out, last_day = [], None
    for k, r in enumerate(rows):
        d = r["start"] if time_only else r["start"].astimezone()
        day = d.strftime("%m-%d")
        tlabel = d.strftime("%H:%M") + (d.strftime(":%S") if span < 3600 else "")
        if not time_only and span > 86400 and day != last_day:
            tlabel = f"{day} {tlabel}"
        last_day = day
        h = 46 if r.get("note") else 32
        cy = 14 + 12 if k == 0 else 12
        h += 14 if k == 0 else 0
        y1 = cy if k == 0 else 0
        y2 = cy if k == len(rows) - 1 else h
        label = r["label"] if len(r["label"]) <= 60 else r["label"][:59] + "…"
        part = (f'<line x1="{LX}" x2="{LX}" y1="{y1}" y2="{y2}" stroke="#d6d9e6" stroke-width="2"/>' if y2 > y1 else "")
        part += (f'<text x="{TX}" y="{cy + 4.5}" text-anchor="end" font-size="13" fill="#6b7280">{esc(tlabel)}</text>'
                 f'<circle cx="{LX}" cy="{cy}" r="6" fill="{accent}" stroke="#ffffff" stroke-width="2.5"/>'
                 f'<text x="{NX}" y="{cy + 4.5}" font-size="13.5" font-weight="600" fill="#1f2430">{esc(label)}</text>')
        if r.get("note"):
            note = r["note"] if len(r["note"]) <= 90 else r["note"][:89] + "…"
            part += f'<text x="{NX}" y="{cy + 22}" font-size="12" fill="#6b7280">{esc(note)}</text>'
        if k == len(rows) - 1:
            h += 4
        out.append(f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {W} {h}" width="100%" role="img">{part}</svg>')
    return out


def _series_svg(tl: dict, accent: str) -> str:
    """A number per time: columns in time order on a value axis."""
    rows = sorted(tl["rows"], key=lambda r: r["start"])
    span = max((rows[-1]["start"] - rows[0]["start"]).total_seconds(), 1.0)
    time_only = rows[0]["start"].tzinfo is timezone.utc and rows[0]["start"].date() == _DAY0.date()
    esc = lambda v: html.escape(str(v), quote=True)
    W, L, R, top, H = 760, 56, 16, 18, 280
    base = H - 36
    vmax = max((r["value"] for r in rows), default=0) or 1
    mag = 10 ** max(0, len(str(int(vmax))) - 1)
    nice = next(m * mag for m in (1, 2, 2.5, 5, 10) if m * mag >= vmax)
    parts = []
    for i in range(5):
        v = nice * i / 4
        y = base - (base - top) * i / 4
        txt = f"{v:,.0f}" if v == int(v) else f"{v:,.1f}"
        parts.append(f'<line x1="{L}" x2="{W - R}" y1="{y:.1f}" y2="{y:.1f}" stroke="#e5e7eb"/>'
                     f'<text x="{L - 8}" y="{y + 4:.1f}" text-anchor="end" font-size="12" fill="#6b7280">{txt}</text>')
    n = len(rows)
    slot = (W - L - R) / n
    bw = max(4.0, min(48.0, slot * 0.62))
    every = max(1, -(-n // 12))
    for i, r in enumerate(rows):
        cx = L + slot * (i + 0.5)
        hgt = (base - top) * r["value"] / nice
        parts.append(f'<rect x="{cx - bw / 2:.1f}" y="{base - hgt:.1f}" width="{bw:.1f}" height="{max(hgt, 0.5):.1f}" rx="3" fill="{accent}"/>')
        if n <= 24 and r["value"]:
            v = r["value"]
            parts.append(f'<text x="{cx:.1f}" y="{base - hgt - 5:.1f}" text-anchor="middle" font-size="11.5" fill="#374151">'
                         f'{(f"{v:,.0f}" if v == int(v) else f"{v:,.1f}")}</text>')
        if i % every == 0:
            parts.append(f'<text x="{cx:.1f}" y="{base + 20}" text-anchor="middle" font-size="12" fill="#6b7280">'
                         f'{esc(_fmt(r["start"], span, time_only))}</text>')
    return (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {W} {H}" width="100%" role="img">'
            + "".join(parts) + "</svg>")


def _span_svg(tl: dict, accent: str) -> str:
    """Bars from start to end, points without an end, round time steps; every text escaped."""
    rows = tl["rows"]
    lo = min(r["start"] for r in rows)
    hi = max(r["end"] or r["start"] for r in rows)
    span = max((hi - lo).total_seconds(), 1.0)
    time_only = lo.tzinfo is timezone.utc and lo.date() == _DAY0.date()
    W, L, R, row_h, top, axis_h = 760, 200, 18, 28, 8, 34     # drawn into the PDF at ~640 px: 13 px text reads at ~11
    H = top + len(rows) * row_h + axis_h
    x = lambda dt: L + (dt - lo).total_seconds() / span * (W - L - R)
    esc = lambda s: html.escape(str(s), quote=True)
    step = next((m * 60 for m in _STEPS_MIN if span / (m * 60) <= 6), 10080 * 60)
    base = lo if time_only else lo.astimezone()
    first = base.replace(second=0, microsecond=0)
    off = (first.utcoffset() or timedelta(0)).total_seconds()
    k = -(-((first.timestamp() + off) // 1) // step)      # ceil, on the local clock
    parts = []
    t = datetime.fromtimestamp(k * step - off, tz=first.tzinfo)
    while t <= hi:
        if t >= lo:
            px = x(t)
            anchor = "start" if px < L + 20 else "end" if px > W - R - 20 else "middle"
            parts.append(f'<line x1="{px:.1f}" x2="{px:.1f}" y1="{top}" y2="{H - axis_h}" stroke="#e5e7eb" stroke-width="1"/>'
                         f'<text x="{px:.1f}" y="{H - axis_h + 20}" text-anchor="{anchor}" font-size="13" fill="#6b7280">'
                         f'{esc(_fmt(t, span, time_only))}</text>')
        t += timedelta(seconds=step)
    for i, r in enumerate(rows):
        y = top + i * row_h
        label = r["label"] if len(r["label"]) <= 26 else r["label"][:25] + "…"
        parts.append(f'<text x="{L - 10}" y="{y + row_h / 2 + 4.5:.1f}" text-anchor="end" font-size="13" fill="#1f2430">'
                     f'{esc(label)}</text>')
        if r["end"] is not None and x(r["end"]) - x(r["start"]) >= 3:
            parts.append(f'<rect x="{x(r["start"]):.1f}" y="{y + 6}" width="{x(r["end"]) - x(r["start"]):.1f}" '
                         f'height="{row_h - 12}" rx="4" fill="{accent}"/>')
        else:
            parts.append(f'<circle cx="{x(r["start"]):.1f}" cy="{y + row_h / 2:.1f}" r="6" fill="{accent}" '
                         f'stroke="#ffffff" stroke-width="2"/>')
    return (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {W} {H}" width="100%" role="img">'
            + "".join(parts) + "</svg>")


# the size the drawing was made at (its viewBox), before the page scaled it to fit
NATURAL_JS = "e => { const b = e.viewBox && e.viewBox.baseVal; return b && b.width ? [b.width, b.height] : null; }"
# [top, bottom] of each box of a diagram, CSS px from the drawing's top: a page is cut between them
# what a cut must not go through: each node and label, and a subgraph's title, but not the subgraph's
# frame itself (a subgraph as one block made a piece as tall as the whole group: it did not fit what was
# left of the page, moved on whole and left most of each page blank)
BOXES_JS = """e => { const t = e.getBoundingClientRect().top;
  return [...e.querySelectorAll('g.node, g.cluster-label, g.edgeLabel, g.actor, rect.note, text.messageText')]
    .map(n => n.getBoundingClientRect()).filter(r => r.height > 0).map(r => [r.top - t, r.bottom - t]); }"""


# The width a page asks for: wider than the window when a table or a chart cannot shrink further, or when a
# box inside it is narrower than what it holds: it would be scrolled sideways, or the content reaches past
# its card (each card is its own picture, cut at its edge). A box that hides its overflow means to.
NEED_WIDTH_JS = r"""() => { const W = document.documentElement.clientWidth;
  let need = Math.max(document.documentElement.scrollWidth, document.body ? document.body.scrollWidth : 0);
  for (const e of document.querySelectorAll('body *')) {
    if (e.clientWidth > 40 && e.scrollWidth > e.clientWidth + 3 && /auto|scroll|visible/.test(getComputedStyle(e).overflowX))
      need = Math.max(need, W + e.scrollWidth - e.clientWidth);
  }
  return Math.ceil(need); }"""


async def fit_width(page, redraw) -> int:
    """Widen the window until the page fits in it; returns the width it is captured at. The page is drawn
    again at each width: a chart that has grown with its window holds its box open and never shrinks, so
    resizing alone made the page wider at every step."""
    width = CAPTURE_WIDTH
    for _ in range(3):
        need = int(await page.evaluate(NEED_WIDTH_JS))
        if need <= width + 1 or width >= CAPTURE_MAX_WIDTH:
            break
        width = min(CAPTURE_MAX_WIDTH, need)
        await page.set_viewport_size({"width": width, "height": 800})
        await redraw()
    return width


async def capture(specs: list[dict]) -> dict:
    """{id: {"ok", "slices": [data URI ...]} | {"ok": False, "error"}} for the html / svg /
    mermaid specs. One browser for all; the context is offline and refuses every request."""
    todo = [s for s in specs if s["kind"] in ("html", "svg", "mermaid")]
    if not todo:
        return {}
    from playwright.async_api import async_playwright
    from glogarch.report.graylog_data import png_to_data_uri, slice_tall_png
    from glogarch.web.routes.ai import preview_document
    out: dict = {}
    async with async_playwright() as p:
        browser = await p.chromium.launch(args=["--no-sandbox", "--disable-dev-shm-usage",
                                                "--font-render-hinting=none"])
        try:
            ctx = await browser.new_context(viewport={"width": CAPTURE_WIDTH, "height": 800}, color_scheme="light",
                                            device_scale_factor=2, offline=True, java_script_enabled=True)
            await ctx.route("**/*", lambda route: route.abort())     # nothing leaves this page
            for s in todo:
                page = await ctx.new_page()
                try:
                    async def draw(src):
                        await page.set_content(preview_document(s["kind"], src, "light"), wait_until="load",
                                               timeout=20000)
                        if s["kind"] == "mermaid":
                            await page.wait_for_selector("pre.mermaid svg, pre.err", timeout=15000)
                        else:
                            await page.wait_for_timeout(1500)      # charts drawing (Chart.js animates)
                        if s["kind"] == "mermaid" and await page.query_selector("pre.err"):
                            raise RuntimeError((await page.inner_text("pre.err"))[:200])

                    await draw(s["src"])
                    if s["kind"] in ("mermaid", "svg"):
                        # the drawing itself, not the page around it (a small diagram sat in a sea of white)
                        sel = "pre.mermaid svg" if s["kind"] == "mermaid" else "svg"
                        el = await page.query_selector(sel)
                        if el is None:
                            raise RuntimeError("nothing was drawn")
                        nat = await el.evaluate(NATURAL_JS)
                        other = turned(s["src"]) if s["kind"] == "mermaid" else None
                        if other and nat and nat[0] > WIDE_FLOW:
                            first = nat
                            await draw(other)
                            el = await page.query_selector(sel)
                            nat = await el.evaluate(NATURAL_JS) if el else None
                            if el is None or not nat or nat[0] >= first[0]:     # no better: as the model drew it
                                await draw(s["src"])
                                el = await page.query_selector(sel)
                        box = await el.bounding_box() or {}
                        png = await el.screenshot()
                        bw, bh = float(box.get("width") or CAPTURE_WIDTH), float(box.get("height") or 0)
                        shown = min(bw, PDF_WIDTH)
                        # taller than a page at the width it is shown: cut at blank rows, never squeezed
                        flow = False
                        if bh * shown / bw > PAGE_FIRST * 1.06:
                            boxes = await el.evaluate(BOXES_JS)
                            slices = page_slices(png, shown, bw, boxes)
                            flow = bool(boxes) and len(slices) > 1
                        else:
                            slices = [png_to_data_uri(png)]
                        out[s["id"]] = {"ok": True, "slices": slices, "width": int(bw), "flow": flow}
                        continue
                    width = await fit_width(page, lambda: draw(s["src"]))
                    # a report page is light: a dashboard the model wrote for the dark chat theme is
                    # turned light before the shot
                    await page.evaluate(LIGHTEN_JS)
                    await page.wait_for_timeout(100)
                    # measure with a short viewport: scrollHeight is never less than the viewport
                    await page.set_viewport_size({"width": width, "height": 100})
                    await page.wait_for_timeout(300)
                    h = await page.evaluate("Math.min(document.documentElement.scrollHeight, %d)" % CAPTURE_MAX_HEIGHT)
                    await page.set_viewport_size({"width": width, "height": max(120, int(h))})
                    await page.wait_for_timeout(400)          # charts redraw at the new size
                    # the dashboard's own blocks, one picture each, so the report can lay them out like
                    # widgets and never cut one at a page end
                    rects = await page.evaluate(BLOCKS_JS)
                    blocks = []
                    for r in rects or []:
                        pad = 0 if isinstance(r.get("g"), (int, float)) else 2    # list pieces meet edge to edge
                        clip = {"x": max(0, r["x"] - pad), "y": max(0, r["y"] - pad),
                                "width": min(width, r["w"] + 2 * pad), "height": min(CAPTURE_MAX_HEIGHT, r["h"] + 2 * pad)}
                        if clip["width"] < 20 or clip["height"] < 16:
                            continue
                        blocks.append({"img": png_to_data_uri(await page.screenshot(clip=clip)),
                                       "width": int(clip["width"]), "height": int(clip["height"]), "half": bool(r["half"]),
                                       "group": int(r["g"]) if isinstance(r.get("g"), (int, float)) else -1})
                    if len(blocks) >= 2:
                        out[s["id"]] = {"ok": True, "blocks": blocks, "width": width}
                        continue
                    png = await page.screenshot(full_page=False)
                    slices = slice_tall_png(png) if h > 1400 else [png_to_data_uri(png)]
                    out[s["id"]] = {"ok": True, "slices": slices, "width": width}
                except Exception as e:       # one drawing that fails says why; the others go on
                    out[s["id"]] = {"ok": False, "error": str(e)[:300] or type(e).__name__}
                finally:
                    await page.close()
        finally:
            await browser.close()
    return out


# Dark page -> light page for the PDF: invert, turn the hues back, and invert photos again so they
# look as they were. Colours keep their hue (a red bar stays red), dark backgrounds become white.
LIGHTEN_JS = r"""() => {
  const rgb = (c) => { const m = /rgba?\(([\d.]+),\s*([\d.]+),\s*([\d.]+)(?:,\s*([\d.]+))?/.exec(c || '');
    return m && (m[4] === undefined || +m[4] > 0.5) ? [+m[1], +m[2], +m[3]] : null; };
  const lum = (c) => (0.2126 * c[0] + 0.7152 * c[1] + 0.0722 * c[2]) / 255;
  const root = document.documentElement, body = document.body;
  let bg = rgb(getComputedStyle(body).backgroundColor) || rgb(getComputedStyle(root).backgroundColor);
  if (!bg) {                       // a page whose colour sits on its first full-width block
    const big = [...body.children].find((e) => e.getBoundingClientRect().width >= innerWidth * 0.9);
    bg = big && rgb(getComputedStyle(big).backgroundColor);
  }
  if (!bg || lum(bg) >= 0.45) return false;
  // the page's own dark ground turns pure white (its inverse would be a pale tint)
  root.style.background = '#000';
  if (rgb(getComputedStyle(body).backgroundColor)) body.style.backgroundColor = '#000';
  root.style.filter = 'invert(1) hue-rotate(180deg)';
  const st = document.createElement('style');
  st.textContent = 'img, video, picture, [style*="background-image"] { filter: invert(1) hue-rotate(180deg); }';
  document.head.appendChild(st);
  return true;
}"""


# The blocks of a model-written dashboard: boxed panels (cards, charts, tables), a row of small tiles
# as one block, and the loose text between them (headings, notes) as bands. Page coordinates.
BLOCKS_JS = r"""() => {
  const W = document.documentElement.clientWidth, MAXH = 1250;
  const pageBg = getComputedStyle(document.body).backgroundColor;
  const clear = (c) => !c || /rgba\(0, 0, 0, 0\)/.test(c) || c === 'transparent';
  const boxed = (el) => { const cs = getComputedStyle(el);
    const bg = cs.backgroundColor, hasBg = !clear(bg) && bg !== pageBg;
    const border = ['Top', 'Right', 'Bottom', 'Left'].some((d) => parseFloat(cs['border' + d + 'Width']) > 0 && cs['border' + d + 'Style'] !== 'none');
    return hasBg || border || (cs.boxShadow && cs.boxShadow !== 'none'); };
  const rect = (el) => { const b = el.getBoundingClientRect(); return {x: b.left + scrollX, y: b.top + scrollY, w: b.width, h: b.height}; };
  const blocks = [], groups = [];
  // a long list of alike rows (a timeline's events, a log list): a few page-high pieces at the list's own
  // width, never one card per row (sixty half-width cards of tiny text)
  const CHUNK = 760, PIECE = 260;   // a list longer than CHUNK goes in pieces of about PIECE px
  const rowList = (c) => {
    const ks = [...c.children].filter((k) => { const b = k.getBoundingClientRect(); return b.width >= 10 && b.height >= 8; });
    if (ks.length < 6) return null;
    const bs = ks.map((k) => k.getBoundingClientRect());
    for (let i = 1; i < bs.length; i++) if (bs[i].top < bs[i - 1].bottom - 2) return null;     // one column
    const hs = bs.map((b) => b.height).sort((a, b) => a - b), med = hs[hs.length >> 1];
    const ws = bs.map((b) => b.width).sort((a, b) => a - b), wmed = ws[ws.length >> 1];
    const alike = bs.filter((b) => b.height <= med * 2.2 && b.height >= med * 0.45 && Math.abs(b.width - wmed) <= wmed * 0.1).length;
    return med <= 140 && alike >= bs.length * 0.8 ? bs : null;
  };
  let ngroups = 0;
  const chunk = (c, bs) => {
    const r = rect(c), gid = ngroups++;
    let top = r.y, bot = r.y;
    for (const b of bs) {
      const bt = b.top + scrollY, bb = b.bottom + scrollY;
      if (bb - top > PIECE && bot > top) { groups.push({el: c, g: gid, x: r.x, y: top, w: r.w, h: bot - top, half: false}); top = bot; }
      bot = bb;
    }
    // a panel stretched by its grid row ends with empty space: stop just after the last row
    groups.push({el: c, g: gid, x: r.x, y: top, w: r.w, h: Math.min(r.y + r.h, bot + 16) - top, half: false});
  };
  const visit = (el) => {
    for (const c of el.children) {
      if (['SCRIPT', 'STYLE', 'TEMPLATE'].includes(c.tagName)) continue;
      const r = c.getBoundingClientRect();
      if (r.width < 10 || r.height < 10) continue;
      // a table is one block, never its cells: a two-line cell is boxed and wide enough to pass for a
      // card, and the rest of the table then came out again as loose text (the table twice, the second
      // time as label-less cells). A long table goes in pieces cut between its rows.
      if (c.tagName === 'TABLE') {
        const bs = [...c.rows].map((k) => k.getBoundingClientRect()).filter((b) => b.height >= 4);
        if (r.height > CHUNK && bs.length >= 2) chunk(c, bs); else blocks.push(c);
        continue;
      }
      if (r.height > CHUNK) { const bs = rowList(c); if (bs) { chunk(c, bs); continue; } }
      const kids = [...c.children].filter((k) => { const b = k.getBoundingClientRect(); return b.width > 40 && b.height > 28; });
      const tiles = kids.length >= 2 && kids.every((k) => boxed(k) && k.getBoundingClientRect().width < W * 0.3)
                    && kids.every((k) => Math.abs(k.getBoundingClientRect().top - kids[0].getBoundingClientRect().top) < r.height);
      if (r.width >= W * 0.45 && tiles && r.height <= MAXH) { blocks.push(c); continue; }
      if (r.width >= W * 0.28 && r.height >= 50 && boxed(c) && (r.height <= MAXH || !c.querySelector('*'))) {
        // a wrapper around the whole page is not a block: look inside it
        const inner = [...c.querySelectorAll('*')].filter((k) => !k.closest('table') && boxed(k)
          && k.getBoundingClientRect().width >= W * 0.28 && k.getBoundingClientRect().height >= 50);
        if (r.width >= W * 0.9 && inner.length >= 2 && r.height > 600) { visit(c); continue; }
        blocks.push(c); continue;
      }
      visit(c);
    }
  };
  visit(document.body);
  const rs = blocks.map((b) => Object.assign(rect(b), {half: b.getBoundingClientRect().width < W * 0.6}))
    .concat(groups.map((g) => ({x: g.x, y: g.y, w: g.w, h: g.h, half: false, g: g.g})));
  // loose text outside every block: headings and notes, merged into full-width bands
  const inBlock = (el) => blocks.some((b) => b.contains(el)) || groups.some((g) => g.el.contains(el));
  const bands = [];
  const walker = document.createTreeWalker(document.body, NodeFilter.SHOW_TEXT);
  while (walker.nextNode()) {
    const n = walker.currentNode, p = n.parentElement;
    if (!n.textContent.trim() || !p || inBlock(p) || ['SCRIPT', 'STYLE'].includes(p.tagName)) continue;
    const r = rect(p);
    if (r.h < 4) continue;
    const hit = bands.find((b) => r.y < b.y + b.h + 10 && r.y + r.h > b.y - 10);
    if (hit) { const top = Math.min(hit.y, r.y), bot = Math.max(hit.y + hit.h, r.y + r.h); hit.y = top; hit.h = bot - top;
               hit.x = Math.min(hit.x, r.x); hit.w = Math.max(hit.x + hit.w, r.x + r.w) - hit.x; }
    else bands.push({x: r.x, y: r.y, w: r.w, h: r.h, half: false});
  }
  // text already inside a picture: inside it both ways (text BESIDE a block, at its height, is not in it)
  const inside = (b, r) => b.y >= r.y - 1 && b.y + b.h <= r.y + r.h + 1 && b.x >= r.x - 1 && b.x + b.w <= r.x + r.w + 1;
  let all = rs.concat(bands.filter((b) => !rs.some((r) => inside(b, r)))
                         .map((b) => Object.assign(b, {text: true})));
  // never cut wrongly: pictures that overlap show the same content twice (a table's cells as blocks AND
  // the table as loose text), and loose text level with a block belongs to the same row (a label beside
  // its value card). Both become one picture; the pieces of one list only meet edge to edge.
  const ovY = (a, b) => Math.min(a.y + a.h, b.y + b.h) - Math.max(a.y, b.y);
  const ovX = (a, b) => Math.min(a.x + a.w, b.x + b.w) - Math.max(a.x, b.x);
  for (let again = true; again;) {
    again = false;
    for (let i = 0; i < all.length && !again; i++) for (let j = i + 1; j < all.length && !again; j++) {
      const a = all[i], b = all[j];
      if (a.g !== undefined && a.g === b.g) continue;
      if (ovY(a, b) > 3 && (ovX(a, b) > 3 || a.text || b.text)) {
        const x = Math.min(a.x, b.x), y = Math.min(a.y, b.y);
        all[i] = {x, y, w: Math.max(a.x + a.w, b.x + b.w) - x, h: Math.max(a.y + a.h, b.y + b.h) - y, merged: true};
        all[i].half = all[i].w < W * 0.6;
        all.splice(j, 1);
        again = true;
      }
    }
  }
  // a merge that grew taller than a picture can be: no blocks at all (the page is then cut at its
  // blank rows), rather than a wrong cut
  if (all.some((r) => r.merged && r.h > MAXH)) return [];
  all.sort((a, b) => (a.y - b.y) || (a.x - b.x));
  // the pieces of one list stay together, where its first piece is (a block of the other column
  // must not land between them)
  const out = [], done = new Set();
  for (const b of all) {
    if (b.g === undefined) { out.push(b); continue; }
    if (done.has(b.g)) continue;
    done.add(b.g);
    out.push(...all.filter((x) => x.g === b.g));
  }
  return out;
}"""


def report_widget(spec: dict, title: str = "", shot: dict | None = None) -> dict:
    title = title or spec.get("title") or ""
    if spec["kind"] in ("html", "svg", "mermaid"):
        shot = shot or {}
        if not shot.get("ok"):
            return {"kind": "none", "title": title, "description": shot.get("error") or ""}
        if shot.get("blocks"):
            return {"kind": "blocks", "title": title, "blocks": shot["blocks"]}
        # drawn at 2x: CSS width = what it measured on the page, never wider than the card
        return {"kind": "image", "title": title, "slices": shot["slices"],
                "img_width": min(int(shot.get("width") or CAPTURE_WIDTH), CAPTURE_WIDTH),
                "flow": bool(shot.get("flow")), "tall": len(shot["slices"]) > 1 and not shot.get("flow")}
    tl = spec["timeline"]
    if _timeline_kind(tl) == "events":
        return {"kind": "svgrows", "title": title, "svgs": events_row_svgs(_events_view(tl)),
                "description": tl["start_name"] + (" → " + tl["end_name"] if tl["end_name"] else "")}
    w = {"kind": "svg", "title": title, "svg": timeline_svg(tl),
         "description": tl["start_name"] + (" → " + tl["end_name"] if tl["end_name"] else "")}
    return w
