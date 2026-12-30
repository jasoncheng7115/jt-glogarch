# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright (C) 2026 Jason Cheng (Jason Tools)
"""Where the second copy goes: a mounted folder (NAS, disk) or S3-compatible storage.

Rules both follow:
* Nothing on the target is deleted or replaced. When the name is taken by a file with other
  content, the new copy gets a name with part of its SHA-256 and both stay.
* A copy counts only after it was checked: a folder is read back and hashed; S3 gets the SHA-256
  with the upload (it refuses other content) and is asked for the size and hash afterwards.
* A marker file written when the settings are saved must be there at every run. A network drive
  that is not mounted looks like an empty folder on the system disk, and would fill it.
"""
from __future__ import annotations

import base64
import errno
import hashlib
import hmac
import json
import os
import shutil
import time
from datetime import datetime, timezone
from pathlib import Path, PurePosixPath
from typing import Callable
from urllib.parse import quote, urlsplit
from xml.etree import ElementTree  # nosec B405 - only _s3_code() uses it, on answers of the configured storage

import httpx

from glogarch.core.config import OffsiteConfig
from glogarch.utils.logging import get_logger

log = get_logger("offsite.targets")

MARKER = ".jt-glogarch-offsite"
CHUNK = 1024 * 1024
S3_MAX_PUT = 5 * 1024 ** 3           # one PUT; larger objects need a multipart upload
KEEP_FREE = 100 * 1024 ** 2


class TargetError(Exception):
    """The storage as a whole cannot be used now: the run stops."""


class OtherSite(TargetError):
    """The marker is another installation's (or this one's before it was installed again)."""

    def __init__(self, text: str, site: str):
        super().__init__(text)
        self.site = site


class FileError(Exception):
    """This one file could not be copied: the run goes on with the next."""


class LocalFileError(FileError):
    """The archive itself is missing or damaged; trying again soon does not help."""


class Cancelled(Exception):
    pass


class Pace:
    """Waits so that no more than `mb_per_second` pass (0 = no limit), and stops when asked to."""

    def __init__(self, mb_per_second: int = 0, cancelled: Callable[[], bool] | None = None):
        self.rate = max(0, int(mb_per_second or 0)) * CHUNK
        self.cancelled = cancelled or (lambda: False)
        self.t0, self.sent = time.monotonic(), 0

    def step(self, n: int) -> None:
        if self.cancelled():
            raise Cancelled()
        self.sent += n
        if self.rate:
            ahead = self.sent / self.rate - (time.monotonic() - self.t0)
            while ahead > 0:
                time.sleep(min(ahead, 0.5))
                if self.cancelled():
                    raise Cancelled()
                ahead = self.sent / self.rate - (time.monotonic() - self.t0)


def hash_file(path: Path, pace: Pace | None = None) -> tuple[str, int]:
    h, n = hashlib.sha256(), 0
    with open(path, "rb") as f:
        while chunk := f.read(CHUNK):
            h.update(chunk)
            n += len(chunk)
            if pace is not None and pace.cancelled():
                raise Cancelled()
    return h.hexdigest(), n


def _other_name(key: str, sha: str) -> str:
    p = PurePosixPath(key)
    stem = p.name[:-len(".json.gz")] if p.name.endswith(".json.gz") else p.stem
    ext = p.name[len(stem):]
    return str(p.with_name(f"{stem}~{sha[:12]}{ext}"))


def target_id(cfg: OffsiteConfig) -> str:
    """Names a storage in the list of copies: another folder or bucket starts from nothing."""
    what = ["path", os.path.normpath(cfg.path)] if cfg.kind == "path" else \
        ["s3", cfg.s3_endpoint.rstrip("/").lower(), cfg.s3_bucket, cfg.s3_prefix.strip("/")]
    return hashlib.sha256(json.dumps(what + [cfg.site_id]).encode()).hexdigest()[:16]


