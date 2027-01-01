#!/bin/bash
# jt-glogarch Upgrade Script
# Usage: sudo bash deploy/upgrade.sh

set -e
INSTALL_DIR="/opt/jt-glogarch"
SERVICE="jt-glogarch"

echo "=== jt-glogarch Upgrade ==="
echo ""

# Check we're root
if [ "$(id -u)" -ne 0 ]; then
    echo "Error: must run as root (sudo)"
    exit 1
fi

# Check install dir
if [ ! -d "$INSTALL_DIR/glogarch" ]; then
    echo "Error: $INSTALL_DIR not found. Is jt-glogarch installed?"
    exit 1
fi

# --- TLS / proxy options (for corporate MITM proxies or a broken CA store) ---
#   --ca-bundle <file>   verify against a custom CA (e.g. the proxy root CA)
#   --insecure           skip TLS verification for this run (like 'curl -k')
# Both also readable from the environment (JT_CA_BUNDLE / JT_INSECURE).
while [ $# -gt 0 ]; do
    case "$1" in
        --ca-bundle) JT_CA_BUNDLE="$2"; shift 2 ;;
        --ca-bundle=*) JT_CA_BUNDLE="${1#*=}"; shift ;;
        --insecure) JT_INSECURE=1; shift ;;
        -h|--help)
            echo "Usage: sudo bash deploy/upgrade.sh [--ca-bundle <file>] [--insecure]"
            exit 0 ;;
        *) echo "Unknown option: $1"; exit 1 ;;
    esac
done
if [ -f "$INSTALL_DIR/deploy/tls-env.sh" ]; then
    source "$INSTALL_DIR/deploy/tls-env.sh"
else
    export GIT_TERMINAL_PROMPT=0; GIT_TLS_OPTS=""; PIP_TLS_OPTS=""
fi

# Show current version
# From / so a run started inside $INSTALL_DIR does not import the SOURCE tree
# and report a version that the installed package may not have.
CURRENT=$(cd / && python3 -c "import glogarch; print(glogarch.__version__)" 2>/dev/null || echo "unknown")
echo "Current version: $CURRENT"

# Did python3 change under us? An OS release upgrade (Ubuntu 22.04 -> 24.04)
# moves python3 from 3.10 to 3.12, and everything pip installed for 3.10 —
# jt-glogarch and all its dependencies — is invisible to 3.12: the service
# crash-loops with "No module named ..." until this script reinstalls it.
PY_NOW=$(python3 -c 'import sys; print("%d.%d" % sys.version_info[:2])')
PY_OLD=""
if [ ! -d "/usr/local/lib/python$PY_NOW/dist-packages/glogarch" ]; then
    PY_OLD=$(ls -d /usr/local/lib/python3.*/dist-packages/glogarch 2>/dev/null \
             | sed -n 's#^/usr/local/lib/python\([0-9.]*\)/.*#\1#p' | sort -V | tail -1)
fi
if [ -n "$PY_OLD" ]; then
    echo ""
    echo "  python3 is now $PY_NOW, but jt-glogarch was installed for Python $PY_OLD"
    echo "  (the operating system was upgraded). Packages under"
    echo "  /usr/local/lib/python$PY_OLD/ are invisible to Python $PY_NOW, so the service"
    echo "  cannot start until this upgrade reinstalls everything for Python $PY_NOW."
    echo "  That takes a few minutes; archives, database and settings are not touched."
fi

# Detect PEP 668 lockdown (Ubuntu 24.04+ / Debian 12+ / Python 3.11+ ship
# /usr/lib/pythonX.Y/EXTERNALLY-MANAGED). Pass --break-system-packages when
# present so the upgrade pip call works the same way install.sh does.
EM_FILE=$(python3 -c 'import sysconfig; print(sysconfig.get_paths()["stdlib"] + "/EXTERNALLY-MANAGED")' 2>/dev/null || true)
PIP_FLAGS=""
if [ -n "$EM_FILE" ] && [ -f "$EM_FILE" ]; then
    PIP_FLAGS="--break-system-packages"
    echo "Detected PEP 668 (EXTERNALLY-MANAGED) — using --break-system-packages"
fi

# 0. Fix permissions and environment (for upgrades from older versions)
usermod -aG systemd-journal jt-glogarch 2>/dev/null || true

