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

"""Application settings and CLI argument parsing.

Configuration is loaded with the following priority (highest wins):

1. CLI arguments       (``--port``, ``--server``, ``--framework``)
2. Environment variables  (``export GEMINI_API_KEY=...``)
3. ``.<env>.env`` file    (e.g. ``.staging.env``)
4. ``.env`` file          (shared defaults)
5. Defaults defined in :class:`Settings`

This means ``GEMINI_API_KEY`` can come from:

- ``export GEMINI_API_KEY=...``             (shell / CI)
- ``.env`` or ``.local.env``                (local dev)
- Docker ``-e`` / Cloud Run env vars        (deployed)
- Platform secrets manager                  (production)
"""

import argparse
from typing import Literal

from pydantic_settings import BaseSettings, SettingsConfigDict


def _build_env_files(env: str | None) -> tuple[str, ...]:
    """Build the list of .env files to load, most specific last.

    pydantic-settings loads files left-to-right, with later files
    overriding earlier ones. We always load ``.env`` as shared defaults,
    then layer the environment-specific file on top (e.g. ``.local.env``).

    The ``.<name>.env`` convention keeps all env files with the ``.env``
    extension, so they sort together in file listings, get syntax
    highlighting, and are auto-gitignored by ``**/*.env``.
    """
    files: list[str] = [".env"]
    if env:
        files.append(f".{env}.env")
    return tuple(files)


class Settings(BaseSettings):
    """Application settings loaded from env vars and .env files.

    Fields are read from environment variables and/or ``.env`` files.
    The ``model_config`` is set dynamically by ``make_settings()``.
    """

    model_config = SettingsConfigDict(
        env_file_encoding="utf-8",
        extra="ignore",
    )

    gemini_api_key: str = ""
    port: int = 8080
    grpc_port: int = 50051
    server: Literal["granian", "uvicorn", "hypercorn"] = "granian"
    framework: Literal["fastapi", "litestar", "quart"] = "fastapi"
    log_level: str = "info"
    telemetry_disabled: bool = False

    # OpenTelemetry collector config — set via env vars or CLI.
    # OTEL_EXPORTER_OTLP_ENDPOINT takes standard OTel precedence.
    otel_exporter_otlp_endpoint: str = ""
    otel_exporter_otlp_protocol: Literal["grpc", "http/protobuf"] = "http/protobuf"
    otel_service_name: str = "genkit-endpoints-hello"

    # Graceful shutdown.
    shutdown_grace: float = 10.0

    # Logging format: "console" (colored) or "json" (machine-parseable).
    log_format: str = "console"

    # Response cache for idempotent flows.
    cache_enabled: bool = True
    cache_ttl: int = 300
    cache_max_size: int = 1024

    # Circuit breaker for LLM API calls.
    cb_enabled: bool = True
    cb_failure_threshold: int = 5
    cb_recovery_timeout: float = 30.0

    # Connection tuning.
    llm_timeout: int = 120_000
    keep_alive_timeout: int = 75

    # Security settings.
    cors_allowed_origins: str = "*"
    trusted_hosts: str = ""
    rate_limit_default: str = "60/minute"
    max_body_size: int = 1_048_576

    # Sentry — only active when SENTRY_DSN is set.
    sentry_dsn: str = ""
    sentry_traces_sample_rate: float = 0.1
    sentry_environment: str = ""


def make_settings(env: str | None = None) -> Settings:
    """Create Settings with the appropriate .env files for the environment."""
    env_files = _build_env_files(env)
    return Settings(_env_file=env_files)  # type: ignore[call-arg]


def parse_args() -> argparse.Namespace:
    """Parse command-line arguments.

    Configuration priority (highest wins)::

        1. CLI arguments      (--port, --server, --framework)
        2. Environment vars    (export GEMINI_API_KEY=...)
        3. .<env>.env file     (e.g. .staging.env via --env)
        4. .env file           (shared defaults)
        5. Settings defaults   (port=8080, server=granian, framework=fastapi)
    """
    parser = argparse.ArgumentParser(
        description="Genkit + ASGI demo server (FastAPI, Litestar, or Quart)",
    )
    parser.add_argument(
        "--env",
        default=None,
        metavar="ENV",
        help="Environment name — loads .<ENV>.env on top of .env (e.g. --env staging loads .staging.env)",
    )
    parser.add_argument(
        "--framework",
        choices=["fastapi", "litestar", "quart"],
        default=None,
        help="ASGI framework (default from settings: fastapi)",
    )
    parser.add_argument(
        "--server",
        choices=["granian", "uvicorn", "hypercorn"],
        default=None,
        help="ASGI server override (default from settings: granian)",
    )
    parser.add_argument(
        "--port",
        type=int,
        default=None,
        help="Port override (default from settings: $PORT or 8080)",
    )
    parser.add_argument(
        "--grpc-port",
        type=int,
        default=None,
        help="gRPC server port (default from settings: $GRPC_PORT or 50051)",
    )
    parser.add_argument(
        "--no-grpc",
        action="store_true",
        default=None,
        help="Disable the gRPC server (only serve REST/ASGI)",
    )
    parser.add_argument(
        "--no-telemetry",
        action="store_true",
        default=None,
        help="Disable all telemetry export (traces, metrics)",
    )
    parser.add_argument(
        "--otel-endpoint",
        default=None,
        metavar="URL",
        help=(
            "OpenTelemetry collector endpoint "
            "(e.g. http://localhost:4318 for Jaeger v2). "
            "Also reads OTEL_EXPORTER_OTLP_ENDPOINT env var."
        ),
    )
    parser.add_argument(
        "--otel-protocol",
        choices=["grpc", "http/protobuf"],
        default=None,
        help="OTLP export protocol (default: http/protobuf)",
    )
    parser.add_argument(
        "--otel-service-name",
        default=None,
        metavar="NAME",
        help="Service name for traces (default: genkit-asgi-hello)",
    )
    return parser.parse_args()
