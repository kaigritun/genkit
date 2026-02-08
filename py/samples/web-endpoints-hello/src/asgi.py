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

"""ASGI application factory for gunicorn / external process managers.

This module provides a ``create_app()`` factory that returns a fully
configured ASGI application with all middleware applied. It is designed
for use with gunicorn + UvicornWorker, which manages worker processes
externally while still speaking ASGI::

    gunicorn -c gunicorn.conf.py 'src.asgi:create_app()'

The factory approach (vs. a module-level ``app`` variable) ensures
each worker process creates its own application instance after fork,
avoiding shared-state issues with the event loop and connections.

For local development, use ``python -m src`` (or ``run.sh``) which
includes the gRPC server and Genkit DevUI. Gunicorn mode only serves
REST endpoints — run the gRPC server separately if needed::

    # Terminal 1: REST via gunicorn (multi-worker)
    gunicorn -c gunicorn.conf.py 'src.asgi:create_app()'

    # Terminal 2: gRPC server (single-process)
    python -c "import asyncio; from src.grpc_server import serve_grpc; asyncio.run(serve_grpc())"
"""

from __future__ import annotations

import os
from collections.abc import Callable
from typing import Any

import structlog

from .config import make_settings
from .connection import configure_httpx_defaults
from .rate_limit import RateLimitMiddleware
from .security import apply_security_middleware
from .sentry_init import setup_sentry
from .util.parse import split_comma_list

logger = structlog.get_logger(__name__)


def create_app() -> Callable[..., Any]:
    """Create a production-ready ASGI application with all middleware.

    Reads configuration from environment variables and ``.env`` files.
    Applies the full security middleware stack, rate limiting, and
    optional Sentry integration.

    Returns:
        A fully configured ASGI application suitable for gunicorn or
        any ASGI server.
    """
    env = os.environ.get("APP_ENV", None)
    settings = make_settings(env=env)
    framework = os.environ.get("FRAMEWORK", settings.framework)

    configure_httpx_defaults()

    if settings.sentry_dsn:
        setup_sentry(
            dsn=settings.sentry_dsn,
            framework=framework,
            environment=settings.sentry_environment or env or "",
            traces_sample_rate=settings.sentry_traces_sample_rate,
        )

    if framework == "litestar":
        from .frameworks.litestar_app import create_app as _create  # noqa: PLC0415
    elif framework == "quart":
        from .frameworks.quart_app import create_app as _create  # noqa: PLC0415
    else:
        from .frameworks.fastapi_app import create_app as _create  # noqa: PLC0415

    from .app_init import ai  # noqa: PLC0415

    app: Any = _create(ai)

    cors_origins = split_comma_list(settings.cors_allowed_origins)
    trusted_hosts = split_comma_list(settings.trusted_hosts)
    app = apply_security_middleware(
        app,
        cors_origins=cors_origins or ["*"],
        trusted_hosts=trusted_hosts or None,
        max_body_size=settings.max_body_size,
    )

    app = RateLimitMiddleware(app, rate=settings.rate_limit_default)

    logger.info(
        "ASGI app factory created app",
        framework=framework,
        rate_limit=settings.rate_limit_default,
    )

    return app
