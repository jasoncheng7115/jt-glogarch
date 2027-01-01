#!/bin/bash
# End-to-end archive round-trip test (part of the release test plan).
#
# Exercises the real pipeline against a live Graylog + OpenSearch:
#   [1] Graylog API-mode archive (export)
#   [2] OpenSearch-direct archive (export)
#   [3] GELF import of an archive back into a Graylog GELF TCP input
#   [4] OpenSearch Bulk import (writes straight to OpenSearch — NOT covered by [3])
#   [5] Re-export dedup: already-archived time is skipped in the QUERY (guards the
#       "export stuck at 0%" bug) while a punched GAP is still re-exported exactly
#   [6] A deleted archive FILE is detected by verify and self-healed on re-export
#   [8] A 4-SHARD index is scanned completely (production has 4 shards, this
#       cluster has 1 — the blind spot that hid a real record-dropping bug)
#   [9] An API export overflows one millisecond (10,500 msgs) and an OpenSearch
#       Direct re-run fetches EXACTLY the missing 500 through the coverage hole
#   [10] The archive index and the look back (1.53) find a seeded connection in the
#       archives of BOTH export modes, with its count, source and account
#   [11] Off-site copies (1.65) of both modes' archives on another disk, then a restore drill
#       from the original AND from the copy; a damaged copy must fail; no drill index stays behind
#   [12] An index that is MERGED while it is scanned (Graylog optimises every index
#       after it rotates) is read completely and once, and its point in time is closed
#   [13] db-rebuild into an empty database gives the same archives, record counts and
#       checksums as the lost one (both export modes); a file copied back is available again
#
# Uses throwaway configs + DBs + archive dirs under /tmp, so it never touches
# the live service's database. A GELF TCP input must be listening on GELF_PORT.
# Run as root on the target host.
#
# Required: GL_PASS (Graylog admin password).
# Optional: GL_URL (http://localhost:9000), OS_URL (http://localhost:9200),
#           GL_USER (admin), GELF_PORT (32202), SEED (300).
set -u

GL_URL="${GL_URL:-http://localhost:9000}"
OS_URL="${OS_URL:-http://localhost:9200}"
GL_USER="${GL_USER:-admin}"
GL_PASS="${GL_PASS:?set GL_PASS to the Graylog admin password}"
GELF_PORT="${GELF_PORT:-32202}"
SEED="${SEED:-300}"
# How much history the export steps cover. The defaults reproduce the original
# behaviour on a quiet test cluster. On a BUSY cluster (a production Graylog
# ingesting hundreds of thousands of messages an hour) `--days 3` means tens of
# millions of documents and hours of load, so set E2E_WINDOW_HOURS to bound it
# — every step still runs, just over less history.
#   E2E_WINDOW_HOURS=2 bash scripts/e2e-archive-test.sh
E2E_WINDOW_HOURS="${E2E_WINDOW_HOURS:-0}"      # 0 = use --days, as before
if [ "$E2E_WINDOW_HOURS" != "0" ]; then
    WIN_FROM="$(date -u -d "$E2E_WINDOW_HOURS hours ago" +%Y-%m-%dT%H:%M:%S)"
    RANGE1="--from $WIN_FROM"
    RANGE3="--from $WIN_FROM"
    echo "  (bounded window: last ${E2E_WINDOW_HOURS}h, from $WIN_FROM UTC)"
else
    RANGE1="--days 1"
    RANGE3="--days 3"
fi
LB_IP="198.18.$((RANDOM % 254 + 1)).$((RANDOM % 254 + 1))"     # new in every run (benchmark range, never real traffic)
W=/tmp/e2e-archive
FAIL=0

echo "=== jt-glogarch e2e archive round-trip test ==="
rm -rf "$W"; mkdir -p "$W/arch_api" "$W/arch_os"

# Graylog relative-search count over the last 24h (URL-encoded query). 24h so a
# re-import that lands 8h earlier — the naive-Taipei-vs-UTC timestamp offset, see
# CLAUDE.md "Restore / Re-import" — is still inside the window.
count() {
    curl -s -u "$GL_USER:$GL_PASS" -H "Accept: application/json" -H "X-Requested-By: cli" \
        "$GL_URL/api/search/universal/relative?query=$1&range=86400&limit=0" \
        | python3 -c 'import sys,json;print(json.load(sys.stdin).get("total_results",-1))' 2>/dev/null || echo -1
}

# Detect OpenSearch auth (none / admin).
if [ "$(curl -s -m5 -o /dev/null -w '%{http_code}' "$OS_URL/_cluster/health")" = "200" ]; then
    OS_USER=""; OS_PASS=""
else
    OS_USER="$GL_USER"; OS_PASS="$GL_PASS"
fi

# The concrete index new messages are written to.
write_index() {
    curl -s -m10 -u "$OS_USER:$OS_PASS" "$OS_URL/_alias/graylog_deflector" \
        | python3 -c 'import sys,json;print(next(iter(json.load(sys.stdin)),""))' 2>/dev/null
}

# Graylog answers 204 when it ACCEPTS the cycle; on a busy host the alias moves later. Exporting
# before that finds the data still in the write index, which OpenSearch Direct skips by design.
cycle_and_wait() {
    local before now i
    before="$(write_index)"
    curl -s -u "$GL_USER:$GL_PASS" -H "X-Requested-By: cli" -X POST \
        "$GL_URL/api/cluster/deflector/cycle" -o /dev/null -w '  cycle -> http %{http_code}\n'
    for i in $(seq 0 119); do
        now="$(write_index)"
        if [ -n "$now" ] && [ "$now" != "$before" ]; then
            echo "  write index moved $before -> $now after ${i}s"; return 0
        fi
        sleep 1
    done
    echo "FAIL: the write index is still ${before:-unknown} 120s after the cycle"; FAIL=1
}

