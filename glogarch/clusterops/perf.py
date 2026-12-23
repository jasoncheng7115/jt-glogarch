# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright (C) 2026 Jason Cheng (Jason Tools)
"""Performance analysis (1.46): where a Graylog cluster is slow, judged from its own figures.

A message passes: input -> input buffer -> journal (disk) -> process buffer -> output buffer ->
OpenSearch. Each stage waits for the next one, so when several are full at once the LAST full stage
is where it is slow and the ones before it only queue behind it. `diagnose()` follows that order.

One sample costs (read-only):
  * `GET /api/cluster` and ONE `POST /api/cluster/metrics/multiple` for all nodes (~50 names),
  * `GET /api/system/stats` on each node's own address (Graylog does not relay it to other nodes); a
    node that cannot be reached there is said to be unread, and asked again after a while,
  * `GET /_nodes/stats/...` on OpenSearch when this server has an OpenSearch connection.
Names of single extractors and lookup tables are read only when somebody looks or something is full.
Nothing on Graylog or OpenSearch is ever changed.
"""
from __future__ import annotations

import asyncio
import re
import statistics
import threading
import time
from urllib.parse import urlparse

from glogarch.graylog.client import GraylogClient
from glogarch.ratelimit.limiter import RateLimiter
from glogarch.utils.errtext import exc_text
from glogarch.utils.logging import get_logger
from glogarch.utils.sanitize import sanitize

log = get_logger(__name__)

WINDOW = 5                 # samples judged together: one busy second is not a bottleneck
FULL, FILLING = 80, 40     # percent of a buffer
META_SEC = 3600            # processor counts, titles, metric names
UNREACHABLE_SEC = 600      # a node address that did not answer is left alone this long
MAX_GAP_SEC = 1800         # counters further apart than this give no rate
DETAIL_EVERY_SEC = 300
CLOSED_AFTER_SEC = 180     # a bottleneck not seen this long (or 3 samples) is over
RENOTIFY_SEC = 6 * 3600
READ_TIMEOUT = 20
DETAIL_NAMES = 40          # timers per request, see cluster_metrics()
DETAIL_SEC = 25

_B, _J = "org.graylog2.buffers.", "org.graylog2.journal."
_LK, _K = "org.graylog2.shared.journal.LocalKafkaJournal.", "org.graylog2.shared.journal.KafkaJournal."
_SB = "org.graylog2.shared.buffers."
STEPS = {                  # what a message goes through in the process buffer
    "decode": _SB + "ProcessBuffer.decodeTime",
    "extractors": "org.graylog2.filters.ExtractorFilter.executionTime",
    "static": "org.graylog2.filters.StaticFieldFilter.executionTime",
    "streams": "org.graylog2.filters.StreamMatcherFilter.executionTime",
    "pipelines": "org.graylog.plugins.pipelineprocessor.processors.PipelineInterpreter.executionTime",
    "geoip": "org.graylog.plugins.map.geoip.GeoIpResolverEngine.resolveTime",
    "dns": "org.graylog2.inputs.codecs.SyslogCodec.resolveTime",
}
TIMERS = {"proc": _SB + "processors.ProcessBufferProcessor.processTime",
          "esout": "org.graylog2.outputs.ElasticSearchOutput.processTime",
          "jwrite": _LK + "writeTime", **STEPS}
GC = tuple(f"jvm.gc.{n}.time" for n in ("G1-Young-Generation", "G1-Old-Generation", "PS-Scavenge",
                                       "PS-MarkSweep", "ParNew", "ConcurrentMarkSweep", "ZGC-Pauses",
                                       "ZGC-Major-Pauses", "ZGC-Minor-Pauses", "Shenandoah-Pauses"))
CORE = [_B + f"{b}.{k}" for b in ("input", "process", "output") for k in ("usage", "size")] + [
    _J + k for k in ("entries-uncommitted", "size", "size-limit", "utilization-ratio", "oldest-segment")] + [
    "org.graylog2.throughput.input", "org.graylog2.throughput.output",
    "org.graylog2.throughput.input.1-sec-rate", "org.graylog2.throughput.output.1-sec-rate",
    "jvm.memory.heap.usage", "jvm.memory.heap.max", _LK + "writeDiscardedMessages", _K + "writeDiscardedMessages",
    _SB + "JournallingMessageHandler.written_bytes", "org.graylog2.outputs.ElasticSearchOutput.failures",
    *GC, *TIMERS.values()]

_META: dict[str, dict] = {}
_busy: set[str] = set()
_lock = threading.Lock()


# ---------------------------------------------------------------- reading

def metric_value(m: dict):
    """The one number (or text) of a gauge / counter / meter; None for a timer."""
    x = (m or {}).get("metric") or {}
    for k in ("value", "count"):
        if k in x:
            return x[k]
    return (x.get("rate") or {}).get("total")


def _num(v) -> float | None:
    if isinstance(v, bool) or not isinstance(v, (int, float)) or v != v or v in (float("inf"), float("-inf")):
        return None
    return float(v)


def timer(m: dict | None) -> list | None:
    """[mean milliseconds, calls per second] of a timer (the last minute's rate), None when it is none."""
    x = (m or {}).get("metric") or {}
    tm, rate = x.get("time") or {}, x.get("rate") or {}
    mean, per = _num(tm.get("mean")), _num(rate.get("one_minute"))
    if mean is None or per is None:
        return None
    unit = {"microseconds": 1000.0, "milliseconds": 1.0, "nanoseconds": 1e6, "seconds": 0.001}.get(
        x.get("duration_unit") or "microseconds", 1000.0)
    return [round(mean / unit, 4), round(per, 2)]


