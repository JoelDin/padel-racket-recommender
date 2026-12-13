"""Small, polite HTTP client used for prices and images.

* Identifies itself with an honest User-Agent.
* Honours robots.txt.
* Throttles requests per host and backs off on HTTP 429 / 5xx.
* Optionally caches responses on disk (used by the catalog builder and images).
"""

from __future__ import annotations

import hashlib
import os
import threading
import time
import urllib.error
import urllib.request
import urllib.robotparser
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


class HttpClient:
    def __init__(
        self,
        min_interval: float = 1.0,
        timeout: float = DEFAULT_TIMEOUT,
        retries: int = 3,
        cache: Path | None = None,
        respect_robots: bool = True,
        host_intervals: dict[str, float] | None = None,
    ) -> None:
        self.min_interval = min_interval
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
    def get_bytes(self, url: str, use_cache: bool = True) -> bytes:
        path = self._cache_path(url)
        if use_cache and path is not None and path.exists():
            return path.read_bytes()
        if not self.allowed(url):
            raise FetchError(f"robots.txt disallows {url}")

        host = urlsplit(url).netloc
        interval = max(self.host_intervals.get(host, self.min_interval), self.crawl_delay(url))
        delay = 2.0
        last_error: Exception | None = None
        with self._host_lock(host):
            for _attempt in range(self.retries + 1):
                wait = self._last_hit.get(host, 0) + interval - time.monotonic()
                if wait > 0:
                    time.sleep(wait)
                self._last_hit[host] = time.monotonic()
                req = urllib.request.Request(
                    url,
                    headers={
                        "User-Agent": USER_AGENT,
                        "Accept-Language": "es-ES,es;q=0.9,en;q=0.8",
                    },
                )
                try:
                    with urllib.request.urlopen(req, timeout=self.timeout) as resp:
                        body = resp.read()
                    break
                except urllib.error.HTTPError as exc:
                    last_error = exc
                    if exc.code in (429, 500, 502, 503, 504):
                        retry_after = exc.headers.get("Retry-After", "")
                        pause = float(retry_after) if retry_after.isdigit() else delay
                        time.sleep(min(pause, 60))
                        delay *= 2
                        continue
                    raise FetchError(f"HTTP {exc.code} for {url}") from exc
                except (urllib.error.URLError, TimeoutError, OSError) as exc:
                    last_error = exc
                    time.sleep(delay)
                    delay *= 2
            else:
                raise FetchError(f"Giving up on {url}: {last_error}")

        if path is not None:
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(body)
        return body

    def get_text(self, url: str, use_cache: bool = True) -> str:
        return self.get_bytes(url, use_cache=use_cache).decode("utf-8", "ignore")
