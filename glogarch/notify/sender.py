# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright (C) 2026 Jason Cheng (Jason Tools)
"""Notification sender — Telegram, Discord, Slack, Teams, Nextcloud Talk, Zulip, Email."""

from __future__ import annotations

from datetime import datetime, timezone
from enum import Enum
from typing import Any

import html as _html
import re
from glogarch.security.attack import incident_techniques
from glogarch.security.logins import account_key
import httpx

from glogarch.core.config import NotifyConfig, get_settings
from glogarch.utils.logging import get_logger

log = get_logger("notify")

TIMEOUT = httpx.Timeout(15.0, connect=5.0)


class NotifyEvent(str, Enum):
    EXPORT_COMPLETE = "export_complete"
    IMPORT_COMPLETE = "import_complete"
    CLEANUP_COMPLETE = "cleanup_complete"
    VERIFY_FAILED = "verify_failed"
    ERROR = "error"
    SENSITIVE_API_OPERATION = "sensitive_api_operation"
    AUDIT_ALERT = "audit_alert"
    SECURITY_INCIDENT = "security_incident"


def _should_send(config: NotifyConfig, event: NotifyEvent) -> bool:
    mapping = {
        NotifyEvent.EXPORT_COMPLETE: config.on_export_complete,
        NotifyEvent.IMPORT_COMPLETE: config.on_import_complete,
        NotifyEvent.CLEANUP_COMPLETE: config.on_cleanup_complete,
        NotifyEvent.VERIFY_FAILED: config.on_verify_failed,
        NotifyEvent.ERROR: config.on_error,
        NotifyEvent.SENSITIVE_API_OPERATION: config.on_sensitive_operation,
        NotifyEvent.AUDIT_ALERT: config.on_audit_alert,
        NotifyEvent.SECURITY_INCIDENT: config.on_security_incident,
    }
    return mapping.get(event, False)


def _has_any_channel(config: NotifyConfig) -> bool:
    return any([
        config.telegram.enabled,
        config.discord.enabled,
        config.slack.enabled,
        config.teams.enabled,
        config.nextcloud_talk.enabled,
        config.zulip.enabled,
        config.webhook.enabled,
        config.email.enabled,
    ])


async def send_notification(
    event: NotifyEvent,
    title: str,
    message: str,
    config: NotifyConfig | None = None,
    rich: bool = False,
) -> list[dict]:
    """Send notification to all enabled channels.

    `rich` (security notifications, 1.32): prose with `code spans` for log
    values, shown as formatted text (Telegram HTML, e-mail paragraphs) instead
    of the fixed-width block the aligned job statistics need.

    Returns list of {channel, success, error} dicts.
    """
    if config is None:
        config = get_settings().notify

    if not _should_send(config, event):
        return []

    if not _has_any_channel(config):
        return []

    timestamp = datetime.now().astimezone().strftime("%Y-%m-%d %H:%M:%S %Z")
    results = await deliver_to_channels(config, title, message, timestamp, rich=rich)

    for r in results:
        if r["success"]:
            log.info("Notification sent", channel=r["channel"], notify_event=event.value)
        else:
            log.error("Notification failed", channel=r["channel"], error=r.get("error"))

    return results


async def deliver_to_channels(config: NotifyConfig, title: str, message: str,
                              timestamp: str, rich: bool = False) -> list[dict]:
    """Send one message to every enabled channel; one result dict per channel.

    The ONLY place the channel list is walked. The test endpoint used to repeat
    it, so every new channel had to be added twice and a missed copy meant "Send
    test" silently skipped a channel that real notifications used (or the other
    way round)."""
    from glogarch.utils import idmask
    if idmask.on("notify"):
        title, message = idmask.mask_tw_ids(title), idmask.mask_tw_ids(message)
    results = []
    # Blank line before the footer. Without it the send time is glued to the
    # last body line, and when that line is an indented bullet — the overflow
    # timestamps, the error list — the footer reads as one more list item.
    full_msg = f"[jt-glogarch] {title}\n{message}\n\n{timestamp}"

    async with httpx.AsyncClient(timeout=TIMEOUT) as client:
        if config.telegram.enabled:
            results.append(await _send_telegram(client, config.telegram, full_msg,
                                                text=_telegram_rich(title, message, timestamp) if rich else None))

        md = _rich_md(message) if rich else message
        if config.discord.enabled:
            results.append(await _send_discord(client, config.discord, title, md, timestamp))

        if config.slack.enabled:
            results.append(await _send_slack(client, config.slack, title,
                                             _rich_md(message, "*") if rich else message, timestamp))

        if config.teams.enabled:
            results.append(await _send_teams(client, config.teams, title, md, timestamp))

        if config.nextcloud_talk.enabled:
            results.append(await _send_nextcloud_talk(client, config.nextcloud_talk, full_msg))

        if config.zulip.enabled:
            results.append(await _send_zulip(client, config.zulip, title, message, timestamp, rich=rich))

    if config.webhook.enabled:
        # its own client: verify_ssl is per channel
        results.append(await _send_webhook(config.webhook, title, message, timestamp))

    if config.email.enabled:
        results.append(await _send_email(config.email, title, message, timestamp, rich=rich))
    return results


# --- Telegram ---

def _telegram_text(message: str) -> str:
    """Build the Telegram body for parse_mode=HTML.

    Two things this must get right:
    - ESCAPE. The text is parsed as HTML, and error lines substitute long URLs
      with a literal "<url>" — Telegram rejects that as an unsupported tag with
      HTTP 400, so the notification never arrives and the failure is swallowed
      by the caller's except. Any '<' in a log line or error message does the
      same thing.
    - MONOSPACE. The stat labels are padded to a common width so the values
      line up; that only shows in a fixed-width block, so wrap it in <pre>.
    """
    return f"<pre>{_html.escape(message)}</pre>"


_CODE_SPAN = re.compile(r"`([^`\n]*)`")


# A rich line that is a heading (starts with a severity mark) or a "Label：value"
# row (our label: short, no colon, no code span). Only OUR text is made bold; a
# value stays as written.
_RICH_HEAD = ("🔴", "🟠", "🟡", "⚪", "🤖")
_RICH_LABEL = re.compile(r"^([^\s:：`][^:：`\n]{0,15}?)([:：] ?)(?!//)(.+)$")


def _rich_render(message: str, esc, code, bold) -> str:
    """One rich message for one channel's markup: `esc` for text, `code` for a
    `code span`, `bold` around a heading line or a row's label (1.35)."""
    def inline(text: str) -> str:
        return "".join(code(p[1:-1]) if len(p) > 1 and p[0] == p[-1] == "`" else esc(p)
                       for p in re.split(r"(`[^`\n]*`)", text))
    out = []
    for line in message.split("\n"):
        line = line.lstrip()
        m = _RICH_LABEL.match(line)
        if line.startswith(_RICH_HEAD):
            out.append(bold(inline(line)))
        elif m:
            out.append(bold(esc(m.group(1))) + esc(m.group(2)) + inline(m.group(3)))
        else:
            out.append(inline(line))
    return "\n".join(out)


def _rich_md(message: str, star: str = "**") -> str:
    """Discord / Teams (`**`) and Slack (`*`): the markdown they render."""
    return _rich_render(message, lambda x: x, lambda x: f"`{x}`", lambda x: f"{star}{x}{star}")


def _rich_html(message: str, code_open: str = "<code>", link_base: str = "") -> str:
    """Escaped HTML of a rich message: `code spans` (log values, already
    backtick-free from _plain) become <code>, headings and row labels <b>;
    everything else is text. With link_base, links into jt-glogarch itself (and
    only those) become <a>: a URL written into a log line must never turn into a
    link in an e-mail."""
    out = _rich_render(message, _html.escape, lambda x: f"{code_open}{_html.escape(x)}</code>",
                       lambda x: f"<b>{x}</b>")
    if link_base:
        base = re.escape(_html.escape(link_base))
        out = re.sub(rf"(?m)^({base}/[A-Za-z0-9/?=&;._-]*)$",
                     lambda m: f'<a href="{m.group(1)}">{m.group(1)}</a>', out)
    return out


_E_CODE = '<code style="background:#f0f0f5;padding:1px 5px;border-radius:4px;font-size:13px">'


def _email_rich_html(message: str, link_base: str = "") -> str:
    """A rich message as e-mail HTML (1.39): the "Label：value" rows of a block in a two-column table, so
    every value starts at the same place; a heading line in bold; a link into jt-glogarch as a short
    link ("Open incident #79 in jt-glogarch") instead of the bare address; other lines as paragraphs.
    Values keep the same escaping and code spans as _rich_html; a log-derived URL is never a link."""
    def inline(text: str) -> str:
        return "".join(f"{_E_CODE}{_html.escape(p[1:-1])}</code>" if len(p) > 1 and p[0] == p[-1] == "`"
                       else _html.escape(p) for p in re.split(r"(`[^`\n]*`)", text))
    out, rows = [], []

    def flush():
        if rows:
            out.append('<table style="border-collapse:collapse;margin:2px 0 6px">' + "".join(
                f'<tr><td style="padding:3px 14px 3px 0;vertical-align:top;white-space:nowrap;font-weight:600;color:#444">'
                f'{_html.escape(k)}</td><td style="padding:3px 0;vertical-align:top">{v}</td></tr>' for k, v in rows)
                + "</table>")
            rows.clear()
    for raw in message.split("\n"):
        line = raw.strip()
        if not line:
            flush()
            out.append('<div style="height:10px"></div>')
            continue
        if link_base and line.startswith(link_base + "/") and re.fullmatch(r"[A-Za-z0-9:/?=&._-]+", line):
            flush()
            m = re.search(r"[?&]incident=(\d+)", line)
            text = _t("link_incident", id=m.group(1)) if m else _t("link_open")
            out.append(f'<div style="margin:4px 0 8px"><a href="{_html.escape(line)}" '
                       f'style="color:#6c63ff;font-weight:600;text-decoration:none">{_html.escape(text)} →</a></div>')
            continue
        lm = _RICH_LABEL.match(line)
        if line.startswith(_RICH_HEAD):
            flush()
            out.append(f'<div style="font-size:15px;font-weight:700;margin:6px 0 4px">{inline(line)}</div>')
        elif lm:
            rows.append((lm.group(1), inline(lm.group(3))))
        else:
            flush()
            out.append(f'<div style="margin:2px 0">{inline(line)}</div>')
    flush()
    return "".join(out)


def _telegram_rich(title: str, message: str, ts: str) -> str:
    return f"<b>[jt-glogarch] {_html.escape(title)}</b>\n\n{_rich_html(message)}\n\n<i>{_html.escape(ts)}</i>"


async def _send_telegram(client: httpx.AsyncClient, cfg, message: str, text: str | None = None) -> dict:
    try:
        resp = await client.post(
            f"https://api.telegram.org/bot{cfg.bot_token}/sendMessage",
            json={"chat_id": cfg.chat_id, "text": text if text is not None else _telegram_text(message),
                  "parse_mode": "HTML"},
        )
        resp.raise_for_status()
        return {"channel": "telegram", "success": True}
    except Exception as e:
        return {"channel": "telegram", "success": False, "error": str(e)}


# --- Discord ---

async def _send_discord(client: httpx.AsyncClient, cfg, title: str, message: str, ts: str) -> dict:
    try:
        resp = await client.post(cfg.webhook_url, json={
            "embeds": [{
                "title": f"jt-glogarch: {title}",
                "description": message,
                "footer": {"text": ts},
                "color": 0x6c63ff,
            }]
        })
        resp.raise_for_status()
        return {"channel": "discord", "success": True}
    except Exception as e:
        return {"channel": "discord", "success": False, "error": str(e)}


# --- Slack ---

def _slack_escape(text: str) -> str:
    """Slack's documented escaping for mrkdwn text: & < > only."""
    return text.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


async def _send_slack(client: httpx.AsyncClient, cfg, title: str, message: str, ts: str) -> dict:
    try:
        resp = await client.post(cfg.webhook_url, json={
            "blocks": [
                {"type": "header", "text": {"type": "plain_text", "text": f"jt-glogarch: {title}"}},
                {"type": "section", "text": {"type": "mrkdwn", "text": _slack_escape(message)}},
                {"type": "context", "elements": [{"type": "mrkdwn", "text": ts}]},
            ]
        })
        resp.raise_for_status()
        return {"channel": "slack", "success": True}
    except Exception as e:
        return {"channel": "slack", "success": False, "error": str(e)}


# --- Microsoft Teams ---

async def _send_teams(client: httpx.AsyncClient, cfg, title: str, message: str, ts: str) -> dict:
    try:
        # Adaptive Card format for Teams Workflows webhook
        resp = await client.post(cfg.webhook_url, json={
            "type": "message",
            "attachments": [{
                "contentType": "application/vnd.microsoft.card.adaptive",
                "content": {
                    "$schema": "http://adaptivecards.io/schemas/adaptive-card.json",
                    "type": "AdaptiveCard",
                    "version": "1.4",
                    "body": [
                        {"type": "TextBlock", "text": f"jt-glogarch: {title}", "weight": "Bolder", "size": "Medium"},
                        {"type": "TextBlock", "text": message, "wrap": True},
                        {"type": "TextBlock", "text": ts, "size": "Small", "isSubtle": True},
                    ],
                }
            }]
        })
        resp.raise_for_status()
        return {"channel": "teams", "success": True}
    except Exception as e:
        return {"channel": "teams", "success": False, "error": str(e)}


# --- Nextcloud Talk ---

async def _send_nextcloud_talk(client: httpx.AsyncClient, cfg, message: str) -> dict:
    try:
        url = f"{cfg.server_url.rstrip('/')}/ocs/v2.php/apps/spreed/api/v1/chat/{cfg.token}"
        resp = await client.post(
            url,
            json={"message": message},
            auth=httpx.BasicAuth(cfg.username, cfg.password),
            headers={
                "OCS-APIRequest": "true",
                "Accept": "application/json",
            },
        )
        resp.raise_for_status()
        return {"channel": "nextcloud_talk", "success": True}
    except Exception as e:
        return {"channel": "nextcloud_talk", "success": False, "error": str(e)}


# --- Zulip ---

# Zulip's Markdown has NO backslash escapes (measured 2026-11-22 with its render
# API: `\*x\*` came out as a backslash plus italics) but passes numeric entities
# through, so a character that could start formatting, a mention (`@**all**`), a
# stream link (`#**x**`), an emoji (`:x:`), KaTeX (`$$`) or a link is written as
# its entity. `&` first, so a log line that already holds `&#42;` stays literal.
_ZULIP_ENT = {c: f"&#{ord(c)};" for c in "*_`#[]~$:|\\@<>"}
_ZULIP_STAT = re.compile(r"^(\S[^:：\n]{0,15}?)[ \u3000]*([:：])[ \u3000]*(\S.*)$")


def _zulip_escape(text: str) -> str:
    return "".join(_ZULIP_ENT.get(c, c) for c in text.replace("&", "&amp;"))


def _zulip_content(title: str, message: str, ts: str, rich: bool = False) -> str:
    """Zulip renders Markdown, one line per line. Until 1.35 the body went into a
    code block (for the padded stat labels): a long line then scrolled sideways
    and a rich message showed its backticks.

    Now every line is ordinary text, escaped, so a log line full of `*`, `_` or
    `#` is shown as written and cannot mention anyone or start a block. Rich
    messages keep their `code spans` (log values, backtick-free from _plain).
    Other messages: a padded "Label: value" row becomes **Label**: value, and an
    indented "- item" a list item; leading spaces are dropped (four of them
    would start a code block)."""
    out = []
    for line in message.split("\n"):
        if rich:
            out.append(_rich_render(line, _zulip_escape, lambda x: f"`{x}`", lambda x: f"**{x}**"))
            continue
        bare = line.strip()
        if bare.startswith("- "):
            out.append("- " + _zulip_escape(bare[2:]))
            continue
        m = _ZULIP_STAT.match(bare)
        if m:
            sep = m.group(2) + (" " if m.group(2) == ":" else "")
            out.append(f"**{_zulip_escape(m.group(1).strip())}**{sep}{_zulip_escape(m.group(3))}")
        else:
            out.append(_zulip_escape(bare))
    body = "\n".join(out).strip("\n")
    return f"**[jt-glogarch] {_zulip_escape(title)}**\n{body}\n\n{_zulip_escape(ts)}"


