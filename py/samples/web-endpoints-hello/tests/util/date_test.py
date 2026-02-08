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

"""Tests for src.util.date — date/time formatting utilities.

Run with::

    cd py/samples/web-endpoints-hello
    uv run pytest tests/util/date_test.py -v
"""

from datetime import datetime, timezone
from unittest.mock import patch

from src.util.date import ISO_FORMAT, UTC_FORMAT, format_utc, utc_now_str


class TestUtcNowStr:  # noqa: D101
    def test_returns_string(self) -> None:  # noqa: D102
        result = utc_now_str()
        assert isinstance(result, str)  # noqa: S101

    def test_default_format_contains_utc(self) -> None:  # noqa: D102
        result = utc_now_str()
        assert result.endswith("UTC")  # noqa: S101

    def test_default_format_matches_pattern(self) -> None:  # noqa: D102
        result = utc_now_str()
        # e.g. "2026-02-07 22:15 UTC"
        parts = result.split()
        assert len(parts) == 3  # noqa: S101
        assert len(parts[0]) == 10  # YYYY-MM-DD  # noqa: S101
        assert len(parts[1]) == 5  # HH:MM  # noqa: S101
        assert parts[2] == "UTC"  # noqa: S101

    def test_custom_format(self) -> None:  # noqa: D102
        result = utc_now_str(fmt="%Y")
        assert len(result) == 4  # noqa: S101
        assert result.isdigit()  # noqa: S101

    def test_frozen_time(self) -> None:  # noqa: D102
        frozen = datetime(2025, 6, 15, 10, 30, tzinfo=timezone.utc)
        with patch("src.util.date.datetime") as mock_dt:
            mock_dt.now.return_value = frozen
            mock_dt.side_effect = lambda *a, **k: datetime(*a, **k)
            result = utc_now_str()
        assert result == "2025-06-15 10:30 UTC"  # noqa: S101

    def test_utc_format_constant(self) -> None:  # noqa: D102
        assert "%Y" in UTC_FORMAT  # noqa: S101
        assert "%M" in UTC_FORMAT  # noqa: S101

    def test_iso_format_constant(self) -> None:  # noqa: D102
        assert "%Y" in ISO_FORMAT  # noqa: S101
        assert "%z" in ISO_FORMAT  # noqa: S101


class TestFormatUtc:  # noqa: D101
    def test_naive_datetime_assumed_utc(self) -> None:  # noqa: D102
        dt = datetime(2025, 1, 1, 12, 0, 0)
        result = format_utc(dt)
        assert result == "2025-01-01 12:00 UTC"  # noqa: S101

    def test_utc_datetime(self) -> None:  # noqa: D102
        dt = datetime(2025, 3, 15, 8, 45, tzinfo=timezone.utc)
        result = format_utc(dt)
        assert result == "2025-03-15 08:45 UTC"  # noqa: S101

    def test_non_utc_timezone_is_converted(self) -> None:  # noqa: D102
        from datetime import timedelta

        est = timezone(timedelta(hours=-5))
        dt = datetime(2025, 1, 1, 12, 0, 0, tzinfo=est)
        result = format_utc(dt)
        # 12:00 EST = 17:00 UTC
        assert result == "2025-01-01 17:00 UTC"  # noqa: S101

    def test_custom_format(self) -> None:  # noqa: D102
        dt = datetime(2025, 6, 1, 0, 0, 0, tzinfo=timezone.utc)
        result = format_utc(dt, fmt="%Y-%m-%d")
        assert result == "2025-06-01"  # noqa: S101

    def test_midnight(self) -> None:  # noqa: D102
        dt = datetime(2025, 12, 31, 0, 0, 0, tzinfo=timezone.utc)
        result = format_utc(dt)
        assert result == "2025-12-31 00:00 UTC"  # noqa: S101
