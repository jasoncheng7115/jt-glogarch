#!/usr/bin/env python3
# SPDX-License-Identifier: AGPL-3.0-or-later
"""Live test of "a log you sent does not show in Search" (clusterops/arrival.py) against a TEST Graylog.

    GL_URL=http://host:9000 GL_USER=admin GL_PASS=... python3 scripts/e2e-arrival-test.py

It creates its own inputs (pipeline drops and refusals by OpenSearch are covered by
tests/test_arrival.py), loses a log in each way it can produce, checks the answer, and deletes the inputs.
UDP/TCP port: E2E_PORT (default 35514); E2E_SEND_PORT when a container publishes it under another number.
Never run it against a production Graylog. Prints RESULT: ALL PASS and exits 0, or lists what failed."""
import asyncio
import json
import os
import socket
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path
from urllib.parse import urlparse

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import httpx  # noqa: E402

from glogarch.clusterops import arrival as A  # noqa: E402
from glogarch.core.config import GraylogServerConfig, Settings  # noqa: E402

URL = os.environ["GL_URL"].rstrip("/")
AUTH = (os.environ.get("GL_USER", "admin"), os.environ["GL_PASS"])
HOST = os.environ.get("GL_HOST") or urlparse(URL).hostname
PORT = int(os.environ.get("E2E_PORT", "35514"))
SEND = int(os.environ.get("E2E_SEND_PORT", PORT))
P = "org.graylog2.inputs."
ANY = "0.0.0.0"  # nosec B104 - the bind address of an input in a throwaway test Graylog
SYSLOG = {"bind_address": ANY, "port": PORT, "recv_buffer_size": 262144, "number_worker_threads": 2,
          "force_rdns": False, "allow_override_date": True, "expand_structured_data": False, "store_full_message": False,
          "charset_name": "UTF-8"}
TCP = {"use_null_delimiter": False, "max_message_size": 2097152, "tls_enable": False, "tls_client_auth": "disabled",
       "tcp_keepalive": False, "tls_cert_file": "", "tls_key_file": "", "tls_client_auth_cert_file": "",
       "tls_key_password": ""}  # nosec B105 - empty: TLS is off on this test input


def udp(data):
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
        s.sendto(data, (HOST, SEND))


FIELD = f"_e2e_{int(datetime.now().timestamp())}"
_open = []


def tcp(data):
    s = socket.create_connection((HOST, SEND), 5)
    if data:
        s.sendall(data)
    _open.append(s)                      # kept open, as a device does


def line(text, **ago):
    return f"<134>{(datetime.now(timezone.utc) + timedelta(**ago)).strftime('%b %e %H:%M:%S')} e2ehost app: {text}".encode()


def gelf(value):
    return json.dumps({"version": "1.1", "host": "e2ehost", "short_message": "e2e", FIELD: value}).encode()


async def main():
    settings = Settings()
    server = GraylogServerConfig(name="e2e", url=URL, username=AUTH[0], password=AUTH[1], verify_ssl=False)
    bad = 0
    async with httpx.AsyncClient(base_url=URL + "/api", auth=AUTH, verify=False, timeout=30,  # nosec B501 - a throwaway test Graylog
                                 headers={"X-Requested-By": "e2e"}) as c:
        async def make(title, kind, conf):
            r = await c.post("/system/inputs", json={"title": title, "type": P + kind, "global": True, "configuration": conf})
            r.raise_for_status()
            return r.json()["id"]
        made = {"udp": await make("jt-e2e-arr-udp", "syslog.udp.SyslogUDPInput", {**SYSLOG, "allow_override_date": False}),
                "tcp": await make("jt-e2e-arr-tcp", "syslog.tcp.SyslogTCPInput", {**SYSLOG, **TCP})}

        async def ready(*names):
            for _ in range(20):
                await asyncio.sleep(1)
                if {i["id"] for i in await A.list_inputs(settings, server) if i["running"]} >= {made[n] for n in names}:
                    return
        async def before(name):
            """Inputs that share the port are made only when the first one has it, or has given it back."""
            if name == "taken" and name not in made:
                made[name] = await make("jt-e2e-arr-taken", "raw.tcp.RawTCPInput", {**SYSLOG, **TCP})
                await asyncio.sleep(5)
            if name == "gelf" and name not in made:
                await c.delete(f"/system/inputs/{made.pop('udp')}")
                await asyncio.sleep(5)
                made[name] = await make("jt-e2e-arr-gelf", "gelf.udp.GELFUDPInput",
                                        {**SYSLOG, "decompress_size_limit": 8388608})
                await ready(name)
        try:
            await ready("udp", "tcp")
            cases = [("stored", "udp", "", lambda: udp(line("ok")), "stored_ok"),
                     ("8 h ahead", "udp", "", lambda: udp(line("ahead", hours=8)), "future_zone"),
                     ("8 h behind", "udp", "", lambda: udp(line("behind", hours=-8)), "past_zone"),
                     ("40 days old", "udp", "", lambda: udp(line("old", days=-40)), "past_clock"),
                     ("not syslog", "udp", "", lambda: udp(b"no header here"), "undecodable"),
                     ("same, override", "tcp", "", lambda: tcp(b"no header here\n"), "stored_ok"),   # "Allow overriding date?" ticked
                     ("another sender", "udp", "192.0.2.9", lambda: udp(line("other")), "other_senders"),
                     ("no newline", "tcp", "", lambda: tcp(line("open")), "tcp_incomplete"),
                     ("nothing sent", "udp", "", None, "nothing"),
                     ("port taken", "taken", "", None, "failed"),
                     ("not GELF", "gelf", "", lambda: udp(b"not json"), "undecodable"),
                     ("refused", "gelf", "", lambda: udp(gelf("text")), "refused")]
            for name, inp, sender, send, want in cases:
                await before(inp)
                if name == "refused":
                    udp(gelf(5))                                                 # makes the field a number
                    await asyncio.sleep(12)
                w = await A.start(settings, server, made[inp], sender)
                if send:
                    send()
                for n in range(22):
                    await asyncio.sleep(2)
                    v = await A.poll(settings, server, A.get_watch(w["id"], server.name))
                    if v["done"] or (want == "nothing" and n > 1):
                        break
                got = v["rows"][0]["verdict"]["code"]
                bad += got != want
                print("ok  " if got == want else "FAIL", f"{name:15} {got}" + ("" if got == want else f" (wanted {want}) "
                      + json.dumps(v["rows"][0]["counts"])), flush=True)
        finally:
            for s in _open:
                s.close()
            for i in made.values():
                await c.delete(f"/system/inputs/{i}")
    print("RESULT: ALL PASS" if not bad else f"RESULT: {bad} FAILED")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
