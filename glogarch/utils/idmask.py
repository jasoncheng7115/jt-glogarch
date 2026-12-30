# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright (C) 2026 Jason Cheng (Jason Tools)
"""Mask Taiwanese national ID and resident certificate numbers in text that leaves this host.

Web applications often carry such a number in a path or a query string, so it ends up in WAF and
web server records, and from there in a notification or in what a language model is given. Only a
number whose check digit is right is masked, and only when it stands alone: an order number, a hash
or a longer code keeps its text. The stored records and the archives are never changed.

Shape: a letter + 9 digits (second character 1/2, or 8/9 on resident certificates since 2021), or
two letters + 8 digits (resident certificates before that). `A123456789` becomes `A1xxxxxx89`:
the same length, and no character a chat application reads as formatting."""
from __future__ import annotations

import re

_LETTER = {c: n for c, n in zip("ABCDEFGHJKLMNPQRSTUVXYWZIO", range(10, 36))}
# A letter or digit before it means "part of something longer", except where that character is the
# end of an escape: %3D (URL), > and \n (JSON).
_ID = re.compile(r"(?:(?<![A-Za-z0-9])|(?<=%[0-9A-Fa-f]{2})|(?<=\\u[0-9A-Fa-f]{4})|(?<=\\[nrtbf]))"
                 r"([A-Za-z][1289A-Da-d]\d{8})(?![A-Za-z0-9])")


def is_tw_id(s: str) -> bool:
    """The check digit is right (both resident certificate formats included)."""
    s = (s or "").upper()
    if len(s) != 10 or s[0] not in _LETTER or not s[2:].isdigit() or not s.isascii():
        return False
    n = _LETTER[s[0]]
    if s[1] in "ABCD":
        second = _LETTER[s[1]] % 10
    elif s[1] in "1289":
        second = int(s[1])
    else:
        return False
    total = n // 10 + (n % 10) * 9 + second * 8
    total += sum(int(d) * w for d, w in zip(s[2:9], range(7, 0, -1))) + int(s[9])
    return total % 10 == 0


def _sub(m: re.Match) -> str:
    v = m.group(1)
    return v[:2] + "xxxxxx" + v[-2:] if is_tw_id(v) else v


def mask_tw_ids(text):
    """`text` with every valid number masked; anything that is not a string comes back as it is."""
    return _ID.sub(_sub, text) if isinstance(text, str) and text else text


def has_tw_id(text: str) -> bool:
    return any(is_tw_id(m.group(1)) for m in _ID.finditer(text or ""))


def mask_messages(messages: list[dict]) -> list[dict]:
    """Chat messages for a language model, masked. Kept as they are: what a person typed
    (`_typed`: they may be asking about that very number, and the tools need it), and a reply that
    carries tool calls or the provider's own blocks, which must go back exactly as it came."""
    out = []
    for m in messages:
        c = m.get("content")
        if m.get("_typed") or m.get("tool_calls") or m.get("_claude_content") or not isinstance(c, str):
            out.append(m)
            continue
        new = mask_tw_ids(c)
        out.append(m if new == c else {**m, "content": new})
    return out


def on(where: str) -> bool:
    """Is masking switched on for `where` ("notify" or "ai")? Off when no setting says so."""
    from glogarch.core.config import get_settings
    return bool(getattr(get_settings().privacy, "mask_tw_id_" + where, False))
