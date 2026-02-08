# Copyright 2026 Google LLC
#
# Licensed under the Apache License, Version 2.0 (the "License");
# you may not use this file except in compliance with the License.
# You may obtain a copy of the License at
#
#     http://www.apache.org/licenses/LICENSE-2.0
#
# Unless required by applicable law or agreed to in writing, software
# distributed under the License is distributed on an "AS IS" BASIS,
# WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND, either express or implied.
# See the License for the specific language governing permissions and
# limitations under the License.
#
# SPDX-License-Identifier: Apache-2.0

"""In-memory TTL response cache for idempotent Genkit flows.

Provides a lightweight async-safe cache that avoids redundant LLM
calls for identical inputs within a configurable time window. This is
critical for production deployments because:

- LLM API calls are **expensive** (~$0.001-0.01 per call).
- Identical prompts produce similar (but not identical) responses.
- Bursty traffic often repeats the same requests.

Design decisions:

- **In-memory** — No external dependency (Redis, Memcached). Suitable
  for single-process deployments (Cloud Run, Lambda). For multi-instance
  deployments, layer a Redis cache in front (see ROADMAP.md).
- **TTL-based** — Entries expire after ``ttl_seconds`` to bound
  staleness. Default 300s (5 min) balances freshness with cost savings.
- **LRU eviction** — ``max_size`` caps memory usage. Least-recently-used
  entries are evicted first when the cache is full.
- **Hash-based keys** — Input models are serialized to JSON and hashed
  with SHA-256 for compact, collision-resistant cache keys.
- **Async-safe** — Uses ``asyncio.Lock`` for safe concurrent access
  (but not multi-process safe; each worker has its own cache).

Configuration via environment variables::

    CACHE_TTL = 300  # seconds (default: 300 = 5 minutes)
    CACHE_MAX_SIZE = 1024  # max entries (default: 1024)
    CACHE_ENABLED = true  # enable/disable (default: true)

Usage::

    from src.cache import FlowCache

    cache = FlowCache(ttl_seconds=300, max_size=1024)

    # Cache a flow call
    result = await cache.get_or_call(
        "translate_text",
        input_model,
        lambda: translate_text(input_model),
    )


    # Use as decorator
    @cache.cached("translate_text")
    async def cached_translate(input: TranslateInput) -> TranslationResult:
        return await translate_text(input)
"""

from __future__ import annotations

import asyncio
import dataclasses
import functools
import time
from collections import OrderedDict
from collections.abc import Awaitable, Callable
from typing import Any, TypeVar

import structlog
from pydantic import BaseModel

from .util.hash import make_cache_key

logger = structlog.get_logger(__name__)

T = TypeVar("T")


@dataclasses.dataclass(slots=True)
class _CacheEntry:
    """A single cached value with creation time for TTL checking.

    Attributes:
        value: The cached result.
        created_at: Monotonic timestamp when the entry was stored.
    """

    value: Any
    created_at: float