def describe(cfg: OffsiteConfig) -> str:
    if cfg.kind == "path":
        return cfg.path
    host = urlsplit(cfg.s3_endpoint).netloc
    return "/".join(x for x in (f"s3://{host}", cfg.s3_bucket, cfg.s3_prefix.strip("/")) if x)


def make(cfg: OffsiteConfig, archive_root: str):
    return PathTarget(cfg, archive_root) if cfg.kind == "path" else S3Target(cfg)


class PathTarget:
    def __init__(self, cfg: OffsiteConfig, archive_root: str):
        self.cfg, self.root, self.archives = cfg, Path(cfg.path), Path(archive_root)

    @staticmethod
    def _dev(p: Path) -> int:
        return os.stat(p).st_dev

    def _why(self, e: OSError) -> TargetError:
        if e.errno in (errno.EROFS, errno.EACCES, errno.EPERM):
            return TargetError(f"The service may not write to {self.root}: allow the folder for the service "
                               f"(systemctl edit jt-glogarch, ReadWritePaths) and give it to the user jt-glogarch")
        if e.errno in (errno.ENOSPC, errno.EDQUOT):
            return TargetError(f"The off-site storage {self.root} is full")
        return TargetError(f"The off-site storage could not be used: {e.strerror or e}")

    def check(self, marker: str = "need") -> None:
        """marker: "need" it (a run), "create" it (settings saved), or do without ("test")."""
        if not self.root.is_absolute():
            raise TargetError("Enter the full path of the folder, starting with /")
        try:
            root, arch = self.root.resolve(), self.archives.resolve()
            if not self.root.is_dir():
                raise TargetError(f"The folder {self.root} does not exist")
            if root == arch or arch in root.parents or root in arch.parents:
                raise TargetError("The off-site folder may not be inside or around the archive folder")
            devs = {self._dev(Path("/"))} | ({self._dev(arch)} if arch.exists() else set())
            if self._dev(root) in devs:
                raise TargetError(f"The folder {self.root} is on the same disk as the archives or the system: "
                                  f"the network drive may not be mounted")
            file = self.root / MARKER
            found = _site_in(file.read_text("utf-8")) if file.exists() else ""
            if found and found != self.cfg.site_id:
                raise OtherSite(f"The folder {self.root} belongs to another jt-glogarch", found)
            if not found and marker == "create":
                tmp = file.with_name(MARKER + ".tmp")
                tmp.write_text(_marker(self.cfg), "utf-8")
                os.replace(tmp, file)
            elif not found and marker == "need":
                raise TargetError(f"The folder {self.root} has no marker file ({MARKER}): the network drive may not "
                                  f"be mounted. Save the settings again if the folder was emptied on purpose")
            if marker != "need":                 # the marker may be there from before, writing may not work any more
                probe = self.root / (MARKER + ".test")
                probe.write_text("ok", "utf-8")
                probe.unlink()
        except (ValueError, AttributeError):
            raise TargetError(f"The marker file in {self.root} cannot be read") from None
        except OSError as e:
            raise self._why(e) from None

    def put(self, src: Path, key: str, sha: str, pace: Pace) -> tuple[str, str, int]:
        """Copy `src`; returns (name on the target, SHA-256, size). `sha` is what it should be ('' = unknown)."""
        size = _local_size(src)
        try:
            free = shutil.disk_usage(self.root).free
        except OSError as e:
            raise self._why(e) from None
        if free < size + KEEP_FREE:
            raise TargetError(f"The off-site storage {self.root} is full")
        dest = self.root / key
        part = dest.with_name(dest.name + ".part")
        h, n = hashlib.sha256(), 0
        try:
            dest.parent.mkdir(parents=True, exist_ok=True)
            with open(part, "wb") as out:
                for chunk in _read(src):
                    h.update(chunk)
                    out.write(chunk)
                    n += len(chunk)
                    pace.step(len(chunk))
                out.flush()
                _sync(out.fileno())
            got = h.hexdigest()
            if sha and got != sha:
                raise LocalFileError("The archive no longer matches its SHA-256; it was not copied")
            back, m = hash_file(part, pace)
            if back != got or m != n:
                raise FileError("The copy read back from the off-site storage does not match its SHA-256")
            if dest.exists():
                if hash_file(dest, pace)[0] == got:
                    part.unlink()
                    self._sidecar(dest, got)
                    return key, got, n
                key = _other_name(key, got)
                dest = self.root / key
            os.replace(part, dest)
            self._sidecar(dest, got)
            return key, got, n
        except OSError as e:
            raise self._why(e) from None
        finally:
            try:
                part.unlink(missing_ok=True)
            except OSError as e:
                log.debug("A partial copy could not be removed", file=str(part), error=str(e))

    @staticmethod
    def _sidecar(dest: Path, sha: str) -> None:
        side = dest.with_name(dest.name + ".sha256")
        if not side.exists():
            side.write_text(f"{sha}  {dest.name}\n", "utf-8")

    def fetch(self, key: str, dest: Path, pace: Pace) -> str:
        h = hashlib.sha256()
        try:
            with open(self.root / key, "rb") as f, open(dest, "wb") as out:
                while chunk := f.read(CHUNK):
                    h.update(chunk)
                    out.write(chunk)
                    pace.step(len(chunk))
        except FileNotFoundError:
            raise FileError("The copy is no longer on the off-site storage") from None
        except OSError as e:
            raise self._why(e) from None
        return h.hexdigest()

    def close(self) -> None:
        pass


