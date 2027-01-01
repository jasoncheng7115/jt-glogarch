# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright (C) 2026 Jason Cheng (Jason Tools)
"""FastAPI application factory."""

from __future__ import annotations

import secrets
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles
from starlette.middleware.base import BaseHTTPMiddleware
from starlette.middleware.sessions import SessionMiddleware

from glogarch.core.config import get_settings
from glogarch.web import settings_rev
from glogarch.web.authz import (ACCESS_AI, ai_only_api_allowed, second_step_done, session_access,
                                 session_is_authenticated, setup_open)
from glogarch.core.database import ArchiveDB
from glogarch.scheduler.scheduler import ArchiveScheduler
from glogarch.utils.logging import get_logger, setup_logging

log = get_logger("web.app")

WEB_DIR = Path(__file__).parent
TEMPLATES_DIR = WEB_DIR / "templates"
STATIC_DIR = WEB_DIR / "static"


class SecurityHeadersMiddleware(BaseHTTPMiddleware):
    """Add security headers to all responses.

    Tuned so an OWASP ZAP baseline scan reports zero High/Medium findings:
    a Content-Security-Policy is always present (frame-ancestors/object-src/
    base-uri locked down), cookies/headers are hardened, sensitive (non-static)
    responses are marked no-store, and the Server banner is removed.

    The UI carries no inline scripts, inline event handlers, or inline style
    attributes (all via external JS event-delegation and CSS classes / CSSOM),
    so 'unsafe-inline' is not needed for either script-src or style-src.
    """

    CSP = (
        "default-src 'self'; "
        "script-src 'self'; "
        "style-src 'self'; "
        "img-src 'self' data:; "
        "font-src 'self'; "
        "connect-src 'self'; "
        "object-src 'none'; "
        "base-uri 'self'; "
        "frame-ancestors 'none'; "
        "form-action 'self'"
    )

    async def dispatch(self, request: Request, call_next):
        response = await call_next(request)
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["X-Frame-Options"] = "DENY"
        response.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
        response.headers["X-XSS-Protection"] = "1; mode=block"
        if response.headers.get("x-jt-preview"):
            # the AI chat's preview of a model-written page (routes/ai.py): its own sandboxing
            # CSP stays, and only this app may frame it
            del response.headers["x-jt-preview"]
            if "content-security-policy" not in response.headers:
                response.headers["Content-Security-Policy"] = self.CSP
            response.headers["X-Frame-Options"] = "SAMEORIGIN"
        else:
            response.headers["Content-Security-Policy"] = self.CSP
        response.headers["Permissions-Policy"] = (
            "geolocation=(), microphone=(), camera=(), payment=(), usb=()"
        )
        response.headers["Cross-Origin-Opener-Policy"] = "same-origin"
        # All subresources are same-origin, so require-corp is safe and clears
        # ZAP's COEP-missing check.
        response.headers["Cross-Origin-Embedder-Policy"] = "require-corp"
        response.headers["Cross-Origin-Resource-Policy"] = "same-origin"
        # Don't let uvicorn advertise itself (MutableHeaders has no .pop()).
        if "server" in response.headers:
            del response.headers["server"]
        # Sensitive (non-static) responses must never be cached by shared caches.
        if not request.url.path.startswith("/static/"):
            response.headers["Cache-Control"] = "no-store, max-age=0"
        elif "cache-control" not in response.headers:
            # revalidate every time (a 304 via the ETag): the ?v= in the page changes only with
            # the version, and a browser's heuristic cache kept serving the previous file after
            # a redeploy of the same version (a fixed scroll bar was still shown)
            response.headers["Cache-Control"] = "no-cache"
        if request.url.scheme == "https":
            response.headers["Strict-Transport-Security"] = "max-age=31536000; includeSubDomains"
        return response


