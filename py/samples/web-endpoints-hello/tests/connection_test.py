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

import os

from src.connection import (
    KEEP_ALIVE_TIMEOUT,
    LLM_TIMEOUT_MS,
    configure_httpx_defaults,
    make_http_options,
)


class TestMakeHttpOptions:  # noqa: D101
    def test_default_timeout(self) -> None:  # noqa: D102
        opts = make_http_options()
        assert opts["timeout"] == LLM_TIMEOUT_MS  # noqa: S101

    def test_custom_timeout(self) -> None:  # noqa: D102
        opts = make_http_options(timeout_ms=60_000)
        assert opts["timeout"] == 60_000  # noqa: S101

    def test_env_override(self, monkeypatch) -> None:  # noqa: ANN001, D102
        monkeypatch.setenv("LLM_TIMEOUT", "90000")
        opts = make_http_options()
        assert opts["timeout"] == 90_000  # noqa: S101


class TestConfigureHttpxDefaults:  # noqa: D101
    def test_sets_env_vars(self, monkeypatch) -> None:  # noqa: ANN001, D102
        monkeypatch.delenv("HTTPX_DEFAULT_MAX_CONNECTIONS", raising=False)
        monkeypatch.delenv("HTTPX_DEFAULT_MAX_KEEPALIVE_CONNECTIONS", raising=False)
        configure_httpx_defaults()
        assert os.environ.get("HTTPX_DEFAULT_MAX_CONNECTIONS") == "100"  # noqa: S101
        assert os.environ.get("HTTPX_DEFAULT_MAX_KEEPALIVE_CONNECTIONS") == "20"  # noqa: S101

    def test_respects_existing_env(self, monkeypatch) -> None:  # noqa: ANN001, D102
        monkeypatch.setenv("HTTPX_DEFAULT_MAX_CONNECTIONS", "50")
        configure_httpx_defaults()
        assert os.environ.get("HTTPX_DEFAULT_MAX_CONNECTIONS") == "50"  # noqa: S101

    def test_custom_pool_sizes(self, monkeypatch) -> None:  # noqa: ANN001, D102
        monkeypatch.delenv("HTTPX_DEFAULT_MAX_CONNECTIONS", raising=False)
        monkeypatch.delenv("HTTPX_DEFAULT_MAX_KEEPALIVE_CONNECTIONS", raising=False)
        monkeypatch.setenv("HTTPX_POOL_MAX", "200")
        monkeypatch.setenv("HTTPX_POOL_MAX_KEEPALIVE", "50")
        configure_httpx_defaults()
        assert os.environ.get("HTTPX_DEFAULT_MAX_CONNECTIONS") == "200"  # noqa: S101
        assert os.environ.get("HTTPX_DEFAULT_MAX_KEEPALIVE_CONNECTIONS") == "50"  # noqa: S101


class TestConstants:  # noqa: D101
    def test_keep_alive_exceeds_lb_default(self) -> None:  # noqa: D102
        assert KEEP_ALIVE_TIMEOUT > 60  # noqa: S101

    def test_llm_timeout_reasonable(self) -> None:  # noqa: D102
        assert LLM_TIMEOUT_MS >= 30_000  # noqa: S101
        assert LLM_TIMEOUT_MS <= 600_000  # noqa: S101