async def _send_zulip(client: httpx.AsyncClient, cfg, title: str, message: str, ts: str,
                      rich: bool = False) -> dict:
    try:
        if not (cfg.server_url and cfg.bot_email and cfg.api_key and cfg.stream):
            raise RuntimeError("Zulip server URL / bot email / API key / stream not set")
        resp = await client.post(
            f"{cfg.server_url.rstrip('/')}/api/v1/messages",
            auth=httpx.BasicAuth(cfg.bot_email, cfg.api_key),
            data={"type": "stream", "to": cfg.stream,
                  "topic": cfg.topic or "jt-glogarch",
                  "content": _zulip_content(title, message, ts, rich)},
        )
        if resp.status_code >= 400:
            # Zulip says what is wrong ("Invalid API key", "Stream 'x' does not
            # exist") — a bare "401" would leave the operator guessing.
            try:
                detail = str(resp.json().get("msg") or "")[:200]
            except ValueError:
                detail = resp.text[:200]
            raise RuntimeError(f"HTTP {resp.status_code}: {detail}" if detail
                               else f"HTTP {resp.status_code}")
        return {"channel": "zulip", "success": True}
    except Exception as e:
        return {"channel": "zulip", "success": False, "error": str(e)}


# --- Standard webhook ---

def webhook_body(title: str, message: str, ts: str) -> bytes:
    """The JSON a webhook receives. Plain text fields: the receiver formats them."""
    import json
    import socket
    return json.dumps({"source": "jt-glogarch", "host": socket.gethostname(), "title": title,
                       "message": message, "time": ts}, ensure_ascii=False, separators=(",", ":")).encode("utf-8")


def webhook_signature(secret: str, stamp: str, body: bytes) -> str:
    """"sha256=" + HMAC-SHA256(secret, "<timestamp>." + body): the timestamp is signed too, so a
    captured request cannot be replayed with a new time."""
    import hashlib
    import hmac
    return "sha256=" + hmac.new(secret.encode("utf-8"), stamp.encode("ascii") + b"." + body, hashlib.sha256).hexdigest()


async def _send_webhook(cfg, title: str, message: str, ts: str) -> dict:
    import time
    from glogarch import __version__
    try:
        if not cfg.webhook_url:
            raise RuntimeError("Webhook URL not set")
        body = webhook_body(title, message, ts)
        headers = {"Content-Type": "application/json; charset=utf-8", "User-Agent": f"jt-glogarch/{__version__}"}
        if cfg.secret:
            stamp = str(int(time.time()))
            headers["X-JT-Timestamp"] = stamp
            headers["X-JT-Signature"] = webhook_signature(cfg.secret, stamp, body)
        async with httpx.AsyncClient(timeout=TIMEOUT, verify=bool(cfg.verify_ssl)) as client:  # nosec B501 - operator's choice per channel
            resp = await client.post(cfg.webhook_url, content=body, headers=headers)
        if resp.status_code >= 400:
            detail = resp.text[:200].strip()
            raise RuntimeError(f"HTTP {resp.status_code}: {detail}" if detail else f"HTTP {resp.status_code}")
        return {"channel": "webhook", "success": True}
    except Exception as e:
        return {"channel": "webhook", "success": False, "error": str(e)}


# --- Email (SMTP) ---

async def _send_email(cfg, title: str, message: str, ts: str, rich: bool = False) -> dict:
    import asyncio
    import smtplib
    from email.mime.text import MIMEText
    from email.mime.multipart import MIMEMultipart

    def _do_send():
        msg = MIMEMultipart("alternative")
        msg["Subject"] = f"{cfg.subject_prefix} {title}"
        msg["From"] = cfg.from_addr
        msg["To"] = ", ".join(cfg.to_addrs)

        text_body = f"{title}\n\n{message}\n\n{ts}"
        # Escaped: messages carry text from logs (an account name tried in a
        # brute force, an IDS signature), and `<url>` placeholders vanished as
        # unknown tags before this.
        if rich:
            body_html = f'<div style="font-size:14px;line-height:1.6">{_email_rich_html(message, _link(""))}</div>'
        else:
            body_html = (f'<pre style="background:#f5f5f5;padding:12px;border-radius:6px;white-space:pre-wrap">'
                         f'{_html.escape(message)}</pre>')
        html_body = f"""<div style="font-family:sans-serif;max-width:640px">
<h2 style="color:#6c63ff">{_html.escape(cfg.subject_prefix)} {_html.escape(title)}</h2>
{body_html}
<p style="color:#888;font-size:12px">{_html.escape(ts)}</p>
</div>"""

        msg.attach(MIMEText(text_body, "plain"))
        msg.attach(MIMEText(html_body, "html"))

        if cfg.smtp_tls:
            server = smtplib.SMTP(cfg.smtp_host, cfg.smtp_port, timeout=15)
            server.ehlo()
            server.starttls()
            server.ehlo()
        else:
            if cfg.smtp_port == 465:
                server = smtplib.SMTP_SSL(cfg.smtp_host, cfg.smtp_port, timeout=15)
            else:
                server = smtplib.SMTP(cfg.smtp_host, cfg.smtp_port, timeout=15)
            server.ehlo()

        try:
            if cfg.smtp_user and cfg.smtp_password:
                server.login(cfg.smtp_user, cfg.smtp_password)
            server.sendmail(cfg.from_addr, cfg.to_addrs, msg.as_string())
        finally:
            server.quit()

    try:
        await asyncio.to_thread(_do_send)
        return {"channel": "email", "success": True}
    except Exception as e:
        return {"channel": "email", "success": False, "error": str(e)}


# --- Notification language ---

