# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright (C) 2026 Jason Cheng (Jason Tools)
"""Vulnerability lookup for AI chat (OFF by default: `cve_lookup.enabled`).

A model cannot know a CVE published after it was trained, and a web search for a fresh CVE id
mostly returns aggregator pages (measured: 7 of 8 Bing results for one CVE came from one junk
site). The authoritative records are three public APIs, each asked for ONE CVE id at a time:

- NVD CVE API 2.0 (services.nvd.nist.gov): description, CVSS, CWE, affected products (CPE),
  references; it also carries CISA's KEV fields once CISA lists the CVE.
- CISA Known Exploited Vulnerabilities catalog (one JSON file, about 2 MB): whether it is
  exploited in the wild, the date added, the due date, the required action, ransomware use.
  Downloaded at most every KEV_TTL seconds and kept in memory; a failed download keeps the
  last catalog and says how old it is.
- Microsoft Security Response Center update guide API (api.msrc.microsoft.com/sug/v2.0):
  title, severity, impact, exploited / publicly disclosed, and per product the KB article and
  the fixed build.

Only a CVE id leaves (`CVE_RE`), so nothing internal can go out with it; the URLs are fixed (no
URL from the page or the model). Measured 2026-12-13: NVD 1-2 s (one request from .36 hung for
30 s and the next took 1 s, so each source has its own timeout and a failure is reported per
source), KEV 0.2 s, MSRC 1 s. NVD allows 5 requests in 30 s without an API key, 50 with one.
"""
from __future__ import annotations

import asyncio
import re
import time

import httpx

from glogarch.utils.logging import get_logger

log = get_logger(__name__)

CVE_RE = re.compile(r"^CVE-\d{4}-\d{4,8}$")
MAX_IDS = 5                         # CVE ids per call
NVD_URL = "https://services.nvd.nist.gov/rest/json/cves/2.0"
KEV_URL = "https://www.cisa.gov/sites/default/files/feeds/known_exploited_vulnerabilities.json"
MSRC_URL = "https://api.msrc.microsoft.com/sug/v2.0/en-US"
NVD_PAGE = "https://nvd.nist.gov/vuln/detail/"
MSRC_PAGE = "https://msrc.microsoft.com/update-guide/vulnerability/"
KEV_PAGE = "https://www.cisa.gov/known-exploited-vulnerabilities-catalog"
SOURCES = ("nvd", "kev", "msrc")
MAX_BYTES = {"nvd": 5_000_000, "kev": 25_000_000, "msrc": 3_000_000}
KEV_TTL = 6 * 3600
MAX_REFS = 10
MAX_PRODUCTS = 25
TEXT_MAX = 1500
_transport = None                   # tests put an httpx.MockTransport here
_kev: dict = {"at": 0.0, "by_id": None, "version": "", "error": ""}
_kev_lock: asyncio.Lock | None = None
_nvd_lock: asyncio.Lock | None = None   # NVD one request at a time: parallel ones timed out (measured)


class CveError(Exception):
    """A source could not answer."""


def ready(cfg) -> bool:
    return bool(getattr(cfg, "enabled", False) and any(getattr(cfg, s, False) for s in SOURCES))


def normalize_ids(raw) -> tuple[list[str], list[str]]:
    """(valid ids upper-cased and de-duplicated, refused inputs). Accepts a list or a text."""
    items = raw if isinstance(raw, list) else re.split(r"[\s,;]+", str(raw or ""))
    ok: list[str] = []
    bad: list[str] = []
    for x in items:
        s = str(x or "").strip().upper()
        if not s:
            continue
        if CVE_RE.match(s):
            if s not in ok:
                ok.append(s)
        else:
            bad.append(s[:40])
    return ok, bad


def _clip(s, n=TEXT_MAX) -> str:
    s = re.sub(r"<[^>]+>", " ", str(s or ""))          # MSRC descriptions are HTML
    s = re.sub(r"\s+", " ", s).strip()
    return s if len(s) <= n else s[:n - 1] + "…"


