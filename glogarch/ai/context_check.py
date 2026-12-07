# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright (C) 2026 Jason Cheng (Jason Tools)
"""Is the model's context window big enough for AI chat, and if not, WHERE to change it.

Two places decide the window jt-glogarch works with: the LLM server (what one request may really
hold) and the "Context window" field of the LLM card (0 = ask the server; a number overrides the
server). They disagree silently: Ollama drops the start of a request longer than its num_ctx
(system rules and tool list included) and the model then writes nonsense such as "{}"; llama.cpp
and vLLM refuse it. So the check compares everything known:

  * the server's figures (model_profile._probe_facts: window per request, model's own maximum,
    llama.cpp slots, Ollama loaded or not),
  * the number set on the page,
  * what the system itself needs (system prompt + the tool list in use + room for results and the
    answer, measured from the code, not a fixed table),
  * what real questions sent (model_profile.after_answer),

and gives findings, each naming the side to change: "server", "page" or "model".
"""
from __future__ import annotations

import json

from glogarch.ai import model_profile as MP
from glogarch.utils.logging import get_logger

log = get_logger("ai.context_check")

LEVELS = ("ok", "info", "warn", "critical")
ANSWER_MIN = 4096          # one short answer
RESULTS_MIN = 4096         # a few tool results
RECOMMENDED_FLOOR = 32768


def _pow2(n: int) -> int:
    p = 4096
    while p < n:
        p *= 2
    return p


async def needs(settings) -> dict:
    """What one request of AI chat holds before any result: the longest system prompt (zh-TW) and
    the tool list this site offers. min = that + a short answer + a few results;
    recommended = room for a multi-step question (twice the base + a long answer)."""
    from glogarch.ai import chat as C
    try:
        tools = await C.available_tools(settings)
    except Exception as e:   # a tool list that cannot be built here: the system prompt still says enough
        log.info("Tool list not built for the context check", error=str(e)[:200])
        tools = []
    defs = [{"type": "function", "function": {"name": t.name, "description": t.description[:520],
                                              "parameters": t.schema}} for t in tools]
    tools_tok = MP.estimate_tokens(json.dumps(defs, ensure_ascii=False))
    system_tok = max(MP.estimate_tokens(C.system_prompt("graylog", lang, theme="light", limits=""))
                     for lang in ("en", "zh-TW", "ja")) + 600      # + this Graylog's limits note
    base = system_tok + tools_tok
    need = _pow2(base + ANSWER_MIN + RESULTS_MIN)
    rec = max(RECOMMENDED_FLOOR, _pow2(2 * base + 8192))
    return {"base": base, "system": system_tok, "tools": tools_tok, "tool_count": len(tools),
            "min": need, "recommended": rec}


def _worst(levels) -> str:
    return max(levels, key=LEVELS.index, default="ok")


def judge(*, kind: str, set_value: int, facts: dict, need: dict, seen: dict | None) -> dict:
    """Pure: the findings from the figures (tests call this directly)."""
    out: list[dict] = []
    if kind == "anthropic":
        return {"level": "ok", "findings": [], "effective": None}

    def add(code, side, level, **params):
        out.append({"code": code, "side": side, "level": level, "params": params})

    src = facts.get("source") or ""
    guessed = src == "Ollama default"
    server = facts.get("context") if facts.get("context") and not guessed else None
    model_max = facts.get("model_max")
    server_kind = facts.get("server") or ""
    slots = facts.get("slots") or 0

    if set_value:
        if server and set_value > server * 1.02:
            add("set_above_server", "page", "critical", set=set_value, server=server)
        elif server and set_value < server * 0.9:
            add("set_below_server", "page", "info", set=set_value, server=server)
        elif not server:
            add("set_unverified", "page", "warn", set=set_value)
    effective = min(set_value, server) if (set_value and server) else (server or set_value or None)

    target = need["recommended"] if not model_max else min(need["recommended"], model_max)
    if model_max and model_max < need["min"]:
        add("model_too_small", "model", "critical", max=model_max, need=need["min"])
    elif effective and effective < need["min"]:
        add("server_small", "server", "critical", n=effective, base=need["base"], need=need["min"],
            rec=target, total=target * max(1, slots))
    elif effective and effective < need["recommended"]:
        add("server_below_rec", "server", "warn", n=effective, rec=target, total=target * max(1, slots))
    if not set_value and not server:
        if guessed:
            add("ollama_not_loaded", "check", "warn", n=facts.get("context") or MP.OLLAMA_DEFAULT_CONTEXT,
                need=need["min"])
        else:
            add("unknown", "page", "warn", n=MP.UNKNOWN_CONTEXT)
    if seen:
        # a real question held more than the server's window: the side is the page when the page's
        # number caused it, else the server
        side = "page" if (set_value and seen["window"] and set_value > seen["window"] * 1.02) else "server"
        add("over_window_seen", side, "critical", sent=seen["sent"], window=seen["window"], at=seen["at"])
    if slots > 1 and any(f["side"] == "server" and f["level"] in ("warn", "critical") for f in out):
        add("llamacpp_slots", "server", "info", slots=slots, n=server or 0)
    how = ""
    if any(f["side"] == "server" and f["code"] != "llamacpp_slots" for f in out):
        how = server_kind or "other"
    return {"level": _worst(f["level"] for f in out), "findings": out, "effective": effective,
            "how": how, "target": target}


async def check(cfg, settings) -> dict:
    """The whole check for one LLM entry: figures + findings."""
    kind = getattr(cfg, "kind", "openai")
    f = await MP.facts(cfg) if kind != "anthropic" else {}
    need = await needs(settings)
    res = judge(kind=kind, set_value=int(getattr(cfg, "context_tokens", 0) or 0), facts=f or {}, need=need,
                seen=MP.last_over_window(cfg))
    res.update({"facts": f or {}, "need": need, "set": int(getattr(cfg, "context_tokens", 0) or 0)})
    return res