mkcfg() {   # $1=name  $2=archdir  $3=export_mode
    cat > "$W/cfg_$1.yaml" <<YAML
servers:
  - {name: local, url: $GL_URL, username: $GL_USER, password: $GL_PASS, verify_ssl: false}
default_server: local
export_mode: $3
export: {base_path: $2}
opensearch: {hosts: ["$OS_URL"], username: "$OS_USER", password: "$OS_PASS", verify_ssl: false}
import: {gelf_host: localhost, gelf_port: $GELF_PORT, gelf_protocol: tcp}
database_path: $W/db_$1.db
log_level: WARNING
YAML
}
mkcfg api "$W/arch_api" api          # separate DBs so cross-mode dedup can't
mkcfg os  "$W/arch_os"  opensearch   # hide one mode's data from the other
chown -R jt-glogarch:jt-glogarch "$W"
PYA="sudo -u jt-glogarch python3 -m glogarch --config $W/cfg_api.yaml"
PYO="sudo -u jt-glogarch python3 -m glogarch --config $W/cfg_os.yaml"

# --- Seed data via GELF TCP so there is something to archive ---
python3 - "$GELF_PORT" "$SEED" "$LB_IP" <<'PYEOF'
import socket, json, sys, time
port, n, lb = int(sys.argv[1]), int(sys.argv[2]), sys.argv[3]
s = socket.create_connection(("127.0.0.1", port), timeout=10)
for i in range(n):
    s.sendall((json.dumps({"version": "1.1", "host": "e2e-test",
                           "short_message": f"e2e archive test msg {i}",
                           "level": 6, "_e2e": "1"}) + "\0").encode())
    time.sleep(0.002)
for i in range(5):                       # for step [10]: contacts to look for in the archives later
    s.sendall((json.dumps({"version": "1.1", "host": "e2e-fw", "level": 6,
                           "short_message": f"srcip=192.0.2.77 dstip={lb} action=accept",
                           "_src_ip": "192.0.2.77", "_dst_ip": lb, "_action": "accept", "_user_name": "e2e-user"}) + "\0").encode())
s.close(); print(f"  seeded {n} GELF messages")
PYEOF
echo "  waiting 20s for Graylog to index..."; sleep 20
seeded="$(count '%2A')"
echo "  1h message count after seed: $seeded"
[ "${seeded:-0}" -ge 1 ] 2>/dev/null || { echo "FAIL: seed not indexed"; FAIL=1; }

# Cycle the deflector so the active write index seals → becomes OS-exportable
# (OpenSearch-direct export always skips the current active write index).
echo "  cycling deflector so the seed index seals..."
cycle_and_wait
echo "  waiting 15s for index ranges to recompute..."; sleep 15

echo "=== [1] Graylog API-mode archive ==="
$PYA export --mode api $RANGE1 --no-resume 2>&1 | tail -3
na="$(find "$W/arch_api" -name '*.json.gz' | wc -l)"
echo "  API archives produced: $na"
[ "$na" -ge 1 ] || { echo "FAIL: API export produced no archive"; FAIL=1; }

echo "=== [2] OpenSearch-direct archive ==="
$PYO export --mode opensearch $RANGE1 --no-resume 2>&1 | tail -3
no="$(find "$W/arch_os" -name '*.json.gz' | wc -l)"
echo "  OS archives produced: $no"
[ "$no" -ge 1 ] || { echo "FAIL: OpenSearch export produced no archive"; FAIL=1; }

echo "=== [10] Archive index and look back ==="
for m in api os; do
    if sudo -u jt-glogarch python3 - "$W/cfg_$m.yaml" "$LB_IP" <<'PYEOF'
import sys, time
from glogarch.archive import index_builder as IB
from glogarch.core.config import load_settings
from glogarch.core.database import ArchiveDB
from glogarch.security import retro_run as RR
st = load_settings(sys.argv[1]); st.security.archive_index = True
db = ArchiveDB(st.database_path); db.connect()
IB.build(st, db, seconds=300)
ix = IB.status(st, db)
lb = RR.start_values(st, db, sys.argv[2] + "\n198.19.255.254", "e2e")
end = time.time() + 300
while lb.status == "running" and time.time() < end:
    time.sleep(0.5)
r = lb.result or {}
v = next(iter(r.get("values", [])), {})
print(f"  {sys.argv[1].split('_')[-1]}: {ix['indexed']}/{ix['archives']} archives indexed, {ix['bytes']} bytes; "
      f"count={v.get('count')} sources={v.get('sources')} accounts={v.get('accounts')} absent={r.get('absent')}")
ok = (ix["archives"] > 0 and ix["indexed"] == ix["archives"] and lb.status == "done" and v.get("count") == 5
      and v["sources"][0][:3] == ["192.0.2.77", 5, 5] and v["accounts"][0][0] == "e2e-user" and r["absent"] == ["198.19.255.254"])
db.close(); sys.exit(0 if ok else 1)
PYEOF
    then echo "  PASS: the look back found the seeded connection in the $m archives"
    else echo "FAIL: look back over the $m archives"; FAIL=1; fi
done

echo "=== [11] Off-site copies and restore drill ==="
NAS=/dev/shm/jt-e2e-nas          # memory: another disk than $W, as a mounted NAS is
rm -rf "$NAS"; mkdir -p "$NAS"; chown jt-glogarch: "$NAS"
for m in api os; do
    if sudo -u jt-glogarch python3 - "$W/cfg_$m.yaml" "$NAS/$m" <<'PYEOF'
import hashlib, os, sys
from pathlib import Path
import httpx
import glogarch.notify.sender as S
from glogarch.core.config import OffsiteConfig, load_settings
from glogarch.core.database import ArchiveDB
from glogarch.offsite import drill as D, runner as R, targets as T
async def _quiet(*a, **k): pass
S.notify_offsite_failed = S.notify_drill_failed = _quiet
st = load_settings(sys.argv[1]); nas = Path(sys.argv[2]); nas.mkdir()
st.offsite = OffsiteConfig(enabled=True, path=str(nas), site_id="e" * 32)
db = ArchiveDB(st.database_path); db.connect()
T.make(st.offsite, st.export.base_path).check("create")
r = R.run(st, db, "manual:offsite"); s = R.status(st, db)
root = Path(st.export.base_path)
same = all(hashlib.sha256((nas / f.relative_to(root)).read_bytes()).digest() == hashlib.sha256(f.read_bytes()).digest()
           for f in root.rglob("*.json.gz"))