def _client(cfg) -> httpx.AsyncClient:
    t = float(max(5, min(int(getattr(cfg, "timeout_seconds", 20) or 20), 120)))
    kw = {"timeout": httpx.Timeout(t, connect=min(t, 10.0)), "verify": bool(getattr(cfg, "verify_ssl", True)),
          "follow_redirects": False, "headers": {"Accept": "application/json", "User-Agent": "jt-glogarch"}}
    if _transport is not None:
        kw["transport"] = _transport
    return httpx.AsyncClient(**kw)


async def _get_json(cfg, src: str, url: str, params=None, headers=None):
    try:
        async with _client(cfg) as c:
            async with c.stream("GET", url, params=params, headers=headers) as r:
                if r.status_code == 404:
                    return None
                if r.status_code in (403, 429):
                    raise CveError(f"{src.upper()} refused the request (HTTP {r.status_code}, rate limit)")
                if r.status_code >= 400:
                    raise CveError(f"{src.upper()} answered HTTP {r.status_code}")
                buf = bytearray()
                async for chunk in r.aiter_bytes():
                    buf += chunk
                    if len(buf) > MAX_BYTES[src]:
                        raise CveError(f"{src.upper()} answer is too large")
    except httpx.TimeoutException as e:
        raise CveError(f"{src.upper()} did not answer in time") from e
    except httpx.HTTPError as e:
        raise CveError(f"{src.upper()} could not be reached: {type(e).__name__}") from e
    import json
    try:
        return json.loads(bytes(buf))
    except ValueError as e:
        raise CveError(f"{src.upper()} answer is not JSON") from e


# ---- NVD -------------------------------------------------------------------------------------
def _nvd_products(conf, desc: str = "") -> list[str]:
    """'vendor product version (range)' per vulnerable CPE match, the products the description
    names first (Log4Shell lists 333, Siemens firmware before Apache Log4j)."""
    out: list[str] = []
    for c in conf or []:
        for node in (c or {}).get("nodes") or []:
            for m in node.get("cpeMatch") or []:
                if not m.get("vulnerable"):
                    continue
                parts = str(m.get("criteria") or "").split(":")
                if len(parts) < 6:
                    continue
                name = f"{parts[3]} {parts[4]}".replace("_", " ")
                ver = parts[5] if parts[5] not in ("*", "-") else ""
                rng = []
                for k, op in (("versionStartIncluding", ">="), ("versionStartExcluding", ">"),
                              ("versionEndIncluding", "<="), ("versionEndExcluding", "<")):
                    if m.get(k):
                        rng.append(f"{op} {m[k]}")
                s = name + (f" {ver}" if ver else "") + (f" ({', '.join(rng)})" if rng else "")
                if s not in out:
                    out.append(s)
    words = set(re.findall(r"[a-z0-9]{3,}", desc.lower()))
    named = [p for p in out if words & set(re.findall(r"[a-z0-9]{3,}", p.split(" (")[0].lower()))]
    return named + [p for p in out if p not in named]


def parse_nvd(data: dict, cve: str) -> dict:
    vulns = (data or {}).get("vulnerabilities") or []
    if not vulns:
        return {"found": False}
    v = (vulns[0] or {}).get("cve") or {}
    desc = next((d.get("value") for d in v.get("descriptions") or [] if d.get("lang") == "en"), "")
    cvss = []
    for key, ver in (("cvssMetricV40", "4.0"), ("cvssMetricV31", "3.1"), ("cvssMetricV30", "3.0"), ("cvssMetricV2", "2.0")):
        for m in (v.get("metrics") or {}).get(key) or []:
            d = m.get("cvssData") or {}
            cvss.append({"version": ver, "score": d.get("baseScore"), "severity": d.get("baseSeverity") or m.get("baseSeverity"),
                         "vector": d.get("vectorString"),
                         "by": "NVD" if m.get("type") == "Primary"
                         else (str(m.get("source"))[:60] if "@" in str(m.get("source") or "") else "secondary")})
    cwe = sorted({d.get("value") for w in v.get("weaknesses") or [] for d in w.get("description") or []
                  if str(d.get("value") or "").startswith("CWE-")})
    prods = _nvd_products(v.get("configurations"), desc)
    out = {"found": True, "url": NVD_PAGE + cve, "published": v.get("published"), "last_modified": v.get("lastModified"),
           "status": v.get("vulnStatus"), "description": _clip(desc), "cvss": cvss[:4], "cwe": cwe[:6],
           "products": prods[:MAX_PRODUCTS], "products_total": len(prods),
           "references": [{"url": r.get("url"), "tags": (r.get("tags") or [])[:4]}
                          for r in (v.get("references") or [])[:MAX_REFS]
                          if str(r.get("url") or "").startswith(("https://", "http://"))]}
    if v.get("cisaExploitAdd"):
        out["cisa_kev"] = {"added": v.get("cisaExploitAdd"), "due": v.get("cisaActionDue"),
                           "name": v.get("cisaVulnerabilityName"), "action": _clip(v.get("cisaRequiredAction"), 400)}
    return out


