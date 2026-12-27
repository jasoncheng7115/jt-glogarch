#!/usr/bin/env python3
# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright (C) 2026 Jason Cheng (Jason Tools)
"""Packet-capture agent for the Graylog Ops page.

Graylog Open does not keep the text of a message OpenSearch refused, nor who sent it. This program runs
on a Graylog host, keeps the last minutes of what reaches the input ports IN MEMORY, and answers one
question from jt-glogarch: "which packet carried this value?". Only the packets that match leave the
host. Nothing is written to disk.

One file, standard library only, Python 3.6 or later. It opens no port: it asks jt-glogarch for work.
It needs CAP_NET_RAW and nothing else.
"""

from __future__ import print_function

import argparse
import base64
import collections
import ctypes
import hashlib
import http.client
import json
import select
import signal
import socket
import ssl
import struct
import sys
import threading
import time
import zlib
from urllib.parse import urlparse

VERSION = 2
CONF = "/etc/jt-ops-agent.json"
ETH_P_IP, ETH_P_IPV6 = 0x0800, 0x86DD
PACKET_OUTGOING = 4
SO_ATTACH_FILTER = 26
SO_RCVBUFFORCE = 33
MAX_MATCH_BYTES = 64 * 1024          # one matched message sent to jt-glogarch
MAX_MATCHES = 20                     # per question
MAX_ANSWER_BYTES = 8 * 1024 * 1024   # all matched messages of one call
MAX_STREAM_BYTES = 4 * 1024 * 1024   # one message of a TCP connection; longer ones are looked at in pieces
# never captured, whatever jt-glogarch asks for: SSH, Graylog's web and API, OpenSearch, MongoDB
NEVER_PORTS = frozenset((22, 9000, 9200, 9300, 27017))
BEFORE = 900                         # seconds a message may wait in Graylog before it is refused
GELF_CHUNK = b"\x1e\x0f"
Pkt = collections.namedtuple("Pkt", "ts proto src sport dport seq data")


# ---- kernel filter ---------------------------------------------------------------------------------

def bpf_program(ports):
    """Classic BPF for a SOCK_DGRAM packet socket (offset 0 = the IP header): TCP or UDP to one of
    `ports`, IPv4 or IPv6, and later IPv4 fragments of UDP (they carry no port)."""
    ports = sorted(set(int(p) for p in ports))[:100]
    LDB, LDH, LDXMSH, LDHX = 0x30, 0x28, 0xB1, 0x48
    JEQ, JSET, AND, RSH, RET = 0x15, 0x45, 0x54, 0x74, 0x06
    n = len(ports)
    ins = []

    def add(code, jt=0, jf=0, k=0):
        ins.append([code, jt, jf, k])
    # labels are resolved after the program is laid out
    L = {}
    fix = []

    def jump(code, k, t=None, f=None):
        fix.append((len(ins), t, f))
        add(code, 0, 0, k)
    add(LDB, k=0)
    add(RSH, k=4)
    jump(JEQ, 6, "v6", None)
    add(LDB, k=9)
    jump(JEQ, 17, "v4frag", None)
    jump(JEQ, 6, "v4port", "drop")
    L["v4frag"] = len(ins)
    add(LDH, k=6)
    jump(JSET, 0x1FFF, "accept", None)
    L["v4port"] = len(ins)
    add(LDXMSH, k=0)
    add(LDHX, k=2)
    fix.append((len(ins), "ports", "ports"))
    add(JEQ, k=0)
    L["v6"] = len(ins)
    add(LDB, k=6)
    jump(JEQ, 17, "v6port", None)
    jump(JEQ, 6, None, "drop")
    L["v6port"] = len(ins)
    add(LDH, k=42)
    L["ports"] = len(ins)
    for i, p in enumerate(ports):
        fix.append((len(ins), "accept", "drop" if i == n - 1 else None))
        add(JEQ, k=p)
    L["drop"] = len(ins)
    add(RET, k=0)
    L["accept"] = len(ins)
    add(RET, k=0x40000)
    for at, t, f in fix:
        ins[at][1] = L[t] - at - 1 if t else 0
        ins[at][2] = L[f] - at - 1 if f else 0
    if not all(0 <= i[1] < 256 and 0 <= i[2] < 256 for i in ins):
        raise ValueError("too many ports for the packet filter")
    return b"".join(struct.pack("HBBI", *i) for i in ins), len(ins)


