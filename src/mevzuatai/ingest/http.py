"""Polite HTTP client: robots.txt, per-host delay, retries, on-disk cache."""

from __future__ import annotations

import hashlib
import json
import logging
import time
import urllib.robotparser
from dataclasses import dataclass
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit

import httpx

log = logging.getLogger(__name__)


class RobotsDisallowed(Exception):
    pass


@dataclass
class FetchResult:
    url: str
    final_url: str
    status: int
    content: bytes
    content_type: str
    from_cache: bool = False

    @property
    def text(self) -> str:
        return self.content.decode("utf-8", errors="replace")


class PoliteClient:
    def __init__(
        self,
        user_agent: str,
        cache_dir: Path | None = None,
        delay: float = 1.5,
        retries: int = 3,
        timeout: float = 60.0,
        respect_robots: bool = True,
    ) -> None:
        self.user_agent = user_agent
        self.cache_dir = cache_dir
        self.delay = delay
        self.retries = retries
        self.respect_robots = respect_robots
        self._last_request: dict[str, float] = {}
        self._robots: dict[str, urllib.robotparser.RobotFileParser | None] = {}
        self._client = httpx.Client(
            headers={"User-Agent": user_agent, "Accept-Language": "tr-TR,tr;q=0.9"},
            timeout=timeout,
            follow_redirects=True,
        )
        if cache_dir:
            cache_dir.mkdir(parents=True, exist_ok=True)

    def close(self) -> None:
        self._client.close()

    def __enter__(self) -> PoliteClient:
        return self

    def __exit__(self, *exc: object) -> None:
        self.close()

    # -- robots -----------------------------------------------------------
    def allowed(self, url: str) -> bool:
        if not self.respect_robots:
            return True
        parts = urlsplit(url)
        base = f"{parts.scheme}://{parts.netloc}"
        if base not in self._robots:
            rp = urllib.robotparser.RobotFileParser()
            try:
                r = self._client.get(base + "/robots.txt")
                if r.status_code >= 400:
                    self._robots[base] = None  # no robots.txt -> allowed
                else:
                    rp.parse(r.text.splitlines())
                    self._robots[base] = rp
            except httpx.HTTPError as e:
                log.warning("robots.txt alınamadı %s: %s", base, e)
                self._robots[base] = None
        rp_ = self._robots[base]
        return True if rp_ is None else rp_.can_fetch(self.user_agent, url)

    # -- cache ------------------------------------------------------------
    def _cache_key(self, method: str, url: str, body: Any) -> str:
        raw = json.dumps([method, url, body], sort_keys=True, ensure_ascii=False)
        return hashlib.sha256(raw.encode()).hexdigest()

    def _cache_get(self, key: str) -> FetchResult | None:
        if not self.cache_dir:
            return None
        meta = self.cache_dir / f"{key}.json"
        blob = self.cache_dir / f"{key}.bin"
        if meta.exists() and blob.exists():
            m = json.loads(meta.read_text())
            return FetchResult(
                url=m["url"],
                final_url=m["final_url"],
                status=m["status"],
                content=blob.read_bytes(),
                content_type=m["content_type"],
                from_cache=True,
            )
        return None

    def _cache_put(self, key: str, res: FetchResult) -> None:
        if not self.cache_dir:
            return
        (self.cache_dir / f"{key}.bin").write_bytes(res.content)
        meta = {
            "url": res.url,
            "final_url": res.final_url,
            "status": res.status,
            "content_type": res.content_type,
            "fetched_at": time.time(),
        }
        (self.cache_dir / f"{key}.json").write_text(json.dumps(meta))

    # -- requests ---------------------------------------------------------
    def _wait(self, url: str) -> None:
        host = urlsplit(url).netloc
        last = self._last_request.get(host)
        if last is not None:
            remaining = self.delay - (time.monotonic() - last)
            if remaining > 0:
                time.sleep(remaining)
        self._last_request[host] = time.monotonic()

    def fetch(
        self,
        url: str,
        *,
        method: str = "GET",
        json_body: Any = None,
        headers: dict[str, str] | None = None,
        use_cache: bool = True,
    ) -> FetchResult:
        if not self.allowed(url):
            raise RobotsDisallowed(url)
        key = self._cache_key(method, url, json_body)
        if use_cache and (cached := self._cache_get(key)):
            return cached
        err: Exception | None = None
        for attempt in range(1, self.retries + 1):
            self._wait(url)
            try:
                r = self._client.request(method, url, json=json_body, headers=headers)
                if r.status_code >= 500 or r.status_code == 429:
                    raise httpx.HTTPStatusError(
                        f"HTTP {r.status_code}", request=r.request, response=r
                    )
                res = FetchResult(
                    url=url,
                    final_url=str(r.url),
                    status=r.status_code,
                    content=r.content,
                    content_type=r.headers.get("content-type", ""),
                )
                if r.status_code < 400:
                    self._cache_put(key, res)
                return res
            except httpx.HTTPError as e:
                err = e
                log.warning("İstek başarısız (%s/%s) %s: %s", attempt, self.retries, url, e)
                time.sleep(self.delay * attempt * 2)
        assert err is not None
        raise err