class FlowCache:
    """In-memory TTL + LRU cache for Genkit flow responses.

    Thread-safe for single-process async use. Each worker process in a
    multi-worker deployment maintains its own independent cache.

    Args:
        ttl_seconds: Time-to-live in seconds. Entries older than this
            are treated as expired. Default: 300 (5 minutes).
        max_size: Maximum number of entries. When full, the
            least-recently-used entry is evicted. Default: 1024.
        enabled: If ``False``, all cache operations are no-ops.
            Default: ``True``.
    """

    def __init__(
        self,
        ttl_seconds: int = 300,
        max_size: int = 1024,
        *,
        enabled: bool = True,
    ) -> None:
        """Initialize the cache with TTL, max size, and enabled flag."""
        self.ttl_seconds = ttl_seconds
        self.max_size = max_size
        self.enabled = enabled
        self._store: OrderedDict[str, _CacheEntry] = OrderedDict()
        self._lock = asyncio.Lock()
        self._hits = 0
        self._misses = 0

    @property
    def hits(self) -> int:
        """Total cache hits since creation."""
        return self._hits

    @property
    def misses(self) -> int:
        """Total cache misses since creation."""
        return self._misses

    @property
    def size(self) -> int:
        """Current number of entries in the cache."""
        return len(self._store)

    @property
    def hit_rate(self) -> float:
        """Cache hit rate as a float between 0.0 and 1.0."""
        total = self._hits + self._misses
        return self._hits / total if total > 0 else 0.0

    def stats(self) -> dict[str, Any]:
        """Return a snapshot of cache statistics.

        Returns:
            Dict with ``hits``, ``misses``, ``hit_rate``, ``size``,
            ``max_size``, ``ttl_seconds``, and ``enabled``.
        """
        return {
            "hits": self._hits,
            "misses": self._misses,
            "hit_rate": round(self.hit_rate, 4),
            "size": self.size,
            "max_size": self.max_size,
            "ttl_seconds": self.ttl_seconds,
            "enabled": self.enabled,
        }

    async def get_or_call(
        self,
        flow_name: str,
        input_data: BaseModel | dict | str,
        call: Callable[[], Awaitable[T]],
    ) -> T:
        """Return a cached result or execute ``call()`` and cache it.

        Args:
            flow_name: Logical name for the flow (used in the cache key).
            input_data: The flow's input (Pydantic model, dict, or string).
            call: An async callable that produces the result on cache miss.

        Returns:
            The (possibly cached) result of the flow call.
        """
        if not self.enabled:
            return await call()

        key = make_cache_key(flow_name, input_data)
        now = time.monotonic()

        async with self._lock:
            entry = self._store.get(key)
            if entry is not None and (now - entry.created_at) < self.ttl_seconds:
                self._store.move_to_end(key)
                self._hits += 1
                logger.debug("Cache hit", flow=flow_name, key=key[:24])
                return entry.value

        self._misses += 1
        result = await call()

        async with self._lock:
            self._store[key] = _CacheEntry(value=result, created_at=now)
            self._store.move_to_end(key)
            while len(self._store) > self.max_size:
                evicted_key, _ = self._store.popitem(last=False)
                logger.debug("Cache eviction (LRU)", evicted_key=evicted_key[:24])

        return result

    async def invalidate(self, flow_name: str, input_data: BaseModel | dict | str) -> bool:
        """Remove a specific entry from the cache.

        Args:
            flow_name: Flow name used when the entry was cached.
            input_data: The input used when the entry was cached.

        Returns:
            ``True`` if the entry was found and removed.
        """
        key = make_cache_key(flow_name, input_data)
        async with self._lock:
            if key in self._store:
                del self._store[key]
                return True
        return False

    async def clear(self) -> int:
        """Remove all entries from the cache.

        Returns:
            The number of entries that were removed.
        """
        async with self._lock:
            count = len(self._store)
            self._store.clear()
            self._hits = 0
            self._misses = 0
        logger.info("Cache cleared", evicted=count)
        return count

    def cached(self, flow_name: str) -> Callable:  # noqa: ANN401
        """Decorator that caches the result of an async function.

        The first positional argument is used as the cache key input.

        Args:
            flow_name: Logical name for the cached flow.

        Returns:
            A decorator that wraps async functions with caching.

        Usage::

            cache = FlowCache()


            @cache.cached("translate_text")
            async def translate(input: TranslateInput) -> TranslationResult:
                return await translate_text(input)
        """

        def decorator(fn: Callable[..., Awaitable[T]]) -> Callable[..., Awaitable[T]]:
            @functools.wraps(fn)
            async def wrapper(*args: Any, **kwargs: Any) -> T:  # noqa: ANN401
                input_data = args[0] if args else kwargs.get("input", "")
                return await self.get_or_call(flow_name, input_data, lambda: fn(*args, **kwargs))

            wrapper.cache = self  # type: ignore[attr-defined]
            return wrapper

        return decorator
