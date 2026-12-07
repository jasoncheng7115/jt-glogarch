# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright (C) 2026 Jason Cheng (Jason Tools)
"""How much the connected model can take: budgets follow the LLM server and model in use.

The context window decides how much of a tool result, of the conversation and
of the tool list goes into one request (chat.py). Asked from the server itself:
  * llama.cpp: GET <root>/props -> default_generation_settings.n_ctx (per slot)
  * vLLM: GET <url>/models -> data[].max_model_len
  * LM Studio: GET <root>/api/v0/models/<model> -> loaded_context_length / max_context_length
  * Ollama: GET <root>/api/ps -> models[].context_length of the loaded model;
    else POST <root>/api/show -> num_ctx in parameters; else Ollama's default
  * Claude API: models.retrieve(model).max_input_tokens
`context_tokens` on the server entry overrides all of it. Read-only GETs to the
configured server, short timeout, cached 10 minutes; unknown -> UNKNOWN_CONTEXT.
"""
from __future__ import annotations

import re
import time
from datetime import datetime

import httpx

from glogarch.utils.logging import get_logger

log = get_logger("ai.profile")

UNKNOWN_CONTEXT = 32768
OLLAMA_DEFAULT_CONTEXT = 4096
CACHE_SEC = 600
PROBE_TIMEOUT = 5.0
MAX_PROBE_BYTES = 2 * 1024 * 1024

_cache: dict[tuple, tuple[float, dict]] = {}


def _root(url: str) -> str:
    u = (url or "").rstrip("/")
    return u[:-3] if u.endswith("/v1") else u


async def _get(c: httpx.AsyncClient, url: str, headers: dict) -> dict | None:
    try:
        r = await c.get(url, headers=headers)
    except httpx.HTTPError:
        return None
    if r.status_code != 200 or len(r.content) > MAX_PROBE_BYTES:
        return None
    try:
        d = r.json()
    except ValueError:
        return None
    return d if isinstance(d, dict) else None


def _int(v) -> int | None:
    try:
        n = int(v)
    except (TypeError, ValueError):
        return None
    return n if n > 0 else None


async def _probe_facts(cfg) -> dict:
    """Everything the server says about the model's window (read-only GETs, one POST /api/show on
    Ollama): {server, context, source, loaded, model_max, slots, version}. `context` is what one
    request may hold now; `model_max` what the model itself was built for (None = not said)."""
    from glogarch.ai.llm import _headers
    f = {"server": "", "context": None, "source": "", "loaded": None, "model_max": None, "slots": None,
         "version": ""}
    h = _headers(cfg)
    root = _root(cfg.url)
    async with httpx.AsyncClient(timeout=PROBE_TIMEOUT, follow_redirects=False) as c:
        props = await _get(c, root + "/props", h)
        models = await _get(c, cfg.url.rstrip("/") + "/models", h)
        mine = [m for m in (models or {}).get("data") or []
                if isinstance(m, dict) and (m.get("id") == cfg.model or not cfg.model)]
        if props:
            n = _int((props.get("default_generation_settings") or {}).get("n_ctx")) or _int(props.get("n_ctx"))
            if n:
                # llama.cpp (and servers built on it): n_ctx here is ONE slot's share of -c
                f.update(server="llamacpp", context=n, source="llama.cpp /props", loaded=True,
                         slots=_int(props.get("total_slots")),
                         version=str(props.get("build_info") or "")[:60])
                for m in mine:
                    f["model_max"] = _int((m.get("meta") or {}).get("n_ctx_train")) or f["model_max"]
                return f
        for m in mine:
            n = _int(m.get("max_model_len")) or _int(m.get("context_length")) or _int(m.get("context_window"))
            if n:
                f.update(server="vllm" if m.get("owned_by") == "vllm" else "openai", context=n,
                         source="/v1/models", loaded=True)
                return f
        lms = await _get(c, f"{root}/api/v0/models/{cfg.model}", h) if cfg.model else None
        if lms:
            n = _int(lms.get("loaded_context_length"))
            f.update(server="lmstudio", model_max=_int(lms.get("max_context_length")),
                     loaded=bool(n) or lms.get("state") == "loaded")
            n = n or f["model_max"]
            if n:
                f.update(context=n, source="LM Studio /api/v0/models")
                return f
        ps = await _get(c, root + "/api/ps", h)
        if ps is not None and isinstance(ps.get("models"), list):
            f.update(server="ollama", loaded=False)
            ver = await _get(c, root + "/api/version", h)
            f["version"] = str((ver or {}).get("version") or "")[:30]
            try:
                r = await c.post(root + "/api/show", headers=h, json={"model": cfg.model})
                show = r.json() if r.status_code == 200 and len(r.content) < MAX_PROBE_BYTES else {}
            except (httpx.HTTPError, ValueError):
                show = {}
            info = (show or {}).get("model_info") if isinstance(show, dict) else None
            if isinstance(info, dict):
                for k, v in info.items():
                    if str(k).endswith(".context_length"):
                        f["model_max"] = _int(v)
                        break
            for m in ps["models"]:
                if isinstance(m, dict) and (m.get("name") == cfg.model or m.get("model") == cfg.model):
                    n = _int(m.get("context_length"))
                    if n:
                        f.update(context=n, source="Ollama /api/ps", loaded=True)
                        return f
            m = re.search(r"(?m)^num_ctx\s+(\d+)", str((show or {}).get("parameters") or ""))
            if m:
                f.update(context=int(m.group(1)), source="Ollama num_ctx")
                return f
            # not loaded and no num_ctx: the real size comes from OLLAMA_CONTEXT_LENGTH (or Ollama's own
            # default for this GPU), which no API shows until the model is loaded
            f.update(context=OLLAMA_DEFAULT_CONTEXT, source="Ollama default")
            return f
    return f


