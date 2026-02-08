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

"""Tests for src.util.parse — string parsing utilities.

Run with::

    cd py/samples/web-endpoints-hello
    uv run pytest tests/util/parse_test.py -v
"""

import pytest

from src.util.parse import PERIOD_MAP, parse_rate, split_comma_list


class TestParseRate:  # noqa: D101
    def test_per_minute(self) -> None:  # noqa: D102
        assert parse_rate("60/minute") == (60, 60)  # noqa: S101

    def test_per_second(self) -> None:  # noqa: D102
        assert parse_rate("10/second") == (10, 1)  # noqa: S101

    def test_per_hour(self) -> None:  # noqa: D102
        assert parse_rate("1000/hour") == (1000, 3600)  # noqa: S101

    def test_per_day(self) -> None:  # noqa: D102
        assert parse_rate("5000/day") == (5000, 86400)  # noqa: S101

    def test_with_whitespace(self) -> None:  # noqa: D102
        assert parse_rate("  100 / minute  ") == (100, 60)  # noqa: S101

    def test_invalid_format(self) -> None:  # noqa: D102
        with pytest.raises(ValueError, match="Invalid rate format"):
            parse_rate("not-a-rate")

    def test_invalid_period(self) -> None:  # noqa: D102
        with pytest.raises(ValueError, match="Invalid rate format"):
            parse_rate("10/fortnight")

    def test_invalid_count(self) -> None:  # noqa: D102
        with pytest.raises(ValueError, match="Invalid rate format"):
            parse_rate("abc/minute")

    def test_zero_count(self) -> None:  # noqa: D102
        assert parse_rate("0/minute") == (0, 60)  # noqa: S101

    def test_large_count(self) -> None:  # noqa: D102
        assert parse_rate("999999/second") == (999999, 1)  # noqa: S101

    def test_case_insensitive_period(self) -> None:  # noqa: D102
        assert parse_rate("10/MINUTE") == (10, 60)  # noqa: S101
        assert parse_rate("10/Minute") == (10, 60)  # noqa: S101

    def test_empty_string_raises(self) -> None:  # noqa: D102
        with pytest.raises(ValueError):
            parse_rate("")


class TestSplitCommaList:  # noqa: D101
    def test_basic_split(self) -> None:  # noqa: D102
        assert split_comma_list("a,b,c") == ["a", "b", "c"]  # noqa: S101

    def test_with_whitespace(self) -> None:  # noqa: D102
        assert split_comma_list("a , b , c") == ["a", "b", "c"]  # noqa: S101

    def test_empty_string(self) -> None:  # noqa: D102
        assert split_comma_list("") == []  # noqa: S101

    def test_whitespace_only(self) -> None:  # noqa: D102
        assert split_comma_list("   ") == []  # noqa: S101

    def test_single_value(self) -> None:  # noqa: D102
        assert split_comma_list("*") == ["*"]  # noqa: S101

    def test_wildcard_origin(self) -> None:  # noqa: D102
        assert split_comma_list("*") == ["*"]  # noqa: S101

    def test_urls(self) -> None:  # noqa: D102
        result = split_comma_list("https://a.com, https://b.com")
        assert result == ["https://a.com", "https://b.com"]  # noqa: S101

    def test_trailing_comma(self) -> None:  # noqa: D102
        assert split_comma_list("a,b,") == ["a", "b"]  # noqa: S101

    def test_leading_comma(self) -> None:  # noqa: D102
        assert split_comma_list(",a,b") == ["a", "b"]  # noqa: S101

    def test_multiple_empty_segments(self) -> None:  # noqa: D102
        assert split_comma_list("a,,b,,,c") == ["a", "b", "c"]  # noqa: S101

    def test_preserves_internal_spaces(self) -> None:  # noqa: D102
        result = split_comma_list("hello world, foo bar")
        assert result == ["hello world", "foo bar"]  # noqa: S101


class TestPeriodMap:  # noqa: D101
    def test_contains_expected_periods(self) -> None:  # noqa: D102
        assert "second" in PERIOD_MAP  # noqa: S101
        assert "minute" in PERIOD_MAP  # noqa: S101
        assert "hour" in PERIOD_MAP  # noqa: S101
        assert "day" in PERIOD_MAP  # noqa: S101

    def test_values_are_seconds(self) -> None:  # noqa: D102
        assert PERIOD_MAP["second"] == 1  # noqa: S101
        assert PERIOD_MAP["minute"] == 60  # noqa: S101
        assert PERIOD_MAP["hour"] == 3600  # noqa: S101
        assert PERIOD_MAP["day"] == 86400  # noqa: S101