class APIAuthMiddleware(BaseHTTPMiddleware):
    """Protect /api/* endpoints — require session authentication.

    /api/health is exempt so external monitoring tools (Prometheus blackbox,
    k8s probes, Uptime Kuma) can poll it without credentials.

    The first-run setup endpoints are also exempt: they are the only pre-auth
    write path and each self-gates to the unconfigured state (returns 403 once
    a server exists), so exposing them before login is safe.
    """

    PUBLIC_API_PATHS = {
        "/api/health",
        "/api/setup/status",
        "/api/setup/admin-password",
        # packet-capture agents (1.44): no browser session; each route checks the agent's own token
        # or the one-time install code before it reads anything else
        "/api/ops/agent/install",
        "/api/ops/agent/register",
        "/api/ops/agent/turn",
    }

    # Endpoints the first-run wizard writes to BEFORE the local admin password
    # (its LAST step) authenticates the session. Allowed only while authz.setup_open
    # says so: granted solely by GET /setup on a box without a server and without an
    # admin password, kept in this process, and over once that password is set.
    SETUP_API_PATHS = {
        "/api/config/servers",
        "/api/config/servers/test",
        "/api/config/opensearch",
        "/api/config/general",
        "/api/opensearch/test",
        "/api/settings/archive-path",
    }

    async def dispatch(self, request: Request, call_next):
        path = request.url.path
        if path.startswith("/api/") and path not in self.PUBLIC_API_PATHS:
            settings = request.app.state.settings
            authed = session_is_authenticated(request.session) and second_step_done(request.session, request.app.state.db)
            if not authed and not (path in self.SETUP_API_PATHS and setup_open(request.session, settings)):
                return JSONResponse({"error": "Not authenticated"}, status_code=401)
            if request.method not in ("GET", "HEAD") and request.headers.get("sec-fetch-site") in ("cross-site", "same-site"):
                # a page of another site, or of another name or port of this host, which SameSite=Strict
                # lets through; browsers set this header themselves
                return JSONResponse({"error": "This request came from another site"}, status_code=403)
            if authed:
                access = session_access(request.session, settings)
                if not access:
                    return JSONResponse({"error": "Not authenticated"}, status_code=401)
                if access == ACCESS_AI and not ai_only_api_allowed(request.method, path, settings.ai):
                    return JSONResponse({"error": "This account may use AI chat only"}, status_code=403)
        if settings_rev.concerns(request.method, path):
            return await settings_rev.guard(request, call_next)
        return await call_next(request)


def _cleanup_stale_jobs(db):
    """Mark all running jobs as failed on startup — they were interrupted by restart."""
    try:
        count = db.cleanup_stale_running_jobs()
        if count:
            log.info("Cleaned up stale running jobs", count=count)
    except Exception as e:
        log.warning("Stale-job crash recovery failed — interrupted jobs may stay 'running'", error=str(e))
    # Case evidence still "collecting" was cut by the restart (nothing runs yet in this process): say so
    # now, not only when someone opens the case, and drop the half-written files.
    try:
        from glogarch.security import case_evidence as CE
        rows = db.conn.execute("SELECT DISTINCT case_id FROM sec_case_artifacts WHERE state = 'collecting'").fetchall()
        for (case_id,) in rows:
            CE.settle_interrupted(db, db.list_case_artifacts(case_id))
        if rows:
            log.info("Marked interrupted case evidence", cases=len(rows))
    except Exception as e:
        log.warning("Interrupted case evidence could not be marked", error=str(e))
    # An import killed mid-flight (e.g. a service restart during an upgrade)
    # leaves its archive row stuck IMPORTING, which the per-archive lock then
    # makes permanently un-importable. Recover them on startup too.
    try:
        recovered = db.recover_stuck_importing()
        if recovered:
            log.info("Recovered stuck importing archives", count=recovered)
    except Exception as e:
        log.warning("Stuck-IMPORTING recovery failed — affected archives stay locked from import", error=str(e))