def _pct(a, b) -> float | None:
    a, b = _num(a), _num(b)
    return round(min(100.0, max(0.0, a / b * 100)), 1) if a is not None and b else None


def node_sample(metrics: list[dict], prev: dict | None, dt: float) -> dict:
    """One Graylog node's figures from its metrics; rates from the counters of the sample before."""
    m = {x.get("full_name"): x for x in metrics or []}
    v = {k: metric_value(x) for k, x in m.items()}
    out: dict = {}
    for b, k in (("input", "ib"), ("process", "pb"), ("output", "ob")):
        used, size = _num(v.get(f"{_B}{b}.usage")), _num(v.get(f"{_B}{b}.size"))
        out[k], out[k + "_n"], out[k + "_size"] = _pct(used, size), used, size
    out["j_n"] = _num(v.get(_J + "entries-uncommitted"))
    out["j_size"], out["j_limit"] = _num(v.get(_J + "size")), _num(v.get(_J + "size-limit"))
    out["j_pct"] = _pct(out["j_size"], out["j_limit"])
    out["heap"] = _pct(v.get("jvm.memory.heap.usage"), 1)
    out["heap_max"] = _num(v.get("jvm.memory.heap.max"))
    lost = [x for x in (_num(v.get(p + "writeDiscardedMessages")) for p in (_LK, _K)) if x is not None]
    gc = [x for x in (_num(v.get(n)) for n in GC) if x is not None]
    c = {"in": _num(v.get("org.graylog2.throughput.input")), "out": _num(v.get("org.graylog2.throughput.output")),
         "lost": max(lost) if lost else None, "gc": sum(gc) if gc else None,
         "wb": _num(v.get(_SB + "JournallingMessageHandler.written_bytes")),
         "fail": _num(v.get("org.graylog2.outputs.ElasticSearchOutput.failures"))}
    out["c"] = c
    old = (prev or {}).get("c") or {}

    def delta(k):
        a, b = c.get(k), old.get(k)
        return a - b if a is not None and b is not None and a >= b and 0 < dt <= MAX_GAP_SEC else None
    for k, gauge in (("in", "org.graylog2.throughput.input.1-sec-rate"), ("out", "org.graylog2.throughput.output.1-sec-rate")):
        d = delta(k)
        out[k] = round(d / dt, 2) if d is not None else _num(v.get(gauge))
    d = delta("gc")
    out["gc"] = round(min(100.0, d / (dt * 1000) * 100), 2) if d is not None else None
    out["lost"] = delta("lost")
    d = delta("wb")
    out["wbps"] = round(d / dt, 1) if d is not None else None
    for k, name in TIMERS.items():
        x = timer(m.get(name))
        if x and x[1] > 0:
            out.setdefault("tm", {})[k] = x
    return out


def host_sample(st: dict, journal_dir: str = "", prev: dict | None = None, dt: float = 0.0) -> dict:
    """CPU, memory, swap and the journal's disk from a node's `/api/system/stats`. `own` = CPU cores the
    Graylog process itself used since the sample before."""
    o = (st or {}).get("os") or {}
    p, mem, sw = o.get("processor") or {}, o.get("memory") or {}, o.get("swap") or {}
    user, sys_, idle, steal = (_num(p.get(k)) for k in ("user", "sys", "idle", "stolen"))
    out = {"cores": int(p.get("total_cores") or 0) or None, "steal": steal,
           "cpu": round(user + sys_, 1) if user is not None and sys_ is not None and (user + sys_ + (idle or 0)) > 0 else None,
           "idle": idle, "load": _num((o.get("load_average") or [None])[0]),
           "mem": _num(mem.get("used_percent")), "mem_total": _num(mem.get("total")),
           "swap_used": _num(sw.get("used")), "swap_total": _num(sw.get("total"))}
    ms, old = _num((((st or {}).get("process") or {}).get("cpu") or {}).get("total")), _num((prev or {}).get("cpu_ms"))
    if ms:
        out["cpu_ms"] = ms
        if old is not None and ms >= old and 0 < dt <= MAX_GAP_SEC:
            out["own"] = round((ms - old) / (dt * 1000), 2)
    fss = ((st or {}).get("fs") or {}).get("filesystems") or {}
    jd = journal_dir.replace("file://", "").rstrip("/")
    f = fss.get(jd) or next((x for k, x in fss.items() if "journal" in k), None)
    if isinstance(f, dict):
        out.update(disk=_num(f.get("used_percent")), disk_free=_num(f.get("available") or f.get("free")),
                   disk_mount=str(f.get("mount") or ""))
    return out


