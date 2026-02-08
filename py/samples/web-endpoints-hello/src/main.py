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

r"""Genkit endpoints demo — entry point (REST + gRPC).

A reference sample showing how to expose Genkit flows over both REST
(ASGI) and gRPC.  REST endpoints are served via FastAPI, Litestar, or
Quart; the gRPC server runs in parallel on a separate port.

The startup sequence applies security hardening in this order::

    1. parse_args() + make_settings()
    2. setup_sentry()          — if SENTRY_DSN is set (catches init errors)
    3. _create_app(framework)
    4. apply_security_middleware() — wraps the ASGI app:
       CORS → TrustedHost → MaxBodySize → SecurityHeaders → RequestId → App
    5. RateLimitMiddleware     — per-client-IP token bucket
    6. setup_otel_instrumentation()
    7. start servers (ASGI + gRPC with interceptors)

CLI Usage::

    python -m src                                   # FastAPI + granian + gRPC
    python -m src --framework litestar              # Litestar + granian + gRPC
    python -m src --framework quart                 # Quart + granian + gRPC
    python -m src --framework fastapi --server uvicorn
    python -m src --env staging                     # load .staging.env
    python -m src --env production --port 9090
    python -m src --no-telemetry                    # disable all telemetry
    python -m src --no-grpc                         # disable the gRPC server
    python -m src --grpc-port 50052                 # custom gRPC port

Module Structure::

    src/
    ├── __init__.py          — Package marker
    ├── __main__.py          — ``python -m src`` entry point
    ├── app_init.py          — Genkit singleton, platform telemetry
    ├── asgi.py              — ASGI app factory for gunicorn (multi-worker)
    ├── cache.py             — TTL response cache for idempotent flows
    ├── circuit_breaker.py   — Circuit breaker for LLM API failures
    ├── config.py            — Settings, env-file handling, CLI parsing
    ├── connection.py        — Connection pool / keep-alive tuning
    ├── flows.py             — Genkit tools and flows
    ├── frameworks/
    │   ├── __init__.py      — Framework adapter package
    │   ├── fastapi_app.py   — FastAPI app factory + routes
    │   ├── litestar_app.py  — Litestar app factory + routes
    │   └── quart_app.py     — Quart app factory + routes
    ├── generated/           — Protobuf + gRPC stubs (auto-generated)
    ├── grpc_server.py       — gRPC service implementation + interceptors
    ├── logging.py           — Structured logging (Rich + structlog)
    ├── main.py              — This file — CLI entry point
    ├── rate_limit.py        — Token-bucket rate limiter (ASGI + gRPC)
    ├── resilience.py        — Cache + circuit breaker singletons
    ├── schemas.py           — Pydantic input/output models (with constraints)
    ├── security.py          — Security headers + body size + request ID middleware
    ├── sentry_init.py       — Optional Sentry error tracking
    ├── server.py            — ASGI server helpers (uvicorn / granian / hypercorn)
    ├── telemetry.py         — OpenTelemetry OTLP instrumentation
    └── util/                — Shared utility functions (independently testable)
        ├── __init__.py      — Utility package marker
        ├── asgi.py          — ASGI response helpers, header extraction
        ├── date.py          — Date/time formatting (UTC)
        ├── hash.py          — Deterministic cache key generation
        └── parse.py         — String parsing (rate strings, comma lists)
"""

import asyncio
import os

import structlog
import uvloop

from .app_init import ai
from .cache import FlowCache
from .circuit_breaker import CircuitBreaker
from .config import make_settings, parse_args
from .connection import configure_httpx_defaults
from .grpc_server import serve_grpc
from .rate_limit import RateLimitMiddleware
from .security import apply_security_middleware
from .sentry_init import setup_sentry
from .server import serve_granian, serve_hypercorn, serve_uvicorn
from .telemetry import setup_otel_instrumentation
from .util.parse import split_comma_list

logger = structlog.get_logger(__name__)


def _create_app(framework: str) -> object:
    """Create the ASGI app using the selected framework adapter.

    Args:
        framework: One of ``"fastapi"``, ``"litestar"``, or ``"quart"``.

    Returns:
        An ASGI-compatible application instance.
    """
    if framework == "litestar":
        from .frameworks.litestar_app import create_app  # noqa: PLC0415
    elif framework == "quart":
        from .frameworks.quart_app import create_app  # noqa: PLC0415
    else:
        from .frameworks.fastapi_app import create_app  # noqa: PLC0415
    return create_app(ai)


async def _serve_both(
    asgi_coro: object,
    grpc_port: int | None,
    rate_limit: str = "60/minute",
    shutdown_grace: float = 10.0,
) -> None:
    """Run the ASGI server and (optionally) the gRPC server concurrently.

    Uses ``asyncio.gather`` so both servers share the same event loop
    that ``ai.run_main()`` manages.

    Args:
        asgi_coro: An awaitable that runs the ASGI server.
        grpc_port: If set, start the gRPC server on this port.
            If ``None``, only the ASGI server runs.
        rate_limit: Rate limit string for the gRPC server.
        shutdown_grace: Seconds to wait for in-flight requests during
            graceful shutdown.
    """
    tasks = [asgi_coro]
    if grpc_port is not None:
        tasks.append(
            serve_grpc(
                port=grpc_port,
                rate_limit=rate_limit,
                shutdown_grace=shutdown_grace,
            )
        )
    await asyncio.gather(*tasks)  # ty: ignore[no-matching-overload]  # type: ignore[reportArgumentType, reportCallIssue]


