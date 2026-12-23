# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright (C) 2026 Jason Cheng (Jason Tools)
"""Structured logging setup."""

from __future__ import annotations

import logging
import os
import re
import sys

import structlog


# control characters (newline, escape sequences) and the Unicode characters that start a line or
# change the reading direction: text from outside could otherwise add a line of its own to the log
_UNSAFE = re.compile("[\x00-\x1f\x7f-\x9f\u2028\u2029\u202a-\u202e\u2066-\u2069]")
_SHORT = {"\n": "\\n", "\r": "\\r", "\t": "\\t"}


def one_line(text: str) -> str:
    """`text` with every such character written as an escape (\\n, \\x1b, \\u202e)."""
    def esc(m):
        c = m.group()
        return _SHORT.get(c) or (f"\\x{ord(c):02x}" if ord(c) < 256 else f"\\u{ord(c):04x}")
    return _UNSAFE.sub(esc, text)


def escape_control_characters(_logger, _method, event_dict):
    """structlog processor: one event stays one line. A traceback (added by the renderer) keeps
    its lines; the other types are printed with repr(), which escapes by itself."""
    return {k if k.isprintable() else one_line(k): one_line(v) if isinstance(v, str) and k not in ("exception", "stack") else v
            for k, v in event_dict.items()}


def want_colors(stream=None) -> bool:
    """Colours for a person at a terminal only: the journal would keep the codes in the text."""
    stream = stream or sys.stderr
    if os.environ.get("NO_COLOR"):
        return False
    try:
        return bool(stream.isatty())
    except (AttributeError, ValueError):       # replaced or closed stream
        return False


def setup_logging(level: str = "INFO") -> None:
    """Configure structlog with console output."""
    log_level = getattr(logging, level.upper(), logging.INFO)

    structlog.configure(
        processors=[
            structlog.contextvars.merge_contextvars,
            structlog.processors.add_log_level,
            structlog.processors.TimeStamper(fmt="iso"),
            escape_control_characters,
            # plain tracebacks: the default one prints every local variable, which may be a password
            structlog.dev.ConsoleRenderer(colors=want_colors(),
                                          exception_formatter=structlog.dev.plain_traceback),
        ],
        wrapper_class=structlog.make_filtering_bound_logger(log_level),
        context_class=dict,
        logger_factory=_SafePrintLoggerFactory(),
        cache_logger_on_first_use=False,
    )


class _SafePrintLoggerFactory:
    """Like structlog.PrintLoggerFactory but always writes to the
    *current* sys.stderr — not the one captured at factory creation
    time. Prevents 'I/O operation on closed file' when stderr is
    replaced (e.g. by pytest or daemon restart).
    """
    def __call__(self, *args, **kwargs):
        return structlog.PrintLogger(file=sys.stderr)


def get_logger(name: str | None = None) -> structlog.stdlib.BoundLogger:
    """Get a structlog logger."""
    return structlog.get_logger(name)