def _marker(cfg: OffsiteConfig) -> str:
    return json.dumps({"site": cfg.site_id, "made_by": "jt-glogarch",
                       "note": "Marks this place as the off-site copy of a jt-glogarch archive. Do not remove."}) + "\n"


def _site_in(text: str) -> str:
    site = json.loads(text).get("site")
    if not isinstance(site, str) or not site.isalnum() or len(site) > 64:
        raise ValueError("no site in the marker")
    return site


def _local_size(src: Path) -> int:
    try:
        return src.stat().st_size
    except OSError:
        raise LocalFileError("The archive file is missing") from None


def _read(src: Path):
    try:
        with open(src, "rb") as f:
            while chunk := f.read(CHUNK):
                yield chunk
    except OSError as e:
        raise LocalFileError(f"The archive file could not be read: {e.strerror or e}") from None


def _sync(fd: int) -> None:
    """To the disk, and out of the page cache, so that reading back asks the storage."""
    try:
        os.fsync(fd)
        os.posix_fadvise(fd, 0, 0, os.POSIX_FADV_DONTNEED)
    except OSError as e:
        if e.errno not in (errno.EINVAL, errno.ENOTSUP, errno.ENOSYS):
            raise
        log.debug("This storage does not support fsync", error=str(e))


# --- S3 ---------------------------------------------------------------------------------------

EMPTY_SHA = hashlib.sha256(b"").hexdigest()


def _enc(s: str, safe: str = "") -> str:
    return quote(s, safe="-_.~" + safe)


def sign_v4(method: str, url: str, headers: dict[str, str], payload_sha: str, *, region: str, access_key: str,
            secret_key: str, now: datetime | None = None, service: str = "s3") -> dict[str, str]:
    """AWS Signature Version 4 with every given header signed. `url` has its path encoded already."""
    now = now or datetime.now(timezone.utc)
    stamp, day = now.strftime("%Y%m%dT%H%M%SZ"), now.strftime("%Y%m%d")
    u = urlsplit(url)
    head = {k.lower(): " ".join(str(v).split()) for k, v in headers.items()}
    head.update({"host": u.netloc, "x-amz-date": stamp, "x-amz-content-sha256": payload_sha})
    names = ";".join(sorted(head))
    query = "&".join(sorted(p if "=" in p else p + "=" for p in u.query.split("&") if p))
    canonical = "\n".join([method, u.path or "/", query,
                           "".join(f"{k}:{head[k]}\n" for k in sorted(head)), names, payload_sha])
    scope = f"{day}/{region}/{service}/aws4_request"
    to_sign = "\n".join(["AWS4-HMAC-SHA256", stamp, scope, hashlib.sha256(canonical.encode()).hexdigest()])
    key = ("AWS4" + secret_key).encode()
    for part in (day, region, service, "aws4_request"):
        key = hmac.new(key, part.encode(), hashlib.sha256).digest()
    sig = hmac.new(key, to_sign.encode(), hashlib.sha256).hexdigest()
    head["authorization"] = f"AWS4-HMAC-SHA256 Credential={access_key}/{scope}, SignedHeaders={names}, Signature={sig}"
    return head


