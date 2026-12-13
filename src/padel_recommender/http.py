"""Small, polite HTTP client used for prices and images.

* Identifies itself with an honest User-Agent.
* Honours robots.txt.
* Throttles requests per host and backs off on HTTP 429 / 5xx.
* Optionally caches responses on disk. Cached copies expire after ``max_age``
  seconds; when a page can't be downloaded (e.g. no internet connection), the
  last downloaded copy is used instead, whatever its age.
"""

from __future__ import annotations

import gzip
import hashlib
import os
import threading
import time
import urllib.error
import urllib.request
import urllib.robotparser
import zlib
from dataclasses import dataclass
from pathlib import Path
from urllib.parse import urlsplit

USER_AGENT = "padel-recommender/0.1 (+https://github.com/JoelDin/padel-racket-recommender)"
DEFAULT_TIMEOUT = 20.0


def cache_dir() -> Path:
    """Per-user cache directory (respects XDG_CACHE_HOME / LOCALAPPDATA)."""
    base = os.environ.get("PADEL_RECOMMENDER_CACHE")
    if base:
        return Path(base)
    if os.name == "nt":
        root = Path(os.environ.get("LOCALAPPDATA", Path.home() / "AppData" / "Local"))
    else:
        root = Path(os.environ.get("XDG_CACHE_HOME", Path.home() / ".cache"))
    return root / "padel-recommender"


class FetchError(RuntimeError):
    pass


@dataclass(frozen=True)
class Response:
    body: bytes
    fetched_at: float  # Unix time of the download
    from_cache: bool  # True when the body comes from the disk cache
    stale: bool = False  # True when it is an expired copy used because the download failed


def _decode_body(body: bytes, encoding: str) -> bytes:
    encoding = encoding.lower().strip()
    if encoding == "gzip":
        return gzip.decompress(body)
    if encoding == "deflate":
        try:
            return zlib.decompress(body)
        except zlib.error:
            return zlib.decompress(body, -zlib.MAX_WBITS)  # raw deflate
    return body