def is_bridge(name, seen={}):  # noqa: B006 - the default is the cache
    """A container host: packets leave towards the container through a bridge, and carry the port the
    input really listens on only there."""
    if name not in seen:
        try:
            with open("/sys/class/net/%s/bridge/bridge_id" % name.replace("/", "")) as f:
                seen[name] = bool(f.read(1))
        except (IOError, OSError):
            seen[name] = False
        if len(seen) > 1000:
            seen.clear()
            return False
    return seen[name]


def open_socket(proto, ports, rcvbuf=16 * 1024 * 1024):
    s = socket.socket(socket.AF_PACKET, socket.SOCK_DGRAM, socket.htons(proto))
    try:
        s.setsockopt(socket.SOL_SOCKET, SO_RCVBUFFORCE, rcvbuf)      # needs CAP_NET_ADMIN
    except OSError:
        s.setsockopt(socket.SOL_SOCKET, socket.SO_RCVBUF, rcvbuf)    # capped by net.core.rmem_max
    attach(s, ports)
    s.setblocking(False)
    return s


def attach(s, ports):
    prog, n = bpf_program(ports)
    buf = ctypes.create_string_buffer(prog, len(prog))
    s.setsockopt(socket.SOL_SOCKET, SO_ATTACH_FILTER, struct.pack("HL", n, ctypes.addressof(buf)))


# ---- packets ---------------------------------------------------------------------------------------

def parse_ip(raw, ts, frags=None):
    """A Pkt from an IP packet, or None (nothing to keep)."""
    if len(raw) < 28:
        return None
    v = raw[0] >> 4
    if v == 4:
        ihl = (raw[0] & 15) * 4
        total = struct.unpack_from("!H", raw, 2)[0] or len(raw)      # 0 = segmentation offload
        proto, src = raw[9], socket.inet_ntoa(raw[12:16])
        fl = struct.unpack_from("!H", raw, 6)[0]
        body = raw[ihl:total]
        if fl & 0x3FFF:                                              # a fragment
            if proto != 17 or frags is None:
                return None
            body = frags.add((src, raw[16:20], raw[4:6]), (fl & 0x1FFF) * 8, bool(fl & 0x2000), body, ts)
            if body is None:
                return None
    elif v == 6:
        proto, src, body = raw[6], socket.inet_ntop(socket.AF_INET6, bytes(raw[8:24])), raw[40:]
    else:
        return None
    if proto == 17 and len(body) > 8:
        sp, dp = struct.unpack_from("!HH", body)
        return Pkt(ts, "udp", src, sp, dp, 0, bytes(body[8:]))
    if proto == 6 and len(body) >= 20:
        sp, dp, seq = struct.unpack_from("!HHI", body)
        data = body[(body[12] >> 4) * 4:]
        if data:
            return Pkt(ts, "tcp", src, sp, dp, seq, bytes(data))
    return None


class Fragments(object):
    """IPv4 fragments of UDP: a syslog or GELF datagram above the MTU.

    Later fragments carry no port, so those of every other UDP service arrive here too and are never
    completed (their first one was filtered out): bounded by number, bytes and age."""

    def __init__(self, keep=2000, max_bytes=8 * 1024 * 1024, max_age=30):
        self.keep, self.max_bytes, self.max_age = keep, max_bytes, max_age
        self.parts, self.bytes = collections.OrderedDict(), 0

    def forget(self, key):
        self.bytes -= sum(len(b) for b in self.parts.pop(key)["got"].values())

    def add(self, key, off, more, body, ts):
        if key in self.parts and ts - self.parts[key]["ts"] > self.max_age:
            self.forget(key)                         # an old datagram with the same number
        p = self.parts.setdefault(key, {"got": {}, "end": None, "ts": ts})
        self.bytes += len(body) - len(p["got"].get(off, b""))
        p["got"][off] = bytes(body)
        if not more:
            p["end"] = off + len(body)
        if p["end"] is not None and sum(len(b) for b in p["got"].values()) >= p["end"]:
            self.forget(key)
            return b"".join(p["got"][o] for o in sorted(p["got"]))
        while self.parts:
            first = next(iter(self.parts))
            if (len(self.parts) <= self.keep and self.bytes <= self.max_bytes
                    and ts - self.parts[first]["ts"] <= self.max_age):
                break
            self.forget(first)
        return None