again = R.run(st, db, "manual:offsite")
print(f"  {nas.name}: {s['copied']}/{s['archives']} archives copied, identical={same}; a second run copied {again.get('copied')}")
ok = s["archives"] > 0 and s["copied"] == s["archives"] and same and not again.get("copied")
st.restore_drill.max_messages = 100_000_000
for src in ("local", "offsite"):
    st.restore_drill.source = src
    d = D.run(st, db, "manual:drill", "e2e")
    print(f"  drill from {src}: {d['status']} {d['indexed']}/{d['expected']} records, {d['sampled']} compared, {d['seconds']} s {d['error'] or ''}")
    ok = ok and d["status"] == "passed" and d["indexed"] == d["expected"] > 0 and d["sampled"] > 0
for f in nas.rglob("*.json.gz"):                      # one changed byte in every copy
    b = bytearray(f.read_bytes()); b[len(b) // 2] ^= 1; os.chmod(f, 0o600); f.write_bytes(b)
d = D.run(st, db, "manual:drill", "e2e")
print(f"  drill from a damaged copy: {d['status']} ({d['error']})")
ok = ok and d["status"] == "failed"
o = st.opensearch
left = httpx.get(o.hosts[0] + "/_cat/indices/jt-restore-drill-*?h=index", verify=False,
                 auth=(o.username, o.password) if o.username else None).text.strip()
print(f"  drill indices left: {left or 'none'}")
db.close(); sys.exit(0 if ok and not left else 1)
PYEOF
    then echo "  PASS: $m archives copied, restored from both places, damage noticed"
    else echo "FAIL: off-site copies / restore drill of the $m archives"; FAIL=1; fi
done
rm -rf "$NAS"

echo "=== [3] GELF import back into :$GELF_PORT ==="
yest="$(date -d 'yesterday' +%Y-%m-%d)"
imp_out="$($PYA import --mode gelf --from "$yest" \
    --target-api-url "$GL_URL" --target-api-username "$GL_USER" --target-api-password "$GL_PASS" 2>&1)"
echo "$imp_out" | grep -E 'Messages sent|indexer failures|Reconciliation|Import completed|Archives:' | tail -6
# Authoritative success = the importer's own compliance reconciliation:
# messages actually sent (>0) AND zero indexer failures.
sent="$(echo "$imp_out" | grep -oE 'Messages sent: [0-9,]+' | grep -oE '[0-9,]+' | tr -d ',' | tail -1)"
if [ "${sent:-0}" -gt 0 ] 2>/dev/null && echo "$imp_out" | grep -q '0 indexer failures'; then
    echo "  PASS: imported $sent messages with 0 indexer failures (compliance OK)"
else
    echo "FAIL: import did not complete cleanly"; FAIL=1
fi
echo "  waiting 20s for re-indexing..."; sleep 20
echo "  (24h Graylog count now: $(count '%2A') — re-imported messages land 8h earlier per the Taipei/UTC offset)"

echo "=== [4] OpenSearch Bulk import ==="
# Bulk writes STRAIGHT to OpenSearch (no Graylog), so step [3] does not cover it.
# This gap is how a "json.load the whole archive" OOM risk survived in the bulk
# path long after the GELF path was converted to streaming. Verify docs land.
osc() {   # curl against OpenSearch, with auth only if the cluster needs it
    if [ -n "$OS_USER" ]; then curl -s -u "$OS_USER:$OS_PASS" "$@"; else curl -s "$@"; fi
}
BIDX="jt_e2e_bulk"
osc -X DELETE "$OS_URL/${BIDX}*" >/dev/null 2>&1
# Do NOT pre-create the index/alias. Preflight must provision the Graylog index
# set AND cycle it so Graylog creates the first write index — that is the real
# first-import path, and it was broken (every first bulk import to a new pattern
# failed with "deflector alias does not exist"). Pre-creating it here both hid
# that bug and raced with Graylog's own provisioning, which silently replaced
# the index we had just written into.
bulk_out="$($PYO import --mode bulk --from "$yest" \
    --target-index-pattern "$BIDX" \
    --target-api-url "$GL_URL" --target-api-username "$GL_USER" \
    --target-api-password "$GL_PASS" 2>&1)"
echo "$bulk_out" | grep -iE 'indexed|failed|messages sent|import completed|archives:' | tail -5
sleep 5
# Count across the WHOLE index pattern, not a hardcoded _0: bulk writes through
# the deflector alias, and preflight may cycle it onto a new index (${BIDX}_1…),
# so checking only _0 can report 0 while the data is really there.
bcount="$(osc "$OS_URL/${BIDX}*/_count" \
    | python3 -c 'import sys,json;print(json.load(sys.stdin).get("count",-1))' 2>/dev/null || echo -1)"
echo "  docs actually in OpenSearch (${BIDX}*): $bcount"
if [ "${bcount:-0}" -gt 0 ] 2>/dev/null && ! echo "$bulk_out" | grep -qiE 'Traceback|MemoryError'; then
    echo "  PASS: bulk import wrote $bcount docs to OpenSearch"
else
    echo "FAIL: bulk import wrote no docs (or crashed)"
    echo "$bulk_out" | tail -15
    FAIL=1
fi
# Clean up after ourselves. Bulk import creates a Graylog Stream + Index Set per
# target pattern, so without this every run leaves one behind for good. Use the
# product's own command (it deletes the stream first, then the index set —
# Graylog refuses to drop an index set a stream still writes to).
$PYO streams-cleanup --prefix "$BIDX" --yes 2>&1 | grep -iE 'deleted|failed' | sed 's/^/  /'
osc -X DELETE "$OS_URL/${BIDX}*" >/dev/null 2>&1   # any index the cleanup missed

# [4b] Bulk import of an API-MODE archive. API archives store ISO-8601
# timestamps (what the REST API returns); Graylog's index template REJECTS
# ISO on the `timestamp` date field, so this exact combination once failed on
# EVERY document (380,961/380,961 at a live site) while OS-export→bulk stayed
# green — the only path e2e used to cover.
echo "=== [4b] Bulk import of an API-mode archive (ISO timestamps) ==="
BIDX2="jt_e2e_bulkapi"
osc -X DELETE "$OS_URL/${BIDX2}*" >/dev/null 2>&1
bulk2_out="$($PYA import --mode bulk --from "$yest"     --target-index-pattern "$BIDX2"     --target-api-url "$GL_URL" --target-api-username "$GL_USER"     --target-api-password "$GL_PASS" 2>&1)"
echo "$bulk2_out" | grep -iE 'indexed|failed|import completed' | tail -3
sleep 5
b2count="$(osc "$OS_URL/${BIDX2}*/_count"     | python3 -c 'import sys,json;print(json.load(sys.stdin).get("count",-1))' 2>/dev/null || echo -1)"
echo "  docs actually in OpenSearch (${BIDX2}*): $b2count"
if [ "${b2count:-0}" -gt 0 ] 2>/dev/null && ! echo "$bulk2_out" | grep -qi 'mapper_parsing_exception'; then
    echo "  PASS: API-mode archive bulk-imported ($b2count docs, no mapper_parsing)"
else
    echo "FAIL: API-archive bulk import wrote no docs / hit mapper_parsing_exception"
    echo "$bulk2_out" | tail -8
    FAIL=1
fi
$PYO streams-cleanup --prefix "$BIDX2" --yes >/dev/null 2>&1
osc -X DELETE "$OS_URL/${BIDX2}*" >/dev/null 2>&1

echo "=== [5] Re-export dedup: skip archived time, still refill gaps ==="
# Guards the "export stuck at 0% for 14h" class of bug: de-dup must happen in the
# QUERY (so an already-archived index is skipped instantly instead of dragging
# hundreds of millions of documents across the network), while a GAP must still
# be re-exported — getting that wrong loses data silently.
W5="$W/dedup"; mkdir -p "$W5/arch"
cat > "$W5/cfg.yaml" <<YAML
servers:
  - {name: local, url: $GL_URL, username: $GL_USER, password: $GL_PASS, verify_ssl: false}
default_server: local
export_mode: opensearch
export: {base_path: $W5/arch}
opensearch: {hosts: ["$OS_URL"], username: "$OS_USER", password: "$OS_PASS", verify_ssl: false}
database_path: $W5/db.db
log_level: WARNING
YAML
chown -R jt-glogarch:jt-glogarch "$W5"
P5="sudo -u jt-glogarch python3 -m glogarch --config $W5/cfg.yaml"
$P5 export --mode opensearch $RANGE3 --no-resume >/dev/null 2>&1
sum5() { sudo -u jt-glogarch python3 -c "import sqlite3;c=sqlite3.connect('$W5/db.db');print(c.execute('SELECT COALESCE(SUM(message_count),0) FROM archives WHERE status=\"completed\"').fetchone()[0])"; }
base="$(sum5)"
echo "  first export archived: $base records"
if [ "${base:-0}" -le 0 ] 2>/dev/null; then
    echo "FAIL: dedup test could not archive anything to work with"; FAIL=1
else
    # (a) re-run with everything covered -> must add nothing, and be quick
    t0=$(date +%s)
    out5="$($P5 export --mode opensearch $RANGE3 --no-resume 2>&1)"
    el=$(( $(date +%s) - t0 ))
    again="$(sum5)"
    echo "  re-export added $(( again - base )) records in ${el}s (expect 0)"
    if [ "$again" != "$base" ]; then
        echo "FAIL: re-export duplicated data ($base -> $again)"; FAIL=1
    elif ! echo "$out5" | grep -qiE "Nothing left to export|Excluding already-archived"; then
        echo "FAIL: re-export did not use query-level dedup (would re-scan everything)"; FAIL=1
    else
        echo "  PASS: already-archived time skipped at the query level"
    fi
    # (b) punch a GAP and confirm exactly that gap is re-exported
    gap="$(sudo -u jt-glogarch python3 - <<PY
import sqlite3, os
c = sqlite3.connect("$W5/db.db")
rows = c.execute("SELECT id,message_count,file_path FROM archives "
                 "WHERE status='completed' ORDER BY time_from").fetchall()
mid = rows[len(rows)//2]
try: os.remove(mid[2])
except OSError: pass
c.execute("DELETE FROM archives WHERE id=?", (mid[0],)); c.commit()
print(mid[1])
PY
)"
    $P5 export --mode opensearch $RANGE3 --no-resume >/dev/null 2>&1
    filled="$(sum5)"
    echo "  gap of $gap records removed; after re-export total=$filled (expect $base)"
    if [ "$filled" = "$base" ]; then
        echo "  PASS: gap re-exported exactly, nothing duplicated"
    else
        echo "FAIL: gap not restored correctly ($base expected, got $filled)"; FAIL=1
    fi
fi

echo "=== [6] Deleted archive FILE: verify detects it, re-export self-heals ==="
# The dedup in [5] trusts the DATABASE. So if an archive FILE disappears while
# its row survives, the export must not keep skipping that time forever. verify
# marks such a row `missing`, and because dedup only counts `completed` rows the
# next export re-archives exactly that range. This is the safety net for the
# whole query-level dedup design — assert the chain end to end.
if [ "${base:-0}" -gt 0 ] 2>/dev/null; then
    victim="$(sudo -u jt-glogarch python3 - <<PY
import sqlite3
c = sqlite3.connect("$W5/db.db")
r = c.execute("SELECT file_path,message_count FROM archives "
              "WHERE status='completed' ORDER BY time_from").fetchall()
m = r[len(r) // 2]
print(f"{m[0]}|{m[1]}")
PY
)"
    vfile="${victim%|*}"; vcount="${victim#*|}"
    rm -f "$vfile"
    echo "  deleted archive file ($vcount records): $(basename "$vfile")"
    vout="$($P5 verify 2>&1)"
    echo "$vout" | grep -iE "Missing files|Valid:" | sed 's/^/    /'
    if echo "$vout" | grep -qiE "Missing files: [1-9]"; then
        echo "  PASS: verify detected the missing archive file"
    else
        echo "FAIL: verify did not detect the deleted archive file"; FAIL=1
    fi
    $P5 export --mode opensearch $RANGE3 --no-resume >/dev/null 2>&1
    healed="$(sum5)"
    echo "  completed records after re-export: $healed (expect $base)"
    if [ "$healed" = "$base" ]; then
        echo "  PASS: the missing range was re-archived automatically"
    else
        echo "FAIL: deleted archive was not self-healed ($base expected, got $healed)"; FAIL=1
    fi
fi

echo ""
echo "=== [7] Clear target index set, then import into it ==="
# This DELETES data on the target, so it is verified every release on a
# throwaway index set of our own — never on the real one. Three properties:
#   (a) the clear leaves exactly ONE index and it is empty (the fresh write index),
#   (b) the target can still ingest afterwards — the whole point,
#   (c) Graylog-internal event index sets are refused outright.
CIDX="jt_e2e_clear"
gql() { curl -s -u "$GL_USER:$GL_PASS" -H 'X-Requested-By: jt-glogarch' "$@"; }

# Provision the set + data by doing a real bulk import into it.
$PYO import --mode bulk --from "$yest" --target-index-pattern "$CIDX" \
    --target-api-url "$GL_URL" --target-api-username "$GL_USER" \
    --target-api-password "$GL_PASS" >/dev/null 2>&1
sleep 5
before_docs="$(osc "$OS_URL/${CIDX}*/_count" \
    | python3 -c 'import sys,json;print(json.load(sys.stdin).get("count",0))' 2>/dev/null || echo 0)"
echo "  seeded index set $CIDX with $before_docs docs"

clear_out="$(GL_URL="$GL_URL" GL_USER="$GL_USER" GL_PASS="$GL_PASS" CIDX="$CIDX" python3 - <<'PYEOF'
import asyncio, os, json
from glogarch.graylog.maintenance import GraylogIndexCleaner
c = GraylogIndexCleaner(api_url=os.environ["GL_URL"],
                        api_username=os.environ["GL_USER"],
                        api_password=os.environ["GL_PASS"])
async def main():
    sets = await c.list_index_sets()
    mine = next((s for s in sets if s["index_prefix"] == os.environ["CIDX"]), None)
    if not mine:
        print(json.dumps({"error": "test index set not listed"})); return
    # (c) internal event sets must never even be offered
    leaked = [s["index_prefix"] for s in sets if s["index_prefix"].startswith("gl-")]
    r = await c.clear_index_set(mine["id"])
    print(json.dumps({"before_count": mine["index_count"], "before_bytes": mine["size_bytes"],
                      "deleted": r["deleted_count"], "kept": r["write_index_kept"],
                      "leaked_internal": leaked}))
asyncio.run(main())
PYEOF
)"
echo "  clear -> $clear_out"
sleep 3
after_docs="$(osc "$OS_URL/${CIDX}*/_count" \
    | python3 -c 'import sys,json;print(json.load(sys.stdin).get("count",-1))' 2>/dev/null || echo -1)"