# Ensure git trusts the install directory (owned by jt-glogarch, not root)
git config --global --add safe.directory "$INSTALL_DIR" 2>/dev/null || true

# 1. Backup DB
echo ""
echo "[1/5] Backing up database..."
mkdir -p /var/backups/jt-glogarch
chown jt-glogarch:jt-glogarch /var/backups/jt-glogarch
# The backups hold conversations, incidents and the secrets of two-step sign-in: for the service account and its group only.
chmod o-rwx /var/backups/jt-glogarch || echo "  (could not close /var/backups/jt-glogarch to other accounts)"
# Keep stderr visible: a genuine backup failure (disk full, permissions) must
# NOT be silently swallowed — that backup is the safety net for this upgrade.
# Only the "command not present in the old version" case is an acceptable skip.
if ( cd "$INSTALL_DIR" && sudo -u jt-glogarch python3 -m glogarch db-backup --help ) >/dev/null 2>&1; then
    # Run from INSTALL_DIR so db-backup finds ./config.yaml (and thus the DB).
    if ! ( cd "$INSTALL_DIR" && sudo -u jt-glogarch python3 -m glogarch db-backup ); then
        echo "  ⚠ WARNING: database backup FAILED (see error above)."
        if read -r -p "  Continue upgrade without a fresh backup? [y/N] " _ans </dev/tty 2>/dev/null; then
            case "$_ans" in
                y|Y) echo "  Continuing without fresh backup." ;;
                *)   echo "  Aborting upgrade."; exit 1 ;;
            esac
        else
            echo "  (non-interactive) Continuing WITHOUT a fresh backup — verify the backup manually."
        fi
    fi
