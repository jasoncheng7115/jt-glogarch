# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright (C) 2026 Jason Cheng (Jason Tools)
"""UDP syslog listener for receiving nginx audit logs."""

from __future__ import annotations

import asyncio
import re
from datetime import datetime
from typing import Any
from urllib.parse import parse_qs, unquote, urlparse

from glogarch.audit import names as N
from glogarch.audit.parser import (
    parse_syslog_payload, parse_syslog_hostname,
    parse_nginx_json, process_raw_entry, is_noise,
)
from glogarch.core.config import ApiAuditConfig, Settings
from glogarch.core.database import ArchiveDB
from glogarch.utils.logging import get_logger

# the fields a user change is told by (no secret is among them: Graylog never returns a password)
USER_FIELDS = ("roles", "permissions", "account_status", "email", "full_name", "first_name", "last_name",
               "timezone", "session_timeout_ms", "read_only", "service_account", "startpage")


def user_state(u: dict) -> dict:
    return {k: u.get(k) for k in USER_FIELDS if k in u}


def user_changes(old: dict | None, new: dict) -> str:
    """What a user change did, short: "roles +Admin −Reader; email a@x → b@x". Without an earlier state,
    the roles it now has (the change the audit needs most)."""
    roles = sorted(str(r) for r in (new.get("roles") or []))
    if not old:
        return f"roles: {', '.join(roles)}" if roles else ""
    parts = []
    for k in ("roles", "permissions"):
        if k not in new or k not in old:
            continue
        a, b = {str(x) for x in old.get(k) or []}, {str(x) for x in new.get(k) or []}
        add, rem = sorted(b - a), sorted(a - b)
        if add or rem:
            bits = [f"+{x}" for x in add[:5]] + [f"−{x}" for x in rem[:5]]
            more = len(add) + len(rem) - len(bits)
            parts.append(f"{k} {' '.join(bits)}" + (f" (+{more} more)" if more > 0 else ""))
    for k in USER_FIELDS[2:]:
        if k in new and k in old and new.get(k) != old.get(k):
            parts.append(f"{k} {str(old.get(k))[:60]} → {str(new.get(k))[:60]}")
    return "; ".join(parts) if parts else "no change to roles, permissions or account details"

log = get_logger("audit.listener")


class AuditSyslogProtocol(asyncio.DatagramProtocol):
    """asyncio UDP protocol for receiving syslog messages."""

    def __init__(self, listener: "AuditSyslogListener"):
        self.listener = listener

    def datagram_received(self, data: bytes, addr: tuple[str, int]) -> None:
        self.listener.handle_datagram(data, addr)


