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

"""Tests for ASGI security middleware.

Covers SecurityHeadersMiddleware, MaxBodySizeMiddleware, and the
apply_security_middleware() stack builder. All tests use a minimal
ASGI echo app — no framework dependency.

Run with::

    cd py/samples/web-endpoints-hello
    uv run pytest tests/security_test.py -v
"""

import json

import pytest

from src.security import (
    DEFAULT_SECURITY_HEADERS,
    MaxBodySizeMiddleware,
    SecurityHeadersMiddleware,
    apply_security_middleware,
)


async def _echo_app(scope, receive, send) -> None:  # noqa: ANN001
    """Minimal ASGI app that returns 200 with a JSON body."""
    body = json.dumps({"status": "ok"}).encode()
    await send({
        "type": "http.response.start",
        "status": 200,
        "headers": [
            (b"content-type", b"application/json"),
            (b"content-length", str(len(body)).encode()),
        ],
    })
    await send({
        "type": "http.response.body",
        "body": body,
    })


def _http_scope(  # noqa: ANN202
    *,
    method="GET",  # noqa: ANN001
    path="/test",  # noqa: ANN001
    scheme="http",  # noqa: ANN001
    headers=None,  # noqa: ANN001
    client=("127.0.0.1", 12345),  # noqa: ANN001
):
    """Build a minimal ASGI HTTP scope dict for testing."""
    return {
        "type": "http",
        "asgi": {"version": "3.0"},
        "http_version": "1.1",
        "method": method,
        "path": path,
        "scheme": scheme,
        "headers": headers or [],
        "client": client,
    }


async def _noop_receive():  # noqa: ANN202
    """No-op receive callable for ASGI."""
    return {"type": "http.request", "body": b""}


class _ResponseCapture:
    """Captures ASGI send messages for test assertions."""

    def __init__(self) -> None:
        self.messages = []

    async def __call__(self, message):  # noqa: ANN001, ANN204
        self.messages.append(message)

    @property
    def start_message(self):  # noqa: ANN202
        for msg in self.messages:
            if msg["type"] == "http.response.start":
                return msg
        return None

    @property
    def status(self):  # noqa: ANN202
        start = self.start_message
        return start["status"] if start else None

    @property
    def headers(self):  # noqa: ANN202
        start = self.start_message
        if not start:
            return {}
        return {name.decode(): value.decode() for name, value in start.get("headers", [])}

    @property
    def body(self):  # noqa: ANN202
        for msg in self.messages:
            if msg["type"] == "http.response.body":
                return msg.get("body", b"")
        return b""


@pytest.mark.asyncio
async def test_security_headers_added_to_http_response() -> None:
    """SecurityHeadersMiddleware injects all default headers on HTTP."""
    middleware = SecurityHeadersMiddleware(_echo_app)
    scope = _http_scope()
    capture = _ResponseCapture()

    await middleware(scope, _noop_receive, capture)

    assert capture.status == 200  # noqa: S101
    headers = capture.headers
    assert headers["x-content-type-options"] == "nosniff"  # noqa: S101
    assert headers["x-frame-options"] == "DENY"  # noqa: S101
    assert headers["referrer-policy"] == "strict-origin-when-cross-origin"  # noqa: S101
    assert headers["x-xss-protection"] == "0"  # noqa: S101
    assert headers["content-security-policy"] == "default-src 'none'"  # noqa: S101
    assert headers["permissions-policy"] == "camera=(), microphone=(), geolocation=()"  # noqa: S101
    assert headers["cross-origin-opener-policy"] == "same-origin"  # noqa: S101


@pytest.mark.asyncio
async def test_security_headers_no_hsts_over_http() -> None:
    """HSTS is NOT added when the request is over plain HTTP."""
    middleware = SecurityHeadersMiddleware(_echo_app)
    scope = _http_scope(scheme="http")
    capture = _ResponseCapture()

    await middleware(scope, _noop_receive, capture)

    assert "strict-transport-security" not in capture.headers  # noqa: S101