after_idx="$(osc "$OS_URL/_cat/indices/${CIDX}*?format=json" \
    | python3 -c 'import sys,json;print(len(json.load(sys.stdin)))' 2>/dev/null || echo -1)"
echo "  after clear: $after_idx index(es), $after_docs docs (expect 1 index, 0 docs)"

if echo "$clear_out" | grep -q '"leaked_internal": \[\]' \
   && [ "${before_docs:-0}" -gt 0 ] 2>/dev/null \
   && [ "$after_docs" = "0" ] && [ "$after_idx" = "1" ]; then
    echo "  PASS: clear emptied the index set and kept one fresh write index"
else
    echo "FAIL: clear did not leave exactly one empty index (or listed an internal set)"
    FAIL=1
fi

# (b) the target must still accept an import — a clear that wedges ingestion
# would be worse than not clearing at all.
$PYO import --mode bulk --from "$yest" --target-index-pattern "$CIDX" \
    --target-api-url "$GL_URL" --target-api-username "$GL_USER" \
    --target-api-password "$GL_PASS" >/dev/null 2>&1
sleep 5
reimp="$(osc "$OS_URL/${CIDX}*/_count" \
    | python3 -c 'import sys,json;print(json.load(sys.stdin).get("count",0))' 2>/dev/null || echo 0)"