else
    # The installed jt-glogarch cannot run its own db-backup: a version from
    # before the command existed, or — after an OS upgrade — one installed for
    # another Python (see above), which used to skip the backup at exactly the
    # upgrade that needs it most. Python's own sqlite3 can always do it, with
    # the same online-backup API and the same file name db-backup uses.
    _db=$(sed -n 's/^database_path:[[:space:]]*//p' "$INSTALL_DIR/config.yaml" 2>/dev/null \
          | head -1 | tr -d "\"'")
    [ -n "$_db" ] || _db="jt-glogarch.db"
    case "$_db" in /*) ;; *) _db="$INSTALL_DIR/$_db" ;; esac
    if [ -f "$_db" ]; then
        _out="/var/backups/jt-glogarch/$(basename "$_db" .db)-$(date -u +%Y%m%dT%H%M%SZ).db"
        if python3 - "$_db" "$_out" <<'PYBACKUP'
import os, sqlite3, sys
os.umask(0o027)
src = sqlite3.connect(f"file:{sys.argv[1]}?mode=ro", uri=True)
dst = sqlite3.connect(sys.argv[2])
src.backup(dst)
dst.close()
src.close()
PYBACKUP
        then
            chown jt-glogarch:jt-glogarch "$_out" 2>/dev/null || true
            echo "  Backup written (Python sqlite3): $_out ($(du -h "$_out" | cut -f1))"
        else
            echo "  ⚠ WARNING: database backup FAILED (see error above)."
            if read -r -p "  Continue upgrade without a fresh backup? [y/N] " _ans </dev/tty 2>/dev/null; then
                case "$_ans" in
                    y|Y) echo "  Continuing without fresh backup." ;;
                    *)   echo "  Aborting upgrade."; exit 1 ;;
                esac
            else
                echo "  (non-interactive) Continuing WITHOUT a fresh backup — verify the backup manually."
            fi
        fi
    else
        echo "  (skip: no database at $_db yet)"
    fi
fi
find /var/backups/jt-glogarch -maxdepth 1 -type f -name '*.db' -perm /007 -exec chmod o-rwx {} + || echo "  (could not close the earlier backups to other accounts)"

# 2. Pull latest
echo ""
echo "[2/5] Pulling latest version..."
cd "$INSTALL_DIR"
# CRITICAL: guarantee user data is git-IGNORED *before* any git stash/clean/pull.
# Installs from before v1.10.3 shipped no .gitignore, so config.yaml, certs/,
# .session_secret and the DB were untracked — and `git stash -u` below would
# sweep them away and never restore them (real data loss). Writing these rules
# first makes stash/clean skip them. Idempotent; the pull later brings the
# committed .gitignore too.
for _pat in "config.yaml" "config.yaml.bak*" "*.db" "*.db-wal" "*.db-shm" \
            ".session_secret" "certs/" ".playwright/" "reports/" "backups/" \
            "jt-library/" "case-evidence/"; do
    grep -qxF "$_pat" "$INSTALL_DIR/.gitignore" 2>/dev/null || echo "$_pat" >> "$INSTALL_DIR/.gitignore"
done
# `set -e` would abort on a bare `git pull` failure (local edits to tracked
# files, e.g. a hotfix, make pull refuse) leaving a half-upgraded box. Try a
# clean pull; if it fails, auto-stash the local changes and retry so the
# upgrade proceeds. User data (config.yaml/certs/DB) is now gitignored above,
# so `git stash -u` never touches it.
# Capture stderr so we can tell a TLS/CA failure (which auto-stash can't fix)
# apart from a local-changes conflict (which it can).
# `timeout` guards against a proxy that black-holes the connection (never hang);
# $GIT_TLS_OPTS carries any --ca-bundle / --insecure choice.
_git_pull() { timeout 180 git $GIT_TLS_OPTS pull --ff-only "$@"; }
_pull_log="$(mktemp 2>/dev/null || echo "/tmp/jt-glogarch-pull.$$")"
if _git_pull 2>"$_pull_log"; then
    [ -s "$_pull_log" ] && cat "$_pull_log"      # show 'From github…' progress
    rm -f "$_pull_log"
else
    _pull_err="$(cat "$_pull_log" 2>/dev/null)"
    rm -f "$_pull_log"
    # A TLS/CA verification failure is NOT a local-changes problem — stashing
    # won't help. Detect it and print an actionable fix instead of a raw git
    # error (real field case: 'server certificate verification failed.
    # CAfile: none' = the host's system CA bundle is missing/broken, or a
    # corporate TLS-interception proxy whose root CA isn't trusted here).
    if printf '%s' "$_pull_err" | grep -qiE 'certificate verification failed|SSL certificate problem|unable to get local issuer|self.signed certificate'; then
        echo "  ⚠ ERROR: git could not verify GitHub's TLS certificate:"
        printf '      %s\n' "$_pull_err" | head -3
        echo ""
        echo "  This host cannot verify HTTPS. Pick ONE fix:"
        echo ""
        echo "  1) Broken/empty CA store ('CAfile: none') — repair it (RECOMMENDED):"
        echo "        sudo apt-get install --reinstall -y ca-certificates && sudo update-ca-certificates"
        echo ""
        echo "  2) Behind a corporate TLS proxy — trust its root CA once (SECURE):"
        echo "        sudo cp <proxy-root-ca>.crt /usr/local/share/ca-certificates/ && sudo update-ca-certificates"
        echo "     …or, without touching the system store, point this upgrade at it:"
        echo "        sudo bash deploy/upgrade.sh --ca-bundle /path/to/proxy-root-ca.crt"
        echo ""
        echo "  3) Accept the risk for this run only (like 'curl -k'):"
        echo "        sudo bash deploy/upgrade.sh --insecure"
        echo ""
        echo "  Fully offline host? Use the offline bundle (no network/TLS):"
        echo "        deploy/upgrade-offline.sh"
        exit 1
    fi
    echo "$_pull_err"
    echo "  Local changes detected — stashing before pull..."
    git stash push -u -m "jt-glogarch upgrade auto-stash" >/dev/null 2>&1 || true
    if ! _git_pull; then
        # A fast-forward is also impossible when UPSTREAM history was rewritten
        # (e.g. a force-push that removed something from old commit messages).
        # Every existing clone then has commits origin no longer contains, and
        # no amount of stashing helps: the upgrade would be blocked forever on
        # every installed site. This deployment tree is a mirror of origin — it
        # is not where anyone develops — so the recovery is to take origin's
        # history verbatim. Tracked local edits are already in the stash above,
        # and user data (config.yaml / *.db / certs/ / reports/) was gitignored
        # before it, so nothing of the operator's is discarded here.
        # >>> divergence-recovery (exercised verbatim by tests/test_upgrade_divergence.py)
        _upstream="$(git rev-parse --abbrev-ref --symbolic-full-name '@{u}' 2>/dev/null || echo origin/main)"
        timeout 180 git $GIT_TLS_OPTS fetch origin >/dev/null 2>&1 || true
        _ahead="$(git rev-list --count "$_upstream..HEAD" 2>/dev/null || echo 0)"
        _behind="$(git rev-list --count "HEAD..$_upstream" 2>/dev/null || echo 0)"
        _recovered=""
        if [ "$_ahead" -gt 0 ] && [ "$_behind" -gt 0 ]; then
            echo "  Upstream history was rewritten ($_ahead local commit(s) are no longer"
            echo "  on $_upstream). Resetting this install to $_upstream..."
            if git reset --hard "$_upstream"; then
                echo "  Reset to $_upstream ($(git rev-parse --short HEAD))."
                _recovered=1
            fi
        fi
        # <<< divergence-recovery
        if [ -z "$_recovered" ]; then
            echo "  ⚠ ERROR: 'git pull' failed even after stashing local changes."
            echo "     Resolve manually (e.g. 'git status' in $INSTALL_DIR) and re-run."
            exit 1
        fi
    fi
    echo "  (local changes saved in 'git stash' — run 'git stash list' to review)"
fi

# 2.5. Ensure op_audit config exists (new in v1.7+)
CONFIG_FILE="$INSTALL_DIR/config.yaml"
if [ -f "$CONFIG_FILE" ]; then
    if ! grep -q "op_audit:" "$CONFIG_FILE" 2>/dev/null; then
        echo ""
        echo "  Adding op_audit config (enabled by default)..."
        cat >> "$CONFIG_FILE" << 'OPAUDIT'

op_audit:
  enabled: true
  listen_port: 8991
  retention_days: 180
  max_body_size: 65536
  alert_sensitive: true
OPAUDIT
        chown jt-glogarch:jt-glogarch "$CONFIG_FILE"
    else
        # op_audit exists — ensure retention_days is present within op_audit block.
        if ! sed -n '/^op_audit:/,/^[^ ]/p' "$CONFIG_FILE" | grep -q "retention_days"; then
            echo "  Adding op_audit.retention_days: 180..."
            # Insert straight after the `op_audit:` header. The previous version
            # appended after a `listen_port` line, which does not exist in the
            # minimal block the Web UI writes (`op_audit:` + `enabled:` only) —
            # so on those hosts the sed matched nothing, changed nothing, and
            # the echo above still announced success. Verified against four real
            # block shapes: minimal, with listen_port, already-present, and
            # op_audit as the last block in the file.
            sed -i '0,/^op_audit:/{/^op_audit:/a\  retention_days: 180
}' "$CONFIG_FILE"
            chown jt-glogarch:jt-glogarch "$CONFIG_FILE"
            # Say what actually happened. An upgrade that reports an edit it did
            # not make is worse than one that admits it could not.
            if sed -n '/^op_audit:/,/^[^ ]/p' "$CONFIG_FILE" | grep -q "retention_days"; then
                echo "    added."
            else
                echo "    ⚠ could not add it automatically — set op_audit.retention_days"
                echo "      manually if you want it explicit (the built-in default 180 applies either way)."
            fi
        fi
    fi
fi

# 3. Install
echo ""
echo "[3/5] Installing..."
# --no-build-isolation builds with the system setuptools; a fresh Python (after
# an OS upgrade) may not have it yet.
if ! python3 -c "import setuptools, wheel" >/dev/null 2>&1; then
    echo "  Installing setuptools/wheel for Python $PY_NOW..."
    pip install $PIP_TLS_OPTS $PIP_FLAGS --no-cache-dir "setuptools>=68.0" wheel 2>&1 | tail -1
fi
pip install $PIP_TLS_OPTS $PIP_FLAGS --no-build-isolation --no-cache-dir --force-reinstall --no-deps "$INSTALL_DIR" 2>&1 | tail -1
# Pull in the [report] extra (Playwright) — an existing install predating PDF
# Reports won't have it; upgrades must. Deps-only, cheap when already satisfied.
# On Ubuntu 24.04 / after an OS-Python major upgrade, pip can ABORT with "Cannot
# uninstall <pkg>, RECORD file not found …installed by debian" when a dependency
# is distro-managed. Retry with --ignore-installed (installs fresh, leaves the
# Debian copies alone). This is also the recovery path after 22.04→24.04, where
# the old deps live under the previous Python and must be reinstalled.
if pip install $PIP_TLS_OPTS $PIP_FLAGS --no-build-isolation --no-cache-dir "$INSTALL_DIR"[report] > /tmp/jt-report-pip.log 2>&1; then
    tail -1 /tmp/jt-report-pip.log
else
    echo "  (deps install hit a distro-managed package — retrying with --ignore-installed)"
    pip install $PIP_TLS_OPTS $PIP_FLAGS --ignore-installed --no-build-isolation --no-cache-dir "$INSTALL_DIR"[report] 2>&1 | tail -1
fi
# Chromium browser + CJK font (best-effort; re-runnable — skips if present).
if [ -f "$INSTALL_DIR/deploy/report-deps.sh" ]; then
    source "$INSTALL_DIR/deploy/report-deps.sh"
    install_report_deps "$PIP_FLAGS"
    # Installing the browser is not proof that it RUNS (missing OS libraries are
    # the usual cause). Launch it once and say so plainly either way.
    verify_report_engine || true
fi

# 3b. Memory safety cap (drop-in — doesn't touch a customer-edited main unit).
# jt-glogarch usually shares the VM with Graylog + OpenSearch; this SOFT cgroup cap
# throttles + reclaims a runaway jt-glogarch (protecting OpenSearch/the box) but
# NEVER OOM-kills it — no hard MemoryMax, so heavy PDF reports (Chromium in the same
# cgroup) aren't killed. Created if absent; an OLD hard-cap drop-in (MemoryMax) is
# migrated to soft-only. A customer's own edit without MemoryMax is left untouched.
DROPIN=/etc/systemd/system/${SERVICE}.service.d/memory.conf
if [ ! -f "$DROPIN" ] || grep -q "MemoryMax" "$DROPIN" 2>/dev/null; then
    mkdir -p "$(dirname "$DROPIN")"
    cat > "$DROPIN" <<'EOF'
[Service]
# SOFT cap: past MemoryHigh the kernel throttles + reclaims but never OOM-kills.
# Raise on large boxes / heavy PDF-report use; lower on very small VMs.
MemoryAccounting=yes
MemoryHigh=3G
EOF
    echo "  Installed memory-cap drop-in ($DROPIN): MemoryHigh=3G (soft, no hard kill)"
    systemctl daemon-reload
fi

# 4. Restart
echo ""
echo "[4/5] Restarting service..."
systemctl restart "$SERVICE"
sleep 2

# 5. Verify
echo ""
echo "[5/5] Verifying..."
NEW=$(python3 -c "import glogarch; print(glogarch.__version__)" 2>/dev/null || echo "unknown")
HEALTH=$(curl -sk https://localhost:8990/api/health 2>/dev/null || echo '{"status":"unreachable"}')
STATUS=$(echo "$HEALTH" | python3 -c "import sys,json;print(json.load(sys.stdin).get('status','?'))" 2>/dev/null || echo "?")

echo ""
echo "=== Upgrade Complete ==="
echo "  $CURRENT → $NEW"
echo "  Health: $STATUS"
if [ -n "$PY_OLD" ]; then
    echo "  Reinstalled for Python $PY_NOW (was $PY_OLD). /usr/local/lib/python$PY_OLD/ is no"
    echo "  longer used by jt-glogarch and can be removed once you have checked nothing else needs it."
fi

# Principle 3: an upgrade must NEVER stop scheduled archiving. "scheduler
# running" is not enough — an enabled schedule that failed to register never
# fires, while the Schedules page still shows a plausible "next run" computed
# from the cron expression. /api/health reports "<registered>/<enabled>".
SCHED=$(echo "$HEALTH" | python3 -c "import sys,json;print(json.load(sys.stdin).get('schedules_registered') or '?')" 2>/dev/null || echo "?")
echo "  Schedules registered: $SCHED"

if [ "$STATUS" != "healthy" ]; then
    echo ""
    echo "⚠ Service may not be healthy. Check: journalctl -u $SERVICE -f"
    echo "$HEALTH" | python3 -c "import sys,json;[print('   -',i) for i in json.load(sys.stdin).get('issues',[])]" 2>/dev/null || true
    exit 1
fi

case "$SCHED" in
    ?*/?*)
        if [ "${SCHED%%/*}" != "${SCHED##*/}" ]; then
            echo ""
            echo "⚠ Some enabled schedules are NOT registered — they will never run."
            echo "  Check the Schedules page and journalctl -u $SERVICE for the reason."
            exit 1
        fi
        ;;
esac