def create_app() -> FastAPI:
    settings = get_settings()
    setup_logging(settings.log_level)

    db = ArchiveDB(settings.database_path)
    db.connect()

    # Share the DB connection with the scheduler to avoid having two
    # independent sqlite3 connections on the same file (which would
    # contend at the SQLite file-lock level causing "database is locked").
    scheduler = ArchiveScheduler(settings, db=db)

    # API Audit listener
    from glogarch.audit.listener import AuditSyslogListener
    audit_listener = AuditSyslogListener(settings.op_audit, db, settings)

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        # Clean up stale running jobs from previous crashes/restarts
        import platform
        log.info("jt-glogarch started", version=__version__, python=platform.python_version(),
                 config=settings._config_path or "-", database=str(settings.database_path))
        _cleanup_stale_jobs(db)
        scheduler.start()
        await audit_listener.start()
        yield
        await audit_listener.stop()
        scheduler.stop()
        db.close()

    from glogarch import __version__
    # docs_url/redoc_url/openapi_url disabled: the interactive docs and the
    # OpenAPI schema sit at the app root (not under /api/), so APIAuthMiddleware
    # would not gate them — leaving them on would let an anonymous client
    # enumerate every endpoint. This is an internal admin tool, not a public API.
    app = FastAPI(
        title="jt-glogarch",
        description="Graylog Open Archive",
        version=__version__,
        lifespan=lifespan,
        docs_url=None,
        redoc_url=None,
        openapi_url=None,
    )

    # Malformed JSON bodies must yield 400 (client error), not a 500 — see
    # OWASP A10 (Mishandling of Exceptional Conditions).
    import json as _json

    @app.exception_handler(_json.JSONDecodeError)
    async def _bad_json(_request, _exc):
        return JSONResponse({"error": "Invalid JSON body"}, status_code=400)

    # Session secret — persist across restarts
    secret_file = Path("/opt/jt-glogarch/.session_secret")
    if secret_file.exists():
        session_secret = secret_file.read_text().strip()
    else:
        session_secret = secrets.token_hex(32)
        try:
            secret_file.write_text(session_secret)
            secret_file.chmod(0o600)
        except Exception as e:
            log.warning("Could not persist the session secret - every restart will invalidate all sessions", error=str(e))

    app.add_middleware(SecurityHeadersMiddleware)
    app.add_middleware(APIAuthMiddleware)
    # SameSite=strict + https_only(Secure) + HttpOnly(default) hardens the
    # session cookie against CSRF and interception — no cross-site nav needs it.
    app.add_middleware(SessionMiddleware, secret_key=session_secret,
                       same_site="strict", max_age=28800, https_only=True)

    app.state.db = db
    app.state.settings_revs = settings_rev.Revisions()
    app.state.settings = settings
    app.state.scheduler = scheduler
    app.state.audit_listener = audit_listener

    # Mount static files
    STATIC_DIR.mkdir(parents=True, exist_ok=True)
    (STATIC_DIR / "css").mkdir(exist_ok=True)
    (STATIC_DIR / "js").mkdir(exist_ok=True)
    app.mount("/static", StaticFiles(directory=str(STATIC_DIR)), name="static")

    # Register routes
    from glogarch.web.routes.api import router as api_router
    from glogarch.web.routes.search import router as search_router
    from glogarch.web.routes.pages import router as pages_router
    from glogarch.web.routes.alerting import router as alerting_router
    from glogarch.web.routes.packs import router as packs_router
    from glogarch.web.routes.ops import router as ops_router
    from glogarch.web.routes.ops_capture import router as ops_capture_router
    from glogarch.web.routes.ops_perf import router as ops_perf_router
    from glogarch.web.routes.security import router as security_router
    from glogarch.web.routes.security_blind import router as security_blind_router
    from glogarch.web.routes.security_retro import router as security_retro_router
    from glogarch.web.routes.security_corr import router as security_corr_router
    from glogarch.web.routes.security_decoys import router as security_decoys_router
    from glogarch.web.routes.security_hunt import router as security_hunt_router
    from glogarch.web.routes.security_block import list_router as block_list_router, router as security_block_router
    from glogarch.web.routes.security_ai import router as security_ai_router
    from glogarch.web.routes.security_attacks import router as security_attacks_router
    from glogarch.web.routes.security_settle import router as security_settle_router
    from glogarch.web.routes.ai import router as ai_router, mcp_router

    app.include_router(api_router, prefix="/api")
    app.include_router(search_router, prefix="/api")
    app.include_router(alerting_router, prefix="/api")
    app.include_router(packs_router, prefix="/api")
    app.include_router(ops_router, prefix="/api")
    app.include_router(ops_capture_router, prefix="/api")
    app.include_router(ops_perf_router, prefix="/api")
    app.include_router(security_router, prefix="/api")
    app.include_router(security_corr_router, prefix="/api")
    app.include_router(security_decoys_router, prefix="/api")
    app.include_router(security_hunt_router, prefix="/api")
    app.include_router(security_block_router, prefix="/api")
    app.include_router(block_list_router)               # read by firewalls: its secret address is the credential
    app.include_router(security_blind_router, prefix="/api")
    app.include_router(security_retro_router, prefix="/api")
    app.include_router(security_ai_router, prefix="/api")
    app.include_router(security_attacks_router, prefix="/api")
    app.include_router(security_settle_router, prefix="/api")
    app.include_router(ai_router, prefix="/api")
    from glogarch.web.routes.ai_followup import router as ai_followup_router
    app.include_router(ai_followup_router, prefix="/api")
    from glogarch.web.routes.ipam import router as ipam_router
    app.include_router(ipam_router, prefix="/api")
    from glogarch.web.routes.misp import router as misp_router
    app.include_router(misp_router, prefix="/api")
    from glogarch.web.routes.websearch import router as websearch_router
    app.include_router(websearch_router, prefix="/api")
    from glogarch.web.routes.cve import router as cve_router
    app.include_router(cve_router, prefix="/api")
    from glogarch.web.routes.privacy import router as privacy_router
    app.include_router(privacy_router, prefix="/api")
    from glogarch.web.routes.offsite import router as offsite_router
    app.include_router(offsite_router, prefix="/api")
    from glogarch.web.routes.identity import router as identity_router
    app.include_router(identity_router, prefix="/api")
    app.include_router(mcp_router)
    from glogarch.web.routes.two_step import api as two_step_api, router as two_step_router
    app.include_router(two_step_api, prefix="/api")
    app.include_router(two_step_router)
    app.include_router(pages_router)

    return app