_MSG = {
    "en": {
        "export_ok": "✅ Export Complete",
        "export_err": "⚠️ Export Completed with Errors",
        "export_overflow": "⚠️ Export Complete (some records exceeded the API per-query limit)",
        "overflow_counts": "({total} in that millisecond: {kept} kept, {unread} unread)",
        "overflow_note": ("What this means: one single millisecond held more than 10,000 messages, "
                          "and 10,000 is the most Graylog's API can return for one query. At the {n} "
                          "timestamp(s) below, the messages past that limit could not be read.\n"
                          "Everything else in those chunks WAS archived — this run did not fail, and "
                          "these windows will NOT be retried.\n"
                          "To collect the remainder, run an OpenSearch Direct export over the hour "
                          "containing each timestamp below. What is already archived is kept and "
                          "skipped; the missing millisecond is fetched (along with anything else in "
                          "that index not yet archived):"),
        "export_body": ("Exported:   {chunks} chunks\n"
                        "Skipped:    {skipped}\n"
                        "Records:    {records}\n"
                        "Files:      {files}\n"
                        "Original:   {original}\n"
                        "Compressed: {compressed}\n"
                        "Duration:   {duration}\n"
                        "Mode:       {mode}"),
        "import_ok": "✅ Import Complete",
        "import_cancelled": "⏹️ Import Cancelled by User",
        "import_err": "⚠️ Import Completed with Errors",
        "import_body": ("Archives: {archives}\n"
                        "Records:  {records}\n"
                        "Duration: {duration}"),
        "cleanup_ok": "✅ Cleanup Complete",
        "cleanup_body": ("Deleted: {deleted} files\n"
                         "Freed:   {freed}"),
        "verify_ok": "✅ Verification Complete",
        "verify_body": ("Valid:   {valid}\n"
                        "Checked: {total}"),
        "verify_fail": "❌ Verification Failed",
        "corrupted": "Corrupted: {n}",
        "tampered": "🚨 TAMPERED (HMAC mismatch): {n}",
        "missing": "Missing:   {n}",
        "error_title": "❌ {op} Error",
        "errors": "Errors: {n}",
        "sensitive_title": "⚠️ {n} Sensitive Operation(s) Detected",
        "audit_alert_title": "⚠️ Operation Audit Alert",
        "audit_alert_body": ("No audit syslog received for {minutes} minutes.\n"
                             "Graylog is reachable but nginx may have stopped forwarding.\n"
                             "Last received: {last}\n"
                             "Check nginx config and syslog on all Graylog nodes."),
        "disk_low_title": "⚠️ Archive disk retention running low",
        "disk_low_body": ("Only ~{months} month(s) of archive capacity left at the current rate.\n"
                          "Free space: {avail} · growing ~{rate}/month.\n"
                          "Expand the archive disk or lower retention before it fills up."),
        "sec_title": "⚠️ Security incidents: {n}",
        "sec_new": "NEW",
        "sec_escalated": "escalated",
        "sec_ongoing": "still ongoing",
        "sec_head": "{icon} {sev} · {det}",
        "sec_e_peer": "From", "sec_e_account": "Account", "sec_e_signature": "Signature",
        "sec_e_host": "Host", "sec_e_entity": "Entity",
        "sec_c_source": "Reported by", "sec_c_vhost": "Site", "sec_c_uri": "Paths",
        "sec_c_http_response_code": "Responses", "sec_c_user_name": "Accounts",
        "sec_c_source_ip": "Source IPs", "sec_c_destination_ip": "Targets", "sec_c_event_category": "Categories",
        "sec_l_size": "Size", "sec_l_status": "Status", "sec_l_waf": "WAF",
        "sec_waf_all": "all blocked ({b})", "sec_waf_none": "none blocked ({p} let through)",
        "sec_waf_some": "{b} blocked · {p} let through",
        "sec_waf_ordinary": " · {n} of them ordinary requests",
        "sec_l_ai": "AI verdict", "sec_l_summary": "Summary",
        "sec_ai_head": "{icon} {sev} · {det} · #{id}",
        "sec_colon": ": ", "sec_ai_conf": " ({confidence})",
        "sec_external": " (external)", "sec_l_ipam": "Host", "sec_l_person": "Person", "sec_ipam_exposed": " (reachable from the internet: {p})", "sec_person_names": " ({n} names on this site)", "sec_ipam_unreg": "internal address not registered in jt-ipam",
        "sec_footer": "Last {minutes} min of logs on Graylog server {server}\nOpen Security Incidents in jt-glogarch for details.",
        "sec_ai_title": "🤖 AI analysis: {n} incident(s)",
        "sec_ab_title": "⛔ Address blocked automatically", "sec_l_reason": "Reason",
        "sec_ab_head": "{address} is on the block list for {hours} h. A firewall blocks it after its next read.",
        "sec_ab_undo": "Not an attacker? Take it off under Security, tab Block list: it is then not blocked automatically for 30 days.",
        "sec_ai_footer": "Graylog server {server} · Advice from the AI model; verify before acting.",
        "link_incident": "Open incident #{id} in jt-glogarch",
        "link_open": "Open in jt-glogarch",
        "sec_ai_v_malicious": "malicious", "sec_ai_v_suspicious": "suspicious", "sec_ai_v_benign": "benign",
        "sec_ai_v_unclear": "unclear", "sec_ai_c_low": "low confidence", "sec_ai_c_medium": "medium confidence",
        "sec_ai_c_high": "high confidence",
        "sec_dg_title_ok": "✅ Weekly security summary — {server}",
        "sec_dg_title_warn": "⚠️ Weekly security summary — {server}: the analysis did not run properly",
        "sec_dg_period": "Last {days} days, until {until}",
        "sec_dg_off": "Security analysis is turned off: no incidents are being detected.",
        "sec_dg_new": "New incidents: {total} (high {high}, medium {medium}, low {low})",
        "sec_dg_open": "Open now: {total} (high {high})",
        "sec_dg_cases": "Investigations: {open} open, {prog} in progress, {closed} closed this week",
        "sec_dg_top": "Most frequent: {items}",
        "sec_dg_risk": "Highest risk: {items}",
        "sec_dg_ai": "AI verdicts: malicious {malicious}, suspicious {suspicious}, benign {benign}, unclear {unclear}",
        "sec_dg_sup": "Suppressions: {active} active, {hit} matched this week",
        "sec_dg_runs": "Analysis runs: {ok} ok, {partial} partial, {error} failed, {skipped} skipped",
        "sec_dg_attack": "ATT&CK techniques watched: {w} of {t}",
        "sec_dg_sep": ", ", "sec_dg_item": "{name} ({n})",
        "sec_br_title_ok": "☀️ Daily security briefing — {server}",
        "sec_br_title_warn": "⚠️ Daily security briefing — {server}: the analysis did not run properly",
        "sec_br_period": "Last {hours} hours, until {until}",
        "sec_br_new": "New incidents: {total} (high {high}, medium {medium}, low {low})",
        "sec_br_usual": "; the {days} day(s) before averaged {avg} a day",
        "sec_br_top": "Look at these first (highest risk):",
        "sec_br_top_line": "{n}. {entity}{asset}: score {score}{change}, {open} open",
        "sec_br_change": " ({d} in 7 days)",
        "sec_br_why": "    mostly from: {det}{factors}",
        "sec_br_waiting": "Waiting for a decision: {total}",
        "sec_br_wait_line": "#{id} {det}: {entity}{verdict}",
        "sec_br_more": "… and {n} more",
        "sec_br_times": " ({n} incidents)",
        "sec_br_silent": "Stopped sending logs: {total} ({items})",
        "sec_br_nothing": "Nothing new in the last {hours} hours and nothing waiting for a decision.",
        "sec_br_f_external": "external source", "sec_br_f_asset": "important asset", "sec_br_f_ti": "on a threat list",
        "sec_br_f_ai": "AI: {v}", "sec_br_f_age": "older", "sec_br_f_closed": "closed",
        "sec_br_factors": " ({items})", "sec_br_asset": " ({name})",
        "ops_src_title": "⚠️ Graylog rejected values of field {field}",
        "ops_src_body": ("Server {server}: {n} message(s) were not stored: field {field} is typed {ftype} "
                         "in the current index and these values do not fit it."),
        "ops_src_line": "Sent by: {who} ({conf})",
        "ops_src_unknown": "Sender: could not be determined from the messages that did get in",
        "ops_src_value": "Rejected value: {value}",
        "ops_src_setter": "Typed {ftype} by values from: {who}",
        "ops_cap_title": "⚠️ Graylog refused messages from {ip}",
        "ops_cap_body": "Server {server}: the capture agent on {host} found messages that were not stored.",
        "ops_cap_line": "- Sender {ip}, input port {port}: field {field} is typed {ftype}, value {value}",
        "ops_cap_more": "- {n} more",
        "ops_conf_certain": "same value seen", "ops_conf_likely": "likely",
        "ops_perf_title": "⚠️ Graylog bottleneck: {what}",
        "ops_perf_body": "Server {server}: this has lasted since {since}.",
        "ops_perf_do": "What to do: {text}",
        "ops_digest_title": "Graylog write failures on {day}",
        "ops_digest_body": "Server {server}: {n} message(s) were not stored on {day}.",
        "ops_digest_field": "{field} ({ftype}): {n}",
        "ops_digest_kind_field_limit": "Too many fields in the index: {n}",
        "ops_digest_kind_node_unavailable": "OpenSearch node unavailable: {n}",
        "ops_digest_kind_other": "Other errors: {n}",
        "ops_digest_kind_type_change": "Field {field} got two types at once: {n}",
        "ops_digest_kind_too_long": "Value too long in field {field}: {n}",
        "sec_failing_title": "❌ Security analysis is not running",
        "sec_failing_body": ("The last {n} runs on server {server} failed, so no incidents are being detected.\n"
                             "Last error: {error}"),
        "sec_sev_high": "HIGH", "sec_sev_medium": "MEDIUM", "sec_sev_low": "LOW",
        "sec_m_count": "events", "sec_m_card_user_name": "accounts", "sec_m_card_source": "hosts",
        "sec_m_card_source_ip": "sources", "sec_m_card_uri": "paths", "sec_m_card_vhost": "sites",
        "sec_m_card_rule_id": "different rules", "sec_c_rule_description": "Wazuh rules", "sec_c_rule_mitre_id": "ATT&CK techniques",
        "sec_c_data_srcip": "Source IPs in the alert",
        "sec_c_inside_host": "Inside hosts that contacted the same target", "sec_c_inside_program": "Programs that contacted the same target", "sec_c_outside_name": "Name of the target",
        "sec_c_inside_host_other": "Inside hosts that contacted the same target on another port",
        "sec_c_inside_program_other": "Programs that contacted the same target on another port",
        "sec_m_success": "successful logins", "sec_m_min_alert_severity": "IDS severity",
        "sec_det_corr": "Correlation: ",
        "sec_l_corr": "What happened",
        "sec_corr_absent": " (not seen)",
        "sec_det_auth_bruteforce": "Brute force (many failed logins from one source)",
        "sec_det_auth_spray": "Password spraying (one source, many accounts)",
        "sec_det_auth_multi_host": "One source failing logins on many hosts",
        "sec_det_account_multi_host": "One account failing logins on many hosts",
        "sec_det_auth_success_after_fail": "Login failed, then succeeded, from the same address",
        "sec_e_peer_src": "Address",
        "sec_internal": " (internal)",
        "sec_m_fail": "failed logins",
        "sec_l_failed": "Failed for",
        "sec_l_ok": "Succeeded for",
        "sec_l_both": "Account",
        "sec_l_note": "What it means",
        "sec_n_guessed": "{a} failed {n} times in a row and then logged in for the first time at {t}. Ask the owner of the account whether this login was theirs. If not, change the password and end its sessions right away.",
        "sec_n_usual": "{a} failed {n} times in a row and then logged in at {t}. It also logged in from this address in the 3 days before, so a typing mistake or a recently changed password is more likely. Ask the owner of the account to be sure.",
        "sec_n_spray": "Several accounts failed from this address, and {a} logged in after failing, at {t}. If several people share this address (a terminal server, a proxy), this can be ordinary use. Ask the owner of {a} whether this login was theirs.",
        "sec_n_mixed": "{a} both failed and succeeded from this address, and had logged in before it failed 5 times, so this does not look like a guessed password. A common cause is a scheduled job, service or device that still uses an old password. Check the passwords stored on this machine.",
        "sec_n_paired": "{a} failed and succeeded equally often, starting and ending at the same time, so this does not look like a guessed password. One login usually leaves both records here: the host first tries the name as a local account, which fails, then accepts it from the domain. To confirm, check that both records carry the same time.",
        "sec_n_other": "The accounts that failed are not the ones that logged in, so no password looks guessed. A common cause is one user working normally while a job or service on the same machine uses an old password. Check the accounts that failed.",
        "sec_n_unknown": "This address failed to log in and also logged in within the same period. The records do not show clearly which account did which. Open the records and check whether an account that failed got in afterwards.",
        "sec_n_ext": " The address is outside your network, so check this one first.",
        "sec_n_auth_bruteforce": "Many failed logins from one address. Check whether a job, service or device there uses an old password, or whether someone is guessing passwords.",
        "sec_n_auth_spray": "One address failed to log in with many accounts. If several people share the address, this can be ordinary; otherwise someone may be trying one password on many accounts.",
        "sec_n_auth_multi_host": "One address failed to log in to many hosts. Check whether it is a management or monitoring machine with an old password, or a machine that is trying others.",
        "sec_n_account_multi_host": "One account failed to log in to many hosts. A changed password that is still stored somewhere is a common cause; ask the owner of the account.",
        "sec_det_ids_alert_passed": "IDS alert not blocked",
        "sec_det_waf_scanner": "Web scanner (many paths through the WAF)",
        "sec_det_source_silent": "Log source went silent",
        "sec_det_account_new_source": "Account logged in from a new source",
        "sec_m_new_sources": "new source(s)",
        "sec_m_usual_networks": "in network(s) this account uses",
        "sec_det_account_off_hours": "Account logged in at an unusual time",
        "sec_det_account_dormant": "Long unused account logged in",
        "sec_det_account_new_host": "Account logged in to a server it had not used",
        "sec_det_impossible_travel": "Logins from places too far apart",
        "sec_det_new_destination": "Important server connected to a new external network",
        "sec_det_archive_lookback": "Contacted something now on a threat list (archives)",
        "sec_m_off_hours": "logged in at",
        "sec_m_usual_hours": "usual hours",
        "sec_m_active_days": "days of history",
        "sec_m_weekend_logins": "earlier weekend logins",
        "sec_m_idle_days": "days since the last login",
        "sec_m_last_login": "last login",
        "sec_m_new_hosts": "new server(s)",
        "sec_m_known_hosts": "servers it usually uses",
        "sec_m_places": "places",
        "sec_m_distance_km": "km apart",
        "sec_m_speed_kmh": "km/h needed at least",
        "sec_m_new_destinations": "new network(s)",
        "sec_m_known_destinations": "networks it usually uses",
        "sec_m_allowed_contacts": "allowed contact(s)",
        "sec_m_listed_total": "listed address(es), domain(s) or hash(es)",
        "sec_m_listed": "listed",
        "sec_m_last_contact": "last contact (UTC)",
        "sec_det_service_interactive": "Service account logged in interactively",
        "sec_det_account_first_admin": "Account used administrator rights for the first time",
        "sec_det_mass_file_access": "Account opened far more files than usual",
        "sec_det_dns_volume": "Far more DNS queries than usual",
        "sec_det_beaconing": "Regular connections to one outside address",
        "sec_m_every_s": "seconds between connections",
        "sec_m_regular_pct": "% of them regular",
        "sec_det_outbound_volume": "Far more data sent out than usual",
        "sec_det_wazuh_alert": "Wazuh raised a high importance alert",
        "sec_det_multi_attack": "One address attacks in several ways",
        "sec_det_ai_service_probe": "Search for exposed AI services",
        "sec_det_decoy_path": "Somebody asked for a decoy path",
        "sec_det_decoy_used": "A decoy was touched",
        "sec_e_decoy": "Decoy",
        "sec_det_log_prompt_injection": "Log text written as an order to an AI",
        "sec_l_outcome": "How far it got",
        "sec_l_kinds": "Ways of attacking",
        "sec_out_stopped": "Refused",
        "sec_out_no_sign": "No sign of success",
        "sec_out_look": "Needs a look",
        "sec_out_unknown": "Cannot tell",
        "sec_ob_waf_blocked": "the WAF blocked every request",
        "sec_ob_refused": "the website refused the requests (4xx)",
        "sec_ob_redirected": "requests were redirected (3xx)",
        "sec_ob_no_answer": "the website did not answer (502–504)",
        "sec_ob_answered": "the website answered some requests with content (2xx)",
        "sec_ob_server_error": "some requests made the website fail (500)",
        "sec_ob_login": "a login from this address succeeded",
        "sec_ob_no_login": "no login from this address succeeded",
        "sec_ob_firewall": "the firewall refused its connections",
        "sec_ob_no_contact": "no inside host connected to it",
        "sec_ob_contact_back": "an inside host connected to it",
        "sec_ob_reply": "the alert is about the reply to a request from inside",
        "sec_ob_none": "the records that would show it are not there",
        "sec_od_ok_paths": "Answered paths",
        "sec_od_logins": "Successful logins",
        "sec_od_inside": "Inside hosts that connected to it",
        "sec_od_shared_cdn": "This address belongs to a content delivery network: many visitors share it",
        "sec_od_shared_dns": "This address is a public DNS server",
        "sec_k_web": "web scan",
        "sec_k_ai": "search for AI services",
        "sec_k_ids": "IDS alert",
        "sec_k_login": "password guessing",
        "sec_k_access": "suspicious login",
        "sec_k_rule": "rule",
        "sec_ao_blocked": "every attempt was refused",
        "sec_ao_no_sign": "no sign of success",
        "sec_ao_succeeded": "the attack succeeded",
        "sec_ao_unknown": "cannot tell",
        "sec_answered": "got an answer or a login this time",
        "sec_m_login_hosts": "logged in to",
        "sec_m_admin_hosts": "used on",
        "sec_m_last_admin": "last used",
        "sec_m_files_now": "files per hour now",
        "sec_m_files_usual": "files per hour, usually",
        "sec_m_dns_now": "DNS queries per hour now",
        "sec_m_dns_usual": "DNS queries per hour, usually",
        "sec_m_dns_names": "different names",
        "sec_m_out_now": "MB per hour sent out now",
        "sec_m_out_usual": "MB per hour, usually",
        "sec_m_destinations": "mostly to",
        "sec_br_settled": "Closed automatically because they are over: {n}",
        "sec_br_retro": "In the archives: {n} item(s) on a threat list were contacted (checked {t}).",
        "sec_br_hunt": "The AI threat hunt suggests {n} thing(s) to check (Security, tab AI verdicts):",
        "sec_br_blocks": "The AI proposes blocking {n} address(es); a person decides (Security, tab Block list):",
        "sec_m_baseline": "messages in the 24 h before it stopped",
        "sec_det_volume_anomaly": "Unusual message volume",
        "sec_m_rate": "per hour now", "sec_m_usual": "usual per hour at this time",
        "sec_m_ratio": "× the usual",
        "datanode_fallback_title": "⚠️ Data Node unusable — archived via Graylog API",
        "datanode_fallback_body": ("Schedule: {schedule}\nServer: {server}\n"
                                   "The Graylog Data Node could not be used: {problem}\n"
                                   "Tried {attempts} time(s) over {minutes} minute(s).\n"
                                   "This run archived through the Graylog API instead, so nothing was skipped.\n"
                                   "Not reachable: check that the Data Node is running and port 9200 is open to this host. "
                                   "Certificate refused: reconnect Data Node access in Settings → Graylog servers."),
        "offsite_failed_title": "⚠️ Off-site copy of the archives is failing",
        "offsite_failed_body": ("Storage: {where}\nProblem: {problem}\nArchives without a copy: {n}\nSince: {since}\n"
                                "Archiving goes on. The copies are tried again at every check; see Off-site Copies."),
        "drill_failed_title": "🚨 Restore drill failed",
        "drill_failed_body": ("Archive: {name}\nProblem: {problem}\n"
                              "This archive did not come back as it should. See Off-site Copies → Restore Drill."),
        "drill_error_title": "⚠️ Restore drill could not be run",
        "drill_error_body": ("Problem: {problem}\n"
                             "This says nothing about the archives. A scheduled drill is tried again the next day."),
        "datanode_renew_failed_title": "⚠️ Data Node certificate renewal failed",
        "datanode_renew_failed_body": ("Server: {server}\nThe certificate expires {expires} ({days} day(s) left).\n"
                                       "Error: {problem}\n"
                                       "jt-glogarch retries daily; if it keeps failing, reconnect "
                                       "Data Node access in Settings → Graylog servers."),
    },
    "zh-TW": {
        "export_ok": "✅ 匯出成功",
        "export_err": "⚠️ 匯出完成（有錯誤）",
        "export_overflow": "⚠️ 匯出完成（部分記錄超出 API 單次上限）",
        "overflow_counts": "（該毫秒共 {total} 筆：已保留 {kept}，未讀取 {unread}）",
        "overflow_note": ("這是什麼意思：同一毫秒內出現超過 10000 筆記錄，而 Graylog API 單次查詢"
                          "最多只能回傳 10000 筆。以下 {n} 個時間點，超出上限的那些記錄無法讀取。\n"
                          "這些區段的其餘記錄都已完整歸檔——本次匯出並未失敗，這些時段也不會重試。\n"
                          "若要補回未讀取的部分，請以 OpenSearch Direct 模式匯出包含以下時間點的那個小時。"
                          "已歸檔的部分會保留並自動略過，缺少的那一毫秒會被補抓"
                          "（該索引內其他尚未歸檔的資料也會一併歸檔）："),
        "export_body": ("匯出區段：{chunks}\n"
                        "略過區段：{skipped}\n"
                        "記錄數　：{records}\n"
                        "寫入檔案：{files}\n"
                        "原始大小：{original}\n"
                        "壓縮後　：{compressed}\n"
                        "耗時　　：{duration}\n"
                        "模式　　：{mode}"),
        "import_ok": "✅ 匯入成功",
        "import_cancelled": "⏹️ 匯入已由使用者取消",
        "import_err": "⚠️ 匯入完成（有錯誤）",
        "import_body": ("歸檔數：{archives}\n"
                        "記錄數：{records}\n"
                        "耗時　：{duration}"),
        "cleanup_ok": "✅ 清理成功",
        "cleanup_body": ("刪除檔案：{deleted}\n"
                         "釋放空間：{freed}"),
        "verify_ok": "✅ 驗證成功",
        "verify_body": ("通過　：{valid}\n"
                        "總檢查：{total}"),
        "verify_fail": "❌ 驗證失敗",
        "corrupted": "損毀　：{n}",
        "tampered": "🚨 遭竄改（HMAC 不符）：{n}",
        "missing": "遺失　：{n}",
        "error_title": "❌ {op} 失敗",
        "errors": "錯誤：{n}",
        "sensitive_title": "⚠️ 偵測到 {n} 個敏感行為",
        "audit_alert_title": "⚠️ 行為稽核警告",
        "audit_alert_body": ("已超過 {minutes} 分鐘未收到稽核 syslog。\n"
                             "Graylog 可連線但 nginx 可能已停止轉送。\n"
                             "最後收到：{last}\n"
                             "請檢查所有 Graylog 節點的 nginx 設定與 syslog 狀態。"),
        "disk_low_title": "⚠️ 歸檔磁碟可存時間偏低",
        "disk_low_body": ("依目前增長速度，歸檔空間大約只剩 ~{months} 個月。\n"
                          "可用空間：{avail} · 每月約增加 {rate}。\n"
                          "請在空間用盡前擴充歸檔磁碟或調低保留設定。"),
        "sec_title": "⚠️ 資安事件：{n} 件",
        "sec_new": "首次出現",
        "sec_escalated": "等級升高",
        "sec_ongoing": "仍在持續",
        "sec_head": "{icon} {sev}｜{det}",
        "sec_e_peer": "攻擊來源", "sec_e_account": "帳號", "sec_e_signature": "IDS 規則",
        "sec_e_host": "主機", "sec_e_entity": "對象",
        "sec_c_source": "偵測來源", "sec_c_vhost": "網站", "sec_c_uri": "路徑",
        "sec_c_http_response_code": "回應碼", "sec_c_user_name": "帳號",
        "sec_c_source_ip": "來源 IP", "sec_c_destination_ip": "目標", "sec_c_event_category": "類別",
        "sec_l_size": "規模", "sec_l_status": "狀態", "sec_l_waf": "WAF",
        "sec_waf_all": "全部擋下（{b} 筆）", "sec_waf_none": "沒有擋下（{p} 筆都放行）",
        "sec_waf_some": "擋下 {b} 筆 · 放行 {p} 筆",
        "sec_waf_ordinary": " · 其中一般請求 {n} 筆",
        "sec_l_ai": "AI 判定", "sec_l_summary": "摘要",
        "sec_ai_head": "{icon} {sev}｜{det}｜#{id}",
        "sec_colon": "：", "sec_ai_conf": "（{confidence}）",
        "sec_external": "（外部）", "sec_l_ipam": "主機", "sec_l_person": "人員", "sec_ipam_exposed": "（可從網際網路連到：{p}）", "sec_person_names": "（本站共 {n} 個名稱）", "sec_ipam_unreg": "jt-ipam 未登記的內部位址",
        "sec_footer": "Graylog 伺服器 {server} 最近 {minutes} 分鐘的記錄\n詳情請到 jt-glogarch 的「資安事件」頁面查看。",
        "sec_ai_title": "🤖 AI 分析：{n} 件事件",
        "sec_ab_title": "⛔ 已自動封鎖位址", "sec_l_reason": "原因",
        "sec_ab_head": "{address} 已放進封鎖名單 {hours} 小時，防火牆下次讀取名單後開始封鎖。",
        "sec_ab_undo": "不是攻擊者？請到「資安」的「封鎖名單」分頁移出名單，之後 30 天不會再自動封鎖。",
        "sec_ai_footer": "Graylog 伺服器 {server} · AI 模型的建議，採取行動前請先查證。",
        "link_incident": "在 jt-glogarch 開啟事件 #{id}",
        "link_open": "在 jt-glogarch 開啟",
        "sec_ai_v_malicious": "惡意", "sec_ai_v_suspicious": "可疑", "sec_ai_v_benign": "無害",
        "sec_ai_v_unclear": "無法判斷", "sec_ai_c_low": "把握程度低", "sec_ai_c_medium": "把握程度中",
        "sec_ai_c_high": "把握程度高",
        "sec_dg_title_ok": "✅ 每週資安摘要：{server}",
        "sec_dg_title_warn": "⚠️ 每週資安摘要：{server}（分析沒有正常執行）",
        "sec_dg_period": "最近 {days} 天，截至 {until}",
        "sec_dg_off": "資安事件分析已關閉：目前沒有在偵測任何事件。",
        "sec_dg_new": "新增事件：{total} 件（高 {high}、中 {medium}、低 {low}）",
        "sec_dg_open": "目前未處理：{total} 件（高 {high}）",
        "sec_dg_cases": "調查案件：{open} 件未開始、{prog} 件進行中、本週結案 {closed} 件",
        "sec_dg_top": "最常見：{items}",
        "sec_dg_risk": "風險最高：{items}",
        "sec_dg_ai": "AI 判定：惡意 {malicious}、可疑 {suspicious}、無害 {benign}、無法判斷 {unclear}",
        "sec_dg_sup": "抑制規則：{active} 條生效、本週有符合的 {hit} 條",
        "sec_dg_runs": "分析執行：成功 {ok}、部分成功 {partial}、失敗 {error}、略過 {skipped}",
        "sec_dg_attack": "監看中的 ATT&CK 技術：{t} 項中 {w} 項",
        "sec_dg_sep": "、", "sec_dg_item": "{name}（{n}）",
        "sec_br_title_ok": "☀️ 每日資安簡報：{server}",
        "sec_br_title_warn": "⚠️ 每日資安簡報：{server}（分析沒有正常執行）",
        "sec_br_period": "最近 {hours} 小時，截至 {until}",
        "sec_br_new": "新增事件：{total} 件（高 {high}、中 {medium}、低 {low}）",
        "sec_br_usual": "，前 {days} 天平均每天 {avg} 件",
        "sec_br_top": "建議先看（風險最高）：",
        "sec_br_top_line": "{n}. {entity}{asset}：風險 {score}{change}，未結案 {open} 件",
        "sec_br_change": "（7 天內 {d}）",
        "sec_br_why": "　　主要來自：{det}{factors}",
        "sec_br_waiting": "等待確認：{total} 件",
        "sec_br_wait_line": "#{id} {det}：{entity}{verdict}",
        "sec_br_more": "…另有 {n} 件",
        "sec_br_times": "（共 {n} 件）",
        "sec_br_silent": "停止傳送記錄：{total} 台（{items}）",
        "sec_br_nothing": "最近 {hours} 小時沒有新增事件，也沒有等待確認的事件。",
        "sec_br_f_external": "外部來源", "sec_br_f_asset": "重要資產", "sec_br_f_ti": "列於威脅情資",
        "sec_br_f_ai": "AI 判定{v}", "sec_br_f_age": "時間較久", "sec_br_f_closed": "已結案",
        "sec_br_factors": "（{items}）", "sec_br_asset": "（{name}）",
        "ops_src_title": "⚠️ Graylog 拒收欄位 {field} 的值",
        "ops_src_body": ("伺服器 {server}：有 {n} 則訊息沒有寫進去。欄位 {field} 在目前的索引是 {ftype} 型別，"
                         "這些值不符合。"),
        "ops_src_line": "送來的來源：{who}（{conf}）",
        "ops_src_unknown": "送來的來源：從已寫入的訊息判斷不出來",
        "ops_src_value": "被拒收的值：{value}",
        "ops_src_setter": "型別 {ftype} 是由這些來源的值決定：{who}",
        "ops_cap_title": "⚠️ Graylog 拒收了 {ip} 送來的訊息",
        "ops_cap_body": "伺服器 {server}：{host} 上的擷取代理程式找到沒有寫進去的訊息。",
        "ops_cap_line": "- 送出者 {ip}，輸入連接埠 {port}：欄位 {field} 是 {ftype} 型別，值為 {value}",
        "ops_cap_more": "- 另有 {n} 筆",
        "ops_conf_certain": "看到相同的值", "ops_conf_likely": "高度可能",
        "ops_perf_title": "⚠️ Graylog 效能瓶頸：{what}",
        "ops_perf_body": "伺服器 {server}：從 {since} 持續到現在。",
        "ops_perf_do": "建議：{text}",
        "ops_digest_title": "Graylog {day} 的寫入失敗",
        "ops_digest_body": "伺服器 {server}：{day} 共有 {n} 則訊息沒有寫進去。",
        "ops_digest_field": "{field}（{ftype}）：{n} 則",
        "ops_digest_kind_field_limit": "索引欄位數超過上限：{n} 則",
        "ops_digest_kind_node_unavailable": "OpenSearch 節點無法使用：{n} 則",
        "ops_digest_kind_other": "其他錯誤：{n} 則",
        "ops_digest_kind_type_change": "欄位 {field} 同時出現兩種型別：{n} 則",
        "ops_digest_kind_too_long": "欄位 {field} 的值太長：{n} 則",
        "sec_failing_title": "❌ 資安事件分析沒有在運作",
        "sec_failing_body": ("伺服器 {server} 最近 {n} 次分析都失敗，目前沒有在偵測資安事件。\n"
                             "最後的錯誤：{error}"),
        "sec_sev_high": "高", "sec_sev_medium": "中", "sec_sev_low": "低",
        "sec_m_count": "筆", "sec_m_card_user_name": "個帳號", "sec_m_card_source": "台主機",
        "sec_m_card_source_ip": "個來源", "sec_m_card_uri": "個路徑", "sec_m_card_vhost": "個網站",
        "sec_m_card_rule_id": "條不同規則", "sec_c_rule_description": "Wazuh 規則", "sec_c_rule_mitre_id": "ATT&CK 技術",
        "sec_c_data_srcip": "告警中的來源 IP",
        "sec_c_inside_host": "連到同一目標的內部主機", "sec_c_inside_program": "連到同一目標的程式", "sec_c_outside_name": "目標名稱",
        "sec_c_inside_host_other": "連到同一目標其他連接埠的內部主機",
        "sec_c_inside_program_other": "連到同一目標其他連接埠的程式",
        "sec_m_success": "次登入成功", "sec_m_min_alert_severity": "IDS 嚴重度",
        "sec_det_corr": "關聯規則：",
        "sec_l_corr": "經過",
        "sec_corr_absent": "（沒有發生）",
        "sec_det_auth_bruteforce": "暴力破解（同一來源大量登入失敗）",
        "sec_det_auth_spray": "密碼噴灑（同一來源嘗試多個帳號）",
        "sec_det_auth_multi_host": "同一來源在多台主機登入失敗",
        "sec_det_account_multi_host": "同一帳號在多台主機登入失敗",
        "sec_det_auth_success_after_fail": "同一來源登入失敗後又登入成功",
        "sec_e_peer_src": "來源位址",
        "sec_internal": "（內部）",
        "sec_m_fail": "次登入失敗",
        "sec_l_failed": "登入失敗的帳號",
        "sec_l_ok": "登入成功的帳號",
        "sec_l_both": "帳號",
        "sec_l_note": "說明",
        "sec_n_guessed": "{a} 連續失敗 {n} 次後，於 {t} 第一次登入成功。請向帳號使用者確認這次登入是否為本人；若不是，請立即更改密碼並中斷現有連線。",
        "sec_n_usual": "{a} 連續失敗 {n} 次後，於 {t} 登入成功。這個帳號在先前 3 天也曾從同一位址登入成功，較可能是輸入錯誤或剛換過密碼。請向帳號使用者確認。",
        "sec_n_spray": "這個位址有多個帳號登入失敗，其中 {a} 失敗後於 {t} 登入成功。如果這個位址由多人共用（例如終端機伺服器、代理伺服器），可能是一般使用。請向 {a} 的使用者確認這次登入是否為本人。",
        "sec_n_mixed": "{a} 從這個位址有失敗也有成功，而且在累積 5 次失敗之前就已登入成功，不像是密碼被猜中。常見的原因是排程、服務或裝置仍在使用舊密碼，請檢查這台主機上儲存的帳號密碼。",
        "sec_n_paired": "{a} 的失敗與成功次數相同，開始與結束的時間也相同，不像是密碼被猜中。多半是同一次登入留下兩筆記錄：主機先當成本機帳號檢查而失敗，再由網域驗證通過。要確認時，請看兩筆記錄的時間是否相同。",
        "sec_n_other": "登入失敗與登入成功的不是同一個帳號，看不出有密碼被猜中。常見的原因是使用者正常工作，而同一台主機上的排程或服務使用舊密碼。請檢查登入失敗的帳號。",
        "sec_n_unknown": "這個位址在同一段時間內有登入失敗，也有登入成功，但記錄看不出各是哪個帳號。請開啟記錄，確認失敗的帳號之後是否登入成功。",
        "sec_n_ext": "來源是外部位址，請優先確認。",
        "sec_n_auth_bruteforce": "同一個位址有大量登入失敗。請確認是那裡的排程、服務或裝置使用舊密碼，還是有人在猜密碼。",
        "sec_n_auth_spray": "同一個位址用多個帳號登入失敗。如果這個位址由多人共用，可能是一般使用；否則可能有人拿同一組密碼嘗試多個帳號。",
        "sec_n_auth_multi_host": "同一個位址在多台主機登入失敗。請確認它是使用舊密碼的管理或監控主機，還是正在嘗試登入其他主機。",
        "sec_n_account_multi_host": "同一個帳號在多台主機登入失敗。常見的原因是密碼已更改，但某處仍儲存舊密碼。請向帳號使用者確認。",
        "sec_det_ids_alert_passed": "IDS 告警未被阻擋",
        "sec_det_waf_scanner": "網站掃描（經 WAF 嘗試大量路徑）",
        "sec_det_source_silent": "記錄來源停止傳送",
        "sec_det_account_new_source": "帳號從新的來源登入",
        "sec_m_new_sources": "新來源",
        "sec_m_usual_networks": "所屬網段此帳號曾使用",
        "sec_det_account_off_hours": "帳號在平常不會登入的時間登入",
        "sec_det_account_dormant": "久未使用的帳號登入",
        "sec_det_account_new_host": "帳號登入沒用過的主機",
        "sec_det_impossible_travel": "短時間內從相距太遠的地點登入",
        "sec_det_new_destination": "重要主機連到新的外部網段",
        "sec_det_archive_lookback": "曾接觸現已列入威脅清單的項目（歸檔）",
        "sec_m_off_hours": "登入時間",
        "sec_m_usual_hours": "平常時段",
        "sec_m_active_days": "天有登入記錄",
        "sec_m_weekend_logins": "次週末登入（過去）",
        "sec_m_idle_days": "天沒登入",
        "sec_m_last_login": "上次登入",
        "sec_m_new_hosts": "沒用過的主機",
        "sec_m_known_hosts": "台平常使用的主機",
        "sec_m_places": "地點",
        "sec_m_distance_km": "公里（相距）",
        "sec_m_speed_kmh": "公里/小時（至少需要的速度）",
        "sec_m_new_destinations": "新網段",
        "sec_m_known_destinations": "個平常連線的網段",
        "sec_m_allowed_contacts": "次放行的連線",
        "sec_m_listed_total": "個清單上的位址、網域或雜湊值",
        "sec_m_listed": "清單上的項目",
        "sec_m_last_contact": "最近一次連線（UTC）",
        "sec_det_service_interactive": "服務帳號出現互動式登入",
        "sec_det_account_first_admin": "帳號首次使用管理權限",
        "sec_det_mass_file_access": "帳號存取的檔案數異常增加",
        "sec_det_dns_volume": "DNS 查詢量異常增加",
        "sec_det_beaconing": "定時連到同一個外部位址",
        "sec_m_every_s": "秒連一次",
        "sec_m_regular_pct": "% 的間隔規律",
        "sec_det_outbound_volume": "對外傳輸量異常增加",
        "sec_det_wazuh_alert": "Wazuh 發出高重要度告警",
        "sec_det_multi_attack": "同一來源以多種手法攻擊",
        "sec_det_ai_service_probe": "探測對外開放的 AI 服務",
        "sec_det_decoy_path": "有人要求誘餌路徑",
        "sec_det_decoy_used": "誘餌被碰觸",
        "sec_e_decoy": "誘餌",
        "sec_det_log_prompt_injection": "記錄中出現對 AI 下指令的文字",
        "sec_l_outcome": "攻擊結果",
        "sec_l_kinds": "攻擊手法",
        "sec_out_stopped": "已擋下",
        "sec_out_no_sign": "未見成功跡象",
        "sec_out_look": "需要查看",
        "sec_out_unknown": "無法判斷",
        "sec_ob_waf_blocked": "WAF 擋下所有請求",
        "sec_ob_refused": "網站拒絕請求（4xx）",
        "sec_ob_redirected": "請求被轉址（3xx）",
        "sec_ob_no_answer": "網站沒有回應（502–504）",
        "sec_ob_answered": "網站以內容回應了部分請求（2xx）",
        "sec_ob_server_error": "部分請求造成網站發生錯誤（500）",
        "sec_ob_login": "有帳號從這個位址登入成功",
        "sec_ob_no_login": "沒有帳號從這個位址登入成功",
        "sec_ob_firewall": "防火牆擋下它的連線",
        "sec_ob_no_contact": "沒有內部主機連向它",
        "sec_ob_contact_back": "有內部主機連向它",
        "sec_ob_reply": "這是內部查詢所得到的回應，不是對方主動連入",
        "sec_ob_none": "缺少可以判斷的記錄",
        "sec_od_ok_paths": "有回應的路徑",
        "sec_od_logins": "登入成功的帳號",
        "sec_od_inside": "連向它的內部主機",
        "sec_od_shared_cdn": "這個位址屬於內容傳遞網路（CDN），由許多訪客共用",
        "sec_od_shared_dns": "這個位址是公用 DNS 伺服器",
        "sec_k_web": "網站掃描",
        "sec_k_ai": "探測 AI 服務",
        "sec_k_ids": "IDS 警示",
        "sec_k_login": "猜測密碼",
        "sec_k_access": "可疑登入",
        "sec_k_rule": "規則",
        "sec_ao_blocked": "所有嘗試都被擋下",
        "sec_ao_no_sign": "未見成功跡象",
        "sec_ao_succeeded": "攻擊成功",
        "sec_ao_unknown": "無法判斷",
        "sec_answered": "這次有得到回應或登入成功",
        "sec_m_login_hosts": "登入的主機",
        "sec_m_admin_hosts": "使用的主機",
        "sec_m_last_admin": "上次使用",
        "sec_m_files_now": "個檔案/小時（目前）",
        "sec_m_files_usual": "個檔案/小時（平常）",
        "sec_m_dns_now": "次 DNS 查詢/小時（目前）",
        "sec_m_dns_usual": "次 DNS 查詢/小時（平常）",
        "sec_m_dns_names": "個不同名稱",
        "sec_m_out_now": "MB/小時送往外部（目前）",
        "sec_m_out_usual": "MB/小時（平常）",
        "sec_m_destinations": "主要目的",
        "sec_br_settled": "已結束並自動結案：{n} 件",
        "sec_br_retro": "歸檔比對：曾接觸 {n} 個威脅清單上的項目（{t} 比對）。",
        "sec_br_hunt": "AI 威脅獵捕建議查看 {n} 項（資安事件頁的「AI 研判」頁籤）：",
        "sec_br_blocks": "AI 建議封鎖 {n} 個位址，等待人員決定（資安事件頁的「封鎖清單」頁籤）：",
        "sec_m_baseline": "筆（停止前 24 小時）",
        "sec_det_volume_anomaly": "記錄量異常",
        "sec_m_rate": "筆/小時（目前）", "sec_m_usual": "筆/小時（平常）",
        "sec_m_ratio": "倍",
        "datanode_fallback_title": "⚠️ Data Node 無法使用，已改用 Graylog API 歸檔",
        "datanode_fallback_body": ("排程：{schedule}\n伺服器：{server}\n"
                                   "無法使用 Graylog Data Node：{problem}\n"
                                   "共試了 {attempts} 次，等了 {minutes} 分鐘。\n"
                                   "本次已改用 Graylog API 歸檔，沒有略過任何資料。\n"
                                   "連不上：請確認 Data Node 正在執行，且本機連得到它的 9200 埠。"
                                   "憑證被拒：請到「設定 → Graylog 伺服器」重新連接 Data Node。"),
        "offsite_failed_title": "⚠️ 歸檔的異地副本複製失敗",
        "offsite_failed_body": ("儲存位置：{where}\n問題：{problem}\n還沒有副本的歸檔：{n} 份\n開始時間：{since}\n"
                                "歸檔作業照常執行，每次檢查都會再試一次。詳情請看「異地副本」頁面。"),
        "drill_failed_title": "🚨 還原演練未通過",
        "drill_failed_body": ("歸檔：{name}\n問題：{problem}\n"
                              "這份歸檔還原後與原本不符。詳情請看「異地副本 → 還原演練」。"),
        "drill_error_title": "⚠️ 還原演練無法執行",
        "drill_error_body": ("問題：{problem}\n"
                             "這不代表歸檔有問題。排程的演練隔天會再試一次。"),
        "datanode_renew_failed_title": "⚠️ Data Node 憑證更新失敗",
        "datanode_renew_failed_body": ("伺服器：{server}\n憑證到期：{expires}（剩 {days} 天）。\n"
                                       "錯誤：{problem}\n"
                                       "jt-glogarch 每天會再試一次；若持續失敗，請到「設定 → Graylog 伺服器」重新連接 Data Node。"),
    },
    "ja": {
        "export_ok": "✅ エクスポート完了",
        "export_err": "⚠️ エクスポート完了（エラーあり）",
        "export_overflow": "⚠️ エクスポート完了（一部のレコードが API の 1 回あたりの上限を超えました）",
        "overflow_counts": "（このミリ秒の合計 {total} 件：保存 {kept} 件、未読 {unread} 件）",
        "overflow_note": ("これは何を意味するか：1 ミリ秒の中に 10,000 件を超えるメッセージがありましたが、"
                          "Graylog API が 1 回のクエリで返せるのは最大 10,000 件です。以下の {n} 件の"
                          "タイムスタンプでは、上限を超えた分のメッセージを読み取れませんでした。\n"
                          "それらの区間のその他のレコードはすべてアーカイブ済みです。今回の実行は失敗ではなく、"
                          "これらの時間帯は再試行されません。\n"
                          "残りを取得するには、以下の各タイムスタンプを含む 1 時間を対象に、OpenSearch 直接モードで"
                          "エクスポートしてください。アーカイブ済みの部分は保持されてスキップされ、欠けている"
                          "ミリ秒が取得されます（そのインデックス内でまだアーカイブされていない他のデータも"
                          "あわせてアーカイブされます）："),
        "export_body": ("エクスポート区間：{chunks}\n"
                        "スキップ区間　　：{skipped}\n"
                        "レコード数　　　：{records}\n"
                        "書き込みファイル：{files}\n"
                        "元のサイズ　　　：{original}\n"
                        "圧縮後　　　　　：{compressed}\n"
                        "所要時間　　　　：{duration}\n"
                        "モード　　　　　：{mode}"),
        "import_ok": "✅ インポート完了",
        "import_cancelled": "⏹️ インポートはユーザーによりキャンセルされました",
        "import_err": "⚠️ インポート完了（エラーあり）",
        "import_body": ("アーカイブ数：{archives}\n"
                        "レコード数　：{records}\n"
                        "所要時間　　：{duration}"),
        "cleanup_ok": "✅ クリーンアップ完了",
        "cleanup_body": ("削除ファイル数：{deleted}\n"
                         "解放容量　　　：{freed}"),
        "verify_ok": "✅ 検証完了",
        "verify_body": ("正常　　：{valid}\n"
                        "検査総数：{total}"),
        "verify_fail": "❌ 検証失敗",
        "corrupted": "破損：{n}",
        "tampered": "🚨 改ざん検出（HMAC 不一致）：{n}",
        "missing": "欠落：{n}",
        "error_title": "❌ {op} エラー",
        "errors": "エラー：{n}",
        "sensitive_title": "⚠️ 重要操作を {n} 件検出しました",
        "audit_alert_title": "⚠️ 操作監査アラート",
        "audit_alert_body": ("監査 syslog を {minutes} 分間受信していません。\n"
                             "Graylog には接続できますが、nginx の転送が停止している可能性があります。\n"
                             "最終受信：{last}\n"
                             "すべての Graylog ノードの nginx 設定と syslog を確認してください。"),
        "disk_low_title": "⚠️ アーカイブディスクの残り保存期間が少なくなっています",
        "disk_low_body": ("現在のペースでは、アーカイブ容量は残り約 {months} か月分です。\n"
                          "空き容量：{avail} · 毎月約 {rate} 増加。\n"
                          "容量が尽きる前に、アーカイブディスクを拡張するか保持期間を短くしてください。"),
        "sec_title": "⚠️ セキュリティインシデント：{n} 件",
        "sec_new": "初検出",
        "sec_escalated": "重大度上昇",
        "sec_ongoing": "継続中",
        "sec_head": "{icon} {sev}｜{det}",
        "sec_e_peer": "攻撃元", "sec_e_account": "アカウント", "sec_e_signature": "IDS ルール",
        "sec_e_host": "ホスト", "sec_e_entity": "対象",
        "sec_c_source": "検知元", "sec_c_vhost": "サイト", "sec_c_uri": "パス",
        "sec_c_http_response_code": "応答コード", "sec_c_user_name": "アカウント",
        "sec_c_source_ip": "送信元 IP", "sec_c_destination_ip": "宛先", "sec_c_event_category": "カテゴリ",
        "sec_l_size": "規模", "sec_l_status": "状態", "sec_l_waf": "WAF",
        "sec_waf_all": "すべてブロック（{b} 件）", "sec_waf_none": "ブロックなし（{p} 件すべて通過）",
        "sec_waf_some": "ブロック {b} 件 · 通過 {p} 件",
        "sec_waf_ordinary": " · うち通常のリクエスト {n} 件",
        "sec_l_ai": "AI 判定", "sec_l_summary": "要約",
        "sec_ai_head": "{icon} {sev}｜{det}｜#{id}",
        "sec_colon": "：", "sec_ai_conf": "（{confidence}）",
        "sec_external": "（外部）", "sec_l_ipam": "ホスト", "sec_l_person": "人物", "sec_ipam_exposed": "（インターネットから到達可能：{p}）", "sec_person_names": "（このサイトで {n} 個の名前）", "sec_ipam_unreg": "jt-ipam に未登録の内部アドレス",
        "sec_footer": "Graylog サーバー {server} の直近 {minutes} 分のログ\n詳細は jt-glogarch の「セキュリティインシデント」ページを確認してください。",
        "sec_ai_title": "🤖 AI 分析：{n} 件のインシデント",
        "sec_ab_title": "⛔ アドレスを自動でブロックしました", "sec_l_reason": "理由",
        "sec_ab_head": "{address} を {hours} 時間ブロックリストに追加しました。ファイアウォールが次に読み取った後にブロックされます。",
        "sec_ab_undo": "攻撃者ではない場合は、「セキュリティ」の「ブロックリスト」タブでリストから外してください。その後 30 日間は自動でブロックされません。",
        "sec_ai_footer": "Graylog サーバー {server} · AI モデルの助言です。対応する前に確認してください。",
        "link_incident": "jt-glogarch でインシデント #{id} を開く",
        "link_open": "jt-glogarch で開く",
        "sec_ai_v_malicious": "悪意あり", "sec_ai_v_suspicious": "不審", "sec_ai_v_benign": "無害",
        "sec_ai_v_unclear": "判断できません", "sec_ai_c_low": "確信度 低", "sec_ai_c_medium": "確信度 中",
        "sec_ai_c_high": "確信度 高",
        "sec_dg_title_ok": "✅ 週次セキュリティサマリー：{server}",
        "sec_dg_title_warn": "⚠️ 週次セキュリティサマリー：{server}（分析が正常に実行されていません）",
        "sec_dg_period": "直近 {days} 日間（{until} まで）",
        "sec_dg_off": "セキュリティ分析は無効です。インシデントは検出されていません。",
        "sec_dg_new": "新規インシデント：{total} 件（高 {high}、中 {medium}、低 {low}）",
        "sec_dg_open": "現在未対応：{total} 件（高 {high}）",
        "sec_dg_cases": "調査ケース：未着手 {open} 件、対応中 {prog} 件、今週クローズ {closed} 件",
        "sec_dg_top": "多い検出：{items}",
        "sec_dg_risk": "リスクが高い対象：{items}",
        "sec_dg_ai": "AI の判定：悪意あり {malicious}、疑わしい {suspicious}、無害 {benign}、判断不能 {unclear}",
        "sec_dg_sup": "抑制ルール：有効 {active} 件、今週一致 {hit} 件",
        "sec_dg_runs": "分析の実行：成功 {ok}、一部成功 {partial}、失敗 {error}、スキップ {skipped}",
        "sec_dg_attack": "監視中の ATT&CK 手法：{t} 件中 {w} 件",
        "sec_dg_sep": "、", "sec_dg_item": "{name}（{n}）",
        "sec_br_title_ok": "☀️ 日次セキュリティブリーフィング：{server}",
        "sec_br_title_warn": "⚠️ 日次セキュリティブリーフィング：{server}（分析が正常に実行されていません）",
        "sec_br_period": "直近 {hours} 時間（{until} まで）",
        "sec_br_new": "新規インシデント：{total} 件（高 {high}、中 {medium}、低 {low}）",
        "sec_br_usual": "、その前の {days} 日間は 1 日平均 {avg} 件",
        "sec_br_top": "先に確認する対象（リスクが高い順）：",
        "sec_br_top_line": "{n}. {entity}{asset}：スコア {score}{change}、未対応 {open} 件",
        "sec_br_change": "（7 日間で {d}）",
        "sec_br_why": "　　主な要因：{det}{factors}",
        "sec_br_waiting": "確認待ち：{total} 件",
        "sec_br_wait_line": "#{id} {det}：{entity}{verdict}",
        "sec_br_more": "…ほか {n} 件",
        "sec_br_times": "（計 {n} 件）",
        "sec_br_silent": "ログの送信が止まったホスト：{total} 台（{items}）",
        "sec_br_nothing": "直近 {hours} 時間に新規インシデントはなく、確認待ちもありません。",
        "sec_br_f_external": "外部の送信元", "sec_br_f_asset": "重要な資産", "sec_br_f_ti": "脅威リストに掲載",
        "sec_br_f_ai": "AI の判定：{v}", "sec_br_f_age": "時間が経過", "sec_br_f_closed": "クローズ済み",
        "sec_br_factors": "（{items}）", "sec_br_asset": "（{name}）",
        "ops_src_title": "⚠️ Graylog がフィールド {field} の値を拒否しました",
        "ops_src_body": ("サーバー {server}：{n} 件のメッセージが保存されませんでした。フィールド {field} は現在のインデックスで "
                         "{ftype} 型のため、これらの値は入りません。"),
        "ops_src_line": "送信元：{who}（{conf}）",
        "ops_src_unknown": "送信元：保存されたメッセージからは特定できません",
        "ops_src_value": "拒否された値：{value}",
        "ops_src_setter": "{ftype} 型を決めた値の送信元：{who}",
        "ops_cap_title": "⚠️ Graylog が {ip} からのメッセージを拒否しました",
        "ops_cap_body": "サーバー {server}：{host} のキャプチャーエージェントが、保存されなかったメッセージを見つけました。",
        "ops_cap_line": "- 送信元 {ip}、入力ポート {port}：フィールド {field} は {ftype} 型、値は {value}",
        "ops_cap_more": "- ほか {n} 件",
        "ops_conf_certain": "同じ値を確認", "ops_conf_likely": "可能性が高い",
        "ops_perf_title": "⚠️ Graylog のボトルネック：{what}",
        "ops_perf_body": "サーバー {server}：{since} から続いています。",
        "ops_perf_do": "推奨事項：{text}",
        "ops_digest_title": "Graylog {day} の書き込み失敗",
        "ops_digest_body": "サーバー {server}：{day} に {n} 件のメッセージが保存されませんでした。",
        "ops_digest_field": "{field}（{ftype}）：{n} 件",
        "ops_digest_kind_field_limit": "インデックスのフィールド数が上限超過：{n} 件",
        "ops_digest_kind_node_unavailable": "OpenSearch ノード利用不可：{n} 件",
        "ops_digest_kind_other": "その他のエラー：{n} 件",
        "ops_digest_kind_type_change": "フィールド {field} に同時に 2 種類の型：{n} 件",
        "ops_digest_kind_too_long": "フィールド {field} の値が長すぎます：{n} 件",
        "sec_failing_title": "❌ セキュリティ分析が動作していません",
        "sec_failing_body": ("サーバー {server} の直近 {n} 回の分析がすべて失敗したため、インシデントを検出できていません。\n"
                             "最後のエラー：{error}"),
        "sec_sev_high": "高", "sec_sev_medium": "中", "sec_sev_low": "低",
        "sec_m_count": "件", "sec_m_card_user_name": "アカウント", "sec_m_card_source": "ホスト",
        "sec_m_card_source_ip": "送信元", "sec_m_card_uri": "パス", "sec_m_card_vhost": "サイト",
        "sec_m_card_rule_id": "種類のルール", "sec_c_rule_description": "Wazuh ルール", "sec_c_rule_mitre_id": "ATT&CK テクニック",
        "sec_c_data_srcip": "アラート内の送信元 IP",
        "sec_c_inside_host": "同じ宛先に接続した内部ホスト", "sec_c_inside_program": "同じ宛先に接続したプログラム", "sec_c_outside_name": "宛先の名前",
        "sec_c_inside_host_other": "同じ宛先の別ポートに接続した内部ホスト",
        "sec_c_inside_program_other": "同じ宛先の別ポートに接続したプログラム",
        "sec_m_success": "回ログイン成功", "sec_m_min_alert_severity": "IDS 重大度",
        "sec_det_corr": "相関ルール：",
        "sec_l_corr": "経過",
        "sec_corr_absent": "（発生なし）",
        "sec_det_auth_bruteforce": "ブルートフォース（同一送信元からの大量のログイン失敗）",
        "sec_det_auth_spray": "パスワードスプレー（同一送信元が多数のアカウントを試行）",
        "sec_det_auth_multi_host": "同一送信元が多数のホストでログイン失敗",
        "sec_det_account_multi_host": "同一アカウントが多数のホストでログイン失敗",
        "sec_det_auth_success_after_fail": "同じ送信元でログイン失敗の後に成功",
        "sec_e_peer_src": "送信元アドレス",
        "sec_internal": "（内部）",
        "sec_m_fail": "回ログイン失敗",
        "sec_l_failed": "ログインに失敗したアカウント",
        "sec_l_ok": "ログインに成功したアカウント",
        "sec_l_both": "アカウント",
        "sec_l_note": "説明",
        "sec_n_guessed": "{a} は {n} 回続けて失敗した後、{t} に初めてログインに成功しました。このログインが本人のものか、アカウントの利用者に確認してください。本人でない場合は、すぐにパスワードを変更し、接続中のセッションを切断してください。",
        "sec_n_usual": "{a} は {n} 回続けて失敗した後、{t} にログインに成功しました。直前の 3 日間にも同じアドレスからログインに成功しているため、入力ミスやパスワード変更直後の可能性が高いと考えられます。アカウントの利用者に確認してください。",
        "sec_n_spray": "このアドレスから複数のアカウントがログインに失敗し、そのうち {a} は失敗の後、{t} にログインに成功しました。複数の人が共有するアドレス（ターミナルサーバー、プロキシなど）であれば、通常の利用の可能性があります。このログインが本人のものか、{a} の利用者に確認してください。",
        "sec_n_mixed": "{a} はこのアドレスから失敗と成功の両方があり、失敗が 5 回に達する前にログインに成功しているため、パスワードを推測されたようには見えません。よくある原因は、古いパスワードを使い続けているスケジュール、サービス、機器です。このマシンに保存されているパスワードを確認してください。",
        "sec_n_paired": "{a} は失敗と成功の回数が同じで、始まりと終わりの時刻も同じため、パスワードを推測されたようには見えません。多くは 1 回のログインが 2 件の記録を残したものです。ホストがまずローカルアカウントとして確認して失敗し、続いてドメインの認証で成功しています。確かめるには、2 件の記録の時刻が同じかどうかを見てください。",
        "sec_n_other": "失敗したアカウントと成功したアカウントは別のもので、パスワードを推測された様子は見られません。よくある原因は、利用者が通常どおり作業している一方で、同じマシンのスケジュールやサービスが古いパスワードを使っている場合です。失敗したアカウントを確認してください。",
        "sec_n_unknown": "このアドレスは同じ期間にログインの失敗と成功の両方がありますが、どのアカウントによるものか記録からははっきりしません。記録を開き、失敗したアカウントがその後ログインに成功していないか確認してください。",
        "sec_n_ext": "送信元は外部アドレスのため、優先して確認してください。",
        "sec_n_auth_bruteforce": "一つのアドレスから大量のログイン失敗があります。そこのスケジュール、サービス、機器が古いパスワードを使っているのか、誰かがパスワードを推測しているのかを確認してください。",
        "sec_n_auth_spray": "一つのアドレスから多数のアカウントでログインに失敗しています。複数の人が共有するアドレスなら通常の利用の可能性があります。そうでない場合は、誰かが同じパスワードを多数のアカウントで試している可能性があります。",
        "sec_n_auth_multi_host": "一つのアドレスから多数のホストへのログインに失敗しています。古いパスワードを使っている管理用・監視用のマシンなのか、ほかのホストへの侵入を試みているのかを確認してください。",
        "sec_n_account_multi_host": "一つのアカウントが多数のホストでログインに失敗しています。よくある原因は、パスワード変更後も古いパスワードがどこかに保存されていることです。アカウントの利用者に確認してください。",
        "sec_det_ids_alert_passed": "ブロックされなかった IDS アラート",
        "sec_det_waf_scanner": "Web スキャン（WAF 経由で多数のパスを試行）",
        "sec_det_source_silent": "ログ送信元の送信停止",
        "sec_det_account_new_source": "アカウントが新しい送信元からログイン",
        "sec_m_new_sources": "新しい送信元",
        "sec_m_usual_networks": "このアカウントが使用中のネットワーク",
        "sec_det_account_off_hours": "アカウントが通常と異なる時間にログイン",
        "sec_det_account_dormant": "長期間使われていないアカウントがログイン",
        "sec_det_account_new_host": "アカウントが使ったことのないサーバーにログイン",
        "sec_det_impossible_travel": "短時間に離れすぎた場所からログイン",
        "sec_det_new_destination": "重要なサーバーが新しい外部ネットワークに接続",
        "sec_det_archive_lookback": "現在脅威リストにある項目との接触（アーカイブ）",
        "sec_m_off_hours": "ログイン時刻",
        "sec_m_usual_hours": "通常の時間帯",
        "sec_m_active_days": "日分の履歴",
        "sec_m_weekend_logins": "回（過去の週末ログイン）",
        "sec_m_idle_days": "日間ログインなし",
        "sec_m_last_login": "前回のログイン",
        "sec_m_new_hosts": "新しいサーバー",
        "sec_m_known_hosts": "台の通常利用サーバー",
        "sec_m_places": "場所",
        "sec_m_distance_km": "km（距離）",
        "sec_m_speed_kmh": "km/h（最低限必要な速度）",
        "sec_m_new_destinations": "新しいネットワーク",
        "sec_m_known_destinations": "件の通常接続先ネットワーク",
        "sec_m_allowed_contacts": "件の許可された接続",
        "sec_m_listed_total": "件のリスト掲載アドレス、ドメイン、ハッシュ",
        "sec_m_listed": "リスト掲載項目",
        "sec_m_last_contact": "最後の接続（UTC）",
        "sec_det_service_interactive": "サービスアカウントが対話型でログイン",
        "sec_det_account_first_admin": "アカウントが初めて管理者権限を使用",
        "sec_det_mass_file_access": "アカウントのファイルアクセス数が急増",
        "sec_det_dns_volume": "DNS クエリ数が急増",
        "sec_det_beaconing": "同じ外部アドレスへの定期的な接続",
        "sec_m_every_s": "秒ごとに接続",
        "sec_m_regular_pct": "% の間隔が規則的",
        "sec_det_outbound_volume": "外部への送信量が急増",
        "sec_det_wazuh_alert": "Wazuh が重要度の高いアラートを検知",
        "sec_det_multi_attack": "同じ送信元が複数の手口で攻撃",
        "sec_det_ai_service_probe": "公開された AI サービスの探索",
        "sec_det_decoy_path": "おとりのパスへの要求",
        "sec_det_decoy_used": "おとりへの接触",
        "sec_e_decoy": "おとり",
        "sec_det_log_prompt_injection": "AI への命令として書かれたログの文字列",
        "sec_l_outcome": "攻撃の結果",
        "sec_l_kinds": "攻撃の手口",
        "sec_out_stopped": "ブロック済み",
        "sec_out_no_sign": "成功の形跡なし",
        "sec_out_look": "要確認",
        "sec_out_unknown": "判断できません",
        "sec_ob_waf_blocked": "WAF がすべてのリクエストをブロック",
        "sec_ob_refused": "サイトがリクエストを拒否（4xx）",
        "sec_ob_redirected": "リクエストはリダイレクト（3xx）",
        "sec_ob_no_answer": "サイトは応答なし（502–504）",
        "sec_ob_answered": "サイトが一部のリクエストに内容を返した（2xx）",
        "sec_ob_server_error": "一部のリクエストでサイトがエラー（500）",
        "sec_ob_login": "この送信元からのログインが成功",
        "sec_ob_no_login": "この送信元からのログイン成功なし",
        "sec_ob_firewall": "ファイアウォールが接続を拒否",
        "sec_ob_no_contact": "内部ホストからの接続なし",
        "sec_ob_contact_back": "内部ホストがこの送信元へ接続",
        "sec_ob_reply": "内部からの問い合わせへの応答に対するアラート",
        "sec_ob_none": "判断に必要なログがありません",
        "sec_od_ok_paths": "応答したパス",
        "sec_od_logins": "ログインに成功したアカウント",
        "sec_od_inside": "接続した内部ホスト",
        "sec_od_shared_cdn": "この送信元は CDN のアドレスで、多数の訪問者が共有しています",
        "sec_od_shared_dns": "この送信元は公開 DNS サーバーです",
        "sec_k_web": "Web スキャン",
        "sec_k_ai": "AI サービスの探索",
        "sec_k_ids": "IDS アラート",
        "sec_k_login": "パスワード推測",
        "sec_k_access": "不審なログイン",
        "sec_k_rule": "ルール",
        "sec_ao_blocked": "すべての試行が拒否された",
        "sec_ao_no_sign": "成功の形跡なし",
        "sec_ao_succeeded": "攻撃成功",
        "sec_ao_unknown": "判断できません",
        "sec_answered": "今回は応答またはログイン成功あり",
        "sec_m_login_hosts": "ログイン先",
        "sec_m_admin_hosts": "使用したサーバー",
        "sec_m_last_admin": "前回の使用",
        "sec_m_files_now": "ファイル/時（現在）",
        "sec_m_files_usual": "ファイル/時（通常）",
        "sec_m_dns_now": "DNS クエリ/時（現在）",
        "sec_m_dns_usual": "DNS クエリ/時（通常）",
        "sec_m_dns_names": "種類の名前",
        "sec_m_out_now": "MB/時を外部へ送信（現在）",
        "sec_m_out_usual": "MB/時（通常）",
        "sec_m_destinations": "主な宛先",
        "sec_br_settled": "終了したため自動でクローズ：{n} 件",
        "sec_br_retro": "アーカイブとの照合：脅威リストの項目 {n} 件との接触がありました（{t} に照合）。",
        "sec_br_hunt": "AI 脅威ハンティングが確認を勧める項目：{n} 件（セキュリティページの「AI の判定」タブ）：",
        "sec_br_blocks": "AI がブロックを提案しているアドレス：{n} 件。担当者の判断待ちです（セキュリティページの「ブロックリスト」タブ）：",
        "sec_m_baseline": "件（停止前の 24 時間）",
        "sec_det_volume_anomaly": "レコード量の異常",
        "sec_m_rate": "件/時（現在）", "sec_m_usual": "件/時（通常）",
        "sec_m_ratio": "倍（通常比）",
        "datanode_fallback_title": "⚠️ Data Node が使用できないため、Graylog API でアーカイブしました",
        "datanode_fallback_body": ("スケジュール：{schedule}\nサーバー：{server}\n"
                                   "Graylog Data Node を使用できません：{problem}\n"
                                   "{attempts} 回試行し、{minutes} 分間待ちました。\n"
                                   "今回は Graylog API でアーカイブしたため、スキップされたデータはありません。\n"
                                   "接続できない場合：Data Node が稼働中で、このホストからポート 9200 に接続できるか確認してください。"
                                   "証明書が拒否された場合：「設定 → Graylog サーバー」で Data Node に再接続してください。"),
        "offsite_failed_title": "⚠️ アーカイブの遠隔コピーに失敗しています",
        "offsite_failed_body": ("保存先：{where}\n問題：{problem}\nコピーのないアーカイブ：{n} 件\n開始時刻：{since}\n"
                                "アーカイブ処理は継続しています。コピーは確認のたびに再試行します。詳細は「遠隔コピー」ページをご覧ください。"),
        "drill_failed_title": "🚨 リストア訓練で不一致が見つかりました",
        "drill_failed_body": ("アーカイブ：{name}\n問題：{problem}\n"
                              "このアーカイブは元どおりにリストアできませんでした。詳細は「遠隔コピー → リストア訓練」をご覧ください。"),
        "drill_error_title": "⚠️ リストア訓練を実行できませんでした",
        "drill_error_body": ("問題：{problem}\n"
                             "アーカイブに問題があるという意味ではありません。スケジュールされた訓練は翌日に再試行します。"),
        "datanode_renew_failed_title": "⚠️ Data Node 証明書の更新に失敗しました",
        "datanode_renew_failed_body": ("サーバー：{server}\n証明書の有効期限：{expires}（残り {days} 日）。\n"
                                       "エラー：{problem}\n"
                                       "jt-glogarch は毎日再試行します。失敗が続く場合は「設定 → Graylog サーバー」で Data Node に再接続してください。"),
    },
}


