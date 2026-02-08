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
    ├── config.py            — Settings, env-file handling, CLI parsing
    ├── flows.py             — Genkit tools and flows
    ├── frameworks/
    │   ├── __init__.py      — Framework adapter package
    │   ├── fastapi_app.py   — FastAPI app factory + routes
    │   ├── litestar_app.py  — Litestar app factory + routes
    │   └── quart_app.py     — Quart app factory + routes
    ├── generated/           — Protobuf + gRPC stubs (auto-generated)
    ├── grpc_server.py       — gRPC service implementation
    ├── logging.py           — Structured logging (Rich + structlog)
    ├── main.py              — This file — CLI entry point
    ├── schemas.py           — Pydantic input/output models
    ├── server.py            — ASGI server helpers (uvicorn / granian)
    └── telemetry.py         — OpenTelemetry OTLP instrumentation
"""

import asyncio
import os

import structlog
import uvloop

from .app_init import ai
from .config import make_settings, parse_args
from .grpc_server import serve_grpc
from .server import serve_granian, serve_hypercorn, serve_uvicorn
from .telemetry import setup_otel_instrumentation

logger = structlog.get_logger(__name__)


def _create_app(framework: str) -> object:
    """Create the ASGI app using the selected framework adapter.

    Args:
        framework: One of ``"fastapi"``, ``"litestar"``, or ``"quart"``.

    Returns:
        An ASGI-compatible application instance.
    """
    if framework == 'litestar':
        from .frameworks.litestar_app import create_app  # noqa: PLC0415
    elif framework == 'quart':
        from .frameworks.quart_app import create_app  # noqa: PLC0415
    else:
        from .frameworks.fastapi_app import create_app  # noqa: PLC0415
    return create_app(ai)


async def _serve_both(
    asgi_coro: object,
    grpc_port: int | None,
) -> None:
    """Run the ASGI server and (optionally) the gRPC server concurrently.

    Uses ``asyncio.gather`` so both servers share the same event loop
    that ``ai.run_main()`` manages.

    Args:
        asgi_coro: An awaitable that runs the ASGI server.
        grpc_port: If set, start the gRPC server on this port.
            If ``None``, only the ASGI server runs.
    """
    tasks = [asgi_coro]
    if grpc_port is not None:
        tasks.append(serve_grpc(port=grpc_port))
    await asyncio.gather(*tasks)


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
        os.environ['GENKIT_TELEMETRY_DISABLED'] = '1'
        logger.info('Telemetry disabled via --no-telemetry flag')

    if args.env:
        logger.info('Loaded settings for environment', env=args.env)

    if settings.gemini_api_key and 'GEMINI_API_KEY' not in os.environ:
        os.environ['GEMINI_API_KEY'] = settings.gemini_api_key

    app = _create_app(framework)
    logger.info(
        'Created ASGI app',
        framework=framework,
        server=server_choice,
        rest_port=port,
        grpc_port=grpc_port or 'disabled',
    )

    # Set up OpenTelemetry with OTLP export if an endpoint is configured.
    otel_endpoint = args.otel_endpoint or settings.otel_exporter_otlp_endpoint
    if otel_endpoint and not args.no_telemetry:
        otel_protocol = args.otel_protocol or settings.otel_exporter_otlp_protocol
        otel_service_name = args.otel_service_name or settings.otel_service_name
        setup_otel_instrumentation(app, otel_endpoint, otel_protocol, otel_service_name)

    if server_choice == 'granian':
        ai.run_main(_serve_both(serve_granian(app, port, settings.log_level), grpc_port))
    elif server_choice == 'hypercorn':
        ai.run_main(_serve_both(serve_hypercorn(app, port, settings.log_level), grpc_port))
    else:
        uvloop.install()
        ai.run_main(_serve_both(serve_uvicorn(app, port, settings.log_level), grpc_port))


if __name__ == '__main__':
    main()