class HttpClient:
    def __init__(
        self,
        min_interval: float = 1.0,
        timeout: float = DEFAULT_TIMEOUT,
        retries: int = 3,
        cache: Path | None = None,
        respect_robots: bool = True,
        host_intervals: dict[str, float] | None = None,
        max_age: float | None = None,
    ) -> None:
        """``max_age``: seconds a cached copy stays valid (None: forever, 0: always refetch)."""
        self.min_interval = min_interval
        self.max_age = max_age
        self.host_intervals = host_intervals or {}
        self.timeout = timeout
        self.retries = retries
        self.cache = cache
        self.respect_robots = respect_robots
        self._last_hit: dict[str, float] = {}
        self._host_locks: dict[str, threading.Lock] = {}
        self._robots: dict[str, urllib.robotparser.RobotFileParser | None] = {}
        self._lock = threading.Lock()

    # -- helpers -----------------------------------------------------------------
    def _host_lock(self, host: str) -> threading.Lock:
        with self._lock:
            return self._host_locks.setdefault(host, threading.Lock())

    def _cache_path(self, url: str) -> Path | None:
        if self.cache is None:
            return None
        digest = hashlib.sha256(url.encode()).hexdigest()[:32]
        return self.cache / digest[:2] / digest

    def allowed(self, url: str) -> bool:
        if not self.respect_robots:
            return True
        parts = urlsplit(url)
        root = f"{parts.scheme}://{parts.netloc}"
        with self._lock:
            known = root in self._robots
        if not known:
            parser: urllib.robotparser.RobotFileParser | None = urllib.robotparser.RobotFileParser()
            try:
                req = urllib.request.Request(
                    root + "/robots.txt", headers={"User-Agent": USER_AGENT}
                )
                with urllib.request.urlopen(req, timeout=self.timeout) as resp:
                    parser.parse(resp.read().decode("utf-8", "ignore").splitlines())
            except Exception:
                parser = None  # robots.txt unreachable: assume allowed
            with self._lock:
                self._robots[root] = parser
        rp = self._robots.get(root)
        return True if rp is None else rp.can_fetch(USER_AGENT, url)

    def crawl_delay(self, url: str) -> float:
        """``Crawl-delay`` requested by the site's robots.txt (0 if none)."""
        if not self.respect_robots:
            return 0.0
        parts = urlsplit(url)
        rp = self._robots.get(f"{parts.scheme}://{parts.netloc}")
        if rp is None:
            return 0.0
        try:
            return float(rp.crawl_delay(USER_AGENT) or 0)
        except (TypeError, ValueError):
            return 0.0

    # -- public API ----------------------------------------------------------------
    def fetch(self, url: str, use_cache: bool = True) -> Response:
        """Download ``url`` (or read a valid cached copy).

        If the download fails and an expired cached copy exists, that copy is
        returned with ``stale=True`` instead of raising.
        """
        path = self._cache_path(url)
        cached_at = path.stat().st_mtime if path is not None and path.exists() else None
        if use_cache and cached_at is not None:
            fresh = self.max_age is None or time.time() - cached_at <= self.max_age
            if fresh:
                return Response(path.read_bytes(), cached_at, from_cache=True)
        try:
            body = self._download(url)
        except FetchError:
            if cached_at is None:
                raise
            return Response(path.read_bytes(), cached_at, from_cache=True, stale=True)
        if path is not None:
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(body)
        return Response(body, time.time(), from_cache=False)

    def cached(self, url: str) -> Response | None:
        """The last downloaded copy of ``url``, whatever its age, without any network access."""
        path = self._cache_path(url)
        if path is None or not path.exists():
            return None
        return Response(path.read_bytes(), path.stat().st_mtime, from_cache=True, stale=True)

    def get_bytes(self, url: str, use_cache: bool = True) -> bytes:
        return self.fetch(url, use_cache=use_cache).body

    def get_text(self, url: str, use_cache: bool = True) -> str:
        return self.get_bytes(url, use_cache=use_cache).decode("utf-8", "ignore")

    def _download(self, url: str) -> bytes:
        if not self.allowed(url):
            raise FetchError(f"robots.txt disallows {url}")
        host = urlsplit(url).netloc
        interval = max(self.host_intervals.get(host, self.min_interval), self.crawl_delay(url))
        delay = 2.0
        last_error: Exception | None = None
        with self._host_lock(host):
            for attempt in range(self.retries + 1):
                last_attempt = attempt == self.retries
                wait = self._last_hit.get(host, 0) + interval - time.monotonic()
                if wait > 0:
                    time.sleep(wait)
                self._last_hit[host] = time.monotonic()
                req = urllib.request.Request(
                    url,
                    headers={
                        "User-Agent": USER_AGENT,
                        "Accept-Language": "es-ES,es;q=0.9,en;q=0.8",
                        # Product pages are ~1 MB of HTML: compression makes them ~8x smaller.
                        "Accept-Encoding": "gzip, deflate",
                    },
                )
                try:
                    with urllib.request.urlopen(req, timeout=self.timeout) as resp:
                        return _decode_body(resp.read(), resp.headers.get("Content-Encoding", ""))
                except urllib.error.HTTPError as exc:
                    last_error = exc
                    if exc.code not in (429, 500, 502, 503, 504):
                        raise FetchError(f"HTTP {exc.code} for {url}") from exc
                    if not last_attempt:
                        retry_after = exc.headers.get("Retry-After", "")
                        pause = float(retry_after) if retry_after.isdigit() else delay
                        time.sleep(min(pause, 60))
                except (urllib.error.URLError, TimeoutError, OSError) as exc:
                    last_error = exc
                    if not last_attempt:
                        time.sleep(delay)
                delay *= 2
        raise FetchError(f"Giving up on {url}: {last_error}")