def _s3_code(body: bytes) -> str:
    try:
        root = ElementTree.fromstring(body[:20000])  # nosec B314 - entities are not expanded from the network
        for el in root.iter():
            if el.tag.rsplit("}", 1)[-1] == "Code":
                return (el.text or "")[:60]
    except ElementTree.ParseError:
        return ""
    return ""


class S3Target:
    def __init__(self, cfg: OffsiteConfig, transport: httpx.BaseTransport | None = None):
        self.cfg = cfg
        u = urlsplit(cfg.s3_endpoint.strip().rstrip("/"))
        host = u.netloc if cfg.s3_path_style else f"{cfg.s3_bucket}.{u.netloc}"
        self.base = f"{u.scheme}://{host}" + (f"/{_enc(cfg.s3_bucket)}" if cfg.s3_path_style else "")
        t = max(10, min(int(cfg.timeout_seconds or 60), 600))
        self.http = httpx.Client(verify=cfg.verify_ssl, timeout=httpx.Timeout(t, connect=15), transport=transport,
                                 follow_redirects=False)

    def _key(self, key: str) -> str:
        pre = self.cfg.s3_prefix.strip("/")
        return f"{pre}/{key}" if pre else key

    def _call(self, method: str, key: str, *, headers: dict | None = None, content=None, sha: str = EMPTY_SHA,
              stream: bool = False) -> httpx.Response:
        url = f"{self.base}/{_enc(self._key(key), '/')}"
        head = sign_v4(method, url, headers or {}, sha, region=self.cfg.s3_region, access_key=self.cfg.s3_access_key,
                       secret_key=self.cfg.s3_secret_key)
        head["accept-encoding"] = "identity"
        try:
            return self.http.send(self.http.build_request(method, url, headers=head, content=content), stream=stream)
        except httpx.HTTPError as e:
            raise TargetError(f"The off-site storage did not answer: {type(e).__name__} {e}".strip()[:300]) from None

    def _refused(self, r: httpx.Response) -> TargetError:
        code = _s3_code(r.content)
        what = f"HTTP {r.status_code}" + (f" {code}" if code else "")
        if code == "NoSuchBucket":
            return TargetError(f"The bucket {self.cfg.s3_bucket} does not exist")
        if r.status_code in (301, 307, 400) and code in ("PermanentRedirect", "TemporaryRedirect",
                                                         "AuthorizationHeaderMalformed", "IllegalLocationConstraintException"):
            return TargetError(f"The bucket is in another region than the one entered ({what})")
        if code == "RequestTimeTooSkewed":
            return TargetError("The clock of this host is wrong: the off-site storage refused the request")
        if r.status_code in (401, 403):
            return TargetError(f"The off-site storage refused the access key ({what}); it needs to list the bucket "
                               f"and to read and write objects")
        return TargetError(f"The off-site storage answered {what}")

    def check(self, marker: str = "need") -> None:
        r, found = self._call("GET", MARKER), ""
        if r.status_code == 200:
            try:
                found = _site_in(r.text)
            except (ValueError, AttributeError):
                raise TargetError("The marker object in the bucket cannot be read") from None
            if found != self.cfg.site_id:
                raise OtherSite("The bucket and prefix belong to another jt-glogarch", found)
        elif r.status_code != 404 or _s3_code(r.content) == "NoSuchBucket":
            raise self._refused(r)
        elif marker == "need":
            raise TargetError(f"The bucket has no marker object ({MARKER}). Save the settings again if the "
                              f"bucket was emptied on purpose")
        if marker != "need":                     # writing may not work any more, or never did
            self._put_marker(MARKER if marker == "create" and not found else MARKER + ".test")

    def _put_marker(self, key: str) -> None:
        body = _marker(self.cfg).encode()
        r = self._call("PUT", key, content=body, sha=hashlib.sha256(body).hexdigest(), headers=self._sum(body=body))
        if r.status_code not in (200, 201, 204):
            raise self._refused(r)

    @staticmethod
    def _sum(sha: str = "", body: bytes = b"") -> dict[str, str]:
        raw = bytes.fromhex(sha) if sha else hashlib.sha256(body).digest()
        return {"x-amz-checksum-sha256": base64.b64encode(raw).decode()}   # needed by buckets with Object Lock

    def _head(self, key: str) -> tuple[int, str] | None:
        r = self._call("HEAD", key)
        if r.status_code == 404:
            return None
        if r.status_code != 200:
            raise self._refused(r)
        return int(r.headers.get("content-length") or 0), (r.headers.get("x-amz-meta-sha256") or "").lower()

    def put(self, src: Path, key: str, sha: str, pace: Pace) -> tuple[str, str, int]:
        size = _local_size(src)
        if size > S3_MAX_PUT:
            raise FileError("The archive is larger than 5 GB, the limit of one S3 upload")
        try:
            got, size = hash_file(src, pace)
        except OSError as e:
            raise LocalFileError(f"The archive file could not be read: {e.strerror or e}") from None
        if sha and got != sha:
            raise LocalFileError("The archive no longer matches its SHA-256; it was not copied")
        have = self._head(key)
        if have and have[1] != got:
            key = _other_name(key, got)
            have = self._head(key)
        if not have or have != (size, got):
            def body():
                for chunk in _read(src):
                    pace.step(len(chunk))
                    yield chunk
            r = self._call("PUT", key, content=body(), sha=got, headers={
                "content-length": str(size), "content-type": "application/gzip", "x-amz-meta-sha256": got,
                **self._sum(got)})
            if r.status_code not in (200, 201, 204):
                code = _s3_code(r.content)
                if code in ("XAmzContentSHA256Mismatch", "BadDigest", "InvalidDigest", "EntityTooLarge", "IncompleteBody"):
                    raise FileError(f"The off-site storage refused the copy ({code})")
                raise self._refused(r)
            have = self._head(key)
            if have is None or have[0] != size or (have[1] and have[1] != got):
                raise FileError("The copy on the off-site storage does not have the size and SHA-256 of the archive")
        side = f"{got}  {PurePosixPath(key).name}\n".encode()
        r = self._call("PUT", key + ".sha256", content=side, sha=hashlib.sha256(side).hexdigest(),
                       headers={"content-type": "text/plain", **self._sum(body=side)})
        if r.status_code not in (200, 201, 204):
            raise self._refused(r)
        return key, got, size

    def fetch(self, key: str, dest: Path, pace: Pace) -> str:
        r = self._call("GET", key, stream=True)
        try:
            if r.status_code == 404:
                raise FileError("The copy is no longer on the off-site storage")
            if r.status_code != 200:
                r.read()
                raise self._refused(r)
            h = hashlib.sha256()
            with open(dest, "wb") as out:
                for chunk in r.iter_raw(CHUNK):
                    h.update(chunk)
                    out.write(chunk)
                    pace.step(len(chunk))
            return h.hexdigest()
        except httpx.HTTPError as e:
            raise TargetError(f"The off-site storage did not answer: {type(e).__name__} {e}".strip()[:300]) from None
        finally:
            r.close()

    def close(self) -> None:
        self.http.close()
