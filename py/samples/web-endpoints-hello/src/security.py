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

"""Security middleware for ASGI applications.

Provides framework-agnostic security hardening that works identically
across FastAPI, Litestar, and Quart:

- **RequestIdMiddleware** — Generates or propagates a unique request
  ID (``X-Request-ID``), binds it to structlog context for correlation.
- **SecurityHeadersMiddleware** — Injects OWASP-recommended HTTP
  response headers (CSP, HSTS, X-Content-Type-Options, etc.).
- **MaxBodySizeMiddleware** — Rejects requests whose
  ``Content-Length`` exceeds a configurable limit (default 1 MB).
- **apply_security_middleware()** — Wraps an ASGI app with the full
  middleware stack (CORS, trusted hosts, security headers, body limit,
  request ID).

All middleware classes are pure ASGI — no framework dependency.
"""

from __future__ import annotations

import uuid
from typing import Any

import structlog
import structlog.contextvars
from starlette.middleware.cors import CORSMiddleware
from starlette.middleware.trustedhost import TrustedHostMiddleware

from .util.asgi import (
    ASGIApp,
    Receive,
    Scope,
    Send,
    get_content_length,
    get_header,
    send_json_error,
)

logger = structlog.get_logger(__name__)


class RequestIdMiddleware:
    """ASGI middleware that assigns a unique ID to every HTTP request.

    If the client sends an ``X-Request-ID`` header, it is reused;
    otherwise a new UUID4 is generated. The ID is:

    1. Bound to ``structlog`` context vars for the duration of the
       request, so every log line includes ``request_id``.
    2. Echoed back in the ``X-Request-ID`` response header for
       client-side correlation.
    3. Stored in ``scope["state"]["request_id"]`` for framework access.

    Args:
        app: The ASGI application to wrap.
    """

    def __init__(self, app: ASGIApp) -> None:
        """Wrap *app* with request-ID propagation."""
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        """Extract or generate a request ID and bind it to the log context."""
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        request_id = get_header(scope, b"x-request-id") or uuid.uuid4().hex

        scope.setdefault("state", {})["request_id"] = request_id

        structlog.contextvars.bind_contextvars(request_id=request_id)

        async def send_with_request_id(message: dict[str, Any]) -> None:
            if message["type"] == "http.response.start":
                headers = list(message.get("headers", []))
                headers.append((b"x-request-id", request_id.encode("latin-1")))
                message["headers"] = headers
            await send(message)

        try:
            await self.app(scope, receive, send_with_request_id)
        finally:
            structlog.contextvars.unbind_contextvars("request_id")

    __slots__ = ("app",)


DEFAULT_SECURITY_HEADERS: list[tuple[bytes, bytes]] = [
    (b"x-content-type-options", b"nosniff"),
    (b"x-frame-options", b"DENY"),
    (b"referrer-policy", b"strict-origin-when-cross-origin"),
    (b"x-xss-protection", b"0"),
    (b"content-security-policy", b"default-src 'none'"),
    (b"permissions-policy", b"camera=(), microphone=(), geolocation=()"),
    (b"cross-origin-opener-policy", b"same-origin"),
]
"""OWASP-recommended headers for JSON API servers (no HTML served)."""


class SecurityHeadersMiddleware:
    """ASGI middleware that adds security headers to every HTTP response.

    Injects OWASP-recommended headers such as ``X-Content-Type-Options``,
    ``Content-Security-Policy``, ``X-Frame-Options``, etc. Also adds
    ``Strict-Transport-Security`` when the request arrived over HTTPS.

    Args:
        app: The ASGI application to wrap.
        hsts_max_age: Max-age for HSTS header in seconds (default: 1 year).
            Set to ``0`` to disable HSTS.
    """

    def __init__(self, app: ASGIApp, *, hsts_max_age: int = 31_536_000) -> None:
        """Wrap *app* with OWASP-recommended security response headers."""
        self.app = app
        self.hsts_max_age = hsts_max_age

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        """Intercept HTTP responses and inject security headers."""
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        is_https = scope.get("scheme") == "https"

        async def send_with_headers(message: dict[str, Any]) -> None:
            if message["type"] == "http.response.start":
                headers = list(message.get("headers", []))
                headers.extend(DEFAULT_SECURITY_HEADERS)
                if is_https and self.hsts_max_age > 0:
                    headers.append((
                        b"strict-transport-security",
                        f"max-age={self.hsts_max_age}; includeSubDomains".encode(),
                    ))
                message["headers"] = headers
            await send(message)

        await self.app(scope, receive, send_with_headers)


class MaxBodySizeMiddleware:
    """ASGI middleware that rejects oversized request bodies.

    Checks the ``Content-Length`` header and returns **413 Payload Too
    Large** if it exceeds ``max_bytes``. Runs before the framework
    parses the body, protecting against memory exhaustion.

    Args:
        app: The ASGI application to wrap.
        max_bytes: Maximum allowed body size in bytes (default: 1 MB).
    """

    def __init__(self, app: ASGIApp, *, max_bytes: int = 1_048_576) -> None:
        """Wrap *app* with a request body size limit of *max_bytes*."""
        self.app = app
        self.max_bytes = max_bytes

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        """Check Content-Length and reject oversized requests."""
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        content_length = get_content_length(scope)

        if content_length is not None and content_length > self.max_bytes:
            await send_json_error(send, 413, "Payload Too Large", f"Max body size is {self.max_bytes} bytes")
            return

        await self.app(scope, receive, send)


def apply_security_middleware(
    app: ASGIApp,
    *,
    cors_origins: list[str] | None = None,
    trusted_hosts: list[str] | None = None,
    max_body_size: int = 1_048_576,
    hsts_max_age: int = 31_536_000,
) -> ASGIApp:
    """Wrap an ASGI app with the full security middleware stack.

    Middleware is applied inside-out. The final order for an incoming
    request is::

        CORS → TrustedHost → MaxBodySize → SecurityHeaders → RequestId → App

    Args:
        app: The ASGI application to wrap.
        cors_origins: Allowed CORS origins (default: ``["*"]``).
        trusted_hosts: If non-empty, only these ``Host`` header values
            are accepted. Empty list disables the check.
        max_body_size: Max request body in bytes (default: 1 MB).
        hsts_max_age: HSTS max-age in seconds (default: 1 year).

    Returns:
        The wrapped ASGI application.
    """
    if cors_origins is None:
        cors_origins = ["*"]

    wrapped = RequestIdMiddleware(app)
    wrapped = SecurityHeadersMiddleware(wrapped, hsts_max_age=hsts_max_age)
    wrapped = MaxBodySizeMiddleware(wrapped, max_bytes=max_body_size)

    if trusted_hosts:
        wrapped = TrustedHostMiddleware(wrapped, allowed_hosts=trusted_hosts)

    wrapped = CORSMiddleware(
        wrapped,
        allow_origins=cors_origins,
        allow_methods=["GET", "POST", "OPTIONS"],
        allow_headers=["*"],
        allow_credentials=False,
    )

    logger.info(
        "Security middleware applied",
        cors_origins=cors_origins,
        trusted_hosts=trusted_hosts or "disabled",
        max_body_size=max_body_size,
        hsts="enabled" if hsts_max_age > 0 else "disabled",
    )

    return wrapped