echo "  re-import after clear: $reimp docs"
if [ "${reimp:-0}" -gt 0 ] 2>/dev/null; then
    echo "  PASS: import into the cleared index set works"
else
    echo "FAIL: target could not ingest after the clear"; FAIL=1
fi
$PYO streams-cleanup --prefix "$CIDX" --yes >/dev/null 2>&1
osc -X DELETE "$OS_URL/${CIDX}*" >/dev/null 2>&1

echo "=== [8] Multi-shard scan: every document is returned ==="
# THE blind spot this suite had for its whole life. Production Graylog indices
# have 4 shards; this test cluster has 1 — so the `search_after` cursor's
# shard-local `_doc` tiebreaker could drop records at a page boundary and no
# data-path test could ever see it. Build a 4-shard index on purpose, with many
# documents sharing each timestamp so sort keys collide across shards, and
# demand the scan return every one.
SIDX="jt_e2e_shards"
osc -X DELETE "$OS_URL/$SIDX" >/dev/null 2>&1
osc -X PUT "$OS_URL/$SIDX" -H 'Content-Type: application/json' -d '{
  "settings": {"number_of_shards": 4, "number_of_replicas": 0},
  "mappings": {"properties": {"timestamp": {"type": "date",
      "format": "uuuu-MM-dd HH:mm:ss.SSS"}, "message": {"type": "keyword"}}}}' >/dev/null 2>&1