@pytest.mark.asyncio
async def test_security_headers_hsts_over_https() -> None:
    """HSTS IS added when the request arrives over HTTPS."""
    middleware = SecurityHeadersMiddleware(_echo_app, hsts_max_age=86400)
    scope = _http_scope(scheme="https")
    capture = _ResponseCapture()

    await middleware(scope, _noop_receive, capture)

    assert "strict-transport-security" in capture.headers  # noqa: S101
    assert "max-age=86400" in capture.headers["strict-transport-security"]  # noqa: S101
    assert "includeSubDomains" in capture.headers["strict-transport-security"]  # noqa: S101


@pytest.mark.asyncio
async def test_security_headers_hsts_disabled_when_zero() -> None:
    """HSTS is not added when hsts_max_age=0, even over HTTPS."""
    middleware = SecurityHeadersMiddleware(_echo_app, hsts_max_age=0)
    scope = _http_scope(scheme="https")
    capture = _ResponseCapture()

    await middleware(scope, _noop_receive, capture)

    assert "strict-transport-security" not in capture.headers  # noqa: S101


@pytest.mark.asyncio
async def test_security_headers_passthrough_for_websocket() -> None:
    """Non-HTTP scopes (e.g. websocket) are passed through unmodified."""
    called = False

    async def ws_app(scope, receive, send) -> None:  # noqa: ANN001
        nonlocal called
        called = True

    middleware = SecurityHeadersMiddleware(ws_app)
    scope = {"type": "websocket"}

    await middleware(scope, _noop_receive, lambda msg: None)

    assert called  # noqa: S101


@pytest.mark.asyncio
async def test_security_headers_preserves_existing_headers() -> None:
    """Existing response headers from the app are preserved."""

    async def app_with_custom_header(scope, receive, send) -> None:  # noqa: ANN001
        await send({
            "type": "http.response.start",
            "status": 200,
            "headers": [(b"x-custom", b"hello")],
        })
        await send({"type": "http.response.body", "body": b""})

    middleware = SecurityHeadersMiddleware(app_with_custom_header)
    scope = _http_scope()
    capture = _ResponseCapture()

    await middleware(scope, _noop_receive, capture)

    assert capture.headers["x-custom"] == "hello"  # noqa: S101
    assert capture.headers["x-content-type-options"] == "nosniff"  # noqa: S101


@pytest.mark.asyncio
async def test_default_security_headers_count() -> None:
    """DEFAULT_SECURITY_HEADERS has the expected number of entries."""
    assert len(DEFAULT_SECURITY_HEADERS) == 7  # noqa: S101


@pytest.mark.asyncio
async def test_max_body_size_allows_small_request() -> None:
    """Requests within the size limit pass through normally."""
    middleware = MaxBodySizeMiddleware(_echo_app, max_bytes=1024)
    scope = _http_scope(headers=[(b"content-length", b"100")])
    capture = _ResponseCapture()

    await middleware(scope, _noop_receive, capture)

    assert capture.status == 200  # noqa: S101


@pytest.mark.asyncio
async def test_max_body_size_rejects_oversized_request() -> None:
    """Requests exceeding the size limit get 413."""
    middleware = MaxBodySizeMiddleware(_echo_app, max_bytes=100)
    scope = _http_scope(headers=[(b"content-length", b"200")])
    capture = _ResponseCapture()

    await middleware(scope, _noop_receive, capture)

    assert capture.status == 413  # noqa: S101
    body_data = json.loads(capture.body)
    assert body_data["error"] == "Payload Too Large"  # noqa: S101
    assert "100" in body_data["detail"]  # noqa: S101


@pytest.mark.asyncio
async def test_max_body_size_allows_exact_limit() -> None:
    """Request whose Content-Length exactly equals max_bytes passes."""
    middleware = MaxBodySizeMiddleware(_echo_app, max_bytes=500)
    scope = _http_scope(headers=[(b"content-length", b"500")])
    capture = _ResponseCapture()

    await middleware(scope, _noop_receive, capture)

    assert capture.status == 200  # noqa: S101


@pytest.mark.asyncio
async def test_max_body_size_no_content_length() -> None:
    """Requests without Content-Length pass through (e.g. chunked)."""
    middleware = MaxBodySizeMiddleware(_echo_app, max_bytes=100)
    scope = _http_scope(headers=[])
    capture = _ResponseCapture()

    await middleware(scope, _noop_receive, capture)

    assert capture.status == 200  # noqa: S101


