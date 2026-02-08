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

"""Tests for src.util.asgi — low-level ASGI helpers.

Run with::

    cd py/samples/web-endpoints-hello
    uv run pytest tests/util/asgi_test.py -v
"""

import json

import pytest

from src.util.asgi import (
    FALLBACK_IP,
    get_client_ip,
    get_content_length,
    get_header,
    send_json_error,
)


def _http_scope(*, headers=None, client=("127.0.0.1", 12345)):  # noqa: ANN001, ANN202
    """Build a minimal ASGI HTTP scope for testing."""
    return {
        "type": "http",
        "asgi": {"version": "3.0"},
        "http_version": "1.1",
        "method": "GET",
        "path": "/test",
        "scheme": "http",
        "headers": headers or [],
        "client": client,
    }


class _ResponseCapture:
    """Captures ASGI send messages for test assertions."""

    def __init__(self) -> None:
        self.messages = []

    async def __call__(self, message):  # noqa: ANN001, ANN204
        self.messages.append(message)

    @property
    def status(self):  # noqa: ANN202
        for msg in self.messages:
            if msg["type"] == "http.response.start":
                return msg["status"]
        return None

    @property
    def headers(self):  # noqa: ANN202
        for msg in self.messages:
            if msg["type"] == "http.response.start":
                return {name.decode(): value.decode() for name, value in msg.get("headers", [])}
        return {}

    @property
    def body(self):  # noqa: ANN202
        for msg in self.messages:
            if msg["type"] == "http.response.body":
                return msg.get("body", b"")
        return b""


class TestSendJsonError:  # noqa: D101
    @pytest.mark.asyncio
    async def test_sends_status_code(self) -> None:  # noqa: D102
        capture = _ResponseCapture()
        await send_json_error(capture, 413, "Payload Too Large", "Body exceeds limit")
        assert capture.status == 413  # noqa: S101

    @pytest.mark.asyncio
    async def test_sends_json_body(self) -> None:  # noqa: D102
        capture = _ResponseCapture()
        await send_json_error(capture, 429, "Too Many Requests", "Slow down")
        body = json.loads(capture.body)
        assert body["error"] == "Too Many Requests"  # noqa: S101
        assert body["detail"] == "Slow down"  # noqa: S101

    @pytest.mark.asyncio
    async def test_content_type_is_json(self) -> None:  # noqa: D102
        capture = _ResponseCapture()
        await send_json_error(capture, 500, "Error", "Oops")
        assert capture.headers["content-type"] == "application/json"  # noqa: S101

    @pytest.mark.asyncio
    async def test_content_length_is_correct(self) -> None:  # noqa: D102
        capture = _ResponseCapture()
        await send_json_error(capture, 400, "Bad Request", "Invalid")
        expected_len = len(json.dumps({"error": "Bad Request", "detail": "Invalid"}).encode())
        assert capture.headers["content-length"] == str(expected_len)  # noqa: S101

    @pytest.mark.asyncio
    async def test_extra_headers_included(self) -> None:  # noqa: D102
        capture = _ResponseCapture()
        await send_json_error(
            capture,
            429,
            "Rate Limited",
            "Wait",
            extra_headers=[(b"retry-after", b"5")],
        )
        assert capture.headers["retry-after"] == "5"  # noqa: S101

    @pytest.mark.asyncio
    async def test_no_extra_headers(self) -> None:  # noqa: D102
        capture = _ResponseCapture()
        await send_json_error(capture, 404, "Not Found", "Gone")
        assert "retry-after" not in capture.headers  # noqa: S101

    @pytest.mark.asyncio
    async def test_sends_two_messages(self) -> None:  # noqa: D102
        capture = _ResponseCapture()
        await send_json_error(capture, 500, "Error", "Oops")
        assert len(capture.messages) == 2  # noqa: S101
        assert capture.messages[0]["type"] == "http.response.start"  # noqa: S101
        assert capture.messages[1]["type"] == "http.response.body"  # noqa: S101


class TestGetClientIp:  # noqa: D101
    def test_with_client_tuple(self) -> None:  # noqa: D102
        scope = _http_scope(client=("10.0.0.1", 5000))
        assert get_client_ip(scope) == "10.0.0.1"  # noqa: S101

    def test_without_client(self) -> None:  # noqa: D102
        scope = _http_scope()
        del scope["client"]
        assert get_client_ip(scope) == FALLBACK_IP  # noqa: S101

    def test_with_none_client(self) -> None:  # noqa: D102
        scope = _http_scope()
        scope["client"] = None
        assert get_client_ip(scope) == FALLBACK_IP  # noqa: S101

    def test_ipv6(self) -> None:  # noqa: D102
        scope = _http_scope(client=("::1", 5000))
        assert get_client_ip(scope) == "::1"  # noqa: S101


class TestGetHeader:  # noqa: D101
    def test_found(self) -> None:  # noqa: D102
        scope = _http_scope(
            headers=[
                (b"x-request-id", b"abc123"),
                (b"content-type", b"application/json"),
            ]
        )
        assert get_header(scope, b"x-request-id") == "abc123"  # noqa: S101

    def test_not_found(self) -> None:  # noqa: D102
        scope = _http_scope(headers=[(b"content-type", b"text/plain")])
        assert get_header(scope, b"x-request-id") is None  # noqa: S101

    def test_empty_headers(self) -> None:  # noqa: D102
        scope = _http_scope(headers=[])
        assert get_header(scope, b"x-request-id") is None  # noqa: S101

    def test_no_headers_key(self) -> None:  # noqa: D102
        scope = {"type": "http"}
        assert get_header(scope, b"x-request-id") is None  # noqa: S101

    def test_returns_first_match(self) -> None:  # noqa: D102
        scope = _http_scope(
            headers=[
                (b"x-custom", b"first"),
                (b"x-custom", b"second"),
            ]
        )
        assert get_header(scope, b"x-custom") == "first"  # noqa: S101

    def test_latin1_decoding(self) -> None:  # noqa: D102
        scope = _http_scope(
            headers=[
                (b"x-custom", "caf\u00e9".encode("latin-1")),
            ]
        )
        assert get_header(scope, b"x-custom") == "caf\u00e9"  # noqa: S101


class TestGetContentLength:  # noqa: D101
    def test_valid_content_length(self) -> None:  # noqa: D102
        scope = _http_scope(headers=[(b"content-length", b"1024")])
        assert get_content_length(scope) == 1024  # noqa: S101

    def test_zero(self) -> None:  # noqa: D102
        scope = _http_scope(headers=[(b"content-length", b"0")])
        assert get_content_length(scope) == 0  # noqa: S101

    def test_missing(self) -> None:  # noqa: D102
        scope = _http_scope(headers=[])
        assert get_content_length(scope) is None  # noqa: S101

    def test_invalid(self) -> None:  # noqa: D102
        scope = _http_scope(headers=[(b"content-length", b"not-a-number")])
        assert get_content_length(scope) is None  # noqa: S101

    def test_empty_value(self) -> None:  # noqa: D102
        scope = _http_scope(headers=[(b"content-length", b"")])
        assert get_content_length(scope) is None  # noqa: S101
