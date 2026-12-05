# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright (C) 2026 Jason Cheng (Jason Tools)
"""Field names and values that name a person, in the shapes different products write them.

Fields: chosen by name (user, account, login, principal, upn, email, actor, target user, display
name on its own, lookup ...; CamelCase like TargetUserName split first), never addresses, agents, geo, ids,
sizes or times. Values: `jason`, `jason@corp.example`, `CORP\\jason`, `CORP+jason` (Graylog's
Windows domain separator), `jason@REALM`, `root(uid=0)`, display names `Jason Cheng`. A search
term matches a value when it is the value's account part, or a whole word of a display name -
never the domain (jason does not match sylvia@jason.tools) and never a longer word (jason does
not match jason2)."""
from __future__ import annotations

import re

_NAME = re.compile(
    r"(^|_)(user|users|username|user_name|userid|account|accountname|account_name|login|logon|principal|upn|"
    r"sam|samaccountname|email|e_mail|mail_from|mail_to|sender|recipient|owner|actor|subject_user|"
    r"target_user|targetuser|src_user|dst_user|lookup|uid|remote_user|"
    r"member|identity|person|employee|operator|by_user|common_name|cn)(_|$)|(^|_)(from|to)$", re.I)
_SKIP = re.compile(
    r"((^|_)(agent|ip|ips|addr|address|pid|port|city|country|geo|geolocation|latitude|longitude|domain|id|ids|"
    r"count|size|bytes|time|timestamp|date|raw|body|host|helo|proto|type|flag|flags|reserved|command|"
    r"hash|sid|guid|truncated|code|status|url|path|file|before|after|agent|id|disk|page|pages|queued|reads|"
    r"writes|samples|total|max|min|package|profile|process|service|task|index|counter|bytes|special)(_|$)|"
    r"(^|_)subject$)", re.I)
# A display name names a person only on its own or next to a person word (UserDisplayName,
# actor_display_name: the person word already matched above). appDisplayName, resourceDisplayName,
# deviceDisplayName (Entra ID sign-ins) name an application, a resource or a device, and
# displayMessage is a message.
_DISPLAY_NAME = re.compile(r"^display_?name$", re.I)
_TARGET = re.compile(r"(target|dst|dest|affected|victim|recipient|(^|_)to$|member|_new_)", re.I)


def field_key(name: str) -> str:
    """TargetUserName -> target_user_name; user.name -> user_name."""
    s = re.sub(r"([a-z0-9])([A-Z])", r"\1_\2", str(name or ""))
    return re.sub(r"[^A-Za-z0-9]+", "_", s).strip("_").lower()


def is_identity_field(name: str) -> bool:
    k = field_key(name)
    return (bool(k) and bool(_NAME.search(k) or _DISPLAY_NAME.match(k)) and not _SKIP.search(k)
            and k not in ("message", "full_message"))


def role(name: str) -> str:
    """'target' for a field naming who an action was done to, else 'actor'."""
    return "target" if _TARGET.search(field_key(name)) else "actor"


_DOMAIN_SEP = re.compile(r"^([^\\+@\s]+)[\\+]([^\\+]+)$")       # CORP\jason, CORP+jason
_UID_SUFFIX = re.compile(r"^(.+?)\(uid=\d+\)$")                     # root(uid=0)


def parts(value) -> tuple[str, str]:
    """(account part in lower case, domain) of a value; display names come back whole."""
    v = str(value or "").strip()
    dom = ""
    m = _UID_SUFFIX.match(v)
    if m:
        v = m.group(1)
    m = _DOMAIN_SEP.match(v)
    if m:
        dom, v = m.group(1), m.group(2)
    if "@" in v and " " not in v:
        v, dom2 = v.split("@", 1)
        dom = dom or dom2
    return v.strip().lower(), dom


def is_person_value(value) -> bool:
    """Not a number, not empty, not a machine account (CORP\\HOST$)."""
    v = str(value or "").strip()
    if not v or v in ("-", "--", "(Empty Value)") or len(v) > 200:
        return False
    if re.fullmatch(r"[\d.:-]+", v):
        return False
    return not parts(v)[0].endswith("$")


def term_of(value) -> str:
    """The search term inside a query value: quotes, escapes and wildcards off, account part only."""
    v = str(value or "").strip()
    if len(v) >= 2 and v[0] == v[-1] == '"':
        v = v[1:-1]
    v = re.sub(r"\\(.)", r"\1", v).strip("*?").strip()
    acc, _ = parts(v)
    return acc


def matches(term: str, value) -> bool:
    """`jason` matches jason, jason@corp, CORP\\jason, jason.cheng (first part of a login) and a display
    name with the word Jason; not jason2, not sylvia@jason.tools, not bounce+x-jason (mail-generated)."""
    t = str(term or "").strip().lower()
    if len(t) < 2:
        return False
    acc, _ = parts(value)
    if acc == t:
        return True
    if " " in t:
        return False
    if " " in acc:                                   # a display name: any whole word
        return t in [w for w in re.split(r"[\s,]+", acc) if w]
    if "+" in acc or "=" in acc:                     # VERP / bounce addresses
        return False
    words = [w for w in re.split(r"[._\-]+", acc) if w]
    return len(words) <= 3 and words[:1] == [t]


def mail_domain(value) -> str:
    """The e-mail style domain of a value (has a dot), '' for none or a Windows domain (CORP\\x).
    A suffix after a second @ is a system's own tag, not part of the domain (PMG's quarantine login
    jason@jason.tools@quarantine is jason@jason.tools)."""
    acc, dom = parts(value)
    dom = dom.split("@", 1)[0]
    return dom.lower() if "." in dom else ""
