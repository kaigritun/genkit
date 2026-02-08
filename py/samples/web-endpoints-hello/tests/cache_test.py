# Copyright 2026 Google LLC  # noqa: D100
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

import asyncio
from unittest.mock import AsyncMock

import pytest
from pydantic import BaseModel

from src.cache import FlowCache


class FakeInput(BaseModel):  # noqa: D101
    text: str = "hello"
    lang: str = "en"


@pytest.fixture
def cache():  # noqa: ANN201, D103
    return FlowCache(ttl_seconds=10, max_size=5, enabled=True)


@pytest.fixture
def disabled_cache():  # noqa: ANN201, D103
    return FlowCache(ttl_seconds=10, max_size=5, enabled=False)


class TestFlowCache:  # noqa: D101
    @pytest.mark.asyncio
    async def test_cache_hit(self, cache) -> None:  # noqa: ANN001, D102
        call = AsyncMock(return_value="result")
        r1 = await cache.get_or_call("f", FakeInput(), call)
        r2 = await cache.get_or_call("f", FakeInput(), call)
        assert r1 == r2 == "result"  # noqa: S101
        assert call.await_count == 1  # noqa: S101
        assert cache.hits == 1  # noqa: S101
        assert cache.misses == 1  # noqa: S101

    @pytest.mark.asyncio
    async def test_cache_miss_different_input(self, cache) -> None:  # noqa: ANN001, D102
        call = AsyncMock(side_effect=["a", "b"])
        r1 = await cache.get_or_call("f", FakeInput(text="x"), call)
        r2 = await cache.get_or_call("f", FakeInput(text="y"), call)
        assert r1 == "a"  # noqa: S101
        assert r2 == "b"  # noqa: S101
        assert call.await_count == 2  # noqa: S101

    @pytest.mark.asyncio
    async def test_ttl_expiry(self) -> None:  # noqa: D102
        cache = FlowCache(ttl_seconds=1, max_size=10)
        call = AsyncMock(side_effect=["old", "new"])
        await cache.get_or_call("f", FakeInput(), call)
        await asyncio.sleep(1.1)
        r2 = await cache.get_or_call("f", FakeInput(), call)
        assert r2 == "new"  # noqa: S101
        assert call.await_count == 2  # noqa: S101

    @pytest.mark.asyncio
    async def test_lru_eviction(self) -> None:  # noqa: D102
        cache = FlowCache(ttl_seconds=60, max_size=3)
        for i in range(5):
            await cache.get_or_call("f", f"input_{i}", AsyncMock(return_value=i))
        assert cache.size == 3  # noqa: S101

    @pytest.mark.asyncio
    async def test_disabled_cache_always_calls(self, disabled_cache) -> None:  # noqa: ANN001, D102
        call = AsyncMock(return_value="r")
        await disabled_cache.get_or_call("f", FakeInput(), call)
        await disabled_cache.get_or_call("f", FakeInput(), call)
        assert call.await_count == 2  # noqa: S101

    @pytest.mark.asyncio
    async def test_invalidate(self, cache) -> None:  # noqa: ANN001, D102
        call = AsyncMock(return_value="r")
        await cache.get_or_call("f", FakeInput(), call)
        removed = await cache.invalidate("f", FakeInput())
        assert removed is True  # noqa: S101
        assert cache.size == 0  # noqa: S101

    @pytest.mark.asyncio
    async def test_invalidate_missing(self, cache) -> None:  # noqa: ANN001, D102
        removed = await cache.invalidate("f", FakeInput())
        assert removed is False  # noqa: S101

    @pytest.mark.asyncio
    async def test_clear(self, cache) -> None:  # noqa: ANN001, D102
        for i in range(3):
            await cache.get_or_call("f", f"input_{i}", AsyncMock(return_value=i))
        count = await cache.clear()
        assert count == 3  # noqa: S101
        assert cache.size == 0  # noqa: S101
        assert cache.hits == 0  # noqa: S101

    @pytest.mark.asyncio
    async def test_stats(self, cache) -> None:  # noqa: ANN001, D102
        call = AsyncMock(return_value="r")
        await cache.get_or_call("f", FakeInput(), call)
        await cache.get_or_call("f", FakeInput(), call)
        stats = cache.stats()
        assert stats["hits"] == 1  # noqa: S101
        assert stats["misses"] == 1  # noqa: S101
        assert stats["size"] == 1  # noqa: S101
        assert stats["hit_rate"] == 0.5  # noqa: S101

    @pytest.mark.asyncio
    async def test_cached_decorator(self) -> None:  # noqa: D102
        cache = FlowCache(ttl_seconds=60, max_size=10)
        call_count = 0

        @cache.cached("my_flow")
        async def my_func(inp) -> str:  # noqa: ANN001
            nonlocal call_count
            call_count += 1
            return f"result_{inp}"

        r1 = await my_func("hello")
        r2 = await my_func("hello")
        assert r1 == r2 == "result_hello"  # noqa: S101
        assert call_count == 1  # noqa: S101

    def test_hit_rate_empty(self, cache) -> None:  # noqa: ANN001, D102
        assert cache.hit_rate == 0.0  # noqa: S101