class Ring(object):
    """The last packets, bounded by bytes and by age."""

    OVERHEAD = 400                   # memory per packet besides its data, measured on the process

    def __init__(self, max_bytes, max_age):
        self.max_bytes, self.max_age = max_bytes, max_age
        self.q, self.bytes, self.lock = collections.deque(), 0, threading.Lock()
        self.since = None                # every packet from here on is still held; None: not capturing yet

    def add(self, p):
        with self.lock:
            self.q.append(p)
            self.bytes += len(p.data) + self.OVERHEAD
            old = p.ts - self.max_age
            while self.q and (self.bytes > self.max_bytes or self.q[0].ts < old):
                gone = self.q.popleft()
                self.bytes -= len(gone.data) + self.OVERHEAD
                self.since = max(self.since or 0.0, gone.ts)

    def snapshot(self, start=0.0, end=float("inf")):
        with self.lock:
            return [p for p in self.q if start <= p.ts <= end]

    def span(self):
        """Seconds of traffic held, quiet ones included."""
        return round(max(0.0, min(time.time() - self.since, self.max_age)), 1) if self.since else 0.0


# ---- finding the message ---------------------------------------------------------------------------

def inflate(data, limit=4 * 1024 * 1024):
    """GELF may be sent compressed (gzip or zlib)."""
    try:
        if data[:2] == b"\x1f\x8b":
            return zlib.decompressobj(31).decompress(data, limit)
        if data[:1] == b"\x78" and len(data) > 2 and (data[0] * 256 + data[1]) % 31 == 0:
            return zlib.decompressobj().decompress(data, limit)
    except zlib.error:
        return data                              # only looks compressed: the bytes as they came
    return data


def messages(packets):
    """(ts, proto, src, dport, bytes) for each whole message in `packets`."""
    chunks, flows = {}, collections.OrderedDict()
    last, before, turned = {}, {}, 0.0               # UDP packets of the last moments only
    for p in packets:
        if p.proto == "udp":
            # a bridge, bond or container network shows one packet on several interfaces
            k = (p.src, p.sport, p.dport, p.data)
            if not 0 <= p.ts - turned < 0.2:
                last, before, turned = {}, last, p.ts
            again = p.ts - last.get(k, before.get(k, -9.0)) < 0.2
            last[k] = p.ts
            if again:
                continue
        if p.proto == "tcp":
            flows.setdefault((p.src, p.sport, p.dport), []).append(p)
        elif p.data[:2] == GELF_CHUNK and len(p.data) > 12:
            c = chunks.setdefault((p.src, p.data[2:10]), {})
            c[p.data[10]] = p
            if len(c) == p.data[11]:
                whole = b"".join(c[i].data[12:] for i in sorted(c))
                del chunks[(p.src, p.data[2:10])]
                yield p.ts, "udp", p.src, p.dport, inflate(whole)
        else:
            yield p.ts, "udp", p.src, p.dport, inflate(p.data)
    for (src, _sport, dport), segs in flows.items():
        for ts, data in stream_messages(segs):
            yield ts, "tcp", src, dport, data


def stream_messages(segs):
    """Messages of one TCP connection: NUL-ended (GELF) or newline-ended (syslog, raw). One at a time:
    a busy connection can be most of what is held, and a copy of it does not fit in memory."""
    base = segs[0].seq
    # sequence numbers wrap at 2**32
    order = sorted(segs, key=lambda p: ((p.seq - base + 2 ** 31) % 2 ** 32))
    run, nxt = [], None
    for p in order:
        rel = (p.seq - base + 2 ** 31) % 2 ** 32
        data = p.data
        if nxt is not None and rel < nxt:
            data = data[nxt - rel:]                  # sent again
            if not data:
                continue
        elif nxt is not None and rel > nxt:          # a gap: never join across it
            for m in cut_messages(run):
                yield m
            run = []
        run.append((p.ts, data))
        nxt = max(nxt or 0, rel + len(p.data))
    for m in cut_messages(run):
        yield m


def cut_messages(run):
    """(time its last byte came, message) for the pieces of a stream without a gap."""
    sep = b"\x00" if any(b"\x00" in data for _ts, data in run) else b"\n"
    rest = bytearray()
    for ts, data in run:
        parts = data.split(sep)
        for part in parts[:-1]:
            if rest:
                rest += part
                part, rest = bytes(rest), bytearray()
            if part.strip():
                yield ts, part.rstrip(b"\r")
        rest += parts[-1]
        if len(rest) > MAX_STREAM_BYTES:             # no end in sight (not a text protocol)
            yield ts, bytes(rest)
            rest = bytearray()
    if rest.strip():
        yield run[-1][0], bytes(rest).rstrip(b"\r")


