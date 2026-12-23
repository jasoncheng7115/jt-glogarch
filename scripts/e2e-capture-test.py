#!/usr/bin/env python3
# SPDX-License-Identifier: AGPL-3.0-or-later
"""Live test of the packet-capture agent and of sending refused messages again (clusterops/capture.py,
resend.py, jt_ops_agent.py) against a TEST Graylog and a TEST jt-glogarch.

    sudo JT_URL=https://host:8990 JT_USER=admin JT_PASS=... JT_SERVER=<name in config.yaml> \\
         GL_URL=http://127.0.0.1:9000 GL_USER=admin GL_PASS=... python3 scripts/e2e-capture-test.py

Run it as root ON the Graylog host (or inside its network namespace): it starts the agent itself, without
installing a service. When jt-glogarch runs on another machine, E2E_BACK_HOST is the address it reaches
this Graylog at. The script creates two GELF inputs (port E2E_PORT, default 35515), makes OpenSearch refuse a
message in every form GELF can take, and checks that each one is found, sent again and searchable. The
inputs and the agent's row are removed afterwards; the `jt_failures` index set and stream stay.
Never run it against a production Graylog. Prints RESULT: ALL PASS and exits 0, or lists what failed."""
import gzip
import json
import os
import re
import socket
import subprocess  # nosec B404 - runs this repository's own agent file
import sys
import tempfile
import time
from pathlib import Path

import httpx

JT, GL = os.environ["JT_URL"].rstrip("/"), os.environ["GL_URL"].rstrip("/")
SERVER = os.environ["JT_SERVER"]
PORT = int(os.environ.get("E2E_PORT", "35515"))
BACK = os.environ.get("E2E_BACK_HOST", "127.0.0.1")      # where jt-glogarch reaches this Graylog's inputs
AGENT = Path(__file__).resolve().parent.parent / "glogarch/clusterops/jt_ops_agent.py"
RUN = int(time.time())
FIELD = f"e2ecap{RUN}"
ANY = "0.0.0.0"  # nosec B104 - the bind address of an input in a throwaway test Graylog
FAILED = []

jt = httpx.Client(base_url=JT, verify=False, timeout=60, follow_redirects=True)  # nosec B501 - test instance, own certificate
gl = httpx.Client(base_url=GL + "/api", timeout=60, headers={"X-Requested-By": "e2e"},
                  auth=(os.environ.get("GL_USER", "admin"), os.environ["GL_PASS"]))


def check(name, ok, more=""):
    print(("  ok    " if ok else "  FAIL  ") + name + ("" if ok else f"  {more}"), flush=True)
    if not ok:
        FAILED.append(name)
    return ok


def login():
    page = jt.get("/login").text
    tok = re.search(r'name="csrf_token" value="([^"]+)"', page).group(1)
    r = jt.post("/login", data={"csrf_token": tok, "username": os.environ.get("JT_USER", "admin"), "password": os.environ["JT_PASS"]})
    m = re.search(r'csrf[^>]*content="([^"]+)"|csrf[^"\n]{0,30}["\']([0-9a-zA-Z_.-]{20,})["\']', r.text)
    jt.headers.update({"X-CSRF-Token": (m.group(1) or m.group(2)) if m else tok, "Origin": JT, "Referer": JT + "/"})
    return "/login" not in str(r.url)


def state():
    return jt.get("/api/ops/capture", params={"server": SERVER}).json()


def gelf(value, **more):
    return json.dumps({"version": "1.1", "host": "e2e-fw", "short_message": "refused on purpose", "_" + FIELD: value, **more}).encode()


def udp(data):
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
        s.sendto(data, ("127.0.0.1", PORT))


def make_input(kind, title, **more):
    r = gl.post("/system/inputs", json={"title": title, "type": "org.graylog2.inputs.gelf." + kind, "global": True, "configuration": {
        "bind_address": ANY, "port": PORT, "recv_buffer_size": 262144, "decompress_size_limit": 8388608, "number_worker_threads": 2, **more}})
    r.raise_for_status()
    return r.json()["id"]


def wait(fn, sec=90, step=3):
    end = time.time() + sec
    while time.time() < end:
        v = fn()
        if v:
            return v
        time.sleep(step)
    return None