class AuditSyslogListener:
    """Listens for nginx syslog UDP audit messages, parses and stores them."""

    def __init__(self, config: ApiAuditConfig, db: ArchiveDB, settings: Settings):
        self.config = config
        self.db = db
        self.settings = settings
        self.transport: asyncio.DatagramTransport | None = None
        self.allowed_ips: set[str] = set()
        self.received_count: int = 0
        self.rejected_count: int = 0
        self.last_received_at: str = ""
        self._batch: list[dict] = []
        self._batch_lock = asyncio.Lock()
        self._flush_task: asyncio.Task | None = None
        self._bind_task: asyncio.Task | None = None
        self.bind_error: str = ""              # why nothing is received right now ("" = listening)
        self._refresh_task: asyncio.Task | None = None
        self._probe_failures: list[str] = []   # why each server's probe failed
        self._probe_fail_streak: int = 0       # consecutive all-servers failures
        self._token_cache: dict[str, str] = {}  # token_prefix → username
        self._token_tried: set[str] = set()  # prefixes already tried async resolve
        self._token_cache_task: asyncio.Task | None = None
        self._session_cache: dict[str, str] = {}  # session_id → username
        self._resource_cache: dict[str, str] = {}  # resource_id → name
        # recent creates: a resource made and removed between two cache refreshes is named from these
        self._creates = N.CreateLog()
        # user id -> the fields a change is told by (1.39): a PUT carries the whole user, not what changed
        self._user_snap: dict[str, dict] = {}

    async def start(self) -> None:
        """Start the UDP listener + periodic tasks."""
        if not self.config.enabled:
            log.info("API Audit disabled")
            return

        # Build initial allowed IPs
        self._build_allowed_ips_from_config()
        # Try to get cluster nodes (may fail if Graylog not ready)
        try:
            await self._refresh_allowed_ips()
        except Exception as e:
            log.warning("Could not refresh cluster IPs on startup", error=str(e))

        # A port that is taken (or a wrong listen_host) used to end the whole start-up: no web page and no
        # scheduled archiving because of the audit port. Everything else starts; this keeps trying.
        if not await self._bind():
            self._bind_task = asyncio.ensure_future(self._bind_again())

        # Periodic flush (every 5 seconds)
        self._flush_task = asyncio.ensure_future(self._periodic_flush())
        # Periodic IP refresh (every 5 minutes)
        self._refresh_task = asyncio.ensure_future(self._periodic_refresh())
        # Token → username cache (every 10 minutes)
        self._token_cache_task = asyncio.ensure_future(self._periodic_token_cache())
        # Heartbeat: detect silent audit failure
        self._heartbeat_task = asyncio.ensure_future(self._periodic_heartbeat())

    _BIND_RETRY = 60        # seconds between two tries
    _BIND_ALERT_AFTER = 5   # tries; a restart that overlaps the old process is over long before

    async def _bind(self) -> bool:
        loop = asyncio.get_running_loop()
        try:
            transport, _ = await loop.create_datagram_endpoint(
                lambda: AuditSyslogProtocol(self),
                # nosec B104 - operator-configurable via op_audit.listen_host; this is
                # only the fallback for an explicitly blank value, and the receiver
                # additionally enforces an IP allowlist.
                local_addr=(self.config.listen_host or "0.0.0.0", self.config.listen_port),  # nosec B104
            )
        except (OSError, OverflowError) as e:      # OverflowError: a port number above 65535
            err = str(e)
            if err != self.bind_error:
                log.error("Operation Audit cannot listen - no audit records are received until it can; "
                          "everything else runs on", host=self.config.listen_host or "0.0.0.0",  # nosec B104
                          port=self.config.listen_port, error=err)
            self.bind_error = err
            return False
        self.transport = transport
        self.bind_error = ""
        log.info("API Audit listener started",
                 port=self.config.listen_port,
                 allowed_ips=sorted(self.allowed_ips))
        return True

    async def _bind_again(self) -> None:
        tries = 1
        while True:
            await asyncio.sleep(self._BIND_RETRY)
            tries += 1
            if await self._bind():
                return
            if tries == self._BIND_ALERT_AFTER:
                await self._send_heartbeat_alert(
                    f"jt-glogarch cannot listen on UDP port {self.config.listen_port}: {self.bind_error}",
                    "Another program is using the port, or op_audit.listen_host is not an address of this host.")

    async def stop(self) -> None:
        if self._bind_task:
            self._bind_task.cancel()
            self._bind_task = None
        self.bind_error = ""
        if self.transport:
            self.transport.close()
            self.transport = None
        if self._flush_task:
            self._flush_task.cancel()
        if hasattr(self, '_heartbeat_task') and self._heartbeat_task:
            self._heartbeat_task.cancel()
        if self._refresh_task:
            self._refresh_task.cancel()
        if self._token_cache_task:
            self._token_cache_task.cancel()
        # Final flush
        await self._flush_batch()
        log.info("API Audit listener stopped")

    def _build_allowed_ips_from_config(self) -> None:
        """Extract IPs from config.yaml servers list."""
        for srv in self.settings.servers:
            try:
                parsed = urlparse(srv.url)
                if parsed.hostname:
                    self.allowed_ips.add(parsed.hostname)
            except Exception as e:
                log.debug("Could not parse configured server URL for the audit allowlist", error=str(e))
        # Always allow localhost
        self.allowed_ips.add("127.0.0.1")
        self.allowed_ips.add("::1")

    async def _refresh_allowed_ips(self) -> None:
        """Query Graylog Cluster API to get all node IPs."""
        import httpx
        for srv in self.settings.servers:
            try:
                auth = None
                if srv.auth_token:
                    auth = (srv.auth_token, "token")
                elif srv.username:
                    auth = (srv.username, srv.password or "")
                async with httpx.AsyncClient(
                    verify=srv.verify_ssl, timeout=10, auth=auth,
                    headers={"Accept": "application/json"},
                ) as client:
                    r = await client.get(f"{srv.url.rstrip('/')}/api/system/cluster/nodes")
                    if r.status_code == 200:
                        nodes = r.json()
                        for node_data in (nodes.values() if isinstance(nodes, dict) else []):
                            addr = node_data.get("transport_address", "")
                            try:
                                host = urlparse(f"http://{addr}").hostname or addr.split(":")[0]
                                if host:
                                    self.allowed_ips.add(host)
                            except Exception as e:
                                log.debug("Could not parse a Graylog cluster node address", error=str(e))
            except Exception as e:
                log.debug("Could not read Graylog cluster nodes for the audit allowlist", error=str(e))

    _HEARTBEAT_INTERVAL = 300   # probe every 5 minutes
    _PROBE_FAIL_ALERT = 2       # consecutive failed probes before alerting
    _HEARTBEAT_WAIT = 30        # wait 30s after probe for syslog to arrive
    _heartbeat_alerted = False
    _last_probe_time: str = ""  # ISO timestamp of last successful probe

    async def _periodic_heartbeat(self) -> None:
        """Active probe: send request through nginx and verify syslog arrives.

        Instead of passively waiting for syslog (which causes false alerts when
        nobody is using Graylog), we actively probe Graylog through nginx.
        If the HTTP response comes back but no syslog arrives, nginx forwarding
        is broken (possibly disabled maliciously).
        """
        await asyncio.sleep(60)  # initial grace period
        while True:
            await asyncio.sleep(self._HEARTBEAT_INTERVAL)
            try:
                # Skip if we never received anything (nginx not configured yet)
                if not self.last_received_at:
                    continue

                # Record syslog timestamp before probe
                ts_before = self.last_received_at

                # Send probe through nginx (HTTPS port 443)
                probe_result = await self._probe_through_nginx()

                if probe_result == "nginx_unreachable":
                    # One failed probe is not an outage. This alert was seen
                    # flapping (fire / restored / fire within 11 minutes) while
                    # a manual probe answered HTTP 200 in 50 ms — a single
                    # transient blip should not page anyone. Require two
                    # consecutive failures (~10 min) before alerting.
                    self._probe_fail_streak += 1
                    why = "; ".join(self._probe_failures) or "no reason captured"
                    if (self._probe_fail_streak >= self._PROBE_FAIL_ALERT
                            and not self._heartbeat_alerted):
                        self._heartbeat_alerted = True
                        log.warning("Audit heartbeat: nginx unreachable on all servers",
                                    consecutive_failures=self._probe_fail_streak,
                                    reasons=why)
                        await self._send_heartbeat_alert(
                            "nginx unreachable on all Graylog servers (HTTPS port 443).\n"
                            f"Reason per server: {why}")
                    else:
                        log.info("Heartbeat probe failed, waiting for a second "
                                 "consecutive failure before alerting",
                                 consecutive_failures=self._probe_fail_streak,
                                 reasons=why)
                    continue

                # Any successful probe ends the streak.
                self._probe_fail_streak = 0

                if probe_result == "no_nginx_url":
                    continue  # Can't derive nginx URL, skip

                if probe_result != "ok":
                    continue

                # Probe succeeded (HTTP response received through nginx).
                # Wait for syslog to arrive.
                await asyncio.sleep(self._HEARTBEAT_WAIT)

                # Check if new syslog arrived after our probe
                if self.last_received_at != ts_before:
                    # Syslog arrived — all good
                    if self._heartbeat_alerted:
                        self._heartbeat_alerted = False
                        log.info("Audit syslog forwarding restored")
                    continue

                # HTTP succeeded but no syslog → nginx forwarding broken
                if not self._heartbeat_alerted:
                    self._heartbeat_alerted = True
                    log.warning("Audit heartbeat: nginx responding but syslog not forwarding")
                    await self._send_heartbeat_alert(
                        "nginx is responding but syslog forwarding appears disabled.\n"
                        "HTTP probe to Graylog through nginx succeeded, "
                        "but no syslog was received.")

            except Exception as e:
                log.debug("Heartbeat check failed", error=str(e))

    async def _probe_through_nginx(self) -> str:
        """Send a GET /api/system through nginx (HTTPS :443) to generate a syslog entry.

        Returns: "ok", "nginx_unreachable", or "no_nginx_url".
        """
        import httpx

        probed = False
        self._probe_failures = []
        for srv in self.settings.servers:
            try:
                parsed = urlparse(srv.url)
                host = parsed.hostname
                if not host:
                    continue

                # Derive nginx URL: same host, HTTPS port 443
                nginx_url = f"https://{host}"

                auth = None
                if srv.auth_token:
                    auth = (srv.auth_token, "token")
                elif srv.username:
                    auth = (srv.username, srv.password or "")

                async with httpx.AsyncClient(
                    verify=srv.verify_ssl, timeout=10, auth=auth,
                    headers={"Accept": "application/json"},
                ) as client:
                    r = await client.get(f"{nginx_url}/api/system")
                    if r.status_code in (200, 401, 403):
                        # Any response means nginx is alive and forwarded
                        probed = True
                        log.debug("Heartbeat probe OK", nginx_url=nginx_url,
                                  status=r.status_code)
            except Exception as e:
                # WARNING, not debug: this is the direct cause of an operator
                # alert. Logged at debug it was dropped by the service's INFO
                # level, so "nginx unreachable" arrived with no way to find out
                # why — timeout, certificate, DNS, all indistinguishable.
                reason = f"{type(e).__name__}: {e}"
                self._probe_failures.append(f"{srv.name} — {reason}")
                log.warning("Heartbeat probe failed", server=srv.name,
                            nginx_url=f"https://{host}", error=reason)

        if not probed:
            return "nginx_unreachable"
        return "ok"

    async def _send_heartbeat_alert(
            self, detail: str,
            hint: str = "Please check nginx syslog configuration on all Graylog nodes.") -> None:
        """Send heartbeat alert notification."""
        try:
            from glogarch.notify.sender import send_notification, NotifyEvent, _t
            body = (
                f"{detail}\n"
                f"Last syslog: {self.last_received_at or 'never'}\n"
                f"{hint}"
            )
            await send_notification(NotifyEvent.AUDIT_ALERT, _t("audit_alert_title"), body)
        except Exception as e:
            log.warning("Audit heartbeat alert notification failed - the alert was NOT delivered", error=str(e))

    async def _periodic_refresh(self) -> None:
        """Refresh allowed IPs every 5 minutes."""
        while True:
            await asyncio.sleep(300)
            try:
                old_count = len(self.allowed_ips)
                await self._refresh_allowed_ips()
                if len(self.allowed_ips) != old_count:
                    log.info("Allowed IPs refreshed", count=len(self.allowed_ips))
            except Exception as e:
                log.warning("Periodic allowed-IP refresh failed - the allowlist may be stale", error=str(e))

    async def _refresh_token_cache(self) -> None:
        """Query Graylog Users API to build token_prefix → username map.

        Strategy:
        1. Get all users from GET /api/users
        2. For each user with tokens, try per-user endpoint GET /api/users/{name}/tokens
           which returns actual token values (the user list endpoint may not)
        3. Map token_value[:8] → username
        """
        import httpx
        for srv in self.settings.servers:
            try:
                auth = None
                if srv.auth_token:
                    auth = (srv.auth_token, "token")
                elif srv.username:
                    auth = (srv.username, srv.password or "")
                async with httpx.AsyncClient(
                    verify=srv.verify_ssl, timeout=10, auth=auth,
                    headers={"Accept": "application/json"},
                ) as client:
                    r = await client.get(f"{srv.url.rstrip('/')}/api/users")
                    if r.status_code != 200:
                        continue
                    users = r.json().get("users", [])
                    for user in users:
                        uname = user.get("username", "")
                        if not uname:
                            continue
                        # Try tokens from user list first (fast path)
                        got_token = False
                        for tok in user.get("tokens", []):
                            tv = tok.get("token", "")
                            if tv and len(tv) >= 8:
                                self._token_cache[tv[:8]] = uname
                                got_token = True
                        # Fallback: per-user token endpoint returns actual values
                        if not got_token and user.get("tokens"):
                            try:
                                tr = await client.get(
                                    f"{srv.url.rstrip('/')}/api/users/{uname}/tokens")
                                if tr.status_code == 200:
                                    tdata = tr.json()
                                    tlist = tdata if isinstance(tdata, list) else tdata.get("tokens", [])
                                    for tok in tlist:
                                        tv = tok.get("token", "")
                                        if tv and len(tv) >= 8:
                                            self._token_cache[tv[:8]] = uname
                            except Exception as e:
                                log.debug("Could not read tokens for a Graylog user", error=str(e))
                self._token_tried.clear()  # reset async resolve attempts
                log.debug("Token cache refreshed", entries=len(self._token_cache))
                return  # One server is enough
            except Exception as e:
                log.warning("Token cache refresh failed - token users will fall back to IP resolution", error=str(e))

    async def _refresh_ip_user_cache(self) -> None:
        """Build IP → username cache and backfill records without username.

        Strategy:
        1. Query Graylog API for human users (exclude system accounts)
        2. If only 1 human user → use as default for all records
        3. If multiple → use login history to map IP → user
        4. Backfill DB records that have no username
        """
        try:
            # 1. Get human users from Graylog API
            human_users = await self._get_human_users()

            # 2. If only 1 human user, use as default
            if len(human_users) == 1:
                default_user = human_users[0]
                if not self._session_cache.get("_default_user"):
                    log.info("Single admin user detected, using as default",
                             user=default_user)
                self._session_cache["_default_user"] = default_user
            elif human_users:
                self._session_cache.pop("_default_user", None)

            # 3. Build from DB: login records that have username in body
            rows = self.db.conn.execute(
                "SELECT DISTINCT remote_addr, username FROM api_audit "
                "WHERE username != '' AND username != '-' "
                "ORDER BY id DESC LIMIT 200"
            ).fetchall()
            for r in rows:
                ip = r["remote_addr"]
                user = r["username"]
                if ip and user:
                    self._session_cache[f"ip:{ip}"] = user

            # 4. Backfill DB records without username — delegate to the locked
            #    helper so we don't race the shared sqlite3 connection with
            #    long-running exporter/importer writes.
            ip_user_pairs: list[tuple[str, str]] = []
            for ip_key, user in list(self._session_cache.items()):
                if not ip_key.startswith("ip:"):
                    continue
                ip_user_pairs.append((ip_key[3:], user))
            default = self._session_cache.get("_default_user", "")
            backfill_count = self.db.backfill_audit_usernames(ip_user_pairs, default)
            if backfill_count:
                log.info("Backfilled audit usernames", count=backfill_count)

        except Exception as e:
            log.warning("IP→user cache refresh failed", error=str(e))

    async def _get_human_users(self) -> list[str]:
        """Query Graylog API for human (non-system) user accounts.

        Includes external (LDAP/SSO) users — they are real users who make API calls.
        Only filters out Graylog built-in system service accounts.
        """
        import httpx
        system_users = {"graylog-sidecar", "graylog-forwarder", "graylog-report",
                        "graylog-datanode", "graylog-web"}
        for srv in self.settings.servers:
            try:
                auth = None
                if srv.auth_token:
                    auth = (srv.auth_token, "token")
                elif srv.username:
                    auth = (srv.username, srv.password or "")
                async with httpx.AsyncClient(
                    verify=srv.verify_ssl, timeout=10, auth=auth,
                    headers={"Accept": "application/json"},
                ) as client:
                    r = await client.get(f"{srv.url.rstrip('/')}/api/users")
                    if r.status_code == 200:
                        users = []
                        for u in r.json().get("users", []):
                            name = u.get("username", "")
                            if name and name not in system_users:
                                users.append(name)
                        return users
            except Exception as e:
                log.debug("Could not list Graylog users for the IP-user cache", error=str(e))
        return []

    async def _periodic_token_cache(self) -> None:
        """Refresh caches: resources every 5 min, IP→user every 2 min, tokens every 10 min."""
        # Initial load — build all caches immediately on startup
        # stored entries first: it reads only our own DB, so it must not wait on Graylog
        try:
            await self._backfill_names()
        except Exception as e:
            log.warning("Could not name stored audit entries shown by id", error=str(e))
        try:
            await self._refresh_resource_cache()
        except Exception as e:
            log.warning("Initial resource cache load failed - target names will be unresolved until the next refresh", error=str(e))
        try:
            await self._refresh_token_cache()
        except Exception as e:
            log.warning("Initial token cache load failed - token users will fall back to IP resolution", error=str(e))
        try:
            await self._refresh_ip_user_cache()
        except Exception as e:
            log.warning("Initial IP-user cache load failed - usernames may be blank until the next refresh", error=str(e))
        cycle = 0
        while True:
            await asyncio.sleep(120)  # every 2 minutes
            cycle += 1
            try:
                await self._refresh_ip_user_cache()
            except Exception as e:
                log.warning("Periodic IP-user cache refresh failed", error=str(e))
            if cycle % 3 == 0:  # every 6 minutes
                try:
                    await self._refresh_resource_cache()
                except Exception as e:
                    log.warning("Periodic resource cache refresh failed - target names may be stale", error=str(e))
            if cycle % 5 == 0:  # every 10 minutes
                try:
                    await self._refresh_token_cache()
                except Exception as e:
                    log.warning("Periodic token cache refresh failed", error=str(e))

    async def _resolve_session(self, session_id: str, entry: dict) -> None:
        """Resolve a Graylog session ID to a username via API.

        Uses the session ID itself as Basic Auth credentials to query
        GET /api/system/sessions — Graylog returns the username for that session.
        Falls back to default_user if resolution fails.
        """
        import httpx
        for srv in self.settings.servers:
            try:
                # Use session ID as Basic Auth: base64(sessionId:session)
                async with httpx.AsyncClient(
                    verify=srv.verify_ssl, timeout=5,
                    auth=(session_id, "session"),
                    headers={"Accept": "application/json"},
                ) as client:
                    r = await client.get(f"{srv.url.rstrip('/')}/api/system/sessions")
                    if r.status_code == 200:
                        data = r.json()
                        user = data.get("username", "")
                        if user and data.get("is_valid"):
                            self._session_cache[session_id] = user
                            entry["username"] = user
                            return
            except Exception as e:
                log.debug("Could not resolve a Graylog session to a username", error=str(e))
        # Fallback: use IP cache or default user
        remote = entry.get("remote_addr", "")
        ip_user = self._session_cache.get(f"ip:{remote}", "")
        default = self._session_cache.get("_default_user", "")
        fallback = ip_user or default
        if fallback and entry.get("username") == session_id:
            entry["username"] = fallback

    def _resolve_target_name(self, uri: str, method: str = "") -> str:
        """Extract resource ID from URI and resolve to human-readable name."""
        # Match patterns like /api/.../inputs/XXXX or /api/.../inputstates/XXXX
        m = re.search(r"/api/(?:system|cluster)/(?:inputs|inputstates)/([a-f0-9]{24})", uri)
        if m:
            rid = m.group(1)
            return self._resource_cache.get(f"input:{rid}", f"input:{rid[:8]}...")
        m = re.search(r"/api/streams/([a-f0-9]{24})", uri)
        if m:
            rid = m.group(1)
            return self._resource_cache.get(f"stream:{rid}", f"stream:{rid[:8]}...")
        # API tokens: name the token, not just its owner. On DELETE the last
        # segment may be the token VALUE itself (Graylog accepts id-or-token),
        # so only a Mongo-style id is ever shown — never a secret.
        m = re.search(r"/api/users/([^/]+)/tokens(?:/([^/?]+))?", uri)
        if m:
            owner = unquote(m.group(1))
            tok = unquote(m.group(2) or "")
            if tok and re.fullmatch(r"[a-f0-9]{24}", tok):
                return f"{owner} / token {tok[:8]}..."
            if tok and method == "POST":
                return f"{owner} / token '{tok[:64]}'"
            return f"{owner} / token"
        m = re.search(r"/api/users/([a-f0-9]{24})(?:/|$)", uri)
        if m:
            rid = m.group(1)
            return self._resource_cache.get(f"user:{rid}", rid)
        m = re.search(r"/api/users/([^/]+?)(?:/|$)", uri)
        if m and m.group(1) not in ("tokens",):
            return m.group(1)  # username in URI (e.g. /api/users/admin)
        m = re.search(r"/api/system/indices/index_sets/([a-f0-9]{24})", uri)
        if m:
            rid = m.group(1)
            return self._resource_cache.get(f"indexset:{rid}", f"indexset:{rid[:8]}...")
        m = re.search(r"/api/events/definitions/([a-f0-9]{24})", uri)
        if m:
            rid = m.group(1)
            return self._resource_cache.get(f"event:{rid}", f"event:{rid[:8]}...")
        m = re.search(r"/api/(?:views|dashboards)/([a-f0-9]{24})", uri)
        if m:
            rid = m.group(1)
            return self._resource_cache.get(f"view:{rid}", f"view:{rid[:8]}...")
        m = re.search(r"/api/system/pipelines/(pipeline|rule)/([a-f0-9]{24})", uri)
        if m:
            kind, rid = m.group(1), m.group(2)
            return self._resource_cache.get(f"pipeline_{kind}:{rid}", f"{kind}:{rid[:8]}...")
        m = re.search(r"/api/system/lookup/(?:tables|adapters|caches)/([a-f0-9]{24}|[^/]+)", uri)
        if m:
            rid = m.group(1)
            return self._resource_cache.get(f"lookup:{rid}", rid)
        m = re.search(r"/api/events/notifications/([a-f0-9]{24})", uri)
        if m:
            rid = m.group(1)
            return self._resource_cache.get(f"event_notif:{rid}", f"notif:{rid[:8]}...")
        # Outputs
        m = re.search(r"/api/system/outputs/([a-f0-9]{24})", uri)
        if m:
            rid = m.group(1)
            return self._resource_cache.get(f"output:{rid}", f"output:{rid[:8]}...")
        # Authentication service backends
        m = re.search(r"/api/system/authentication/services/backends/([a-f0-9]{24})", uri)
        if m:
            rid = m.group(1)
            return self._resource_cache.get(f"auth_backend:{rid}", f"backend:{rid[:8]}...")
        # Content packs (UUID with dashes)
        m = re.search(r"/api/system/content_packs/([a-f0-9\-]{36})", uri)
        if m:
            cpid = m.group(1)
            return self._resource_cache.get(f"content_pack:{cpid}", cpid)
        # Deflector cycle contains index set ID
        m = re.search(r"/api/(?:system|cluster)/deflector/([a-f0-9]{24})/cycle", uri)
        if m:
            rid = m.group(1)
            return self._resource_cache.get(f"indexset:{rid}", f"indexset:{rid[:8]}...")
        # GRN in share URLs: grn::::dashboard:ID, grn::::stream:ID, etc.
        m = re.search(r"grn::::(\w+):\s*([a-f0-9]{24})", uri)
        if m:
            rtype, rid = m.group(1), m.group(2)
            cache_map = {
                "dashboard": f"view:{rid}",
                "search": f"view:{rid}",
                "stream": f"stream:{rid}",
                "event_definition": f"event:{rid}",
                "notification": f"event_notif:{rid}",
            }
            cache_key = cache_map.get(rtype, "")
            if cache_key:
                return self._resource_cache.get(cache_key, f"{rtype}:{rid[:8]}...")
            return f"{rtype}:{rid[:8]}..."
        return ""

    async def _backfill_names(self) -> None:
        """Stored entries shown by id (a resource made and removed between two refreshes, or a
        Graylog 7 create whose title sat under `entity`) get the name their create gave."""
        if self.db is None:
            return
        rows = await asyncio.to_thread(self.db.api_audit_rows_to_name, sorted(N.CREATE_KIND))
        pairs = N.fill_stored(rows)
        if pairs:
            n = await asyncio.to_thread(self.db.set_api_audit_target_names, pairs)
            log.info("Named stored audit entries", count=n)

    @staticmethod
    async def _paged(client, url: str, key: str, max_pages: int = 50) -> list[dict]:
        """Every element of a paginated Graylog list (one page of 100 missed the rest)."""
        out: list[dict] = []
        sep = "&" if "?" in url else "?"
        for page in range(1, max_pages + 1):
            r = await client.get(f"{url}{sep}per_page=100&page={page}")
            if r.status_code != 200:
                break
            d = r.json()
            items = d.get(key) or d.get("elements") or []
            out.extend(i for i in items if isinstance(i, dict))
            total = d.get("total") or 0
            if not items or len(items) < 100 or len(out) >= total:
                break
        return out

    async def _refresh_resource_cache(self) -> None:
        """Cache Graylog resource IDs → names (inputs, streams, etc.)."""
        # Build into a FRESH dict and swap at the end. Mutating the live
        # cache in place never removed anything, so IDs of deleted Graylog
        # resources accumulated for the life of the process; clearing it
        # first would instead leave a window where lookups return blanks.
        _new: dict[str, str] = {}
        _snap: dict[str, dict] = {}
        import httpx
        for srv in self.settings.servers:
            try:
                auth = None
                if srv.auth_token:
                    auth = (srv.auth_token, "token")
                elif srv.username:
                    auth = (srv.username, srv.password or "")
                async with httpx.AsyncClient(
                    verify=srv.verify_ssl, timeout=10, auth=auth,
                    headers={"Accept": "application/json"},
                ) as client:
                    # Inputs
                    r = await client.get(f"{srv.url.rstrip('/')}/api/system/inputs")
                    if r.status_code == 200:
                        for inp in r.json().get("inputs", []):
                            _new[f"input:{inp['id']}"] = inp.get("title", inp["id"])
                    # Streams
                    r = await client.get(f"{srv.url.rstrip('/')}/api/streams")
                    if r.status_code == 200:
                        for s in r.json().get("streams", []):
                            _new[f"stream:{s['id']}"] = s.get("title", s["id"])
                    # Index sets
                    r = await client.get(f"{srv.url.rstrip('/')}/api/system/indices/index_sets")
                    if r.status_code == 200:
                        for s in r.json().get("index_sets", []):
                            _new[f"indexset:{s['id']}"] = s.get("title", s["id"])
                    # Views / Dashboards
                    for v in await AuditSyslogListener._paged(client, f"{srv.url.rstrip('/')}/api/views", "views"):
                        _new[f"view:{v['id']}"] = v.get("title", v["id"])
                    # Lookup tables, adapters, caches
                    for path, key in (("tables", "lookup_tables"), ("adapters", "data_adapters"),
                                      ("caches", "caches")):
                        for t in await AuditSyslogListener._paged(client, f"{srv.url.rstrip('/')}/api/system/lookup/{path}", key):
                            _new[f"lookup:{t['id']}"] = t.get("title", t["id"])
                    # Pipelines
                    r = await client.get(f"{srv.url.rstrip('/')}/api/system/pipelines/pipeline")
                    if r.status_code == 200:
                        for p in (r.json() if isinstance(r.json(), list) else []):
                            _new[f"pipeline_pipeline:{p['id']}"] = p.get("title", p["id"])
                    # Pipeline rules
                    r = await client.get(f"{srv.url.rstrip('/')}/api/system/pipelines/rule")
                    if r.status_code == 200:
                        for p in (r.json() if isinstance(r.json(), list) else []):
                            _new[f"pipeline_rule:{p['id']}"] = p.get("title", p["id"])
                    # Event definitions
                    for e in await AuditSyslogListener._paged(client, f"{srv.url.rstrip('/')}/api/events/definitions",
                                               "event_definitions"):
                        _new[f"event:{e['id']}"] = e.get("title", e["id"])
                    # Event notifications
                    for n in await AuditSyslogListener._paged(client, f"{srv.url.rstrip('/')}/api/events/notifications",
                                               "notifications"):
                        _new[f"event_notif:{n['id']}"] = n.get("title", n["id"])
                    # Outputs
                    r = await client.get(f"{srv.url.rstrip('/')}/api/system/outputs")
                    if r.status_code == 200:
                        for o in r.json().get("outputs", []):
                            _new[f"output:{o['id']}"] = o.get("title", o["id"])
                    # Authentication service backends
                    r = await client.get(f"{srv.url.rstrip('/')}/api/system/authentication/services/backends")
                    if r.status_code == 200:
                        for b in r.json().get("backends", []):
                            bid = b.get("id", "")
                            if bid:
                                _new[f"auth_backend:{bid}"] = b.get("title", bid)
                    # Content packs (UUID with dashes)
                    r = await client.get(f"{srv.url.rstrip('/')}/api/system/content_packs?per_page=100")
                    if r.status_code == 200:
                        for cp in r.json().get("content_packs", []):
                            cpid = cp.get("id", "")
                            if cpid:
                                _new[f"content_pack:{cpid}"] = cp.get("name", cpid)
                    # Users (ID → username, for share grantee resolution)
                    r = await client.get(f"{srv.url.rstrip('/')}/api/users")
                    if r.status_code == 200:
                        for u in r.json().get("users", []):
                            uid = u.get("id", "")
                            uname = u.get("username", "")
                            if uid and uname:
                                full = u.get("full_name") or uname
                                _new[f"user:{uid}"] = full
                                _snap[uid] = user_state(u)
                    log.debug("Resource cache refreshed", total=len(_new))
                # the first server that answers is enough. This was a `return`, which skipped the swap
                # below: the cache stayed empty and every audit target showed a bare id.
                break
            except Exception as e:
                log.warning("Resource cache refresh failed - audit target names will be stale", error=str(e))

        if _new:
            self._resource_cache = _new
        if _snap:
            self._user_snap = _snap

    def _describe_user_change(self, entry: dict, uri: str, body_raw: str) -> None:
        """A user change names the account and what changed (1.39): Graylog 7 edits by id and sends the
        whole user, so the account comes from the body and the change from the last known state."""
        import json as _json
        try:
            body = _json.loads(body_raw) if body_raw and body_raw != "-" else None
        except ValueError as e:
            log.debug("User change body is not JSON", error=str(e)[:80])
            return
        if not isinstance(body, dict) or not body.get("username"):
            return
        m = re.search(r"/api/users/(?:id/)?([a-f0-9]{24})(?:/|$|\?)", uri)
        uid = m.group(1) if m else str(body.get("id") or "")
        name = str(body.get("username"))[:100]
        change = user_changes(self._user_snap.get(uid), body)
        target = entry.get("target_name") or ""
        if not target or re.fullmatch(r"[a-f0-9]{24}", target):
            target = name
        entry["target_name"] = (f"{target} · {change}" if change else target)[:500]
        if uid and str(entry.get("status_code", "")).startswith("2"):
            self._user_snap[uid] = user_state(body)     # the next change is told against this one

    def _resolve_token_username(self, username: str) -> str:
        """If username is token:XXXXXXXX..., try to resolve from cache."""
        if not username.startswith("token:"):
            return username
        prefix = username[6:].rstrip(".")  # "token:abcd1234..." → "abcd1234"
        resolved = self._token_cache.get(prefix)
        if resolved:
            return f"{resolved} (token)"
        return username

    async def _resolve_token_via_api(self, full_token: str, entry: dict) -> None:
        """Resolve unresolved token by querying per-user token endpoints."""
        import httpx
        prefix = full_token[:8]
        if prefix in self._token_tried:
            return
        self._token_tried.add(prefix)
        for srv in self.settings.servers:
            try:
                auth = None
                if srv.auth_token:
                    auth = (srv.auth_token, "token")
                elif srv.username:
                    auth = (srv.username, srv.password or "")
                async with httpx.AsyncClient(
                    verify=srv.verify_ssl, timeout=10, auth=auth,
                    headers={"Accept": "application/json"},
                ) as client:
                    r = await client.get(f"{srv.url.rstrip('/')}/api/users")
                    if r.status_code != 200:
                        continue
                    for user in r.json().get("users", []):
                        uname = user.get("username", "")
                        if not uname:
                            continue
                        tr = await client.get(
                            f"{srv.url.rstrip('/')}/api/users/{uname}/tokens")
                        if tr.status_code != 200:
                            continue
                        tdata = tr.json()
                        tlist = tdata if isinstance(tdata, list) else tdata.get("tokens", [])
                        for tok in tlist:
                            tv = tok.get("token", "")
                            if tv and len(tv) >= 8 and tv[:8] == prefix:
                                self._token_cache[prefix] = uname
                                entry["username"] = f"{uname} (token)"
                                log.info("Token resolved via API", user=uname)
                                return
            except Exception as e:
                log.debug("Could not resolve a token prefix to a username via the Graylog API", error=str(e))

    async def _periodic_flush(self) -> None:
        """Flush batch to DB every 5 seconds."""
        while True:
            await asyncio.sleep(5)
            await self._flush_batch()

    async def _flush_batch(self) -> None:
        """Write accumulated entries to DB."""
        async with self._batch_lock:
            if not self._batch:
                return
            batch = self._batch[:]
            self._batch.clear()
            self._overflow_logged = False   # re-arm the drop warning
        try:
            count = self.db.insert_api_audit_batch(batch)
            if count:
                log.debug("Flushed audit entries", count=count)

                # Check for sensitive operations and notify
                if self.config.alert_sensitive:
                    sensitive = [e for e in batch if e.get("is_sensitive")]
                    if sensitive:
                        await self._notify_sensitive(sensitive)
        except Exception as e:
            log.error("Failed to flush audit batch", error=str(e))

    @staticmethod
    def _format_sensitive_body(entries: list[dict]) -> tuple[str, int]:
        """Format the body of a sensitive-operation notification.

        Deduplicate by (username, remote_addr, operation, target_name, status_code).
        remote_addr is in the key so the same user appearing from two different
        IPs (a security-relevant signal) doesn't get merged into one line.

        Returns (body_text, distinct_groups).
        """
        groups: dict[tuple, int] = {}
        for e in entries:
            key = (e.get("username", "?"), e.get("remote_addr", ""),
                   e.get("operation", "?"), e.get("target_name", ""),
                   e.get("status_code", 0))
            groups[key] = groups.get(key, 0) + 1

        lines: list[str] = []
        for (user, ip, op, target, status), count in list(groups.items())[:5]:
            user_part = f"{user}@{ip}" if ip else user
            target_part = f" [{target}]" if target else ""
            count_part = f" ×{count}" if count > 1 else ""
            lines.append(f"{user_part} — {op}{target_part} → {status}{count_part}")
        if len(groups) > 5:
            lines.append(f"... +{len(groups) - 5} more")
        return "\n".join(lines), len(groups)

    async def _notify_sensitive(self, entries: list[dict]) -> None:
        """Send notification for sensitive API operations."""
        try:
            from glogarch.notify.sender import send_notification, NotifyEvent, _t
            body, n_groups = self._format_sensitive_body(entries)
            title = _t("sensitive_title", n=n_groups)
            await send_notification(NotifyEvent.SENSITIVE_API_OPERATION, title, body)
        except Exception as e:
            log.warning("Failed to send sensitive operation notification", error=str(e))

    _MAX_BATCH_PENDING = 10000  # Drop if batch grows too large (DoS protection)
    _MAX_PACKET_SIZE = 65536    # Ignore oversized UDP packets

    def handle_datagram(self, data: bytes, addr: tuple[str, int]) -> None:
        """Process a received UDP syslog datagram."""
        src_ip = addr[0]

        # IP allowlist check
        if self.allowed_ips and src_ip not in self.allowed_ips:
            self.rejected_count += 1
            if self.rejected_count % 100 == 1:
                log.warning("Rejected audit syslog from unknown IP",
                            ip=src_ip, total_rejected=self.rejected_count)
            return

        # DoS protection: drop if batch queue too large or packet oversized
        if len(data) > self._MAX_PACKET_SIZE:
            return
        if len(self._batch) > self._MAX_BATCH_PENDING:
            # Dropping an audit record must never be silent — this is a
            # compliance trail. Log at most once per flush so a burst cannot
            # itself flood the log.
            if not getattr(self, "_overflow_logged", False):
                self._overflow_logged = True
                log.warning("Audit batch full — DISCARDING records; the DB is not "
                            "keeping up with the syslog rate",
                            pending=len(self._batch), limit=self._MAX_BATCH_PENDING)
            return

        self.received_count += 1
        self.last_received_at = datetime.utcnow().isoformat() + "Z"

        # Parse syslog → JSON → structured entry
        payload = parse_syslog_payload(data)
        if not payload:
            return
        raw = parse_nginx_json(payload)
        if not raw:
            return

        # Fallback: if nginx JSON server_name is empty (no server_name directive
        # in nginx server block), use the hostname from the syslog envelope.
        if not raw.get("server_name"):
            hostname = parse_syslog_hostname(data)
            if hostname:
                raw["server_name"] = hostname

        # Skip background polling noise
        method = raw.get("method", "")
        uri = raw.get("uri", "")
        if is_noise(method, uri):
            return

        entry = process_raw_entry(raw, max_body_size=self.config.max_body_size)
        auth_type = entry.pop("_auth_type", "")
        full_token = entry.pop("_full_token", "")
        cookie_session = entry.pop("_cookie_session", "")
        username = entry.get("username", "")
        remote_addr = entry.get("remote_addr", "")

        # Login request — extract username from request body JSON
        if entry.get("operation") == "auth.login":
            body = raw.get("request_body") or ""
            if body and body != "-":
                try:
                    import json as _json
                    body_data = _json.loads(body)
                    body_user = body_data.get("username", "")
                    if body_user:
                        entry["username"] = body_user
                        username = body_user
                        self._session_cache[f"ip:{remote_addr}"] = body_user
                        log.info("Login detected", ip=remote_addr, user=body_user)
                except Exception as e:
                    log.debug("Could not parse a login request body for the username", error=str(e))

        # Resolve token → username
        if auth_type == "token":
            resolved = self._resolve_token_username(username)
            if resolved != username:
                entry["username"] = resolved
            elif full_token:
                # Cache miss — resolve asynchronously via per-user token API
                asyncio.get_event_loop().create_task(
                    self._resolve_token_via_api(full_token, entry)
                )
        # Resolve session → username via Graylog API
        elif auth_type == "session" and username:
            resolved = self._session_cache.get(username)
            if resolved:
                entry["username"] = resolved
            else:
                # Async resolve — will update entry before batch flush
                log.debug("Session resolve queued", session=username[:8],
                          op=entry.get("operation"))
                asyncio.get_event_loop().create_task(
                    self._resolve_session(username, entry)
                )
        elif not auth_type and cookie_session:
            # No Authorization header but cookie has session ID — resolve it
            resolved = self._session_cache.get(cookie_session)
            if resolved:
                entry["username"] = resolved
            else:
                asyncio.get_event_loop().create_task(
                    self._resolve_session(cookie_session, entry)
                )
        elif not auth_type and not username:
            # No Authorization header and no cookie — use IP cache or default user
            ip_user = self._session_cache.get(f"ip:{remote_addr}", "")
            default = self._session_cache.get("_default_user", "")
            if ip_user:
                entry["username"] = ip_user
            elif default:
                entry["username"] = default

        # Fill server_name if empty (nginx $server_name may be blank)
        if not entry.get("server_name") and self.settings.servers:
            entry["server_name"] = self.settings.servers[0].name

        # Resolve target resource name (input/stream/user ID → human name)
        target_name = self._resolve_target_name(uri, method)
        if target_name:
            entry["target_name"] = target_name
        if entry.get("operation") == "user.modify":
            self._describe_user_change(entry, uri, raw.get("request_body") or "")

        # For search operations, extract the query
        if entry.get("operation") in ("search.execute", "search.create", "search.update") and not entry.get("target_name"):
            # GET /api/search/universal/relative?query=xxx
            qs = entry.get("query_string", "")
            if qs:
                params = parse_qs(qs)
                q = params.get("query", params.get("q", [""]))[0]
                if q:
                    q = unquote(q)
                    entry["target_name"] = q[:100] + ("..." if len(q) > 100 else "")
            # POST /api/views/search/sync — query is in body
            if not entry.get("target_name"):
                body_raw = raw.get("request_body") or ""
                if body_raw and body_raw != "-":
                    try:
                        import json as _json
                        body_obj = _json.loads(body_raw)
                        for qobj in body_obj.get("queries", []):
                            q = qobj.get("query", {}).get("query_string", "")
                            if q and q != "*":
                                entry["target_name"] = q[:100] + ("..." if len(q) > 100 else "")
                                break
                    except Exception as e:
                        log.debug("Could not extract the search query from the request body", error=str(e))

        # For create/modify operations, extract title/name/username from request body
        if not entry.get("target_name"):
            t = N.body_target(entry.get("operation", ""), raw.get("request_body") or "")
            if t:
                entry["target_name"] = t

        # an id the cache does not know (made and removed between two refreshes): the create that made it
        m = N.PLACEHOLDER_RE.match(entry.get("target_name") or "")
        if m and N.PLACEHOLDER_KIND.get(m.group(1)):
            title = self._creates.match(N.PLACEHOLDER_KIND[m.group(1)], m.group(2))
            if title:
                entry["target_name"] = title

        # Fallback: extract meaningful segment from URI for operations without target
        if not entry.get("target_name"):
            op = entry.get("operation", "")
            # Map operation prefixes to URI segment extraction
            uri_hints = {
                "cluster_config": r"/api/system/cluster_config/([^/?]+)",
                "field_mapping": r"/api/system/indices/mappings",
                "processing": r"/api/system/(?:processing|messageprocessors)/(\w+)",
                "deflector": r"/api/(?:system|cluster)/deflector",
                "index": r"/api/system/indexer/indices/([^/]+)",
                "grok": r"/api/system/grok(?:/([^/]+))?",
                "content_pack": r"/api/system/content_packs(?:/([^/]+))?",
            }
            for prefix, pattern in uri_hints.items():
                if op.startswith(prefix):
                    m = re.search(pattern, uri)
                    if m and m.lastindex:
                        entry["target_name"] = m.group(1)
                    break

        # For share operations, enrich target with grantees from body
        if entry.get("operation") == "share.modify" and entry.get("target_name"):
            body_raw = raw.get("request_body") or ""
            if body_raw and body_raw != "-":
                try:
                    import json as _json
                    body_obj = _json.loads(body_raw)
                    caps = body_obj.get("selected_grantee_capabilities", {})
                    grantees = []
                    for grn, perm in caps.items():
                        # grn::::user:ID or grn::::team:ID
                        m = re.search(r"grn::::(\w+):\s*([a-f0-9]{24})", grn)
                        if m:
                            gtype, gid = m.group(1), m.group(2)
                            if gtype == "user":
                                # Try resource cache for user ID → name
                                uname = self._resource_cache.get(f"user:{gid}", "")
                                grantees.append(f"{uname or gid[:8]} ({perm})")
                            else:
                                grantees.append(f"{gtype}:{gid[:8]} ({perm})")
                    if grantees:
                        entry["target_name"] += " → " + ", ".join(grantees[:3])
                except Exception as e:
                    log.debug("Could not derive grantee names for a sharing operation", error=str(e))

        # For logout, use the username as target
        if entry.get("operation") == "auth.logout" and not entry.get("target_name"):
            entry["target_name"] = entry.get("username", "")

        self._creates.record(entry.get("operation", ""), entry.get("timestamp", ""),
                             entry.get("request_time_ms", 0.0), entry.get("target_name", ""),
                             entry.get("status_code", 0))

        # Queue for batch insert
        asyncio.get_event_loop().create_task(self._enqueue(entry))

    async def _enqueue(self, entry: dict) -> None:
        async with self._batch_lock:
            self._batch.append(entry)

    def get_status(self) -> dict:
        return {
            "enabled": self.config.enabled,
            "listening": self.transport is not None,
            "bind_error": self.bind_error,
            "port": self.config.listen_port,
            "received": self.received_count,
            "rejected": self.rejected_count,
            "last_received_at": self.last_received_at,
            "allowed_ips": sorted(self.allowed_ips),
            "heartbeat_alert": self._heartbeat_alerted,
        }