def os_sample(n: dict, prev: dict | None, dt: float) -> dict:
    """One OpenSearch node's figures from `_nodes/stats`."""
    osd, fs, idx = n.get("os") or {}, n.get("fs") or {}, n.get("indices") or {}
    w = (n.get("thread_pool") or {}).get("write") or {}
    ing, mer = idx.get("indexing") or {}, idx.get("merges") or {}
    tot = fs.get("total") or {}
    devs = (fs.get("io_stats") or {}).get("devices") or []
    c = {"rej": _num(w.get("rejected")), "docs": _num(ing.get("index_total")), "ims": _num(ing.get("index_time_in_millis")),
         "thr": (_num(mer.get("total_throttled_time_in_millis")) or 0) + (_num(ing.get("throttle_time_in_millis")) or 0),
         "io": {str(d.get("device_name")): d.get("io_time_in_millis") for d in devs if _num(d.get("io_time_in_millis")) is not None}}
    old = (prev or {}).get("c") or {}
    ok = 0 < dt <= MAX_GAP_SEC

    def delta(k):
        a, b = c.get(k), old.get(k)
        return a - b if ok and a is not None and b is not None and a >= b else None
    busy = [(c["io"][k] - v) / (dt * 1000) * 100 for k, v in (old.get("io") or {}).items()
            if ok and k in c["io"] and c["io"][k] >= v]
    docs, ims, rej, thr = delta("docs"), delta("ims"), delta("rej"), delta("thr")
    size, avail = _num(tot.get("total_in_bytes")), _num(tot.get("available_in_bytes"))
    cpu = osd.get("cpu") or {}
    return {"name": str(n.get("name") or ""), "host": str(n.get("host") or n.get("ip") or ""),
            "roles": [r for r in n.get("roles") or [] if r in ("data", "cluster_manager", "master", "ingest")],
            "data": "data" in (n.get("roles") or []), "cpu": _num(cpu.get("percent")),
            "load": _num((cpu.get("load_average") or {}).get("1m")), "mem": _num((osd.get("mem") or {}).get("used_percent")),
            "heap": _num(((n.get("jvm") or {}).get("mem") or {}).get("heap_used_percent")),
            "w_active": _num(w.get("active")), "w_queue": _num(w.get("queue")), "w_threads": _num(w.get("threads")),
            "rej": rej, "docs": round(docs / dt, 1) if docs is not None else None,
            "ms_doc": round(ims / docs, 3) if docs and ims is not None else None,
            "io": round(min(100.0, max(busy)), 1) if busy else None,
            "thr": round(min(100.0, thr / (dt * 1000) * 100), 1) if thr is not None else None,
            "disk": round((size - avail) / size * 100, 1) if size and avail is not None else None,
            "disk_free": avail, "c": c}


async def cluster_metrics(client: GraylogClient, names: list[str], ids: set[str], size: int = 41,
                          budget: float = 60.0) -> dict:
    """{node id: [metric]}. Graylog gives each node about one second to answer the cluster-wide request and
    leaves a slower one out of the answer without a word (measured on 7.2: 248 timers = no node at all,
    120 = one of two, 60 = both in 0.6 s). So: a limited number of names per request, and a node that is
    missing is asked again with half as many. No new request after `budget` seconds: what was read is kept."""
    out: dict[str, list] = {}
    until = time.monotonic() + budget

    async def ask(part: list[str], want: set[str]) -> set[str]:
        d = await client.post_once("/api/cluster/metrics/multiple", json={"metrics": part}) or {}
        got = {i for i in want if (d.get(i) or {}).get("metrics")}
        for i in got:
            out.setdefault(i, []).extend(d[i]["metrics"])
        return want - got
    for a in range(0, len(names), size):
        if time.monotonic() > until:
            log.info("Not all metrics read in time", read=a, of=len(names))
            break
        part = names[a:a + size]
        missing = await ask(part, set(ids))
        if missing and len(part) > 1:
            half = (len(part) + 1) // 2
            for b in (part[:half], part[half:]):
                await ask(b, missing)
    return out


async def _get(client: GraylogClient, path: str, timeout: float = READ_TIMEOUT):
    """GET without the client's retries: a sample that fails is simply missing, the next one is near."""
    await client.rate_limiter.acquire()
    r = await client._client.get(path, timeout=timeout)
    r.raise_for_status()
    return r.json()


def _meta(server) -> dict:
    return _META.setdefault(server.name, {"nodes": {}, "conf": {}, "down": {}, "names": [], "names_at": 0.0, "titles": {}})


def _same_host(a: str, b: str) -> bool:
    ha, hb = urlparse(a), urlparse(b)
    return bool(ha.hostname) and (ha.hostname, ha.port) == (hb.hostname, hb.port)


async def _host_stats(settings, server, client, node: dict, only: bool, meta: dict,
                      prev: dict | None, dt: float) -> dict:
    """`/api/system/stats` (+ processor counts, hourly) of one node, asked at its own address."""
    nid = node["id"]
    url = re.sub(r"/api/?$", "", str(node.get("transport") or "")).rstrip("/")
    own = only or _same_host(url, server.url)
    down = meta["down"].get(nid)
    if down and time.monotonic() - down[0] < UNREACHABLE_SEC:
        return {"unread": down[1]}
    c = client if own else GraylogClient(server.model_copy(update={"url": url}), RateLimiter(settings.rate_limit))
    try:
        if not own and not url:
            raise ValueError("no address")
        st = await _get(c, "/api/system/stats", 15)
        cf = meta["conf"].get(nid)
        if not cf or time.monotonic() - cf[0] > META_SEC:
            conf = await _get(c, "/api/system/configuration", 15)
            try:
                jr = (await _get(c, "/api/system/journal", 15) or {}).get("journal_config") or {}
            except Exception as e:
                log.info("Journal settings not read", node=nid, error=exc_text(e)[:200])
                jr = {}
            cf = meta["conf"][nid] = (time.monotonic(), {
                "ibp": conf.get("inputbuffer_processors"), "pbp": conf.get("processbuffer_processors"),
                "obp": conf.get("outputbuffer_processors"), "batch": conf.get("output_batch_size"),
                "jdir": jr.get("directory") or "", "jage": jr.get("max_age")})
        meta["down"].pop(nid, None)
        return {**host_sample(st, cf[1]["jdir"], prev, dt), "conf": {k: v for k, v in cf[1].items() if k != "jdir"}}
    except Exception as e:
        why = sanitize(exc_text(e))[:160]
        meta["down"][nid] = (time.monotonic(), why)
        return {"unread": why}
    finally:
        if c is not client:
            await c.close()