def main():
    if not check("sign in to jt-glogarch", login()):
        return
    inputs, proc, tmp = [], None, tempfile.TemporaryDirectory()
    try:
        inputs.append(make_input("udp.GELFUDPInput", "e2e capture udp"))
        inputs.append(make_input("tcp.GELFTCPInput", "e2e capture tcp", use_null_delimiter=True, max_message_size=2097152, tls_enable=False))
        cmd = jt.post("/api/ops/agent/command", json={"server": SERVER, "url": JT}).json()["command"]
        pin, code = re.search(r"--pinnedpubkey (\S+)", cmd).group(1).strip("'"), re.search(r"X-Code: ([\w-]+)", cmd).group(1)
        curl = ["curl", "-fsSk", "--pinnedpubkey", pin, "-H", "X-Code: " + code]
        script = subprocess.run([*curl, JT + "/api/ops/agent/install"], capture_output=True)  # nosec B603
        check("the install script is served to the pinned key", script.stdout.startswith(b"#!/bin/bash"), script.stderr[:200])
        bad = subprocess.run(["curl", "-fsSk", "--pinnedpubkey", "sha256//" + "A" * 43 + "=", JT + "/api/health"],  # nosec B603 B607
                             capture_output=True)
        check("another key is refused by curl", bad.returncode == 90, bad.returncode)
        reg = [*curl, "-H", "Content-Type: application/json", "-d", json.dumps({"host": f"e2e-{RUN}"}), JT + "/api/ops/agent/register"]
        conf = subprocess.run(reg, capture_output=True).stdout  # nosec B603
        check("the code works once", bool(conf) and subprocess.run(reg, capture_output=True).returncode == 22)  # nosec B603
        path = Path(tmp.name) / "conf.json"
        path.write_bytes(conf)
        proc = subprocess.Popen([sys.executable, "-I", str(AGENT), "--config", str(path)])  # nosec B603
        me = wait(lambda: next((a for a in state()["agents"] if a["host"] == f"e2e-{RUN}" and PORT in (a["ports"] or [])), None), 400)
        if not check("the agent watches the new inputs", bool(me), state()["agents"]):
            return
        setup = jt.post("/api/ops/resend/setup", json={"server": SERVER, "host": BACK, "port": PORT, "null_end": True})
        check("the jt_failures index set and stream are set up", setup.status_code == 200, setup.text[:200])
        udp(gelf(7))                                      # the first value decides the type: a number
        check("a number is stored", bool(wait(lambda: gl.get("/search/universal/relative", params={
            "query": f"{FIELD}:7", "range": 600, "limit": 1}, headers={"Accept": "application/json"}).json().get("total_results"))))
        want = {f"UDP-{RUN}": "udp", f"TCP-{RUN}": "tcp", f"BIG-{RUN}": "udp", f"GZ-{RUN}": "udp", f"CH-{RUN}": "udp"}
        udp(gelf(f"UDP-{RUN}"))
        with socket.create_connection(("127.0.0.1", PORT), 5) as s:
            s.sendall(gelf(f"TCP-{RUN}") + b"\0")
        udp(gelf(f"BIG-{RUN}", _pad="y" * 6000))
        udp(gzip.compress(gelf(f"GZ-{RUN}")))
        body = gelf(f"CH-{RUN}", _pad="z" * 3000)
        parts = [body[i:i + 1200] for i in range(0, len(body), 1200)]
        for i, p in enumerate(parts):
            udp(b"\x1e\x0f" + b"e2ecapt1" + bytes([i, len(parts)]) + p)

        def rows():
            return {r["value"]: r for r in state()["rows"] if r["field"] == FIELD}
        wait(lambda: set(want) <= set(rows()), 120)
        got = rows()
        for v, proto in want.items():
            check(f"found: {v.split('-')[0]}", v in got and got[v]["proto"] == proto and got[v]["named"] and got[v]["src"] == "127.0.0.1",
                  got.get(v))
        ids = [r["id"] for r in got.values()]
        text = jt.get("/api/ops/capture/message", params={"server": SERVER, "id": got[f"GZ-{RUN}"]["id"]}).json() if f"GZ-{RUN}" in got else {}
        check("the original text is shown", "refused on purpose" in str(text.get("text")), text)
        jt.post("/api/ops/resend/send", json={"server": SERVER, "ids": ids})
        check("every copy is searchable", bool(wait(lambda: ids and all(r["state"] == "arrived" for r in rows().values()), 120)),
              {v: r["state"] for v, r in rows().items()})
        again = jt.post("/api/ops/resend/send", json={"server": SERVER, "ids": ids}).json()
        check("what arrived is not sent a second time", again.get("sent") == 0, again)
        check("no copy was refused", not [r for r in state()["rows"] if r["field"].startswith("jt_failure")])
    finally:
        if proc:
            proc.terminate()
        tmp.cleanup()
        for a in state()["agents"]:
            if a["host"] == f"e2e-{RUN}":
                jt.post("/api/ops/agent/remove", json={"server": SERVER, "id": a["id"]})
        for i in inputs:
            gl.delete(f"/system/inputs/{i}")


main()
print("RESULT: ALL PASS" if not FAILED else "RESULT: FAILED: " + ", ".join(FAILED))
sys.exit(1 if FAILED else 0)
