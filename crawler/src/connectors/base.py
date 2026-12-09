from __future__ import annotations

import asyncio
import random
from dataclasses import dataclass
from typing import Dict, List, Optional
from urllib.parse import urlparse

import httpx

from ..models import CompanyConfig, RawJob, SourceConfig
from ..storage import CrawlerStorage

DEFAULT_HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 "
        "(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36 "
        "(+https://github.com/luizgumachado/crawler-vagas)"
    ),
    "Accept-Language": "pt-BR,pt;q=0.9,en-US;q=0.8,en;q=0.7",
}


class BoardNotAvailableError(Exception):
    """Indica que o board/endpoint configurado não existe ou não está acessível (aciona fallback)."""


@dataclass
class ConnectorResult:
    jobs: List[RawJob]
    source_label: str
    note: str = ""


class PoliteHttpClient:
    """Cliente HTTP assíncrono com semáforo por domínio, jitter cortês e cache ETag."""

    def __init__(self, storage: Optional[CrawlerStorage] = None, timeout: float = 18.0) -> None:
        self.storage = storage
        self._client = httpx.AsyncClient(
            headers=DEFAULT_HEADERS,
            timeout=httpx.Timeout(timeout, connect=10.0),
            follow_redirects=True,
        )
        self._domain_locks: Dict[str, asyncio.Semaphore] = {}

    def _get_lock(self, url: str) -> asyncio.Semaphore:
        host = urlparse(url).netloc.lower()
        if host not in self._domain_locks:
            self._domain_locks[host] = asyncio.Semaphore(1)
        return self._domain_locks[host]

    async def close(self) -> None:
        await self._client.aclose()

    async def get(
        self,
        url: str,
        *,
        params: Optional[Dict[str, object]] = None,
        headers: Optional[Dict[str, str]] = None,
        use_cache: bool = False,
    ) -> httpx.Response:
        lock = self._get_lock(url)
        req_headers = dict(headers or {})

        cached_tuple = None
        if use_cache and self.storage and not params:
            cached_tuple = self.storage.get_http_cache(url)
            if cached_tuple:
                etag, last_mod, _ = cached_tuple
                if etag:
                    req_headers["If-None-Match"] = etag
                if last_mod:
                    req_headers["If-Modified-Since"] = last_mod

        async with lock:
            await asyncio.sleep(random.uniform(0.15, 0.45))
            for attempt in range(2):
                resp = await self._client.get(url, params=params, headers=req_headers)
                if resp.status_code == 304 and cached_tuple and cached_tuple[2] is not None:
                    return httpx.Response(
                        200,
                        text=cached_tuple[2],
                        headers=resp.headers,
                        request=resp.request,
                    )
                if resp.status_code in (429, 502, 503, 504) and attempt == 0:
                    await asyncio.sleep(1.5)
                    continue
                break

        if use_cache and self.storage and not params and resp.status_code == 200:
            etag = resp.headers.get("ETag")
            last_mod = resp.headers.get("Last-Modified")
            if etag or last_mod:
                self.storage.set_http_cache(url, etag, last_mod, resp.text)

        return resp

    async def post_json(
        self,
        url: str,
        payload: Dict[str, object],
        *,
        headers: Optional[Dict[str, str]] = None,
    ) -> httpx.Response:
        lock = self._get_lock(url)
        req_headers = {"Accept": "application/json", "Content-Type": "application/json"}
        if headers:
            req_headers.update(headers)

        async with lock:
            await asyncio.sleep(random.uniform(0.2, 0.5))
            for attempt in range(2):
                resp = await self._client.post(url, json=payload, headers=req_headers)
                if resp.status_code in (429, 502, 503, 504) and attempt == 0:
                    await asyncio.sleep(1.5)
                    continue
                break
        return resp


class BaseConnector:
    async def fetch(
        self,
        company: CompanyConfig,
        source: SourceConfig,
        http: PoliteHttpClient,
    ) -> ConnectorResult:
        raise NotImplementedError