REAL_PROBE_FACTS = _probe_facts     # tests stub _probe_facts in conftest and put this back


async def _probe_openai(cfg) -> tuple[int | None, str]:
    f = await _probe_facts(cfg)
    return f["context"], f["source"]


_facts_cache: dict[tuple, tuple[float, dict]] = {}


async def facts(cfg, fresh: bool = False) -> dict:
    """_probe_facts() for one LLM entry, cached like profile(); {} for Claude or a URL not allowed."""
    if getattr(cfg, "kind", "openai") == "anthropic":
        return {}
    key = (cfg.url, cfg.model)
    hit = _facts_cache.get(key)
    if hit and not fresh and time.time() - hit[0] < CACHE_SEC:
        return hit[1]
    out: dict = {}
    try:
        from glogarch.ai.llm import check_url
        if not check_url(cfg.url, cfg.allow_external):
            out = await _probe_facts(cfg)
    except Exception as e:   # a probe never stops a question
        log.info("Model facts not read", error=str(e)[:200])
    _facts_cache[key] = (time.time(), out)
    return out


# What real questions sent: per (url, model), the latest request that held more than the server's
# window (process memory; a restart forgets it, the settings check then rests on the server's figures)
_seen: dict[tuple, dict] = {}
OVER_WINDOW = 1.15      # estimate_tokens is rough: only a clear excess counts


async def after_answer(cfg, sent: int, counted: int = 0) -> dict | None:
    """After an answer: did its largest request hold more than the server's real window? The
    window is read again when it was only guessed (an Ollama model not loaded before the question
    is loaded now). Returns {sent, window, counted} and keeps it for the settings check."""
    if getattr(cfg, "kind", "openai") == "anthropic" or sent <= 0:
        return None
    f = await facts(cfg)
    if f and f.get("source") == "Ollama default":
        f = await facts(cfg, fresh=True)
    window = (f or {}).get("context") if (f or {}).get("source") != "Ollama default" else None
    if not window or sent <= window * OVER_WINDOW:
        return None
    seen = {"sent": int(sent), "window": int(window), "counted": int(counted or 0),
            "at": datetime.now().astimezone().isoformat(timespec="seconds")}
    _seen[(cfg.url, cfg.model)] = seen
    return seen


def last_over_window(cfg) -> dict | None:
    return _seen.get((cfg.url, cfg.model))


async def profile(cfg) -> dict:
    """{context: int, source: str, known: bool} for one LLM server entry."""
    if getattr(cfg, "context_tokens", 0):
        return {"context": int(cfg.context_tokens), "source": "set", "known": True}
    key = (getattr(cfg, "kind", "openai"), cfg.url, cfg.model)
    hit = _cache.get(key)
    if hit and time.time() - hit[0] < CACHE_SEC:
        return hit[1]
    n, src = None, ""
    try:
        if getattr(cfg, "kind", "openai") == "anthropic":
            from glogarch.ai import claude_api
            n = await claude_api.context_tokens(cfg)
            src = "Claude models API" if n else ""
        else:
            from glogarch.ai.llm import check_url
            if not check_url(cfg.url, cfg.allow_external):
                n, src = await _probe_openai(cfg)
    except Exception as e:   # a probe never stops a question
        log.info("Model context not read", error=str(e)[:200])
    out = ({"context": int(n), "source": src, "known": True} if n
           else {"context": UNKNOWN_CONTEXT, "source": "unknown", "known": False})
    _cache[key] = (time.time(), out)
    return out


def estimate_tokens(text: str) -> int:
    """Rough tokens of a text: ~4 ASCII characters a token, ~1 token a CJK character
    (Qwen / Claude tokenizers measure close to that on mixed log JSON)."""
    if not text:
        return 0
    ascii_n = sum(1 for ch in text if ord(ch) < 128)
    return ascii_n // 4 + (len(text) - ascii_n) + 1


def chars_for_tokens(tokens: int) -> int:
    """Characters of tool-result JSON that fit `tokens` (mostly ASCII, some CJK)."""
    return int(tokens * 3)