# 40 timestamps x 30 documents = 1200 docs; every timestamp exists on several
# shards, which is exactly the collision the old cursor mishandled.
python3 - "$OS_URL" "$SIDX" <<'PYEOF' >/dev/null 2>&1
import json, sys, urllib.request
url, idx = sys.argv[1], sys.argv[2]
lines = []
n = 0
for t in range(40):
    ts = f"2026-01-01 00:{t:02d}:00.000"
    for k in range(30):
        lines.append(json.dumps({"index": {"_index": idx, "_id": f"d{n}"}}))
        lines.append(json.dumps({"timestamp": ts, "message": f"m{n}"}))
        n += 1
body = ("\n".join(lines) + "\n").encode()
req = urllib.request.Request(f"{url}/_bulk", data=body,
                             headers={"Content-Type": "application/x-ndjson"}, method="POST")
urllib.request.urlopen(req).read()
urllib.request.urlopen(urllib.request.Request(f"{url}/{idx}/_refresh", method="POST")).read()
PYEOF

shard_out="$(OS_URL="$OS_URL" SIDX="$SIDX" python3 - <<'PYEOF'
import asyncio, json, os
from glogarch.core.config import OpenSearchConfig
from glogarch.opensearch.client import OpenSearchClient, IncompleteIndexScan

CFG = OpenSearchConfig(hosts=[os.environ["OS_URL"]], verify_ssl=False)
IDX = os.environ["SIDX"]


async def scan(batch):
    seen, last, inversions = 0, None, 0
    async with OpenSearchClient(CFG) as c:
        try:
            async for docs in c.iter_index_docs(IDX, batch_size=batch,
                                                delay_between_requests_ms=0):
                for d in docs:
                    ts = d.get("timestamp")
                    if last is not None and ts is not None and ts < last:
                        inversions += 1
                    last = ts
                seen += len(docs)
        except IncompleteIndexScan as e:
            return e.fetched, inversions, "incomplete"
    return seen, inversions, "ok"


async def main():
    async with OpenSearchClient(CFG) as c:
        total = (await c.post(f"/{IDX}/_count", json={"query": {"match_all": {}}}))["count"]
        shards = await c.get_shard_count(IDX)
    # A page that lands INSIDE a group of colliding sort keys is what the old
    # cursor mishandled; 250 does not divide the 30-per-timestamp groups.
    os.environ["JT_OS_SCAN_SINGLE_CURSOR"] = "1"
    old = await scan(250)
    os.environ.pop("JT_OS_SCAN_SINGLE_CURSOR")
    new = await scan(250)
    print(json.dumps({"total": total, "shards": shards,
                      "old": old[0], "new": new[0], "inversions": new[1]}))

asyncio.run(main())
PYEOF
)"
# structlog writes to stdout, so keep only the JSON line the probe printed.
shard_json="$(echo "$shard_out" | grep '^{' | tail -1)"
echo "  $shard_json"
sfield() { echo "$shard_json" | python3 -c "import sys,json;print(json.load(sys.stdin)[\"$1\"])" 2>/dev/null || echo -1; }
s_total="$(sfield total)"
s_shards="$(sfield shards)"
s_new="$(sfield new)"
s_inv="$(sfield inversions)"
s_old="$(sfield old)"
echo "  old single cursor read $s_old of $s_total (informational — the loss is"
echo "  page-boundary dependent; tests/test_os_shard_scan.py reproduces it exactly)"
if [ "$s_shards" != "4" ]; then
    echo "FAIL: the test index is not 4 shards ($s_shards) — this step proves nothing"; FAIL=1
elif [ "$s_new" = "$s_total" ] && [ "$s_inv" = "0" ]; then
    echo "  PASS: per-shard scan returned all $s_total docs of a 4-shard index, in timestamp order"
else
    echo "FAIL: multi-shard scan returned $s_new of $s_total docs, $s_inv order inversions"; FAIL=1
fi
osc -X DELETE "$OS_URL/$SIDX" >/dev/null 2>&1

echo "=== [12] An index that is merged while it is read ==="
# Graylog optimises (force merges) an index about half a minute after it rotates,
# which is when an export reads it. `_doc`, the tiebreaker of the cursor, is
# numbered afresh by that merge. Build many small segments that share a few
# milliseconds, merge them after the first page, and demand every document once.
MIDX="jt_e2e_merge"
merge_out="$(OS_URL="$OS_URL" MIDX="$MIDX" python3 - <<'PYEOF'
import asyncio, json, os
from glogarch.core.config import OpenSearchConfig
from glogarch.opensearch.client import IncompleteIndexScan, OpenSearchClient

CFG = OpenSearchConfig(hosts=[os.environ["OS_URL"]], verify_ssl=False)
IDX, N, SEGS = os.environ["MIDX"], 30000, 15


async def build(c, shards):
    try:
        await c._request("DELETE", f"/{IDX}")
    except Exception as e:
        assert "404" in str(e), e
    await c._request("PUT", f"/{IDX}", json={
        "settings": {"number_of_shards": shards, "number_of_replicas": 0,
                     "refresh_interval": "-1", "merge.policy.segments_per_tier": 50,
                     "merge.policy.max_merge_at_once": 50},
        "mappings": {"properties": {"message": {"type": "keyword"}, "timestamp": {
            "type": "date", "format": "uuuu-MM-dd HH:mm:ss.SSS"}}}})
    per = N // SEGS
    for s in range(SEGS):
        rows = []
        for k in range(per):
            i = s * per + k
            rows.append(json.dumps({"index": {"_id": f"d{i}"}}))
            rows.append(json.dumps({"timestamp": f"2026-01-01 00:00:00.{(i * 7) % 3:03d}",
                                    "message": f"m{i}"}))
        await c._request("POST", f"/{IDX}/_bulk", content="\n".join(rows) + "\n",
                         headers={"Content-Type": "application/x-ndjson"})
        await c._request("POST", f"/{IDX}/_refresh")


