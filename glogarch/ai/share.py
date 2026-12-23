# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright (C) 2026 Jason Cheng (Jason Tools)
"""An AI answer's conclusion to colleagues, through the notification channels already set up.

Conversations belong to one user, so a link to the conversation would open nothing for a colleague. The
message carries the text itself, and a link to the investigation case when the conversation was saved
as one (cases are for every user)."""
from __future__ import annotations

import re

from glogarch.ai.scheduled import excerpt

CHANNELS = ("telegram", "discord", "slack", "teams", "nextcloud_talk", "zulip", "webhook", "email")
MAX_NOTE = 500

_T = {
    "title": {"en": "AI chat result", "zh-TW": "智慧問答結論", "ja": "AI チャットの結論"},
    "from": {"en": "Sent by", "zh-TW": "傳送者", "ja": "送信者"},
    "question": {"en": "Question", "zh-TW": "問題", "ja": "質問"},
    "more": {"en": "(shortened; tables and charts are left out)", "zh-TW": "（內容已縮短，未含表格與圖表）",
             "ja": "（短縮しています。表とグラフは含みません）"},
    "case": {"en": "Investigation case", "zh-TW": "調查案件", "ja": "調査案件"},
}


def channels(notify) -> list[str]:
    return [c for c in CHANNELS if getattr(getattr(notify, c, None), "enabled", False)]


def only(notify, picked: list[str]):
    """The notification settings with just these channels on (a copy: the saved settings stay)."""
    cfg = notify.model_copy(deep=True)
    for c in CHANNELS:
        ch = getattr(cfg, c, None)
        if ch is not None and c not in picked:
            ch.enabled = False
    return cfg


def compose(*, lang: str, conv_title: str, user: str, note: str, question: str, answer: str, case_link: str = "") -> tuple[str, str]:
    """(title, body) of the message."""
    L = {k: v.get(lang, v["en"]) for k, v in _T.items()}
    colon = ": " if lang == "en" else "："
    text, cut = excerpt(answer)
    dropped = cut or "```" in (answer or "") or re.search(r"(?m)^\s*\|.*\|\s*$", answer or "") is not None
    lines = [f"{L['from']}{colon}{user}"]
    note = re.sub(r"[\x00-\x08\x0b-\x1f\x7f]", " ", str(note or "")).strip()[:MAX_NOTE]
    if note:
        lines.append(note)
    if question:
        lines.append(L["question"] + colon + " ".join(question.split())[:400])
    lines.append(re.sub(r"`([^`\n]+)`", r"\1", text))          # sent as plain text: the marks would show
    if dropped:
        lines.append(L["more"])
    if case_link:
        lines.append(f"{L['case']}{colon}{case_link}")
    return f"💬 {L['title']}{colon}{' '.join(str(conv_title or '').split())[:150]}", "\n\n".join(x for x in lines if x)