def _t(key: str, **kwargs) -> str:
    lang = "en"
    try:
        lang = get_settings().notify.language or "en"
    except Exception as e:
        log.debug("Could not read the notification language setting; defaulting to English", error=str(e))
    tpl = _MSG.get(lang, _MSG["en"]).get(key, _MSG["en"].get(key, key))
    return tpl.format(**kwargs) if kwargs else tpl



def _fmt_overflow_ts(ts: str) -> str:
    """Render an overflow timestamp in BOTH local and UTC time.

    Graylog's API returns UTC (`...Z`), but the operator re-runs the window in
    a UI that shows THEIR timezone. On Asia/Taipei that is an 8-hour gap — the
    whole point of listing these timestamps is that the window can be re-run,
    and a bare UTC string invites re-running the wrong eight hours.
    """
    raw = (ts or "").strip()
    try:
        dt = datetime.fromisoformat(raw.replace("Z", "+00:00"))
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        local = dt.astimezone()
        return f"{local.strftime('%Y-%m-%d %H:%M:%S.%f')[:-3]} {local.strftime('%z')[:3]}:00  (UTC {raw})"
    except Exception:
        return raw


# --- Convenience functions ---

async def notify_export_complete(
    chunks: int, records: int, skipped: int, errors: list[str],
    files: int = 0, original_bytes: int = 0, compressed_bytes: int = 0,
    duration_seconds: float = 0, mode: str = "api",
    truncations: list[str] | None = None,
    overflows: list[dict] | None = None,
):
    truncations = truncations or []
    overflows = overflows or []
    # Title precedence: a real failure outranks an overflow-only caveat, which
    # outranks a clean success. A run that archived everything except a few
    # over-full seconds is NOT "completed with errors" — that wording made a
    # customer think exports were failing when 9.1M records were being saved
    # every run. Give overflows their own accurate, non-alarming title.
    if errors:
        title = _t("export_err")
    elif truncations:
        title = _t("export_overflow")
    else:
        title = _t("export_ok")
    def _fmt_bytes(b):
        for u in ['B', 'KB', 'MB', 'GB', 'TB']:
            if b < 1024: return f"{b:.1f} {u}"
            b /= 1024
        return f"{b:.1f} PB"
    def _fmt_dur(s):
        if s < 60: return f"{int(s)}s"
        m = int(s // 60)
        if m < 60: return f"{m}m{int(s % 60)}s"
        h = m // 60
        return f"{h}h{m % 60}m"
    lines = [_t("export_body",
                chunks=chunks, skipped=skipped,
                records=f"{records:,}",
                files=files,
                original=_fmt_bytes(original_bytes),
                compressed=_fmt_bytes(compressed_bytes),
                duration=_fmt_dur(duration_seconds),
                mode=mode.upper())]
    if errors:
        lines.append("")          # keep the stats block visually separate
        lines.append(_t("errors", n=len(errors)))
        for e in errors[:3]:
            # Strip long URLs from error strings to keep notifications compact
            import re as _re
            short = _re.sub(r"https?://\S+", "<url>", str(e))
            lines.append(f"  - {short[:80]}")
    if truncations:
        lines.append("")          # keep the stats block visually separate
        lines.append(_t("overflow_note", n=len(truncations)))
        if overflows:
            for ow in overflows[:5]:
                line = f"  - {_fmt_overflow_ts(ow.get('timestamp', ''))}"
                if isinstance(ow.get("unread"), int):
                    # The one number that decides whether it is worth re-running.
                    line += "  " + _t("overflow_counts", total=f"{ow['total']:,}",
                                      kept=f"{ow['kept']:,}", unread=f"{ow['unread']:,}")
                lines.append(line)
        else:
            for tr in truncations[:5]:
                # Just the timestamp — the full remedy is in the header note.
                ts = tr.split(" had ")[0].split(" held ")[0].replace("Timestamp ", "")
                lines.append(f"  - {_fmt_overflow_ts(ts)}")
    # An overflow-only run is a warning, not an error event: everything that
    # could be read WAS archived.
    if errors:
        event = NotifyEvent.ERROR
    elif truncations:
        event = NotifyEvent.WARNING if hasattr(NotifyEvent, "WARNING") else NotifyEvent.EXPORT_COMPLETE
    else:
        event = NotifyEvent.EXPORT_COMPLETE
    await send_notification(event, title, "\n".join(lines))


async def notify_import_complete(archives: int, records: int, errors: list[str],
                                 duration_seconds: float = 0,
                                 cancelled: bool = False):
    # A user-initiated cancel is not an error and must not be reported as
    # "completed (with errors)" — a customer read exactly that mail as a
    # failed/partial import. The cancel pseudo-error is dropped from the list;
    # any REAL errors that happened before the cancel are still shown.
    if cancelled:
        errors = [e for e in errors if "cancelled by user" not in e.lower()]
        title = _t("import_cancelled")
    else:
        title = _t("import_err") if errors else _t("import_ok")
    def _fmt_dur(s):
        if s < 60: return f"{int(s)}s"
        m = int(s // 60)
        if m < 60: return f"{m}m{int(s % 60)}s"
        h = m // 60
        return f"{h}h{m % 60}m"
    lines = [_t("import_body", archives=archives, records=f"{records:,}",
                 duration=_fmt_dur(duration_seconds))]
    if errors:
        lines.append(_t("errors", n=len(errors)))
        for e in errors[:3]:
            import re as _re
            short = _re.sub(r"https?://\S+", "<url>", str(e))
            lines.append(f"  - {short[:80]}")
    event = NotifyEvent.ERROR if errors else NotifyEvent.IMPORT_COMPLETE
    await send_notification(event, title, "\n".join(lines))


async def notify_cleanup_complete(deleted: int, freed_bytes: int):
    freed_mb = freed_bytes / 1024 / 1024
    await send_notification(
        NotifyEvent.CLEANUP_COMPLETE,
        _t("cleanup_ok"),
        _t("cleanup_body", deleted=deleted, freed=f"{freed_mb:.1f} MB"),
    )


async def notify_verify_failed(corrupted: list[str], missing: list[str],
                               tampered: list[str] | None = None):
    lines = []
    if tampered:
        lines.append(_t("tampered", n=len(tampered)))   # security event — listed first
    if corrupted:
        lines.append(_t("corrupted", n=len(corrupted)))
    if missing:
        lines.append(_t("missing", n=len(missing)))
    await send_notification(
        NotifyEvent.VERIFY_FAILED,
        _t("verify_fail"),
        "\n".join(lines),
    )


async def notify_error(operation: str, error: str):
    await send_notification(
        NotifyEvent.ERROR,
        _t("error_title", op=operation),
        error[:500],
    )


async def notify_datanode_fallback(schedule: str, server: str, problem: str,
                                   attempts: int = 1, waited_sec: int = 0):
    """A scheduled OpenSearch-direct run could not use the Data Node
    certificate and archived through the Graylog API instead."""
    await send_notification(
        NotifyEvent.ERROR,
        _t("datanode_fallback_title"),
        _t("datanode_fallback_body", schedule=schedule, server=server, problem=problem[:300],
           attempts=attempts, minutes=round((waited_sec or 0) / 60)),
    )


async def notify_datanode_renew_failed(server: str, expires: str, days, problem: str):
    await send_notification(
        NotifyEvent.ERROR,
        _t("datanode_renew_failed_title"),
        _t("datanode_renew_failed_body", server=server, expires=expires, days=days,
           problem=problem[:300]),
    )


def _local(at: str) -> str:
    """A stored UTC time in local time; the text as it is when it cannot be read."""
    try:
        d = datetime.fromisoformat((at or "").replace("Z", "+00:00"))
    except ValueError:
        return at or "-"
    if d.tzinfo is None:
        d = d.replace(tzinfo=timezone.utc)
    return d.astimezone().strftime("%Y-%m-%d %H:%M")


async def notify_offsite_failed(where: str, problem: str, waiting: int, since: str):
    """Copies to the off-site storage have been failing; once per streak, again after a week."""
    await send_notification(
        NotifyEvent.ERROR, _t("offsite_failed_title"),
        _t("offsite_failed_body", where=where, problem=problem[:300], n=waiting, since=_local(since)))


async def notify_drill_failed(result: str, name: str, problem: str):
    """`failed`: the archive did not come back as it should. `error`: the drill could not be run."""
    kind = "drill_failed" if result == "failed" else "drill_error"
    await send_notification(
        NotifyEvent.VERIFY_FAILED if result == "failed" else NotifyEvent.ERROR,
        _t(kind + "_title"), _t(kind + "_body", name=name, problem=problem[:300]))


async def notify_disk_low(remaining_months: float, available_bytes: int,
                          bytes_per_month: float):
    """Warn that the archive disk will fill in ~remaining_months at the current
    compressed-growth rate. Routed through the ERROR event so it reaches any
    enabled channel without new config wiring."""
    def _fmt(b):
        for u in ['B', 'KB', 'MB', 'GB', 'TB']:
            if b < 1024:
                return f"{b:.1f} {u}"
            b /= 1024
        return f"{b:.1f} PB"
    await send_notification(
        NotifyEvent.ERROR,
        _t("disk_low_title"),
        _t("disk_low_body", months=remaining_months,
           avail=_fmt(available_bytes), rate=_fmt(bytes_per_month)),
    )


# --- Security incidents ----------------------------------------------------

def _plain(value: str, limit: int = 120) -> str:
    """Log-derived text for a notification: no control characters or line
    breaks, clipped, backticks neutralised, then put in a code span so Discord/
    Slack/Teams/Zulip markdown cannot turn it into a link or heading."""
    s = "".join(" " if (ord(c) < 32 or ord(c) == 127) else c for c in str(value))
    s = " ".join(s.split()).replace("`", "'")
    if len(s) > limit:
        s = s[:limit - 1] + "…"
    return f"`{s}`"


# what these count are failed logins, and saying "events" left the reader to guess that
_LOGIN_FAILS = ("auth_bruteforce", "auth_spray", "auth_multi_host", "auth_success_after_fail", "account_multi_host")


def _sec_stats(metrics: dict, detector: str = "") -> str:
    parts = []
    first = [k for k in ("count", "success") if k in metrics]
    for k in first + [k for k in metrics if k not in first]:
        v = metrics[k]
        if v is None or (k == "count" and metrics.keys() & {"rate", "files_now", "dns_now", "out_now"}):   # the amount per hour says it
            continue
        key = "sec_m_fail" if k == "count" and detector in _LOGIN_FAILS else "sec_m_" + k.replace(":", "_")
        label = _t(key)
        if label == key:
            continue
        if isinstance(v, list):
            parts.append(f"{label} {', '.join(_plain(str(x), 60) for x in v[:5])}")
            continue
        if isinstance(v, float) and v.is_integer():
            v = int(v)
        parts.append(f"{v:,} {label}" if isinstance(v, (int, float)) and not isinstance(v, bool)
                     and k != "min:alert_severity" else f"{label} {v}")
    return " · ".join(parts)


def _link(path: str) -> str:
    """A link into jt-glogarch for a notification, or "" when notify.link_base_url
    is not set (the default). The address is validated when saved."""
    try:
        base = get_settings().notify.link_base_url
    except Exception as e:   # no settings loaded (a CLI run): no link
        log.debug("No jt-glogarch address for notification links", error=str(e))
        return ""
    return f"{base}{path}" if base else ""


_SEV_ICON = {"high": "🔴", "medium": "🟠", "low": "🟡"}
# which kind of thing the entity is, per detection (the label of its line)
_ENTITY_KIND = {
    "waf_scanner": "peer", "auth_bruteforce": "peer", "auth_spray": "peer",
    "auth_multi_host": "peer", "auth_success_after_fail": "peer",
    "account_multi_host": "account", "account_new_source": "account",
    "account_off_hours": "account", "account_dormant": "account", "account_new_host": "account",
    "impossible_travel": "account", "new_destination": "host", "archive_lookback": "host",
    "service_interactive": "account", "account_first_admin": "account", "mass_file_access": "account",
    "dns_volume": "host", "outbound_volume": "host", "beaconing": "host", "wazuh_alert": "host",
    "ids_alert_passed": "signature", "source_silent": "host",
    "multi_attack": "peer", "ai_service_probe": "peer", "log_prompt_injection": "host",
    "decoy_path": "peer", "decoy_used": "decoy",
}
_ATTACK_KINDS = ("web", "ai", "ids", "login", "access", "rule")
_CONTEXT_ORDER = ("rule_description", "rule_mitre_id", "data_srcip", "source", "vhost", "user_name", "source_ip", "destination_ip",
                  "outside_name", "inside_host", "inside_program", "inside_host_other",
                  "inside_program_other", "event_category", "uri", "http_response_code")


def _sec_det(detector: str, m: dict) -> str:
    if detector.startswith("sigma:"):
        return "Sigma: " + _plain(str(m.get("sigma_title") or detector))
    if detector.startswith("corr:"):
        return _t("sec_det_corr") + _plain(str(m.get("corr_title") or detector))
    return _t("sec_det_" + detector)


def _sec_values(vals: list) -> str:
    """`a` · or `a` ×3 · `b` ×1 when there is more than one."""
    if len(vals) == 1:
        return _plain(str(vals[0][0]), 80)
    return " · ".join(f"{_plain(str(v), 80)} ×{int(n):,}" for v, n in vals)


def _sec_detail(detector: str, entity: str, external, m: dict, *, size: bool = True) -> list[str]:
    """The "Label：value" lines of one incident (1.35): what it is, which source
    reported it, where, how much."""
    sep = _t("sec_colon")
    kind = _ENTITY_KIND.get(detector, "entity")
    where = _t("sec_external") if external else ""
    if kind == "peer" and not external:      # an address of the site's own network is not "the attacker"
        kind = "peer_src"
        where = _t("sec_internal") if external is not None else ""
    lines = [f"{_t('sec_e_' + kind)}{sep}{_plain(entity)}{where}"]
    steps = m.get("corr_steps") if isinstance(m.get("corr_steps"), list) else []
    if steps:
        lines.append(f"{_t('sec_l_corr')}{sep}" + " → ".join(
            _plain(str(x.get("name") or "")) + (_t("sec_corr_absent") if x.get("absent") else f" ×{int(x.get('count') or 0):,}")
            for x in steps if isinstance(x, dict)))
    ip = m.get("ipam") if isinstance(m.get("ipam"), dict) else None
    if ip and ip.get("found"):
        parts = []
        for k in ("hostname", "device", "switch_port", "customer"):
            v = str(ip.get(k) or "").strip()
            if v and v not in parts:
                parts.append(v)
        if parts:
            lines.append(f"{_t('sec_l_ipam')}{sep}{_plain(' · '.join(parts))}"
                         + (_t("sec_ipam_exposed", p=", ".join(ip.get("ports") or []) or "-") if ip.get("exposed") else ""))
    elif ip and ip.get("internal"):
        lines.append(f"{_t('sec_l_ipam')}{sep}{_t('sec_ipam_unreg')}")
    pr = m.get("person") if isinstance(m.get("person"), dict) else None
    if pr and pr.get("label") and int(pr.get("names") or 0) > 1:
        lines.append(f"{_t('sec_l_person')}{sep}{_plain(str(pr['label']))}{_t('sec_person_names', n=int(pr['names']))}")
    ctx = m.get("context") if isinstance(m.get("context"), dict) else {}
    for k in _CONTEXT_ORDER:
        if k in ("uri", "http_response_code"):
            continue
        if k == "user_name" and m.get("login_failed"):
            failed, ok = m["login_failed"], m.get("login_ok") or []
            if len(failed) == len(ok) == 1 and account_key(failed[0][0]) == account_key(ok[0][0]):
                lines.append(f"{_t('sec_l_both')}{sep}{_plain(str(ok[0][0]), 80)}")
            else:
                lines.append(f"{_t('sec_l_failed')}{sep}{_sec_values(failed)}")
                lines.append(f"{_t('sec_l_ok')}{sep}{_sec_values(ok)}")
        elif ctx.get(k):
            lines.append(f"{_t('sec_c_' + k)}{sep}{_sec_values(ctx[k])}")
    if "blocked" in m:
        b, pz = int(m.get("blocked") or 0), int(m.get("passed") or 0)
        waf = (_t("sec_waf_all", b=f"{b:,}") if not pz else
               _t("sec_waf_none", p=f"{pz:,}") if not b else _t("sec_waf_some", b=f"{b:,}", p=f"{pz:,}"))
        if m.get("ordinary"):
            waf += _t("sec_waf_ordinary", n=f"{int(m['ordinary']):,}")
        lines.append(f"{_t('sec_l_waf')}{sep}{waf}")
    kinds = [k for k in m.get("kinds") or [] if k in _ATTACK_KINDS]
    if kinds:
        lines.append(f"{_t('sec_l_kinds')}{sep}{' · '.join(_t('sec_k_' + k) for k in kinds)}")
    stats = _sec_stats(m, detector) if size else ""
    if stats:
        lines.append(f"{_t('sec_l_size')}{sep}{stats}")
    for k in ("uri", "http_response_code"):
        if ctx.get(k):
            lines.append(f"{_t('sec_c_' + k)}{sep}{_sec_values(ctx[k])}")
    return lines


def _sec_outcome(m: dict) -> list[str]:
    """How far the attack got (security/outcome.py): the result, what it rests on, and for one to
    look at also the accounts, paths and inside hosts."""
    o = m.get("outcome") if isinstance(m.get("outcome"), dict) else {}
    if o.get("result") not in ("stopped", "no_sign", "look", "unknown"):
        return []
    sep = _t("sec_colon")
    why = " · ".join(_t("sec_ob_" + b) for b in o.get("basis") or [] if "sec_ob_" + b in _MSG["en"])
    if not why and o["result"] == "unknown":
        why = _t("sec_ob_none")
    lines = [f"{_t('sec_l_outcome')}{sep}{_t('sec_out_' + o['result'])}" + (f" · {why}" if why else "")]
    if o["result"] == "look":
        for k in ("logins", "ok_paths", "inside"):
            if o.get(k):
                lines.append(f"{_t('sec_od_' + k)}{sep}{_sec_values(o[k][:3])}")
    if o.get("shared") in ("cdn", "dns"):
        lines.append(f"{_t('sec_l_note')}{sep}{_t('sec_od_shared_' + o['shared'])}")
    return lines


def _sec_note(detector: str, external, m: dict) -> str:
    """One or two sentences for a failed-login incident: what happened and what to check."""
    if detector not in _LOGIN_FAILS:
        return ""
    if detector != "auth_success_after_fail":
        return _t("sec_n_" + detector)
    at = str(m.get("login_ok_at") or "")
    if at:
        at = datetime.fromisoformat(at.replace("Z", "+00:00")).astimezone().strftime("%Y-%m-%d %H:%M")
    s = _t("sec_n_" + (m.get("login_kind") or "unknown"), a=_plain(str(m.get("login_account") or ""), 80),
           n=f"{int(m.get('login_run') or 0):,}", t=at)
    return s + (_t("sec_n_ext") if external else "")


async def notify_security_incidents(items: list[dict], server: str, window_minutes: int):
    """items: {detector, entity, severity, external, change, metrics}."""
    if not items:
        return []
    blocks = []
    sep = _t("sec_colon")
    for it in items:
        m = it.get("metrics") or {}
        det = it["detector"]
        flags = []
        if it.get("is_new"):
            flags.append(_t("sec_new"))
        if it.get("change") in ("escalated", "ongoing"):
            flags.append(_t("sec_" + it["change"]))
        if it.get("answered"):
            flags.append(_t("sec_answered"))
        tids = [t["id"] for t in incident_techniques(it)]
        lines = [_t("sec_head", icon=_SEV_ICON.get(it["severity"], "⚪"),
                    sev=_t("sec_sev_" + it["severity"]), det=_sec_det(det, m))]
        lines += _sec_detail(det, it["entity"], it.get("external"), m)
        lines += _sec_outcome(m)
        note = _sec_note(det, it.get("external"), m)
        if note:
            lines.append(f"{_t('sec_l_note')}{sep}{note}")
        if flags:
            lines.append(f"{_t('sec_l_status')}{sep}{' · '.join(flags)}")
        if tids:
            lines.append(f"ATT&CK{sep}{', '.join(tids)}")
        url = _link(f"/security?incident={int(it['id'])}") if it.get("id") else ""
        if url:
            lines.append(url)
        blocks.append("\n".join(lines))
    body = "\n\n".join(blocks) + "\n\n" + _t("sec_footer", minutes=window_minutes, server=server)
    return await send_notification(NotifyEvent.SECURITY_INCIDENT, _t("sec_title", n=len(items)), body, rich=True)


async def notify_security_ai(items: list[dict], server: str):
    """Follow-up after automatic AI analysis (security.ai_notify_verdicts):
    items: {incident: dict, row: analysis row}. Log-derived text goes through _plain()."""
    if not items:
        return []
    blocks = []
    sep = _t("sec_colon")
    for it in items:
        inc, row = it["incident"], it["row"]
        m = inc.get("metrics") or {}
        det = str(inc.get("detector") or "")
        summary = " ".join(str((row.get("result") or {}).get("summary") or "").split())[:300]
        try:     # the model copies UTC times from the evidence ("02:21:53Z"): the reader's local time
            from glogarch.ai.summary_report import localize_times
            summary = localize_times(summary)
        except Exception as e:
            log.debug("AI summary times not localized", error=str(e))
        sev = inc.get("severity") or ""
        lines = [_t("sec_ai_head", icon=_SEV_ICON.get(sev, "🤖"), sev=_t("sec_sev_" + sev) if sev else "",
                    det=_sec_det(det, m), id=inc["id"])]
        lines += _sec_detail(det, inc.get("entity", ""), inc.get("external"), m, size=False)
        lines.append(f"{_t('sec_l_ai')}{sep}{_t('sec_ai_v_' + row['verdict'])}"
                     f"{_t('sec_ai_conf', confidence=_t('sec_ai_c_' + row['confidence']))}")
        got = str((row.get("result") or {}).get("outcome") or "")
        if got in ("blocked", "no_sign", "succeeded"):
            lines.append(f"{_t('sec_l_outcome')}{sep}{_t('sec_ao_' + got)}")
        if summary:
            lines.append(f"{_t('sec_l_summary')}{sep}{summary}")
        url = _link(f"/security?incident={int(inc['id'])}") if inc.get("id") else ""
        if url:
            lines.append(url)
        blocks.append("\n".join(lines))
    body = "\n\n".join(blocks) + "\n\n" + _t("sec_ai_footer", server=server)
    return await send_notification(NotifyEvent.SECURITY_INCIDENT, _t("sec_ai_title", n=len(items)), body, rich=True)


async def notify_auto_block(entry: dict, inc: dict):
    """An address was blocked without a person (security.block_auto = "on", added 1.67). It says how to undo it."""
    sep, m, det = _t("sec_colon"), inc.get("metrics") or {}, str(inc.get("detector") or "")
    lines = [_t("sec_ab_head", address=_plain(entry["value"]), hours=int(entry["hours"]))]
    if det:
        lines.append(f"{_t('sec_l_reason')}{sep}{_sec_det(det, m)} (#{int(entry['incident_id'])})")
    summary = " ".join(str(entry.get("reason") or "").split())[:300]
    if summary:
        lines.append(f"{_t('sec_l_summary')}{sep}{_plain(summary)}")
    lines.append(_t("sec_ab_undo"))
    url = _link(f"/security?incident={int(entry['incident_id'])}") if inc.get("id") else ""
    if url:
        lines.append(url)
    return await send_notification(NotifyEvent.SECURITY_INCIDENT, _t("sec_ab_title"), "\n".join(lines), rich=True)


def format_security_digest(d: dict, server: str) -> tuple[str, str]:
    """(title, body) of the weekly summary in the notification language."""
    def names(rows):
        # a Sigma title is user text (code span); our own detection names are not
        return _t("sec_dg_sep").join(
            _t("sec_dg_item", name=_plain(str(r["title"]), 80) if r["title"] else _t("sec_det_" + r["detector"]),
               n=r["count"]) for r in rows)
    lines = [_t("sec_dg_period", days=d["days"],
                until=datetime.now().astimezone().strftime("%Y-%m-%d %H:%M"))]
    if not d.get("enabled"):
        lines.append(_t("sec_dg_off"))
    r = d["runs"]
    lines.append(_t("sec_dg_runs", ok=r["ok"], partial=r["partial"], error=r["error"], skipped=r["skipped"]))
    lines.append(_t("sec_dg_new", total=d["new_total"], **d["new"]))
    lines.append(_t("sec_dg_open", total=sum(d["open"].values()), high=d["open"]["high"]))
    c = d["cases"]
    lines.append(_t("sec_dg_cases", open=c["open"], prog=c["in_progress"], closed=c["closed_in_week"]))
    if d["top_detectors"]:
        lines.append(_t("sec_dg_top", items=names(d["top_detectors"])))
    if d["risk_top"]:
        lines.append(_t("sec_dg_risk", items=_t("sec_dg_sep").join(
            _t("sec_dg_item", name=_plain(str(x["entity"]), 60), n=f"{x['score']:g}") for x in d["risk_top"])))
    if any(d["verdicts"].values()):
        lines.append(_t("sec_dg_ai", **d["verdicts"]))
    s_ = d["suppressions"]
    if s_["active"] or s_["hit_in_week"]:
        lines.append(_t("sec_dg_sup", active=s_["active"], hit=s_["hit_in_week"]))
    lines.append(_t("sec_dg_attack", w=d["attack"]["watched"], t=d["attack"]["total"]))
    from glogarch.security.digest import healthy
    title = _t("sec_dg_title_ok" if healthy(d) else "sec_dg_title_warn", server=server)
    return title, "\n".join(lines)


async def notify_security_digest(d: dict, server: str):
    """The weekly summary (security/digest.py). Routed like incidents."""
    title, body = format_security_digest(d, server)
    url = _link("/security")
    if url:
        body += f"\n\n{url}"
    return await send_notification(NotifyEvent.SECURITY_INCIDENT, title, body, rich=True)


def _brief_det(detector: str, title) -> str:
    """A rule's own title is text a person typed (code span); our detection names are not."""
    return _plain(str(title), 80) if title else _t("sec_det_" + detector)


def format_security_briefing(d: dict, server: str) -> tuple[str, str]:
    """(title, body) of the daily briefing in the notification language."""
    from glogarch.security.digest import healthy
    sep = _t("sec_dg_sep")
    lines = [_t("sec_br_period", hours=d["hours"], until=datetime.now().astimezone().strftime("%Y-%m-%d %H:%M"))]
    if not d.get("enabled"):
        lines.append(_t("sec_dg_off"))
    ok = healthy(d)
    if not ok:
        r = d["runs"]
        lines.append(_t("sec_dg_runs", ok=r["ok"], partial=r["partial"], error=r["error"], skipped=r["skipped"]))
    if ok and not (d["new_total"] or d["waiting_total"] or d["silent_total"]):
        lines.append(_t("sec_br_nothing", hours=d["hours"]))
    else:
        usual = d.get("usual_per_day")
        lines.append(_t("sec_br_new", total=d["new_total"], **d["new"])
                     + (_t("sec_br_usual", days=d["usual_days"], avg=f"{usual:g}") if usual is not None else ""))
        if d["top_detectors"]:
            lines.append(_t("sec_dg_top", items=sep.join(
                _t("sec_dg_item", name=_brief_det(x["detector"], x["title"]), n=x["count"]) for x in d["top_detectors"])))
    lines.append(_t("sec_dg_open", total=sum(d["open"].values()), high=d["open"]["high"]))
    if d.get("settled"):
        lines.append(_t("sec_br_settled", n=d["settled"]))
    if d["waiting"]:
        lines += ["", _t("sec_br_waiting", total=d["waiting_total"])]
        for w in d["waiting"]:
            v = _t("sec_br_factors", items=_t("sec_br_f_ai", v=_t("sec_ai_v_" + w["verdict"]))) if w["verdict"] else ""
            lines.append(_SEV_ICON.get(w["severity"], "⚪") + " " + _t(
                "sec_br_wait_line", id=w["id"], det=_brief_det(w["detector"], w["title"]),
                entity=_plain(str(w["entity"]), 60),
                verdict=(_t("sec_br_times", n=w["times"]) if w.get("times", 1) > 1 else "") + v))
        more = d["waiting_total"] - sum(w.get("times", 1) for w in d["waiting"])
        if more > 0:
            lines.append(_t("sec_br_more", n=more))
    if d["risk_top"]:
        lines += ["", _t("sec_br_top")]
        for n, x in enumerate(d["risk_top"], 1):
            ch = x["change"]
            lines.append(_t("sec_br_top_line", n=n, entity=_plain(str(x["entity"]), 60),
                            asset=_t("sec_br_asset", name=_plain(str(x["asset"]), 40)) if x["asset"] else "",
                            score=f"{x['score']:g}", open=x["incidents"],
                            change=_t("sec_br_change", d=f"{ch:+g}") if ch else ""))
            why = [_t("sec_br_f_ai", v=_t("sec_ai_v_" + f["v"])) if f["k"] == "ai" else _t("sec_br_f_" + f["k"])
                   for f in x["why"]["factors"]]
            lines.append(_t("sec_br_why", det=_brief_det(x["why"]["detector"], x["why"]["title"]),
                            factors=_t("sec_br_factors", items=sep.join(why)) if why else ""))
    if d.get("lookback"):
        lines += ["", _t("sec_br_retro", n=d["lookback"]["found"], t=d["lookback"]["at"])]
    if d.get("blocks"):
        lines += ["", _t("sec_br_blocks", n=d["blocks"]["total"])] + ["• " + _plain(x, 60) for x in d["blocks"]["values"]]
    if d.get("hunt"):                   # titles written by the model from log data: plain text
        lines += ["", _t("sec_br_hunt", n=d["hunt"]["findings"])] + [
            "• " + _plain(str(x), 120) for x in d["hunt"]["titles"]]
    if d["silent"]:
        more = d["silent_total"] - len(d["silent"])
        lines += ["", _t("sec_br_silent", total=d["silent_total"], items=sep.join(
            [_plain(str(x), 60) for x in d["silent"]] + ([_t("sec_br_more", n=more)] if more else [])))]
    return _t("sec_br_title_ok" if ok else "sec_br_title_warn", server=server), "\n".join(lines)


async def notify_security_briefing(d: dict, server: str):
    """The daily briefing (security/briefing.py). Routed like incidents."""
    title, body = format_security_briefing(d, server)
    url = _link("/security")
    if url:
        body += f"\n\n{url}"
    return await send_notification(NotifyEvent.SECURITY_INCIDENT, title, body, rich=True)


async def notify_security_failing(server: str, runs: int, error: str):
    from glogarch.utils.sanitize import sanitize
    return await send_notification(
        NotifyEvent.ERROR, _t("sec_failing_title"),
        _t("sec_failing_body", server=server, n=runs, error=sanitize(error)[:300]))


def _ops_who(s: dict) -> str:
    inp, src = s.get("input") or "", s.get("source") or ""
    return _plain(f"{src} / {inp}" if inp else src, 80)


async def notify_ops_sources(server: str, r: dict, fresh: list, count: int):
    """Cluster Ops (1.42): a field's values were rejected and a sender not reported before was
    found (or none could be found, said once). Routed like the other operational warnings."""
    field, ftype = r.get("field", ""), r.get("ftype", "")
    lines = [_t("ops_src_body", server=server, n=count or "?", field=_plain(field, 80), ftype=_plain(ftype, 20))]
    srcs = [s for s in r.get("sources") or [] if f"{s.get('input')}|{s.get('source')}" in fresh]
    for s in srcs[:5]:
        lines.append(_t("ops_src_line", who=_ops_who(s), conf=_t("ops_conf_" + s.get("confidence", "likely"))))
    if not srcs:
        lines.append(_t("ops_src_unknown"))
    for v in (r.get("values") or [])[:2]:
        lines.append(_t("ops_src_value", value=_plain(v, 80)))
    if r.get("setters"):
        lines.append(_t("ops_src_setter", ftype=_plain(ftype, 20),
                        who=", ".join(_ops_who(s) for s in r["setters"][:3])))
    url = _link("/cluster-ops#refused")
    if url:
        lines.append(url)
    return await send_notification(NotifyEvent.ERROR, _t("ops_src_title", field=_plain(field, 60)),
                                   "\n".join(lines), rich=True)


async def notify_ops_caught(server: str, rows: list[dict]):
    """Graylog Ops (1.44): an agent found refused messages of a sender not reported before. The text of
    the message stays on the page: only the field, its value and the sender are sent."""
    lines = [_t("ops_cap_body", server=server, host=_plain(rows[0]["host"], 60))]
    for r in rows[:5]:
        lines.append(_t("ops_cap_line", ip=_plain(r["src"], 45), port=r["port"], field=_plain(r["field"], 60),
                        ftype=_plain(r["ftype"], 20), value=_plain(r["value"], 80)))
    if len(rows) > 5:
        lines.append(_t("ops_cap_more", n=len(rows) - 5))
    url = _link("/cluster-ops#refused")
    if url:
        lines.append(url)
    ips = list(dict.fromkeys(r["src"] for r in rows))
    return await send_notification(NotifyEvent.ERROR, _t("ops_cap_title", ip=_plain(", ".join(ips[:3]), 120)),
                                   "\n".join(lines), rich=True)


async def notify_ops_digest(server: str, day: str, rows: list[dict]):
    """Cluster Ops (1.42): one summary of a day's write failures."""
    total = sum(int(r.get("count") or 0) for r in rows)
    lines = [_t("ops_digest_body", server=server, day=day, n=total)]
    for r in rows[:15]:
        if r.get("kind") == "field_type":
            line = "- " + _t("ops_digest_field", field=_plain(r["field"], 60), ftype=_plain(r.get("ftype", ""), 20),
                             n=r["count"])
            if r.get("sources"):
                line += " — " + ", ".join(_ops_who(s) for s in r["sources"][:3])
            lines.append(line)
        else:
            lines.append("- " + _t("ops_digest_kind_" + (r.get("kind") if r.get("kind") in
                                   ("field_limit", "node_unavailable", "type_change", "too_long") else "other"),
                                    n=r["count"], field=_plain(str(r.get("field") or ""), 60)))
    url = _link("/cluster-ops#refused")
    if url:
        lines.append(url)
    return await send_notification(NotifyEvent.ERROR, _t("ops_digest_title", day=day), "\n".join(lines), rich=True)


async def notify_ops_perf(server: str, findings: list[dict]):
    """Performance analysis (1.46): bottlenecks that have lasted longer than the set time."""
    from glogarch.clusterops import perf_text as X
    lang = get_settings().notify.language
    lang = lang if lang in X.LANGS else "en"
    lines, first = [], ""
    since = min(float(f.get("since") or datetime.now().timestamp()) for f in findings)
    lines.append(_t("ops_perf_body", server=server, since=datetime.fromtimestamp(since).strftime("%m-%d %H:%M")))
    for f in findings[:5]:
        d = X.describe(f, lang)
        head = _plain(d["title"], 200)
        first = first or head
        lines.append(f"\n{head}" + (f" — {_plain(f['host'], 80)}" if f.get("host") else ""))
        lines += ["- " + _plain(x, 300) for x in d["evidence"][:3]]
        if d["advice"]:
            lines.append(_t("ops_perf_do", text=_plain(d["advice"][0], 400)))
    url = _link("/cluster-ops#perf")
    if url:
        lines.append("\n" + url)
    return await send_notification(NotifyEvent.ERROR, _t("ops_perf_title", what=first), "\n".join(lines), rich=True)