async def scan(shards, live):
    async with OpenSearchClient(CFG) as c:
        await build(c, shards)
        if live:
            c._snapshots_ok = False
            c._SNAPSHOT_MAX_REOPEN = 0
        got, merged = [], False
        short = False
        try:
            async for docs in c.iter_index_docs(IDX, batch_size=1000,
                                                delay_between_requests_ms=0):
                got += [d["message"] for d in docs]
                if not merged:
                    merged = True
                    await c._request("POST", f"/{IDX}/_forcemerge",
                                     params={"max_num_segments": "1"})
                    await c._request("POST", f"/{IDX}/_refresh")
        except IncompleteIndexScan:
            short = True
        nodes = (await c._request("GET", "/_nodes/stats/indices/search"))["nodes"]
        left = sum(n["indices"]["search"].get("point_in_time_current", 0) for n in nodes.values())
        await c._request("DELETE", f"/{IDX}")
        return {"read": len(got), "once": len(set(got)), "short": short, "pits_left": left}


async def main():
    print(json.dumps({"n": N, "one": await scan(1, False), "four": await scan(4, False),
                      "live": await scan(1, True)}))

asyncio.run(main())
PYEOF
)"
merge_json="$(printf '%s\n' "$merge_out" | grep '^{' | tail -1)"
echo "  $merge_json"
if python3 -c '
import json,sys
d=json.loads(sys.argv[1]); n=d["n"]
sys.exit(0 if all(d[k]["read"]==d[k]["once"]==n and not d[k]["short"] and not d[k]["pits_left"] for k in ("one","four")) else 1)' "$merge_json" 2>/dev/null; then
  echo "  PASS: an index merged during the scan is read completely, once, and no point in time is left open"
else
  echo "FAIL: an index merged during the scan was not read completely: $(printf '%s\n' "$merge_out" | tail -5)"; FAIL=1
fi

echo "=== [9] Overflow hole: OS Direct re-run fetches exactly the missing millisecond ==="
# An API-mode export cannot read past Graylog's 10,000-per-query ceiling inside
# ONE millisecond. It archives everything else and reports the overflow — and
# its remedy ("re-run this window in OpenSearch Direct") used to fetch NOTHING,
# because the hour's API archive counted as full coverage. Seed 10,500 messages
# into a single millisecond, export via the API, then re-run OpenSearch Direct
# over the same window and require exactly the missing 500 back.
W9=/tmp/e2e-archive/ov; rm -rf "$W9"; mkdir -p "$W9/arch"
# An hour WITHOUT a burst of an earlier run: two bursts in one hour are two holes, and the re-run
# rightly brings back 1,000 (seen when the test ran twice within the hour).
for h in $(seq 0 20); do
    OV_TS="$(date -u -d "$((30 + h * 60)) minutes ago" +%Y-%m-%dT%H:%M:00.000Z)"
    ov_h="$(date -u -d "$OV_TS" '+%Y-%m-%d %H')"
    ov_old="$(curl -s -m10 -u "$OS_USER:$OS_PASS" "$OS_URL/graylog_*/_count" -H 'Content-Type: application/json' \
        -d "{\"query\":{\"bool\":{\"filter\":[{\"term\":{\"source\":\"e2e-overflow\"}},{\"range\":{\"timestamp\":{\"gte\":\"$ov_h:00:00.000\",\"lte\":\"$ov_h:59:59.999\"}}}]}}}" \
        | python3 -c 'import sys,json;print(json.load(sys.stdin).get("count",-1))' 2>/dev/null || echo -1)"
    [ "$ov_old" = "0" ] && break
done
echo "  burst hour: $ov_h (messages of earlier bursts there: $ov_old)"
python3 - "$GELF_PORT" "$OV_TS" <<'PYEOF'
import socket, json, sys, datetime
port, ts = int(sys.argv[1]), sys.argv[2]
epoch = datetime.datetime.strptime(ts, "%Y-%m-%dT%H:%M:%S.%fZ").replace(
    tzinfo=datetime.timezone.utc).timestamp()
s = socket.create_connection(("127.0.0.1", port), timeout=10)
buf = b""
for i in range(10500):
    buf += (json.dumps({"version": "1.1", "host": "e2e-overflow", "timestamp": epoch,
                        "short_message": f"overflow burst {i}", "level": 6,
                        "_e2e_overflow": "1"}) + "\0").encode()
    if len(buf) > 65536:
        s.sendall(buf); buf = b""
if buf:
    s.sendall(buf)
s.close(); print("  seeded 10,500 messages into", ts)
PYEOF
# The whole burst must be indexed BEFORE the cycle, or the late part lands in the new write index.
# Count THIS burst only: one left by an earlier run on the same stack made the wait end at once.
OV_Q="{\"query\":{\"bool\":{\"filter\":[{\"term\":{\"source\":\"e2e-overflow\"}},{\"term\":{\"timestamp\":\"$(date -u -d "$OV_TS" '+%Y-%m-%d %H:%M:%S.000')\"}}]}}}"
for i in $(seq 1 60); do
    ov_n="$(curl -s -m10 -u "$OS_USER:$OS_PASS" "$OS_URL/graylog_*/_count" -H 'Content-Type: application/json' -d "$OV_Q" \
        | python3 -c 'import sys,json;print(json.load(sys.stdin).get("count",0))' 2>/dev/null || echo 0)"
    [ "${ov_n:-0}" -ge 10500 ] && break; sleep 2
done
echo "  burst indexed: ${ov_n:-0} of 10500 after about $((i*2))s"
[ "${ov_n:-0}" -ge 10500 ] || { echo "FAIL: the burst was not fully indexed"; FAIL=1; }
cycle_and_wait
echo "  waiting 15s for index ranges to recompute..."; sleep 15
cat > "$W9/cfg.yaml" <<YAML
servers:
  - {name: local, url: $GL_URL, username: $GL_USER, password: $GL_PASS, verify_ssl: false}