async def _opensearch(settings, server, prev: list, dt: float) -> tuple[list | None, str]:
    try:
        cfg = settings.get_opensearch(server.name)
    except Exception as e:
        return None, sanitize(exc_text(e))[:160]
    if cfg is None or not getattr(cfg, "hosts", None):
        return None, "none"
    from glogarch.opensearch.client import OpenSearchClient
    try:
        async with OpenSearchClient(cfg) as c:
            d = await asyncio.wait_for(c.get("/_nodes/stats/os,jvm,thread_pool,fs,indices"
                                             "?filter_path=nodes.*.name,nodes.*.host,nodes.*.ip,nodes.*.roles,nodes.*.os,"
                                             "nodes.*.jvm.mem.heap_used_percent,nodes.*.thread_pool.write,nodes.*.fs.total,"
                                             "nodes.*.fs.io_stats,nodes.*.indices.indexing,nodes.*.indices.merges"),
                                       READ_TIMEOUT)
    except Exception as e:
        return None, sanitize(exc_text(e))[:160] or type(e).__name__
    old = {x.get("name"): x for x in prev or []}
    return sorted((os_sample(n, old.get(n.get("name")), dt) for n in ((d or {}).get("nodes") or {}).values()),
                  key=lambda x: x["name"]), ""


async def _titles(client: GraylogClient, meta: dict) -> dict:
    """{extractor or cache id: (kind, title, where)}; hourly."""
    if meta["titles"] and time.monotonic() - meta.get("titles_at", 0) < META_SEC:
        return meta["titles"]
    out: dict[str, tuple] = {}
    try:
        for i in ((await _get(client, "/api/system/inputs")) or {}).get("inputs") or []:
            for x in ((await _get(client, f"/api/system/inputs/{i['id']}/extractors")) or {}).get("extractors") or []:
                out[str(x.get("id"))] = ("extractor", str(x.get("title") or ""), str(i.get("title") or ""))
        for what, key in (("caches", "caches"), ("adapters", "data_adapters")):
            for x in ((await _get(client, f"/api/system/lookup/{what}?per_page=500")) or {}).get(key) or []:
                out[str(x.get("id"))] = ("lookup", str(x.get("title") or x.get("name") or ""), "")
    except Exception as e:
        log.info("Titles for the performance analysis not complete", error=exc_text(e)[:200])
    meta["titles"], meta["titles_at"] = out, time.monotonic()
    return out


_ONE_RE = re.compile(r"^org\.graylog2\.(?:inputs\.extractors\.\w+\.\w+\.([0-9a-f-]{20,})\.completeExecutionTime"
                     r"|lookup\.caches\.([0-9a-f]{20,})\.lookupTime"
                     r"|lookup\.adapters\.\w+\.([0-9a-f]{20,})\.\w+Time)$")


async def read_detail(client: GraylogClient, server) -> dict:
    """{node id: [{kind, title, where, ms, per_s, share}]}: single extractors and lookup tables, the ones
    that take the most time first. `share` = percent of one CPU core."""
    meta = _meta(server)
    if not meta["names"] or time.monotonic() - meta["names_at"] > META_SEC:
        names = ((await _get(client, "/api/system/metrics/names")) or {}).get("names") or []
        meta["names"], meta["names_at"] = [n for n in names if _ONE_RE.match(n)][:3000], time.monotonic()
    if not meta["names"]:
        return {}
    titles = await _titles(client, meta)
    d = await cluster_metrics(client, meta["names"], set(meta["nodes"]), DETAIL_NAMES, DETAIL_SEC)
    out = {}
    for nid, x in d.items():
        rows = []
        for m in x:
            tm, hit = timer(m), _ONE_RE.match(m.get("full_name") or "")
            if not tm or not hit or tm[1] <= 0:
                continue
            i = hit.group(1) or hit.group(2) or hit.group(3)
            kind, title, where = titles.get(i, ("extractor" if hit.group(1) else "lookup", i, ""))
            rows.append({"kind": kind, "title": title, "where": where, "ms": round(tm[0], 3), "per_s": tm[1],
                         "share": round(tm[0] * tm[1] / 10, 2)})
        out[nid] = sorted(rows, key=lambda r: -r["share"])[:10]
    return out


async def take_sample(settings, server, prev: dict | None = None) -> dict:
    """One reading of the whole cluster: {at, nodes: {id: ...}, os: [...] | None, errors: []}."""
    meta, at = _meta(server), time.time()
    dt = at - float((prev or {}).get("at") or 0) if prev else 0.0
    out: dict = {"at": round(at, 1), "nodes": {}, "errors": []}
    async with GraylogClient(server, RateLimiter(settings.rate_limit)) as client:
        cl = await _get(client, "/api/cluster") or {}
        if not meta["nodes"] or set(cl) - set(meta["nodes"]) or time.monotonic() - meta.get("nodes_at", 0) > META_SEC:
            ns = (await _get(client, "/api/system/cluster/nodes") or {}).get("nodes") or []
            meta["nodes"] = {x.get("node_id"): x.get("transport_address") or "" for x in ns}
            meta["nodes_at"] = time.monotonic()
        ids = [i for i in cl if i]
        met = await cluster_metrics(client, CORE, set(ids))
        hosts = await asyncio.gather(*(_host_stats(settings, server, client, {"id": i, "transport": meta["nodes"].get(i)},
                                                   len(ids) == 1, meta, ((prev or {}).get("nodes") or {}).get(i), dt)
                                       for i in ids))
        for i, h in zip(ids, hosts):
            info, x = cl.get(i) or {}, met.get(i) or []
            s = node_sample(x, ((prev or {}).get("nodes") or {}).get(i), dt)
            s.update(h)
            s.update(host=str(info.get("hostname") or i[:8]), leader=bool(info.get("is_leader")),
                     processing=info.get("is_processing"), answered=bool(x),
                     addr=urlparse(str(meta["nodes"].get(i) or "")).hostname or "")
            out["nodes"][i] = s
        try:            # how many stream outputs exist beside OpenSearch: none = nothing else can hold up writing
            out["outputs"] = int((await _get(client, "/api/system/outputs")).get("total"))
        except Exception as e:
            log.debug("Number of stream outputs not read", server=server.name, error=exc_text(e)[:200])
    out["os"], why = await _opensearch(settings, server, (prev or {}).get("os") or [], dt)
    if out["os"] is None:
        out["os_why"] = why
    # a node that did not give its CPU: an OpenSearch node on the same machine saw the same CPU
    for s in out["nodes"].values():
        if s.get("unread"):
            twin = next((o for o in out["os"] or [] if o["host"] and o["host"] == s.get("addr")), None)
            if twin:
                s.update(cpu=twin["cpu"], mem=twin["mem"], load=twin["load"], from_os=True)
    return out


