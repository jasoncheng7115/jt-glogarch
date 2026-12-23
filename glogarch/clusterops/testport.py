# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright (C) 2026 Jason Cheng (Jason Tools)
"""A temporary UDP + TCP port on this host that shows what a device really sends.

Graylog keeps no text of a message it could not decode, so the only way to see it is to receive it.
An operator opens the port from the Graylog Ops page, points the device at this host and reads the
packets, the sender and the likely format. It replaces a throwaway raw input or `nc` on the host.

Limits: one port at a time, 1024 and above (the service has no right to lower ones), closed by itself
after `MAX_MINUTES` at most, `KEEP` packets of `KEEP_BYTES` each, in memory only,
cleared `CLEAR_AFTER_SEC` after it closed. Nothing is stored in the database, forwarded or
answered.
"""
from __future__ import annotations

import asyncio
import json
import re
import time
from collections import deque
from datetime import datetime, timedelta, timezone

from glogarch.clusterops.arrival import offset_kind
from glogarch.utils.logging import get_logger

log = get_logger(__name__)
KEEP = 50
KEEP_BYTES = 4096
MAX_MINUTES = 30
MAX_CONNECTIONS = 20
CLEAR_AFTER_SEC = 1800      # the list can still be read this long after the port closed
TCP_IDLE_SEC = 3.0          # what came is shown after this long without more
MIN_PORT = 1024
_RFC5424 = re.compile(r"^<\d{1,3}>\d{1,2} (\S+) ")
_RFC3164 = re.compile(r"^<\d{1,3}>([A-Z][a-z]{2} [ \d]\d \d{2}:\d{2}:\d{2})(?: |$)")
_KV_TIME = re.compile(r"\b\d{4}-\d{2}-\d{2}[T ]\d{2}:\d{2}:\d{2}")


def _offset(d: datetime, now: datetime) -> dict:
    sec = int(round((d - now).total_seconds()))
    return {"sec": sec, "kind": offset_kind(sec)}


def recognise(data: bytes, transport: str, now: datetime | None = None) -> dict:
    """{"format", "input", "notes": [codes], "offset"}: what this looks like, the Graylog input
    family that reads it, and what would keep it from being read or found. `offset` compares the
    message's own time with now the way Graylog does: a time without a zone is taken as UTC."""
    now = now or datetime.now(timezone.utc)
    notes: list[str] = []
    res = {"format": "text", "input": "raw", "notes": notes, "offset": None}
    if not data:
        return {**res, "format": "empty", "input": ""}
    if data[:2] in (b"\x16\x03", b"\x80\x2e") and len(data) > 5:
        return {**res, "format": "tls", "input": ""}
    if transport == "udp" and data[:2] == b"\x1e\x0f":
        return {**res, "format": "gelf_chunk", "input": "gelf"}
    if data[:2] == b"\x1f\x8b" or data[:2] in (b"\x78\x01", b"\x78\x9c", b"\x78\xda"):
        return {**res, "format": "compressed", "input": "gelf"}
    if transport == "udp" and data[:2] in (b"\x00\x05", b"\x00\x09", b"\x00\x0a") and len(data) >= 16:
        return {**res, "format": {5: "netflow5", 9: "netflow9", 10: "ipfix"}[data[1]],
                "input": "ipfix" if data[1] == 10 else "netflow"}
    if data[:2] in (b"2W", b"2J", b"2C", b"1W", b"1J", b"1D"):
        return {**res, "format": "beats", "input": "beats"}
    text = data.decode("utf-8", "replace")
    if "�" in text[:KEEP_BYTES - 8]:
        notes.append("not_utf8")
    if re.match(r"^(GET|POST|PUT|HEAD|OPTIONS) \S+ HTTP/", text):
        return {**res, "format": "http", "input": "gelf_http"}
    framed = re.match(r"^\d{1,6} (?=<\d{1,3}>)", text)
    if framed and transport == "tcp":
        text = text[framed.end():]
    elif transport == "tcp" and len(data) < KEEP_BYTES and not data.rstrip(b" ").endswith((b"\n", b"\x00")):
        notes.append("no_end")
    if text.lstrip().startswith("{"):
        res.update(format="json", input="raw")
        try:
            body = json.loads(text.strip().split("\n", 1)[0].rstrip("\x00"))
        except ValueError:
            return res
        if isinstance(body, dict) and ("short_message" in body or "version" in body and "host" in body):
            res.update(format="gelf", input="gelf")
            if not body.get("short_message"):
                notes.append("gelf_no_short_message")
            try:
                res["offset"] = _offset(datetime.fromtimestamp(float(body["timestamp"]), timezone.utc), now)
            except (KeyError, TypeError, ValueError, OverflowError, OSError):
                res["offset"] = None              # no usable time: Graylog takes the time it came in
        return res
    if re.match(r"^<\d{1,3}>", text):
        res["input"] = "syslog"
        m = _RFC5424.match(text)
        if m:
            res["format"] = "syslog5424"
            try:
                d = datetime.fromisoformat(re.sub(r"(\.\d{6})\d+", r"\1", m.group(1)).replace("Z", "+00:00"))
                res["offset"] = _offset(d if d.tzinfo else d.replace(tzinfo=timezone.utc), now)
            except ValueError:
                notes.append("bad_time")
        else:
            res["format"] = "syslog3164"
            m = _RFC3164.match(text)
            if m:
                try:
                    d = datetime.strptime(f"{now.year} {m.group(1)}", "%Y %b %d %H:%M:%S").replace(tzinfo=timezone.utc)
                    if d - now > timedelta(days=180):
                        d = d.replace(year=now.year - 1)
                    res["offset"] = _offset(d, now)
                except ValueError:
                    notes.append("bad_time")
            else:
                notes.append("syslog_odd_time")
        if "CEF:0|" in text or "CEF:1|" in text:
            res.update(format="cef", input="cef")
        elif "LEEF:" in text:
            res["format"] = "leef"
        return res
    if "CEF:0|" in text or "CEF:1|" in text:
        return {**res, "format": "cef", "input": "cef"}
    if sum(1 for ch in text if ch < " " and ch not in "\r\n\t") > len(text) / 10:
        return {**res, "format": "binary", "input": ""}
    if _KV_TIME.search(text[:200]):
        notes.append("time_not_read")
    return res


