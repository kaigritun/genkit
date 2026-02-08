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

r"""Genkit + ASGI demo — entry point.

A reference sample showing how to integrate Google Genkit with ASGI web
frameworks (FastAPI, Litestar, or Quart).  All three frameworks' native
ASGI support means Genkit flows can be called directly —
``await tell_joke(input)`` — with no adapter needed.

CLI Usage::

    python -m src                                   # FastAPI + granian
    python -m src --framework litestar              # Litestar + granian
    python -m src --framework quart                 # Quart + granian
    python -m src --framework fastapi --server uvicorn
    python -m src --env staging                     # load .staging.env
    python -m src --env production --port 9090
    python -m src --no-telemetry                    # disable all telemetry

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
    ├── logging.py           — Structured logging (Rich + structlog)
    ├── main.py              — This file — CLI entry point
    ├── schemas.py           — Pydantic input/output models
    ├── server.py            — ASGI server helpers (uvicorn / granian)
    └── telemetry.py         — OpenTelemetry OTLP instrumentation
"""

import os

import structlog
import uvloop

from .app_init import ai
from .config import make_settings, parse_args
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


def main() -> None:
    """CLI entry point — parse args, configure, and start the server."""
    args = parse_args()

    settings = make_settings(env=args.env)
    port = args.port or settings.port
    server_choice = args.server or settings.server
    framework = args.framework or settings.framework

    if args.no_telemetry:
        os.environ['GENKIT_TELEMETRY_DISABLED'] = '1'
        logger.info('Telemetry disabled via --no-telemetry flag')

    if args.env:
        logger.info('Loaded settings for environment', env=args.env)

    if settings.gemini_api_key and 'GEMINI_API_KEY' not in os.environ:
        os.environ['GEMINI_API_KEY'] = settings.gemini_api_key

    app = _create_app(framework)
    logger.info('Created ASGI app', framework=framework, server=server_choice, port=port)

    # Set up OpenTelemetry with OTLP export if an endpoint is configured.
    otel_endpoint = args.otel_endpoint or settings.otel_exporter_otlp_endpoint
    if otel_endpoint and not args.no_telemetry:
        otel_protocol = args.otel_protocol or settings.otel_exporter_otlp_protocol
        otel_service_name = args.otel_service_name or settings.otel_service_name
        setup_otel_instrumentation(app, otel_endpoint, otel_protocol, otel_service_name)

    if server_choice == 'granian':
        ai.run_main(serve_granian(app, port, settings.log_level))
    elif server_choice == 'hypercorn':
        ai.run_main(serve_hypercorn(app, port, settings.log_level))
    else:
        uvloop.install()
        ai.run_main(serve_uvicorn(app, port, settings.log_level))


if __name__ == '__main__':
    main()