# ---------------------------------------------------------------- judging (pure)

def med(rows: list[dict], k: str) -> float | None:
    v = [x for x in (_num(r.get(k)) for r in rows) if x is not None]
    return round(statistics.median(v), 2) if v else None


def _level(p: float | None) -> str:
    return "none" if p is None else "bad" if p >= FULL else "warn" if p >= FILLING else "ok"


def _slope(rows: list[dict], k: str) -> float | None:
    """Change per second over the window, only when it kept its direction (each step the same way)."""
    v = [(r["_at"], _num(r.get(k))) for r in rows if _num(r.get(k)) is not None]
    if len(v) < 3 or v[-1][0] <= v[0][0]:
        return None
    steps = [b[1] - a[1] for a, b in zip(v, v[1:])]
    total = v[-1][1] - v[0][1]
    same = sum(1 for s in steps if s * total > 0)
    return total / (v[-1][0] - v[0][0]) if same >= len(steps) - 1 and same >= 2 else 0.0


def threads_busy(rows: list[dict], key: str, threads) -> float | None:
    """How busy a pool of threads is, percent: calls per second x time per call / threads."""
    v = [r["tm"][key][0] * r["tm"][key][1] / 10 for r in rows if (r.get("tm") or {}).get(key)]
    return round(min(100.0, statistics.median(v) / threads), 1) if v and threads else None


def step_times(rows: list[dict]) -> list[dict]:
    """The processing steps by the time they take: [{step, ms, share}], `ms` per call. The steps are
    timed one by one by Graylog, so they do not add up exactly to the time per message."""
    out = []
    for k in STEPS:
        v = [r["tm"][k] for r in rows if (r.get("tm") or {}).get(k)]
        if v:
            ms = statistics.median(x[0] for x in v)
            out.append({"step": k, "ms": round(ms, 3), "share": round(statistics.median(x[0] * x[1] / 10 for x in v), 2)})
    return sorted(out, key=lambda x: -x["share"])


def os_reasons(o: dict) -> list[list]:
    """Why an OpenSearch node is slow, as [reason, value] (from the medians of the window)."""
    out = []
    for k, lim in (("io", 80), ("cpu", 85), ("heap", 85), ("thr", 20)):
        if (o.get(k) or 0) >= lim:
            out.append([k, o[k]])
    if o.get("rej"):
        out.append(["rej", o["rej"]])
    if (o.get("w_queue") or 0) > (o.get("w_threads") or 8):
        out.append(["queue", o["w_queue"]])
    return out


OS_KEYS = ("cpu", "load", "mem", "heap", "w_active", "w_queue", "w_threads", "docs", "ms_doc", "io", "thr", "disk", "disk_free")
NODE_KEYS = ("ib", "pb", "ob", "ib_n", "pb_n", "ob_n", "in", "out", "j_n", "j_pct", "j_size", "j_limit", "heap", "heap_max",
             "gc", "cpu", "idle", "steal", "load", "cores", "mem", "mem_total", "swap_used", "swap_total", "disk",
             "disk_free", "wbps", "own")