def printable(data: bytes) -> str:
    """Text as it came; what cannot be printed is written as \\xNN so nothing is hidden."""
    text = data.decode("utf-8", "backslashreplace")
    return "".join(ch if ch.isprintable() or ch in "\r\n\t" else f"\\x{ord(ch):02x}" for ch in text)


class TestPort:
    def __init__(self, port: int, minutes: int, sender: str, owner: str):
        self.port, self.sender, self.owner = port, sender, owner
        self.until = time.monotonic() + minutes * 60
        self.packets: deque = deque(maxlen=KEEP)
        self.total = self.ignored = self.seq = self.open_tcp = 0
        self._udp = self._tcp = self._timer = None

    async def open(self) -> None:
        port, loop = self, asyncio.get_running_loop()

        class Udp(asyncio.DatagramProtocol):
            def datagram_received(self, data, addr):
                port.take(data, addr[0], "udp")
        # nosec B104 - the point is to receive from devices; opened by an operator, time-limited, keeps nothing
        self._udp, _ = await loop.create_datagram_endpoint(Udp, local_addr=("0.0.0.0", self.port))  # nosec B104
        try:
            self._tcp = await asyncio.start_server(self._serve, "0.0.0.0", self.port)  # nosec B104 - as above
        except OSError:
            self._udp.close()
            raise
        self._timer = loop.call_later(max(0.1, self.until - time.monotonic()), self.close)

    def close(self) -> None:
        if not self.is_open:
            return
        if self._timer:
            self._timer.cancel()
        if self._udp:
            self._udp.close()
        if self._tcp:
            self._tcp.close()
        self._udp = self._tcp = None
        self._timer = asyncio.get_running_loop().call_later(CLEAR_AFTER_SEC, self.packets.clear)

    @property
    def is_open(self) -> bool:
        return self._udp is not None

    def take(self, data: bytes, ip: str, transport: str) -> None:
        ip = ip.removeprefix("::ffff:")
        if self.sender and ip != self.sender:
            self.ignored += 1
            return
        self.total += 1
        self.seq += 1
        self.packets.append({"n": self.seq, "at": datetime.now(timezone.utc).isoformat(), "ip": ip, "transport": transport,
                             "size": len(data), "cut": len(data) > KEEP_BYTES, "text": printable(data[:KEEP_BYTES]),
                             **recognise(data[:KEEP_BYTES], transport)})

    async def _serve(self, reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
        ip = (writer.get_extra_info("peername") or ("?",))[0]
        if self.open_tcp >= MAX_CONNECTIONS or (self.sender and ip != self.sender):
            self.ignored += 1
            writer.close()
            return
        self.open_tcp += 1
        try:
            got_any = False
            while self.is_open:
                buf = b""
                while len(buf) < KEEP_BYTES and not buf.endswith((b"\n", b"\x00")):
                    try:
                        part = await asyncio.wait_for(reader.read(KEEP_BYTES), TCP_IDLE_SEC)
                    except asyncio.TimeoutError:
                        break
                    if not part:
                        if buf or not got_any:
                            self.take(buf, ip, "tcp")
                        return
                    buf += part
                if buf:
                    got_any = True
                    self.take(buf, ip, "tcp")
        except (ConnectionError, OSError) as e:
            log.info("Test port connection ended", sender=ip, error=str(e)[:200])
        finally:
            self.open_tcp -= 1
            writer.close()

    def view(self) -> dict:
        return {"open": self.is_open, "port": self.port, "sender": self.sender, "owner": self.owner,
                "seconds_left": max(0, int(self.until - time.monotonic())) if self.is_open else 0,
                "total": self.total, "ignored": self.ignored, "kept": KEEP, "packets": list(reversed(self.packets))}


_current: TestPort | None = None


async def open_port(port: int, minutes: int, sender: str = "", owner: str = "") -> TestPort:
    """ValueError (English) when it cannot be opened."""
    global _current
    if not MIN_PORT <= port <= 65535:
        raise ValueError("The test port must be between 1024 and 65535")
    if _current and _current.is_open:
        raise ValueError(f"A test port is already open: {_current.port}")
    p = TestPort(port, max(1, min(minutes, MAX_MINUTES)), sender, owner)
    try:
        await p.open()
    except OSError as e:
        log.info("Test port not opened", port=port, error=str(e))
        raise ValueError(f"Port {port} cannot be opened on this host, it may already be in use") from e
    if _current:
        _current.packets.clear()
    _current = p
    return p


def close_port() -> TestPort | None:
    if _current:
        _current.close()
    return _current


def current() -> dict:
    return _current.view() if _current else {"open": False, "packets": []}
