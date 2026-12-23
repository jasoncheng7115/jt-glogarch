# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright (C) 2026 Jason Cheng (Jason Tools)
"""The one command that installs the packet-capture agent on a Graylog host.

The command carries the public key of jt-glogarch's certificate (curl's `--pinnedpubkey`), so the script
comes from this server even though its certificate is self-signed, and a one-time code in a header, so
the code is in no access log. The script never holds the agent's token: the agent's host trades the code
for it over the same pinned connection.
"""
from __future__ import annotations

import base64
import hashlib
import re
import shlex
import socket
import ssl
from pathlib import Path
from urllib.parse import urlsplit

from glogarch.clusterops import jt_ops_agent

_HOST = re.compile(r"^(\[[0-9A-Fa-f:.]+\]|[A-Za-z0-9.\-]{1,253})$")


def clean_url(text: str) -> str:
    """`https://host[:port]`, nothing else (it ends up in a shell command). ValueError otherwise."""
    u = urlsplit(str(text or "").strip().rstrip("/"))
    try:
        port = u.port
    except ValueError:
        port = -1
    host = u.netloc.rsplit(":", 1)[0] if port is not None else u.netloc
    if u.scheme != "https" or u.path or u.query or u.fragment or port == -1 or not _HOST.match(host):
        raise ValueError("The address must look like https://host:port")
    return f"https://{host}" + (f":{port}" if port is not None else "")


def _tlv(d: bytes, i: int) -> tuple[int, int, int]:
    """(tag, start of the content, end) of the DER element at `i`."""
    n, j = d[i + 1], i + 2
    if n & 0x80:
        k = n & 0x7F
        n, j = int.from_bytes(d[j:j + k], "big"), j + k
    return d[i], j, j + n


def public_key(der: bytes) -> bytes:
    """The SubjectPublicKeyInfo of a certificate, the part curl pins."""
    _, i, _ = _tlv(der, 0)               # Certificate
    _, i, _ = _tlv(der, i)               # tbsCertificate
    if der[i] == 0xA0:                   # version, absent in a v1 certificate
        i = _tlv(der, i)[2]
    for _ in range(5):                   # serial, signature, issuer, validity, subject
        i = _tlv(der, i)[2]
    return der[i:_tlv(der, i)[2]]


def pins(url: str, certfile: str) -> dict:
    """What identifies the server at `url`: read from the address itself, because a proxy in front may
    show another certificate; from jt-glogarch's own file when it cannot reach that address."""
    u = urlsplit(url)
    ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
    ctx.check_hostname = False
    ctx.verify_mode = ssl.CERT_NONE      # the certificate is only read here, nothing is sent
    try:
        with socket.create_connection((u.hostname, u.port or 443), timeout=5) as s, ctx.wrap_socket(s, server_hostname=u.hostname) as t:
            der = t.getpeercert(True)
    except OSError:
        text = Path(certfile).read_text()
        end = "-----END CERTIFICATE-----"
        der = ssl.PEM_cert_to_DER_cert(text[text.index("-----BEGIN CERTIFICATE-----"):text.index(end) + len(end)])
    return {"fingerprint": hashlib.sha256(der).hexdigest(),
            "pin": "sha256//" + base64.b64encode(hashlib.sha256(public_key(der)).digest()).decode()}


def command(url: str, pin: str, code: str) -> str:
    return (f"curl -fsSk --pinnedpubkey {shlex.quote(pin)} -H {shlex.quote('X-Code: ' + code)} "
            f"{shlex.quote(url + '/api/ops/agent/install')} | sudo bash")


def script(url: str, pin: str, code: str) -> str:
    src = Path(jt_ops_agent.__file__).read_text(encoding="utf-8")
    values = f"URL={shlex.quote(url)}\nPIN={shlex.quote(pin)}\nCODE={shlex.quote(code)}\n"
    agent = base64.encodebytes(src.encode()).decode()
    return _SCRIPT.replace("@VALUES@\n", values).replace("@AGENT@\n", agent)


