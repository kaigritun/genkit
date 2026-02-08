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

"""ASGI server helpers — granian, uvicorn, and hypercorn.

All three servers accept any ASGI application (FastAPI, Litestar, Quart, etc.)
and serve it on the configured port.

Two servers run concurrently at startup:

1. An ASGI server (granian, uvicorn, or hypercorn) serves the app on ``$PORT``.
2. ``ai.run_main()`` starts the Genkit reflection server on ``:4000`` (dev only).
"""

from collections.abc import Callable
from typing import Any

import uvicorn

# ASGI application type — frameworks return callables matching the ASGI spec.
# Using Callable[..., Any] since FastAPI, Litestar, and Quart all satisfy this.
ASGIApp = Callable[..., Any]  # noqa: ANN401 - ASGI apps are callables with complex signatures


async def serve_uvicorn(app: ASGIApp, port: int, log_level: str) -> None:
    """Start the ASGI app via uvicorn.

    Args:
        app: Any ASGI-compatible application.
        port: TCP port to bind.
        log_level: Logging level (e.g. ``"info"``, ``"debug"``).
    """
    config = uvicorn.Config(
        app,
        host='0.0.0.0',  # noqa: S104 - bind to all interfaces for container/dev use
        port=port,
        log_level=log_level,
    )
    server = uvicorn.Server(config)
    await server.serve()


async def serve_granian(app: ASGIApp, port: int, log_level: str) -> None:
    """Start the ASGI app via granian's embedded async server.

    Granian is a Rust-powered ASGI server that provides high throughput
    with its own optimized event loop. The embed API runs the server
    as an asyncio task, compatible with ``ai.run_main()``.

    Args:
        app: Any ASGI-compatible application.
        port: TCP port to bind.
        log_level: Logging level (unused by granian embed, kept for API
            symmetry).
    """
    try:
        from granian.constants import Interfaces  # noqa: PLC0415
        from granian.server.embed import Server  # noqa: PLC0415
    except ImportError as err:
        raise SystemExit(
            'granian is not installed. Install it with:\n'
            '  pip install granian\n'
            'Or add "granian>=1.0.0" to your pyproject.toml dependencies.'
        ) from err

    server = Server(
        app,
        address='0.0.0.0',  # noqa: S104 - bind to all interfaces for container/dev use
        port=port,
        interface=Interfaces.ASGI,
    )
    await server.serve()


async def serve_hypercorn(app: ASGIApp, port: int, log_level: str) -> None:
    """Start the ASGI app via Hypercorn.

    Hypercorn supports HTTP/2 and is written by the same author as Quart,
    making it the natural pairing for Quart apps. It uses anyio under the
    hood, supporting both asyncio and trio event loops.

    Args:
        app: Any ASGI-compatible application.
        port: TCP port to bind.
        log_level: Logging level (e.g. ``"info"``, ``"debug"``).
    """
    try:
        from hypercorn.asyncio import serve  # noqa: PLC0415
        from hypercorn.config import Config  # noqa: PLC0415
    except ImportError as err:
        raise SystemExit(
            'hypercorn is not installed. Install it with:\n'
            '  pip install hypercorn\n'
            'Or add "hypercorn>=0.17.0" to your pyproject.toml dependencies.'
        ) from err

    config = Config()
    config.bind = [f'0.0.0.0:{port}']  # noqa: S104 - bind to all interfaces for container/dev use
    config.loglevel = log_level.upper()
    await serve(app, config)  # type: ignore[arg-type]
