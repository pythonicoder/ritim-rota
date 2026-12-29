"""Cached JSON client that every external API call goes through."""

import asyncio
import hashlib
import json
import time
from typing import Any

import httpx

from ..errors import ProviderError
from ..storage import Storage

HOUR = 3600
DAY = 24 * HOUR


class CachedClient:
    def __init__(self, client: httpx.AsyncClient, storage: Storage) -> None:
        self.client = client
        self.storage = storage
        self._locks: dict[str, asyncio.Lock] = {}
        self._last_call: dict[str, float] = {}

    async def json(
        self,
        url: str,
        *,
        params: dict[str, Any] | None = None,
        data: dict[str, str] | None = None,
        ttl: float = DAY,
        min_interval: float = 0,
        timeout: float = 15,
    ) -> Any:
        """Sends a GET (or a POST if `data` is given). `min_interval` is a per-host rate limit."""
        raw = json.dumps([url, params, data], sort_keys=True)
        key = hashlib.sha256(raw.encode()).hexdigest()
        if (hit := self.storage.cache_get(key)) is not None:
            return hit

        host = httpx.URL(url).host
        if min_interval:
            async with self._locks.setdefault(host, asyncio.Lock()):
                wait = self._last_call.get(host, 0) + min_interval - time.monotonic()
                if wait > 0:
                    await asyncio.sleep(wait)
                self._last_call[host] = time.monotonic()
        try:
            response = await self.client.request(
                "POST" if data else "GET", url, params=params, data=data, timeout=timeout
            )
            response.raise_for_status()
            result = response.json()
        except (httpx.HTTPError, ValueError) as exc:
            raise ProviderError(
                "provider_down", f"{host} is not responding.", host=host
            ) from exc
        self.storage.cache_set(key, result, ttl)
        return result