# Everything is inside main(): a download cut short runs nothing.
_SCRIPT = r'''#!/bin/bash
# jt-glogarch packet-capture agent: installs one Python file and one systemd service.
main() {
set -euo pipefail
@VALUES@
DIR=/usr/local/lib/jt-ops-agent
CONF=/etc/jt-ops-agent.json
UNIT=/etc/systemd/system/jt-ops-agent.service
ACCOUNT=jt-ops-agent
fail() { echo "ERROR: $*" >&2; exit 1; }

[ "$(id -u)" = 0 ] || fail "run this as root (sudo)"
[ -d /run/systemd/system ] || fail "this host does not run systemd"
command -v curl >/dev/null || fail "curl is not installed"
PY=""
for p in /usr/bin/python3 /usr/libexec/platform-python; do
  if [ -x "$p" ] && "$p" -c 'import sys; sys.exit(sys.version_info < (3, 6))' 2>/dev/null; then PY=$p; break; fi
done
[ -n "$PY" ] || fail "Python 3.6 or later is needed (/usr/bin/python3)"

TMP=$(mktemp -d); trap 'rm -rf "$TMP"' EXIT
base64 -d > "$TMP/agent.py" <<'AGENT_END'
@AGENT@
AGENT_END
"$PY" -c 'import ast, sys; ast.parse(open(sys.argv[1], encoding="utf-8").read())' "$TMP/agent.py" || fail "the agent file is damaged"

echo "Registering this host with $URL"
( umask 077
  curl -fsSk --pinnedpubkey "$PIN" -H "X-Code: $CODE" -H "Content-Type: application/json" \
    -d "{\"host\": \"$(hostname | tr -cd 'A-Za-z0-9_.-')\"}" "$URL/api/ops/agent/register" -o "$TMP/conf.json"
) || fail "registering failed: the command works once, for 30 minutes. Get a new one on the Graylog Ops page"

# a firewall rule on this host that moves a port to an input's port: the packets show the first one
{ iptables-save -t nat; ip6tables-save -t nat; nft list ruleset; } > "$TMP/nat" 2>/dev/null || true
"$PY" - "$TMP/conf.json" "$TMP/nat" <<'PY_END'
import json, re, sys
conf = json.load(open(sys.argv[1]))
nat = open(sys.argv[2], errors="replace").read()
got = set(re.findall(r"--dport (\d+)\b[^\n]*-j REDIRECT --to-ports (\d+)\b", nat))
got |= set(re.findall(r"dport (\d+)\b[^\n]*\bredirect to :(\d+)\b", nat))
conf["redirects"] = sorted([int(a), int(b)] for a, b in got)
json.dump(conf, open(sys.argv[1], "w"), indent=1)
PY_END

id "$ACCOUNT" >/dev/null 2>&1 || useradd --system --user-group --no-create-home --home-dir /nonexistent --shell "$(command -v nologin || echo /bin/false)" "$ACCOUNT"
install -d -m 0755 "$DIR"
install -m 0644 "$TMP/agent.py" "$DIR/jt_ops_agent.py"
install -m 0640 -o root -g "$ACCOUNT" "$TMP/conf.json" "$CONF"
cat > "$DIR/uninstall.sh" <<UNINSTALL_END
#!/bin/bash
# Removes the jt-glogarch packet-capture agent from this host.
systemctl disable --now jt-ops-agent.service 2>/dev/null
rm -f "$UNIT" "$CONF"
systemctl daemon-reload
userdel "$ACCOUNT" 2>/dev/null
rm -rf "$DIR"
echo "The agent is removed. Remove its row on the Graylog Ops page too."
UNINSTALL_END
chmod 0755 "$DIR/uninstall.sh"
cat > "$UNIT" <<UNIT_END
[Unit]
Description=jt-glogarch packet-capture agent (Graylog Ops)
After=network-online.target
Wants=network-online.target

[Service]
ExecStart=$PY -I $DIR/jt_ops_agent.py --config $CONF
User=$ACCOUNT
Group=$ACCOUNT
AmbientCapabilities=CAP_NET_RAW
CapabilityBoundingSet=CAP_NET_RAW
NoNewPrivileges=yes
RestrictAddressFamilies=AF_PACKET AF_INET AF_INET6 AF_UNIX
ProtectSystem=strict
ProtectHome=yes
PrivateTmp=yes
PrivateDevices=yes
ProtectKernelModules=yes
ProtectKernelTunables=yes
ProtectControlGroups=yes
LimitCORE=0
MemoryMax=400M
MemorySwapMax=0
CPUQuota=50%
Nice=10
Restart=always
RestartSec=10

[Install]
WantedBy=multi-user.target
UNIT_END
chmod 0644 "$UNIT"
systemctl daemon-reload
systemctl enable jt-ops-agent.service >/dev/null 2>&1
systemctl restart jt-ops-agent.service
sleep 3
systemctl is-active --quiet jt-ops-agent.service || { journalctl -u jt-ops-agent -n 20 --no-pager; fail "the service did not start"; }
echo "The agent is running. Remove it later with: sudo bash $DIR/uninstall.sh"
}
main "$@"
'''