default_server: local
export_mode: api
export: {base_path: $W9/arch}
opensearch: {hosts: ["$OS_URL"], username: "$OS_USER", password: "$OS_PASS", verify_ssl: false}
database_path: $W9/db.db
log_level: WARNING
YAML
chown -R jt-glogarch:jt-glogarch "$W9"
P9="sudo -u jt-glogarch python3 -m glogarch --config $W9/cfg.yaml"
OV_FROM="$(date -u -d "$OV_TS" +%Y-%m-%dT%H:00:00)"
OV_TO="$(date -u -d "$OV_TS + 1 hour" +%Y-%m-%dT%H:00:00)"
# Scoped to THE HOUR: an OpenSearch-direct run scans the whole index minus what
# is already archived (the requested window selects indices, not documents), so
# it also picks up any other not-yet-archived data in that index. The claim
# under test is about the hour with the hole: it must gain exactly the 500
# records the API could not read, and nothing already archived is re-fetched.
sum9() { sudo -u jt-glogarch python3 -c "import sqlite3;c=sqlite3.connect('$W9/db.db');print(c.execute('SELECT COALESCE(SUM(message_count),0) FROM archives WHERE status=\"completed\" AND time_from=?', ('${OV_FROM}Z',)).fetchone()[0])"; }
holes9() { sudo -u jt-glogarch python3 -c "import sqlite3;c=sqlite3.connect('$W9/db.db');print(c.execute('SELECT COUNT(*) FROM archives WHERE overflow_ms IS NOT NULL').fetchone()[0])"; }

api_out="$($P9 export --mode api --from "$OV_FROM" --to "$OV_TO" --no-resume 2>&1)"
api_n="$(sum9)"; holes="$(holes9)"
echo "  API export archived $api_n records in the hour; archives with an overflow hole: $holes"
if [ "${holes:-0}" -ge 1 ] 2>/dev/null; then
    echo "  PASS: API export recorded the overflow on the archive row"
else
    echo "FAIL: no overflow recorded — did the burst land in one millisecond? ($(echo "$api_out" | tail -2))"; FAIL=1
fi

sed -i 's/^log_level: .*/log_level: INFO/' "$W9/cfg.yaml"
$P9 export --mode opensearch --from "$OV_FROM" --to "$OV_TO" --no-resume >"$W9/os.log" 2>&1
os_rc=$?
os_n="$(sum9)"
added=$(( os_n - api_n ))
echo "  OpenSearch Direct re-run added $added records to that hour (expect 500 — the missing millisecond only)"
if [ "$added" = "500" ]; then
    echo "  PASS: the hole let OS Direct fetch exactly the unread records of that hour, nothing already archived"
else
    echo "FAIL: expected +500 in the hour, got +$added (0 = de-duplicated away; ~10,000 = the hour was re-fetched)"; FAIL=1
    echo "  OpenSearch Direct exit code $os_rc, its output:"; tail -60 "$W9/os.log" | cut -c1-400 | sed 's/^/    /'
    curl -s -u "$OS_USER:$OS_PASS" "$OS_URL/_cat/indices/graylog_*?h=index,docs.count,status" | sed 's/^/    /'
    curl -s -u "$OS_USER:$OS_PASS" "$OS_URL/_alias/graylog_deflector" | cut -c1-200 | sed 's/^/    /'; echo
fi

echo ""
echo "=== [13] Rebuild the database from the archive files ==="
# A lost database is replaced by what the files say, so the two must agree.
sed "s#^database_path: .*#database_path: $W9/rebuilt.db#" "$W9/cfg.yaml" > "$W9/cfg-rebuild.yaml"
chown jt-glogarch:jt-glogarch "$W9/cfg-rebuild.yaml"
P13="sudo -u jt-glogarch python3 -m glogarch --config $W9/cfg-rebuild.yaml"
$P13 db-rebuild --yes 2>&1 | grep -E "scanned|inserted|errors" | sed 's/^/    /'
cmp13="$(sudo -u jt-glogarch python3 - <<PY
import sqlite3
def rows(p):
    return {r[0]: r[1:] for r in sqlite3.connect(p).execute(
        "SELECT file_path, message_count, checksum_sha256, server_name, stream_id FROM archives WHERE status='completed'")}
a, b = rows("$W9/db.db"), rows("$W9/rebuilt.db")
size = sqlite3.connect("$W9/rebuilt.db").execute("SELECT COUNT(*) FROM archives WHERE original_size_bytes > file_size_bytes").fetchone()[0]
print("same" if a == b and a and size == len(b) else f"different: {len(a)} before, {len(b)} rebuilt, {sum(a[k] != b.get(k) for k in a)} not equal, {size} with a size",
      len(a), sum(r[0] for r in a.values()))
PY
)"
if [ "${cmp13%% *}" = "same" ]; then
    echo "  PASS: the rebuilt database has the same archives, record counts and checksums (${cmp13#* } archives/records)"
else
    echo "FAIL: the rebuilt database is $cmp13"; FAIL=1
fi
back="$(sudo -u jt-glogarch python3 -c "import sqlite3;print(sqlite3.connect('$W9/rebuilt.db').execute('SELECT file_path FROM archives LIMIT 1').fetchone()[0])")"
mv "$back" "$W9/aside"; $P13 verify >/dev/null 2>&1
mv "$W9/aside" "$back"; $P13 db-rebuild --yes >/dev/null 2>&1
state="$(sudo -u jt-glogarch python3 -c "import sqlite3;print(sqlite3.connect('$W9/rebuilt.db').execute('SELECT status FROM archives WHERE file_path=?', ('$back',)).fetchone()[0])")"
if [ "$state" = "completed" ]; then
    echo "  PASS: an archive marked missing is available again once its file is copied back"
else
    echo "FAIL: the archive whose file was copied back is still '$state'"; FAIL=1
fi

echo ""
echo "=== RESULT: $([ $FAIL -eq 0 ] && echo 'ALL PASS' || echo 'FAILURES') ==="
exit $FAIL