@pytest.mark.asyncio
async def test_max_body_size_invalid_content_length() -> None:
    """Non-numeric Content-Length is ignored (request passes through)."""
    middleware = MaxBodySizeMiddleware(_echo_app, max_bytes=100)
    scope = _http_scope(headers=[(b"content-length", b"not-a-number")])
    capture = _ResponseCapture()

    await middleware(scope, _noop_receive, capture)

    assert capture.status == 200  # noqa: S101


@pytest.mark.asyncio
async def test_max_body_size_passthrough_for_websocket() -> None:
    """Non-HTTP scopes pass through MaxBodySizeMiddleware."""
    called = False

    async def ws_app(scope, receive, send) -> None:  # noqa: ANN001
        nonlocal called
        called = True

    middleware = MaxBodySizeMiddleware(ws_app, max_bytes=100)
    scope = {"type": "websocket"}

    await middleware(scope, _noop_receive, lambda msg: None)

    assert called  # noqa: S101


@pytest.mark.asyncio
async def test_apply_security_middleware_returns_callable() -> None:
    """apply_security_middleware wraps an app and returns a callable."""
    wrapped = apply_security_middleware(_echo_app)
    assert callable(wrapped)  # noqa: S101


@pytest.mark.asyncio
async def test_apply_security_middleware_adds_cors_headers() -> None:
    """The full middleware stack adds CORS headers to preflight requests."""
    wrapped = apply_security_middleware(
        _echo_app,
        cors_origins=["https://example.com"],
    )
    scope = _http_scope(
        method="OPTIONS",
        headers=[
            (b"origin", b"https://example.com"),
            (b"access-control-request-method", b"POST"),
        ],
    )
    capture = _ResponseCapture()

    await wrapped(scope, _noop_receive, capture)

    assert "access-control-allow-origin" in capture.headers  # noqa: S101


@pytest.mark.asyncio
async def test_apply_security_middleware_with_trusted_hosts() -> None:
    """Trusted hosts middleware rejects requests with wrong Host header."""
    wrapped = apply_security_middleware(
        _echo_app,
        trusted_hosts=["good.example.com"],
    )
    scope = _http_scope(
        headers=[
            (b"host", b"evil.example.com"),
        ],
    )
    capture = _ResponseCapture()

    await wrapped(scope, _noop_receive, capture)

    assert capture.status == 400  # noqa: S101


@pytest.mark.asyncio
async def test_apply_security_middleware_body_limit_in_stack() -> None:
    """The full stack rejects oversized bodies."""
    wrapped = apply_security_middleware(
        _echo_app,
        max_body_size=50,
    )
    scope = _http_scope(
        method="POST",
        headers=[
            (b"content-length", b"999"),
            (b"host", b"localhost"),
        ],
    )
    capture = _ResponseCapture()

    await wrapped(scope, _noop_receive, capture)

    assert capture.status == 413  # noqa: S101


@pytest.mark.asyncio
async def test_apply_security_middleware_security_headers_in_stack() -> None:
    """The full stack injects security headers on normal responses."""
    wrapped = apply_security_middleware(_echo_app)
    scope = _http_scope(headers=[(b"host", b"localhost")])
    capture = _ResponseCapture()

    await wrapped(scope, _noop_receive, capture)

    assert capture.status == 200  # noqa: S101
    assert capture.headers.get("x-content-type-options") == "nosniff"  # noqa: S101


@pytest.mark.asyncio
async def test_apply_security_middleware_default_cors_wildcard() -> None:
    """Default CORS allows all origins (wildcard)."""
    wrapped = apply_security_middleware(_echo_app)
    scope = _http_scope(
        method="OPTIONS",
        headers=[
            (b"origin", b"https://anything.example.com"),
            (b"access-control-request-method", b"POST"),
        ],
    )
    capture = _ResponseCapture()

    await wrapped(scope, _noop_receive, capture)

    assert capture.headers.get("access-control-allow-origin") == "*"  # noqa: S101


@pytest.mark.asyncio
async def test_apply_security_middleware_no_trusted_hosts() -> None:
    """Without trusted_hosts, all Host headers are accepted."""
    wrapped = apply_security_middleware(
        _echo_app,
        trusted_hosts=None,
    )
    scope = _http_scope(
        headers=[(b"host", b"any-host.example.com")],
    )
    capture = _ResponseCapture()

    await wrapped(scope, _noop_receive, capture)

    assert capture.status == 200  # noqa: S101