def needles(value):
    """(byte forms a value can have on the wire: plain and JSON-escaped, whether it was cut short)."""
    v = str(value)
    cut = v.endswith("...")
    if cut:
        v = v[:-3]
    esc = json.dumps(v)[1:-1]
    forms = {v.encode("utf-8", "replace"), esc.encode(), esc.replace("/", "\\/").encode(),
             json.dumps(v, ensure_ascii=False)[1:-1].encode("utf-8", "replace")}
    return [f for f in forms if f], cut


def has_value(data, forms, cut=False):
    """The value as a word of its own: 12 is not found inside 2012. A value cut short may go on."""
    for f in forms:
        i = data.find(f)
        while i >= 0:
            a, b = data[i - 1:i] if i else b"", data[i + len(f):i + len(f) + 1]
            if not (a.isalnum() and f[:1].isalnum()) and (cut or not (b.isalnum() and f[-1:].isalnum())):
                return True
            i = data.find(f, i + 1)
    return False


def find(packets, field, value, first, last, limit=MAX_MATCHES):
    """Messages carrying `value` (refused between `first` and `last`): those naming `field` too come
    first, then the nearest in time. Returns (matches, how many there were)."""
    (forms, cut), name = needles(value), str(field).encode("utf-8", "replace")
    if not forms:
        return [], 0
    short = len(str(value)) < 4
    got, total = [], 0
    for ts, proto, src, dport, data in messages(packets):
        if not has_value(data, forms, cut):
            continue
        named = name in data
        if short and not named:
            continue                                 # "5" alone is in half of all messages
        far = max(0.0, first - ts, ts - last)
        total += 1
        got.append((0 if named else 1, far, -ts, proto, src, dport, len(data), data[:MAX_MATCH_BYTES]))
        if len(got) >= limit + 100:                  # a common value is in every message: keep the best only
            got.sort(key=lambda g: g[:3])
            del got[limit:]
    got.sort(key=lambda g: g[:3])
    return [{"named": g[0] == 0, "ts": round(-g[2], 3), "proto": g[3], "src": g[4], "port": g[5], "bytes": g[6],
             "raw": base64.b64encode(g[7]).decode()} for g in got[:limit]], total


# ---- talking to jt-glogarch ------------------------------------------------------------------------

class Server(object):
    """HTTPS to jt-glogarch. Its certificate is usually self-signed, so it is checked by fingerprint."""

    def __init__(self, conf):
        u = urlparse(conf["url"])
        if u.scheme != "https":
            raise ValueError("the jt-glogarch address must start with https://")
        self.host, self.port, self.base = u.hostname, u.port or 443, u.path.rstrip("/")
        self.token, self.pin = conf["token"], conf["fingerprint"].replace(":", "").lower()

    def post(self, path, body):
        ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
        ctx.check_hostname = False
        ctx.verify_mode = ssl.CERT_NONE              # the fingerprint below is the check
        c = http.client.HTTPSConnection(self.host, self.port, timeout=30, context=ctx)
        try:
            c.connect()
            got = hashlib.sha256(c.sock.getpeercert(True)).hexdigest()
            if got != self.pin:
                raise ValueError("the certificate of jt-glogarch is not the expected one (%s...)" % got[:16])
            c.request("POST", self.base + path, json.dumps(body).encode(),
                      {"Content-Type": "application/json", "Authorization": "Bearer " + self.token})
            r = c.getresponse()
            data = r.read()
            if r.status != 200:
                raise ValueError("jt-glogarch answered HTTP %d" % r.status)
            return json.loads(data.decode())
        finally:
            c.close()