def main() -> None:
    """CLI entry point — parse args, configure, and start the servers."""
    args = parse_args()

    settings = make_settings(env=args.env)
    port = args.port or settings.port
    grpc_port: int | None = args.grpc_port or settings.grpc_port
    server_choice = args.server or settings.server
    framework = args.framework or settings.framework

    if args.no_grpc:
        grpc_port = None

    if args.no_telemetry:
        os.environ["GENKIT_TELEMETRY_DISABLED"] = "1"
        logger.info("Telemetry disabled via --no-telemetry flag")

    if args.env:
        logger.info("Loaded settings for environment", env=args.env)

    if settings.gemini_api_key and "GEMINI_API_KEY" not in os.environ:
        os.environ["GEMINI_API_KEY"] = settings.gemini_api_key

    # Configure outbound connection pool and LLM timeout early.
    os.environ.setdefault("LLM_TIMEOUT", str(settings.llm_timeout))
    configure_httpx_defaults()

    # Initialize the response cache and circuit breaker as module-level
    # singletons so flows.py can import them.
    from . import resilience  # noqa: PLC0415

    resilience.flow_cache = FlowCache(
        ttl_seconds=settings.cache_ttl,
        max_size=settings.cache_max_size,
        enabled=settings.cache_enabled,
    )
    resilience.llm_breaker = CircuitBreaker(
        failure_threshold=settings.cb_failure_threshold,
        recovery_timeout=settings.cb_recovery_timeout,
        enabled=settings.cb_enabled,
        name="llm",
    )
    logger.info(
        "Resilience initialized",
        cache_enabled=settings.cache_enabled,
        cache_ttl=settings.cache_ttl,
        cache_max_size=settings.cache_max_size,
        circuit_breaker_enabled=settings.cb_enabled,
        cb_failure_threshold=settings.cb_failure_threshold,
        cb_recovery_timeout=settings.cb_recovery_timeout,
    )

    # Initialize Sentry early (before app creation) so init errors are captured.
    sentry_env = settings.sentry_environment or (args.env or "")
    if settings.sentry_dsn:
        setup_sentry(
            dsn=settings.sentry_dsn,
            framework=framework,
            environment=sentry_env,
            traces_sample_rate=settings.sentry_traces_sample_rate,
        )

    # Create the framework-specific ASGI app.
    app = _create_app(framework)

    # Apply security middleware stack (CORS, trusted hosts, body limit, headers).
    cors_origins = split_comma_list(settings.cors_allowed_origins)
    trusted_hosts = split_comma_list(settings.trusted_hosts)
    app = apply_security_middleware(
        app,  # ty: ignore[invalid-argument-type]  # type: ignore[reportArgumentType]
        cors_origins=cors_origins or ["*"],
        trusted_hosts=trusted_hosts or None,
        max_body_size=settings.max_body_size,
    )

    # Apply rate limiting.
    app = RateLimitMiddleware(app, rate=settings.rate_limit_default)

    logger.info(
        "Created ASGI app",
        framework=framework,
        server=server_choice,
        rest_port=port,
        grpc_port=grpc_port or "disabled",
        rate_limit=settings.rate_limit_default,
    )

    # Set up OpenTelemetry with OTLP export if an endpoint is configured.
    otel_endpoint = args.otel_endpoint or settings.otel_exporter_otlp_endpoint
    if otel_endpoint and not args.no_telemetry:
        otel_protocol = args.otel_protocol or settings.otel_exporter_otlp_protocol
        otel_service_name = args.otel_service_name or settings.otel_service_name
        setup_otel_instrumentation(app, otel_endpoint, otel_protocol, otel_service_name)

    rate_limit = settings.rate_limit_default
    shutdown_grace = settings.shutdown_grace
    keep_alive = settings.keep_alive_timeout

    if server_choice == "granian":
        ai.run_main(
            _serve_both(
                serve_granian(app, port, settings.log_level, keep_alive),
                grpc_port,
                rate_limit,
                shutdown_grace,
            )
        )
    elif server_choice == "hypercorn":
        ai.run_main(
            _serve_both(
                serve_hypercorn(app, port, settings.log_level, keep_alive),
                grpc_port,
                rate_limit,
                shutdown_grace,
            )
        )
    else:
        uvloop.install()
        ai.run_main(
            _serve_both(
                serve_uvicorn(app, port, settings.log_level, keep_alive),
                grpc_port,
                rate_limit,
                shutdown_grace,
            )
        )


if __name__ == "__main__":
    main()