def diagnose(samples: list[dict], detail: dict | None = None) -> dict:
    """The state of every stage and what is wrong, from the last `WINDOW` samples (oldest first)."""
    samples = samples[-WINDOW:]
    if not samples:
        return {"at": None, "samples": 0, "nodes": [], "os": None, "findings": []}
    last = samples[-1]
    F: list[dict] = []

    def add(fid, level, host="", node="", stage="", **p):
        F.append({"id": fid, "level": level, "host": host, "node": node, "stage": stage,
                  "p": {k: v for k, v in p.items() if v is not None}})

    osn = None
    if last.get("os") is not None:
        osn = []
        for o in last["os"]:
            rs = [x for s in samples for x in s.get("os") or [] if x["name"] == o["name"]]
            d = {**{k: o.get(k) for k in ("name", "host", "roles", "data")}, **{k: med(rs, k) for k in OS_KEYS}}
            d["rej"] = sum(_num(x.get("rej")) or 0 for x in rs)
            d["reasons"] = os_reasons(d)
            osn.append(d)
    os_bad = [o for o in osn or [] if o["data"] and o["reasons"]]

    nodes = []
    for nid, cur in last["nodes"].items():
        rows = [{**s["nodes"][nid], "_at": s["at"]} for s in samples if nid in s.get("nodes", {})]
        host = cur.get("host") or nid[:8]
        n = {"id": nid, "host": host, "leader": cur.get("leader"), "processing": cur.get("processing"),
             "answered": cur.get("answered", True), "unread": cur.get("unread"), "from_os": cur.get("from_os"),
             "conf": cur.get("conf") or {}, **{k: med(rows, k) for k in NODE_KEYS}}
        n["steps"], n["tops"] = step_times(rows), (detail or {}).get(nid) or []
        n["lost"] = sum(_num(r.get("lost")) or 0 for r in rows)
        conf = n["conf"]
        n["pb_busy"] = threads_busy(rows, "proc", conf.get("pbp"))
        n["ob_busy"] = threads_busy(rows, "esout", conf.get("obp"))
        tm = [r["tm"] for r in rows if r.get("tm")]
        n["proc_ms"] = round(statistics.median(x["proc"][0] for x in tm if "proc" in x), 3) if any("proc" in x for x in tm) else None
        n["jw_ms"] = round(statistics.median(x["jwrite"][0] for x in tm if "jwrite" in x), 3) if any("jwrite" in x for x in tm) else None
        n["es_ms"] = round(statistics.median(x["esout"][0] for x in tm if "esout" in x), 2) if any("esout" in x for x in tm) else None
        nodes.append(n)
        here = {"host": host, "node": nid}
        if not n["answered"]:
            add("no_answer", "bad", **here, stage="input")
            n["stages"] = {}
            continue
        grow = _slope(rows, "j_n")
        n["j_grow"] = round(grow, 2) if grow else 0.0
        st = n["stages"] = {"input": "ok", "ib": _level(n["ib"]), "journal": _level(n["j_pct"]),
                            "pb": _level(n["pb"]), "ob": _level(n["ob"]), "os": "none"}
        busy_cpu = n["cpu"] is not None and n["cpu"] >= 80
        low_cpu = n["cpu"] is not None and n["cpu"] < 65

        # the last full stage is the slow one; the ones before it only wait for it
        if st["ob"] == "bad":
            ev = dict(ob=n["ob"], es_ms=n["es_ms"], ob_busy=n["ob_busy"], obp=conf.get("obp"))
            if os_bad:
                add("out_os", "bad", **here, stage="os", **ev, os=[[o["name"], o["reasons"]] for o in os_bad])
                st["os"] = "bad"
            elif osn is None:
                add("out_unknown", "bad", **here, stage="os", **ev)
            elif (n["es_ms"] or 0) >= (2000 if last.get("outputs") != 0 else 100):
                # blocked writes: the timers count them only when they end. Without a stream output there is
                # nothing but OpenSearch left to wait for
                add("out_slow", "bad", **here, stage="os", **ev)
                st["os"] = "bad"
            elif n["ob_busy"] is not None and n["ob_busy"] < 50:
                add("out_stream", "bad", **here, stage="ob", **ev)
            else:
                add("out_threads", "bad", **here, stage="ob", **ev)
        elif st["pb"] == "bad":
            slow = n["steps"][0] if n["steps"] else None
            wait = [x for x in n["steps"] if x["step"] in ("dns", "geoip") and x["ms"] >= 5] or \
                   [x for x in n["tops"] if x["kind"] == "lookup" and x["ms"] >= 5 and x["share"] >= 20]
            # busy threads that use little CPU time are waiting for something, not computing
            waits = n["own"] is not None and bool(conf.get("pbp")) and (n["pb_busy"] or 0) >= 70 and n["own"] < 0.5 * conf["pbp"]
            ev = dict(pb=n["pb"], cpu=n["cpu"], own=n["own"], pb_busy=n["pb_busy"], pbp=conf.get("pbp"), cores=n["cores"],
                      proc_ms=n["proc_ms"], slow=slow, tops=n["tops"][:3], steal=n["steal"])
            if n["processing"] is False:
                add("paused", "bad", **here, stage="pb", j_n=n["j_n"])
            elif low_cpu and (wait or waits):
                add("proc_wait", "bad", **here, stage="pb", **ev, wait=wait[0] if wait else None)
            elif low_cpu and (conf.get("pbp") or 0) < (n["cores"] or 0):
                add("proc_threads", "bad", **here, stage="pb", **ev)
            elif busy_cpu or n["cpu"] is not None:
                add("proc_cpu", "bad", **here, stage="pb", **ev)
            else:
                add("proc_unknown", "bad", **here, stage="pb", **ev)
        elif n["processing"] is False:
            add("paused", "bad", **here, stage="pb", j_n=n["j_n"])
        elif st["ib"] == "bad":
            add("in_journal", "bad", **here, stage="journal", ib=n["ib"], jw_ms=n["jw_ms"], disk=n["disk"], cpu=n["cpu"])

        if n["lost"]:
            add("lost", "bad", **here, stage="journal", lost=int(n["lost"]), j_pct=n["j_pct"])
            st["journal"] = "bad"
        traffic = max(n["in"] or 0, 1)
        if grow and grow > 0 and (n["j_n"] or 0) > traffic * 30:
            eta = None
            if n["wbps"] and n["in"] and n["j_limit"] and n["j_size"] is not None:
                per = n["wbps"] / n["in"]
                eta = max(0, (n["j_limit"] - (n["j_n"] or 0) * per)) / (grow * per)
            add("journal_grows", "bad", **here, stage="journal", j_n=n["j_n"], grow=n["j_grow"], tin=n["in"], tout=n["out"],
                j_pct=n["j_pct"], eta=round(eta) if eta is not None else None, age=conf.get("jage"))
            st["journal"] = "bad"
        elif (n["j_n"] or 0) > traffic * 60 and n["processing"] is not False:
            drain = n["j_n"] / -grow if grow and grow < 0 else None
            add("journal_backlog", "warn", **here, stage="journal", j_n=n["j_n"], tin=n["in"], tout=n["out"],
                drain=round(drain) if drain else None)
            st["journal"] = "warn" if st["journal"] == "ok" else st["journal"]
        if (n["gc"] or 0) >= 10 or (n["heap"] or 0) >= 90:
            add("graylog_memory", "bad" if (n["gc"] or 0) >= 25 else "warn", **here, stage="pb", gc=n["gc"], heap=n["heap"],
                heap_max=n["heap_max"], mem_total=n["mem_total"])
        if (n["steal"] or 0) >= 10:
            add("steal", "warn", **here, stage="pb", steal=n["steal"], cpu=n["cpu"])
        if (n["swap_used"] or 0) > 512 * 2**20 and (_pct(n["swap_used"], n["swap_total"]) or 0) >= 50:
            add("swap", "warn", **here, stage="pb", used=n["swap_used"], total=n["swap_total"], mem=n["mem"])
        if (n["cpu"] or 0) >= 85 and not any(f["id"].startswith("proc_") and f["node"] == nid for f in F):
            add("cpu", "warn", **here, stage="pb", cpu=n["cpu"], cores=n["cores"], slow=n["steps"][0] if n["steps"] else None)
        if (n["disk"] or 0) >= 85:
            add("disk", "bad" if n["disk"] >= 95 else "warn", **here, stage="journal", disk=n["disk"], free=n["disk_free"])
        total = sum(int(conf.get(k) or 0) for k in ("ibp", "pbp", "obp"))
        if n["cores"] and total > n["cores"]:
            add("threads_over_cores", "info", **here, stage="pb", total=total, cores=n["cores"], ibp=conf.get("ibp"),
                pbp=conf.get("pbp"), obp=conf.get("obp"))
        if n["unread"]:
            add("unread", "info", **here, stage="pb", why=n["unread"])

    for o in osn or []:
        if o["reasons"] and not any(f["id"] == "out_os" for f in F):
            add("os_busy", "warn", host=o["name"], stage="os", reasons=o["reasons"])
        if (o["disk"] or 0) >= 85 and o["data"]:
            add("os_disk", "bad" if o["disk"] >= 90 else "warn", host=o["name"], stage="os", disk=o["disk"], free=o["disk_free"])
    if osn is None:
        add("os_unread", "info", stage="os", why=last.get("os_why") or "none")
    lv = "none" if osn is None else max(["ok", *(f["level"] for f in F if f["stage"] == "os" and f["level"] in ("warn", "bad"))],
                                        key=("ok", "warn", "bad").index)
    ins = [n["in"] or 0 for n in nodes]
    if len(nodes) > 1 and sum(ins) >= 50 and max(ins) / sum(ins) >= 0.8:
        top = nodes[ins.index(max(ins))]
        add("uneven", "info", host=top["host"], node=top["id"], stage="input", share=round(max(ins) / sum(ins) * 100), nodes=len(nodes))
    for n in nodes:
        if n.get("stages"):
            n["stages"]["os"] = "bad" if n["stages"]["os"] == "bad" else lv
            worst = next((f["stage"] for f in F if f["level"] == "bad" and f["node"] == n["id"]), "")
            n["bottleneck"] = worst
    order = {"bad": 0, "warn": 1, "info": 2}
    F.sort(key=lambda f: order[f["level"]])      # stable: within a level, cause before consequence
    return {"at": last["at"], "samples": len(samples), "nodes": sorted(nodes, key=lambda n: n["host"]), "os": osn,
            "os_level": lv, "os_why": last.get("os_why"), "findings": F}


