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
from typing import NoReturn

import pytest

from src.circuit_breaker import CircuitBreaker, CircuitOpenError, CircuitState


@pytest.fixture
def breaker():  # noqa: ANN201, D103
    return CircuitBreaker(failure_threshold=3, recovery_timeout=1.0, name="test")


@pytest.fixture
def disabled_breaker():  # noqa: ANN201, D103
    return CircuitBreaker(failure_threshold=3, recovery_timeout=1.0, enabled=False)


class TestCircuitBreakerBasic:  # noqa: D101
    @pytest.mark.asyncio
    async def test_starts_closed(self, breaker) -> None:  # noqa: ANN001, D102
        assert breaker.state == CircuitState.CLOSED  # noqa: S101

    @pytest.mark.asyncio
    async def test_successful_call_passes_through(self, breaker) -> None:  # noqa: ANN001, D102
        result = await breaker.call(self._success)
        assert result == "ok"  # noqa: S101
        assert breaker.state == CircuitState.CLOSED  # noqa: S101

    @pytest.mark.asyncio
    async def test_single_failure_stays_closed(self, breaker) -> None:  # noqa: ANN001, D102
        with pytest.raises(ValueError):
            await breaker.call(self._fail)
        assert breaker.state == CircuitState.CLOSED  # noqa: S101

    @pytest.mark.asyncio
    async def test_opens_after_threshold(self, breaker) -> None:  # noqa: ANN001, D102
        for _ in range(3):
            with pytest.raises(ValueError):
                await breaker.call(self._fail)
        assert breaker.state == CircuitState.OPEN  # noqa: S101

    @pytest.mark.asyncio
    async def test_open_rejects_calls(self, breaker) -> None:  # noqa: ANN001, D102
        await self._trip(breaker)
        with pytest.raises(CircuitOpenError) as exc_info:
            await breaker.call(self._success)
        assert exc_info.value.retry_after > 0  # noqa: S101

    @pytest.mark.asyncio
    async def test_disabled_passes_through(self, disabled_breaker) -> None:  # noqa: ANN001, D102
        result = await disabled_breaker.call(self._success)
        assert result == "ok"  # noqa: S101
        for _ in range(10):
            with pytest.raises(ValueError):
                await disabled_breaker.call(self._fail)
        # Still passes — disabled means transparent.
        result = await disabled_breaker.call(self._success)
        assert result == "ok"  # noqa: S101

    @staticmethod
    async def _success() -> str:
        return "ok"

    @staticmethod
    async def _fail() -> NoReturn:
        raise ValueError("boom")

    @staticmethod
    async def _trip(breaker) -> None:  # noqa: ANN001
        for _ in range(breaker.failure_threshold):
            try:
                await breaker.call(TestCircuitBreakerBasic._fail)
            except ValueError:
                pass


class TestCircuitBreakerRecovery:  # noqa: D101
    @pytest.mark.asyncio
    async def test_transitions_to_half_open(self, breaker) -> None:  # noqa: ANN001, D102
        await TestCircuitBreakerBasic._trip(breaker)
        assert breaker.state == CircuitState.OPEN  # noqa: S101
        await asyncio.sleep(1.1)
        # Next call triggers transition to HALF_OPEN and succeeds.
        result = await breaker.call(self._success)
        assert result == "ok"  # noqa: S101
        assert breaker.state == CircuitState.CLOSED  # noqa: S101

    @pytest.mark.asyncio
    async def test_half_open_failure_reopens(self, breaker) -> None:  # noqa: ANN001, D102
        await TestCircuitBreakerBasic._trip(breaker)
        await asyncio.sleep(1.1)
        with pytest.raises(ValueError):
            await breaker.call(self._fail)
        assert breaker.state == CircuitState.OPEN  # noqa: S101

    @pytest.mark.asyncio
    async def test_success_resets_failure_count(self, breaker) -> None:  # noqa: ANN001, D102
        # Two failures (below threshold), then success resets count.
        for _ in range(2):
            with pytest.raises(ValueError):
                await breaker.call(self._fail)
        await breaker.call(self._success)
        # One more failure should not trip (count was reset).
        with pytest.raises(ValueError):
            await breaker.call(self._fail)
        assert breaker.state == CircuitState.CLOSED  # noqa: S101

    @staticmethod
    async def _success() -> str:
        return "ok"

    @staticmethod
    async def _fail() -> NoReturn:
        raise ValueError("boom")


class TestCircuitBreakerStats:  # noqa: D101
    @pytest.mark.asyncio
    async def test_stats_tracking(self, breaker) -> None:  # noqa: ANN001, D102
        await breaker.call(self._success)
        try:
            await breaker.call(self._fail)
        except ValueError:
            pass
        stats = breaker.stats()
        assert stats["total_calls"] == 2  # noqa: S101
        assert stats["total_successes"] == 1  # noqa: S101
        assert stats["total_failures"] == 1  # noqa: S101
        assert stats["name"] == "test"  # noqa: S101

    @pytest.mark.asyncio
    async def test_rejected_count(self, breaker) -> None:  # noqa: ANN001, D102
        await TestCircuitBreakerBasic._trip(breaker)
        try:
            await breaker.call(self._success)
        except CircuitOpenError:
            pass
        assert breaker.stats()["total_rejected"] == 1  # noqa: S101

    @pytest.mark.asyncio
    async def test_manual_reset(self, breaker) -> None:  # noqa: ANN001, D102
        await TestCircuitBreakerBasic._trip(breaker)
        assert breaker.state == CircuitState.OPEN  # noqa: S101
        await breaker.reset()
        assert breaker.state == CircuitState.CLOSED  # noqa: S101
        result = await breaker.call(self._success)
        assert result == "ok"  # noqa: S101

    @staticmethod
    async def _success() -> str:
        return "ok"

    @staticmethod
    async def _fail() -> NoReturn:
        raise ValueError("boom")


class TestCircuitOpenError:  # noqa: D101
    def test_retry_after(self) -> None:  # noqa: D102
        err = CircuitOpenError(retry_after=5.0)
        assert err.retry_after == 5.0  # noqa: S101
        assert "5.0" in str(err)  # noqa: S101

    def test_custom_message(self) -> None:  # noqa: D102
        err = CircuitOpenError(retry_after=1.0, message="custom")
        assert str(err) == "custom"  # noqa: S101