async def nvd(cfg, cve: str) -> dict:
    """One request at a time (three at once from log4: one timed out), and asked once more after a
    timeout (a request from .36 hung for 30 s, the next one took 1 s)."""
    global _nvd_lock
    if _nvd_lock is None:
        _nvd_lock = asyncio.Lock()
    key = str(getattr(cfg, "nvd_api_key", "") or "").strip()
    async with _nvd_lock:
        for attempt in (1, 2):
            try:
                data = await _get_json(cfg, "nvd", NVD_URL, params={"cveId": cve},
                                       headers={"apiKey": key} if key else None)
                break
            except CveError as e:
                if attempt == 2 or "in time" not in str(e):
                    raise
                log.info("NVD did not answer in time; asking once more", cve=cve)
    return parse_nvd(data or {}, cve)


# ---- CISA KEV --------------------------------------------------------------------------------
def parse_kev(data: dict) -> tuple[dict, str]:
    by_id = {}
    for e in (data or {}).get("vulnerabilities") or []:
        cid = str((e or {}).get("cveID") or "").upper()
        if CVE_RE.match(cid):
            by_id[cid] = e
    if not by_id:
        raise CveError("The CISA KEV catalog is empty or not in the expected format")
    return by_id, str((data or {}).get("catalogVersion") or "")


async def _kev_catalog(cfg, force: bool = False) -> tuple[dict, str, float, str]:
    """(by_id, version, age seconds, warning). Re-downloaded after KEV_TTL; a failed download keeps
    the last catalog (with a warning) and raises only when there is none."""
    global _kev_lock
    if _kev_lock is None:
        _kev_lock = asyncio.Lock()
    async with _kev_lock:
        now = time.monotonic()
        if force or _kev["by_id"] is None or now - _kev["at"] > KEV_TTL:
            try:
                by_id, ver = parse_kev(await _get_json(cfg, "kev", KEV_URL) or {})
                _kev.update(at=now, by_id=by_id, version=ver, error="")
            except CveError as e:
                if _kev["by_id"] is None:
                    raise
                _kev["error"] = str(e)
                log.warning("CISA KEV refresh failed; using the last catalog", error=str(e))
        return _kev["by_id"], _kev["version"], now - _kev["at"], _kev["error"]


async def kev(cfg, cve: str) -> dict:
    by_id, ver, age, warn = await _kev_catalog(cfg)
    e = by_id.get(cve)
    out: dict = {"listed": bool(e), "catalog_version": ver, "url": KEV_PAGE}
    if warn:
        out["warning"] = f"Catalog {int(age // 3600)} h old: {warn}"
    if e:
        out.update(name=e.get("vulnerabilityName"), vendor=e.get("vendorProject"), product=e.get("product"),
                   added=e.get("dateAdded"), due=e.get("dueDate"), action=_clip(e.get("requiredAction"), 400),
                   ransomware=e.get("knownRansomwareCampaignUse"), description=_clip(e.get("shortDescription"), 600),
                   cwe=(e.get("cwes") or [])[:4])
    return out