SERIES_MAX = ("ib", "pb", "ob", "j_n", "heap", "gc", "steal", "cpu", "io", "w_queue")
TREND_NODE = ("in", "out", "ib", "pb", "ob", "j_n", "cpu", "steal", "heap", "mem", "gc")
TREND_OS = ("cpu", "io", "heap", "w_queue", "docs")


def trend(samples: list[dict], since: float, until: float, points: int = 240) -> dict:
    """The samples as at most `points` steps: the highest value of a step for fill levels and load,
    the average for messages per second. A step without a sample is None: `skip` lists those that only lie
    between two samples taken at the usual interval (the line goes on), the others are a gap."""
    inside = [s["at"] for s in samples if since <= s["at"] <= until]
    if inside:                                     # a chart that starts where the samples start
        since = min(inside[0], until - 600)
    span = max(1.0, until - since)
    gaps = sorted(b["at"] - a["at"] for a, b in zip(samples, samples[1:]))
    every = gaps[len(gaps) // 2] if gaps else 60.0
    n = max(1, min(points, int(span / max(every * 1.2, 1.0)) + 1))
    step = span / n
    nodes: dict = {}
    oss: dict = {}

    def put(store, key, name, row, keys, i):
        d = store.setdefault(key, {"name": name, "s": {k: [[] for _ in range(n)] for k in keys}})
        d["name"] = name
        for k in keys:
            v = _num(row.get(k))
            if v is not None:
                d["s"][k][i].append(v)
    for s in samples:
        if not since <= s["at"] <= until:
            continue
        i = min(n - 1, int((s["at"] - since) / step))
        for nid, x in s.get("nodes", {}).items():
            put(nodes, nid, x.get("host") or nid[:8], x, TREND_NODE, i)
        for x in s.get("os") or []:
            put(oss, x["name"], x["name"], x, TREND_OS, i)

    def done(store):
        return [{"id": k, "name": d["name"], "s": {m: [None if not c else round(max(c) if m in SERIES_MAX else sum(c) / len(c), 2)
                                                       for c in cells] for m, cells in d["s"].items()}}
                for k, d in sorted(store.items(), key=lambda kv: kv[1]["name"])]
    cell = [min(n - 1, int((at - since) / step)) for at in inside]
    apart = [b - a for a, b in zip(inside, inside[1:])]
    skip: list[int] = []
    for k, (a, b) in enumerate(zip(cell, cell[1:])):
        near = apart[max(0, k - 3):k] + apart[k + 1:k + 4]       # the interval may have been changed on the way
        if b - a > 1 and apart[k] <= 2.5 * max(near[-1] if near else 0, statistics.median(near) if near else every):
            skip += range(a + 1, b)
    return {"from": since, "to": until, "step": step, "n": n, "skip": skip, "nodes": done(nodes), "os": done(oss)}


def bridged(data: list, skip: list[int]) -> list:
    """`data` with the `skip` steps on the straight line between their neighbours (a chart library that cannot skip)."""
    out, idx = list(data), [i for i, v in enumerate(data) if v is not None]
    jump = set(skip)
    for a, b in zip(idx, idx[1:]):
        if b - a > 1 and all(i in jump for i in range(a + 1, b)):
            for i in range(a + 1, b):
                out[i] = round(data[a] + (data[b] - data[a]) * (i - a) / (b - a), 2)
    return out


# ---------------------------------------------------------------- a run: store, follow, notify

def fkey(f: dict) -> str:
    return f"{f['id']}|{f['node'] or f['host']}"


def follow(state: dict | None, diag: dict, minutes: int, interval: float) -> tuple[dict, list[dict], list[dict]]:
    """How long each serious finding has lasted. Returns (new state, findings to notify now, ended ones).

    One notification per bottleneck, once it lasted `minutes` (lost messages: at once), and not again
    within 6 hours even if it comes and goes."""
    st = {"open": dict((state or {}).get("open") or {}), "told": dict((state or {}).get("told") or {})}
    now, tell, ended = float(diag["at"] or time.time()), [], []
    for f in diag["findings"]:
        if f["level"] != "bad":
            continue
        k = fkey(f)
        o = st["open"].get(k) or {"since": now}
        st["open"][k] = {"since": o["since"], "last": now, "f": f}
        lasted = now - o["since"]
        if (f["id"] == "lost" or lasted >= minutes * 60) and now - float(st["told"].get(k) or 0) >= RENOTIFY_SEC:
            tell.append({**f, "since": o["since"]})
    over = max(CLOSED_AFTER_SEC, 3 * interval)
    for k in list(st["open"]):
        o = st["open"][k]
        if now - o["last"] > over:
            ended.append({"key": k, "since": o["since"], "until": o["last"], "f": o["f"]})
            del st["open"][k]
    st["told"] = {k: v for k, v in st["told"].items() if now - float(v) < RENOTIFY_SEC}
    return st, tell, ended


async def run_sample(settings, db, server, detail: bool = False, notify: bool = True) -> dict:
    """Take one sample, store it, follow what is wrong, notify. Used by the schedule and the page."""
    with _lock:
        if server.name in _busy:
            return {"busy": True}
        _busy.add(server.name)
    cfg = settings.ops
    try:
        prev = db.perf_last(server.name)
        s = await take_sample(settings, server, prev)
        db.perf_add(server.name, s["at"], s)
        rows = db.perf_rows(server.name, s["at"] - WINDOW * max(120, cfg.perf_interval_seconds * 1.5), limit=WINDOW)
        diag = diagnose(rows)
        old, old_at = db.ops_get(server.name, "perf_detail")
        full = any(f["id"].startswith(("proc_", "cpu")) for f in diag["findings"])
        if detail or (full and s["at"] - float((old or {}).get("at") or 0) > DETAIL_EVERY_SEC):
            try:
                async with GraylogClient(server, RateLimiter(settings.rate_limit)) as c:
                    old = {"at": s["at"], "nodes": await read_detail(c, server)}
                db.ops_set(server.name, "perf_detail", old)
            except Exception as e:
                log.info("Single extractors and lookup tables not read", server=server.name, error=exc_text(e)[:200])
        diag = diagnose(rows, (old or {}).get("nodes"))
        st, tell, ended = follow(db.ops_get(server.name, "perf_open")[0], diag, cfg.perf_minutes, cfg.perf_interval_seconds)
        if ended:
            past = (db.ops_get(server.name, "perf_past")[0] or []) + ended
            db.ops_set(server.name, "perf_past", past[-60:])
        if tell and notify and cfg.perf_notify:
            try:
                from glogarch.notify.sender import notify_ops_perf
                if await notify_ops_perf(server.name, tell):
                    for f in tell:
                        st["told"][fkey(f)] = s["at"]
            except Exception as e:
                log.warning("Performance notification failed", server=server.name, error=exc_text(e))
        db.ops_set(server.name, "perf_open", st)
        db.ops_set(server.name, "perf_error", None)
        return {"at": s["at"], "findings": len(diag["findings"])}
    except Exception as e:
        why = sanitize(exc_text(e))[:300] or type(e).__name__
        db.ops_set(server.name, "perf_error", {"at": time.time(), "error": why})
        log.warning("Performance sample failed", server=server.name, error=why)
        return {"error": why}
    finally:
        with _lock:
            _busy.discard(server.name)


def current(db, server: str, interval: float) -> dict:
    """The stored state for the page: diagnosis of the newest samples, how long each finding has lasted,
    and the bottlenecks that ended in the last 7 days."""
    last = db.perf_last(server)
    rows = db.perf_rows(server, last["at"] - WINDOW * max(120, interval * 1.5), limit=WINDOW) if last else []
    det = db.ops_get(server, "perf_detail")[0] or {}
    d = diagnose(rows, det.get("nodes"))
    d["tops_at"] = det.get("at")
    op = (db.ops_get(server, "perf_open")[0] or {}).get("open") or {}
    for f in d["findings"]:
        o = op.get(fkey(f))
        if o:
            f["since"] = o["since"]
    week = time.time() - 7 * 86400
    d["past"] = [x for x in reversed(db.ops_get(server, "perf_past")[0] or []) if x.get("until", 0) >= week]
    d["error"] = db.ops_get(server, "perf_error")[0]
    return d
