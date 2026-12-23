"""Official endoflife.date API client — fetch + TTL cache.

One public, free, keyless source (community-maintained lifecycle data, ~490 products):

  * GET https://endoflife.date/api/all.json          -> ["python", "nodejs", ...] product slug catalog
  * GET https://endoflife.date/api/{product}.json    -> [{"cycle": "3.15", "releaseDate": "2026-10-09",
                                                         "eol": "2031-10-31" | false | true,
                                                         "latest": "3.15.3", "latestReleaseDate": "...",
                                                         "lts": false | true | "2022-08-01",
                                                         "support": "2028-10-09" | false | true,
                                                         "extendedSupport": ..., "codename": ...}, ...]

No API key, no login, no scraping. Nothing is stored; responses are cached in-process
for a short TTL so repeated stack audits and upcoming-EOL scans stay fast.
An unknown product returns HTTP 404 from endoflife.date and is surfaced as ``None``
(not an error) so the API can answer with ``status: UNKNOWN``.
"""

from __future__ import annotations

import os
import re
import threading
import time
from typing import Any

import httpx

USER_AGENT = "stack-eol-risk-radar/1.0 (+https://api.market)"
API_BASE = "https://endoflife.date/api"
ALL_PRODUCTS_URL = f"{API_BASE}/all.json"

# endoflife.date slugs are lower-case ASCII letters, digits and hyphens.
SLUG_RE = re.compile(r"^[a-z0-9][a-z0-9-]{0,63}$")

_MISSING = object()


class SourceError(Exception):
    """The endoflife.date API failed or returned an unusable response."""


class TTLCache:
    """Tiny thread-safe in-process cache with per-entry expiry."""

    def __init__(self) -> None:
        self._data: dict[Any, tuple[float, Any]] = {}
        self._lock = threading.Lock()

    def get(self, key: Any) -> Any:
        with self._lock:
            item = self._data.get(key)
            if item is None:
                return _MISSING
            expires_at, value = item
            if expires_at <= time.monotonic():
                self._data.pop(key, None)
                return _MISSING
            return value

    def set(self, key: Any, value: Any, ttl: float) -> None:
        if ttl <= 0:
            return
        with self._lock:
            self._data[key] = (time.monotonic() + ttl, value)

    def clear(self) -> None:
        with self._lock:
            self._data.clear()

    def __len__(self) -> int:
        with self._lock:
            return len(self._data)


def _env_float(name: str, default: float) -> float:
    raw = os.environ.get(name)
    if raw is None or str(raw).strip() == "":
        return default
    try:
        return float(raw)
    except ValueError:
        return default


_CACHE = TTLCache()


def clear_cache() -> None:
    _CACHE.clear()


def product_api_url(slug: str) -> str:
    return f"{API_BASE}/{slug}.json"


def _short_error(resp: httpx.Response) -> str:
    try:
        body = resp.json()
        if isinstance(body, dict):
            return str(body.get("message") or body.get("error") or body)[:300]
        return str(body)[:300]
    except ValueError:
        return (resp.text or "").strip()[:300]


class SourceClient:
    """httpx-backed client for endoflife.date (catalog + per-product cycles)."""

    def __init__(self, http: httpx.Client, cache: TTLCache | None = None) -> None:
        self.http = http
        self.cache = cache if cache is not None else _CACHE
        self._lock = threading.Lock()
        self.requests = 0  # upstream HTTP calls actually sent
        self.catalog_requests = 0
        self.cache_hits = 0
        self.errors = 0
        self.retries = 0

    # ------------------------------------------------------------------ #
    # internal: GET with retry/backoff on 429/5xx; 404 is returned to caller
    # ------------------------------------------------------------------ #
    def _get(self, url: str, *, accept_404: bool) -> httpx.Response | None:
        attempts = 3
        last_error = ""
        for attempt in range(1, attempts + 1):
            try:
                resp = self.http.get(url)
            except httpx.HTTPError as exc:
                with self._lock:
                    self.errors += 1
                last_error = f"{exc.__class__.__name__}: {exc}"
                if attempt < attempts:
                    with self._lock:
                        self.retries += 1
                    time.sleep(0.2 * attempt)
                    continue
                raise SourceError(f"endoflife.date request failed: {last_error}") from exc

            with self._lock:
                self.requests += 1
            status = resp.status_code

            if status == 200:
                return resp

            if status == 404 and accept_404:
                return None

            if status == 429 or status >= 500:
                with self._lock:
                    self.errors += 1
                last_error = f"HTTP {status}: {_short_error(resp)}"
                if attempt < attempts:
                    with self._lock:
                        self.retries += 1
                    retry_after = resp.headers.get("Retry-After")
                    wait = 0.3 * attempt
                    if retry_after:
                        try:
                            wait = min(2.0, float(retry_after))
                        except ValueError:
                            pass
                    time.sleep(max(0.1, wait))
                    continue
                raise SourceError(f"endoflife.date is unavailable (HTTP {status}): {_short_error(resp)}")

            with self._lock:
                self.errors += 1
            raise SourceError(f"endoflife.date returned HTTP {status}: {_short_error(resp)}")

        raise SourceError(f"endoflife.date request failed: {last_error}")

    # ------------------------------------------------------------------ #
    # catalog: GET /api/all.json -> list of product slugs
    # ------------------------------------------------------------------ #
    def all_products(self) -> list[str]:
        key = ("catalog",)
        cached = self.cache.get(key)
        if cached is not _MISSING:
            with self._lock:
                self.cache_hits += 1
            return cached

        resp = self._get(ALL_PRODUCTS_URL, accept_404=False)
        assert resp is not None
        with self._lock:
            self.catalog_requests += 1
        try:
            data = resp.json()
        except ValueError as exc:
            with self._lock:
                self.errors += 1
            raise SourceError("endoflife.date catalog returned invalid JSON.") from exc
        if not isinstance(data, list) or not all(isinstance(x, str) for x in data):
            with self._lock:
                self.errors += 1
            raise SourceError("endoflife.date catalog returned an unexpected response shape.")
        products = sorted({x.strip().lower() for x in data if x.strip()})
        self.cache.set(key, products, _env_float("CATALOG_TTL_SECONDS", 21600.0))
        return products

    # ------------------------------------------------------------------ #
    # cycles: GET /api/{product}.json -> list of cycle dicts | None (404)
    # ------------------------------------------------------------------ #
    def product_cycles(self, slug: str) -> list[dict[str, Any]] | None:
        if not isinstance(slug, str) or not SLUG_RE.match(slug):
            return None

        key = ("product", slug)
        cached = self.cache.get(key)
        if cached is not _MISSING:
            with self._lock:
                self.cache_hits += 1
            return cached

        resp = self._get(product_api_url(slug), accept_404=True)
        if resp is None:
            ttl = _env_float("CACHE_TTL_SECONDS", 300.0)
            self.cache.set(key, None, ttl)
            return None

        try:
            data = resp.json()
        except ValueError as exc:
            with self._lock:
                self.errors += 1
            raise SourceError(f"endoflife.date returned invalid JSON for product '{slug}'.") from exc
        if not isinstance(data, list) or not all(isinstance(x, dict) for x in data):
            with self._lock:
                self.errors += 1
            raise SourceError(f"endoflife.date returned an unexpected response shape for product '{slug}'.")
        self.cache.set(key, data, _env_float("CACHE_TTL_SECONDS", 300.0))
        return data