# ---- MSRC ------------------------------------------------------------------------------------
def parse_msrc(vuln: dict, prods: dict, cve: str) -> dict:
    vs = (vuln or {}).get("value") or []
    if not vs:
        return {"found": False}
    v = vs[0]
    products = []
    for p in (prods or {}).get("value") or []:
        kbs = p.get("kbArticles") or []
        products.append({"product": p.get("product"), "platform": p.get("platform") or "",
                         "kb": [str(k.get("articleName")) for k in kbs if k.get("articleName")][:3],
                         "fixed_build": next((k.get("fixedBuildNumber") for k in kbs if k.get("fixedBuildNumber")), ""),
                         "status": p.get("productStatus") or ""})
    return {"found": True, "url": MSRC_PAGE + cve, "title": v.get("cveTitle"), "released": v.get("releaseDate"),
            "revised": v.get("latestRevisionDate"), "severity": v.get("severity"), "impact": v.get("impact"),
            "exploited": v.get("exploited"), "publicly_disclosed": v.get("publiclyDisclosed"),
            "exploitability": v.get("latestSoftwareRelease"), "score": v.get("baseScore"),
            "vector": v.get("vectorString"), "description": _clip(v.get("description")),
            "faq": _clip(" ".join(str(x) for x in (v.get("faqs") or [])[:3] if isinstance(x, str)), 800) or None,
            "products": products[:MAX_PRODUCTS], "products_total": len(products)}


async def msrc(cfg, cve: str) -> dict:
    flt = {"$filter": f"cveNumber eq '{cve}'"}            # cve matched CVE_RE: no quote can get in
    vuln = await _get_json(cfg, "msrc", MSRC_URL + "/vulnerability", params=flt)
    if not (vuln or {}).get("value"):
        return {"found": False}
    prods = await _get_json(cfg, "msrc", MSRC_URL + "/affectedProduct", params=flt)
    return parse_msrc(vuln, prods or {}, cve)


# ---- one call --------------------------------------------------------------------------------
_RUN = {"nvd": nvd, "kev": kev, "msrc": msrc}


async def _one(cfg, cve: str) -> dict:
    srcs = [s for s in SOURCES if getattr(cfg, s, False)]
    res = await asyncio.gather(*(_RUN[s](cfg, cve) for s in srcs), return_exceptions=True)
    out: dict = {"cve": cve}
    for s, r in zip(srcs, res):
        if isinstance(r, CveError):
            out[s] = {"error": str(r)}
        elif isinstance(r, BaseException):
            log.warning("CVE lookup source failed", source=s, cve=cve, error=repr(r))
            out[s] = {"error": f"{s.upper()} lookup failed: {type(r).__name__}"}
        else:
            out[s] = r
    found = [s for s in srcs if (out[s].get("found") or out[s].get("listed"))]
    out["found_in"] = found
    if not found and all("error" not in out[s] for s in srcs):
        out["note"] = "No source knows this CVE id: it may not be published yet, or the id may be wrong."
    return out


async def lookup(cfg, ids) -> dict:
    ok, bad = normalize_ids(ids)
    if not ok:
        raise CveError("Give one or more CVE ids such as CVE-2021-44228")
    if len(ok) > MAX_IDS:
        raise CveError(f"At most {MAX_IDS} CVE ids per call")
    results = await asyncio.gather(*(_one(cfg, c) for c in ok))
    out = {"results": list(results),
           "sources": [s for s in SOURCES if getattr(cfg, s, False)],
           "note": "Official records only. Quote them with their URL; the logs still have to show whether this "
                   "site is affected."}
    if bad:
        out["refused"] = bad
    return out


async def probe(cfg) -> dict:
    """Settings test: look up CVE-2021-44228 (in all three sources) and report each source."""
    out = {}
    for s in SOURCES:
        if not getattr(cfg, s, False):
            continue
        t0 = time.monotonic()
        try:
            if s == "kev":
                await _kev_catalog(cfg, force=True)
            r = await _RUN[s](cfg, "CVE-2021-44228")
            ok = bool(r.get("found") or r.get("listed"))
            out[s] = {"ok": ok, "ms": int((time.monotonic() - t0) * 1000),
                      "error": "" if ok else "The test CVE was not found"}
        except CveError as e:
            out[s] = {"ok": False, "ms": int((time.monotonic() - t0) * 1000), "error": str(e)}
    return out