class Agent(object):
    def __init__(self, conf):
        self.server = Server(conf)
        mb = int(conf.get("max_mb", 256))
        self.ring = Ring(mb * 1024 * 1024 * 3 // 4, int(conf.get("max_age", 900)))
        # messages naming a field that was refused before: kept longer, for sites too busy for the ring
        self.kept = Ring(mb * 1024 * 1024 // 4, 6 * 3600)
        self.redirects = [(int(a), int(b)) for a, b in conf.get("redirects", [])]
        self.ports, self.fields, self.socks = [], [], []
        self.seen, self.lost, self.error, self.stop = 0, 0, "", False
        self.frags = Fragments()

    def set_ports(self, ports):
        ports = set(int(p) for p in ports if 0 < int(p) < 65536)
        # the firewall of this host may move a port to an input's port; packets show the first one
        ports |= set(a for a, b in self.redirects if b in ports)
        ports = sorted(ports - NEVER_PORTS)[:100]
        if ports == self.ports and self.socks:
            return
        self.ports = ports
        if not ports:
            socks, self.socks = self.socks, []
            for s in socks:
                s.close()
        elif self.socks:
            for s in self.socks:
                attach(s, ports)
        else:
            self.socks = [open_socket(ETH_P_IP, ports), open_socket(ETH_P_IPV6, ports)]
            self.ring.since = time.time()

    def capture(self):
        # One buffer for every packet: recvfrom() takes 256 KB for each and shrinks it, which leaves
        # holes in the heap, so the process grew while the packets it held did not.
        buf = bytearray(262144)
        view = memoryview(buf)
        while not self.stop:
            socks = self.socks
            if not socks:
                time.sleep(0.5)
                continue
            try:
                ready = select.select(socks, [], [], 1.0)[0]
            except (OSError, ValueError):
                ready = []                           # closed by set_ports
            for s in ready:
                for _ in range(500):
                    try:
                        size, addr = s.recvfrom_into(buf)
                    except (BlockingIOError, InterruptedError):
                        break
                    except OSError:
                        break
                    if addr[2] == PACKET_OUTGOING and not is_bridge(addr[0]):
                        continue                     # sent by this host (loopback shows both)
                    p = parse_ip(bytes(view[:size]), time.time(), self.frags)
                    if p is None or p.dport not in self.ports:
                        continue
                    self.seen += 1
                    self.ring.add(p)
                    if self.fields and any(f in p.data for f in self.fields):
                        self.kept.add(p)

    def drops(self):
        for s in self.socks:
            try:                                     # PACKET_STATISTICS: received, dropped since the last read
                self.lost += struct.unpack("II", s.getsockopt(263, 6, 8))[1]
            except OSError:
                return self.lost
        return self.lost

    def status(self):
        return {"version": VERSION, "host": socket.gethostname(), "python": "%d.%d" % sys.version_info[:2], "ports": self.ports,
                "seen": self.seen, "lost": self.drops(), "span": self.ring.span(), "bytes": self.ring.bytes + self.kept.bytes,
                "error": self.error}

    def answer(self, ask):
        first, last = float(ask["first"]), float(ask["last"])
        a, b = first - BEFORE, last + 5
        packets = self.ring.snapshot(a, b)
        kept = self.kept.snapshot(a, b)
        only = set(id(p) for p in kept)              # the smaller of the two: no longer in the ring
        for p in packets:
            only.discard(id(p))
        packets += [p for p in kept if id(p) in only]
        packets.sort(key=lambda p: p.ts)
        n = max(1, min(MAX_MATCHES, int(ask.get("n", 1))))
        found, total = find(packets, ask["field"], ask["value"], first, last, n)
        since = self.ring.since
        return {"id": ask["id"], "found": found, "total": total, "covered": since is not None and since <= first - 2}

    def turn(self, answers):
        r = self.server.post("/api/ops/agent/turn", {"status": self.status(), "answers": answers})
        try:
            if r.get("ports") is not None:
                self.set_ports(r["ports"])
            self.error = ""
        except OSError as e:
            self.error = "cannot capture: %s" % e
        self.fields = [str(f).encode() for f in (r.get("fields") or [])[:20]]
        out, room = [], MAX_ANSWER_BYTES
        for ask in (r.get("asks") or [])[:50]:
            a = self.answer(ask)
            size = sum(len(f["raw"]) for f in a["found"])
            if size > room:
                a["found"] = []                      # the count still says that it was here
            else:
                room -= size
            out.append(a)
        return out, max(2, min(60, int(r.get("wait", 15))))

    def run(self):
        t = threading.Thread(target=self.capture)
        t.daemon = True
        t.start()
        answers, wait, said = [], 5, ""
        while not self.stop:
            try:
                answers, wait = self.turn(answers)
                if said:
                    log("connected again")
                said = ""
                if answers:
                    continue
            except Exception as e:  # noqa: BLE001 - keep capturing while jt-glogarch restarts
                if str(e) != said:
                    log("cannot reach jt-glogarch: %s" % e)
                said, wait = str(e), 15
            time.sleep(wait)


def log(msg):
    print(msg, flush=True)


def main():
    ap = argparse.ArgumentParser(description="jt-glogarch packet-capture agent")
    ap.add_argument("--config", default=CONF)
    ap.add_argument("--check", action="store_true", help="connect once and print the answer")
    a = ap.parse_args()
    with open(a.config) as f:
        conf = json.load(f)
    agent = Agent(conf)
    signal.signal(signal.SIGTERM, lambda *_: sys.exit(0))
    if a.check:
        print(json.dumps(agent.server.post("/api/ops/agent/turn", {"status": agent.status(), "answers": []}), indent=1))
        return
    agent.run()


if __name__ == "__main__":
    main()
