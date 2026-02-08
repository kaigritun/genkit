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

"""Tests for application configuration and CLI argument parsing.

Covers Settings defaults, environment variable loading, .env file
resolution, and parse_args() CLI argument handling.

Run with::

    cd py/samples/web-endpoints-hello
    uv run pytest tests/config_test.py -v
"""

from unittest.mock import patch

import pytest

from src.config import Settings, _build_env_files, make_settings, parse_args


def test_build_env_files_no_env() -> None:
    """Without an env name, only .env is returned."""
    files = _build_env_files(None)
    assert files == (".env",)  # noqa: S101


def test_build_env_files_with_env() -> None:
    """With an env name, both .env and .<env>.env are returned."""
    files = _build_env_files("staging")
    assert files == (".env", ".staging.env")  # noqa: S101


def test_build_env_files_local() -> None:
    """Common 'local' env name produces .local.env."""
    files = _build_env_files("local")
    assert files == (".env", ".local.env")  # noqa: S101


def test_settings_defaults() -> None:
    """Settings has sensible defaults for all fields."""
    settings = Settings()

    assert settings.port == 8080  # noqa: S101
    assert settings.grpc_port == 50051  # noqa: S101
    assert settings.server == "granian"  # noqa: S101
    assert settings.framework == "fastapi"  # noqa: S101
    assert settings.log_level == "info"  # noqa: S101
    assert settings.telemetry_disabled is False  # noqa: S101
    # gemini_api_key defaults to '' but may be set via env; skip asserting value.
    assert isinstance(settings.gemini_api_key, str)  # noqa: S101
    assert settings.otel_service_name == "genkit-endpoints-hello"  # noqa: S101
    assert settings.otel_exporter_otlp_endpoint == ""  # noqa: S101
    assert settings.otel_exporter_otlp_protocol == "http/protobuf"  # noqa: S101


def test_settings_from_env_vars() -> None:
    """Settings can be overridden via environment variables."""
    env = {
        "PORT": "9090",
        "GRPC_PORT": "50052",
        "SERVER": "uvicorn",
        "FRAMEWORK": "litestar",
        "LOG_LEVEL": "debug",
    }
    with patch.dict("os.environ", env, clear=False):
        settings = Settings()

    assert settings.port == 9090  # noqa: S101
    assert settings.grpc_port == 50052  # noqa: S101
    assert settings.server == "uvicorn"  # noqa: S101
    assert settings.framework == "litestar"  # noqa: S101
    assert settings.log_level == "debug"  # noqa: S101


def test_settings_extra_fields_ignored() -> None:
    """Unknown environment variables don't cause errors."""
    with patch.dict("os.environ", {"UNKNOWN_FIELD": "test"}, clear=False):
        settings = Settings()

    assert settings.port == 8080  # Defaults still work.  # noqa: S101


def test_settings_server_choices() -> None:
    """Only valid server choices are accepted."""
    for valid in ("granian", "uvicorn", "hypercorn"):
        with patch.dict("os.environ", {"SERVER": valid}, clear=False):
            settings = Settings()
            assert settings.server == valid  # noqa: S101


def test_settings_framework_choices() -> None:
    """Only valid framework choices are accepted."""
    for valid in ("fastapi", "litestar", "quart"):
        with patch.dict("os.environ", {"FRAMEWORK": valid}, clear=False):
            settings = Settings()
            assert settings.framework == valid  # noqa: S101


def test_make_settings_returns_settings() -> None:
    """make_settings returns a Settings instance."""
    settings = make_settings()
    assert isinstance(settings, Settings)  # noqa: S101


def test_make_settings_with_env_name() -> None:
    """make_settings with an env name doesn't crash (files may not exist)."""
    settings = make_settings(env="test")
    assert isinstance(settings, Settings)  # noqa: S101


def test_parse_args_defaults() -> None:
    """parse_args with no arguments returns Nones for optional fields."""
    with patch("sys.argv", ["prog"]):
        args = parse_args()

    assert args.env is None  # noqa: S101
    assert args.framework is None  # noqa: S101
    assert args.server is None  # noqa: S101
    assert args.port is None  # noqa: S101
    assert args.grpc_port is None  # noqa: S101
    assert args.no_grpc is None  # noqa: S101
    assert args.no_telemetry is None  # noqa: S101
    assert args.otel_endpoint is None  # noqa: S101
    assert args.otel_protocol is None  # noqa: S101
    assert args.otel_service_name is None  # noqa: S101


def test_parse_args_port_override() -> None:
    """--port sets the port value."""
    with patch("sys.argv", ["prog", "--port", "9090"]):
        args = parse_args()

    assert args.port == 9090  # noqa: S101


def test_parse_args_grpc_port() -> None:
    """--grpc-port sets the gRPC port value."""
    with patch("sys.argv", ["prog", "--grpc-port", "50052"]):
        args = parse_args()

    assert args.grpc_port == 50052  # noqa: S101


def test_parse_args_no_grpc() -> None:
    """--no-grpc disables the gRPC server."""
    with patch("sys.argv", ["prog", "--no-grpc"]):
        args = parse_args()

    assert args.no_grpc is True  # noqa: S101


def test_parse_args_framework_choice() -> None:
    """--framework accepts valid choices."""
    for fw in ("fastapi", "litestar", "quart"):
        with patch("sys.argv", ["prog", "--framework", fw]):
            args = parse_args()
        assert args.framework == fw  # noqa: S101


def test_parse_args_server_choice() -> None:
    """--server accepts valid choices."""
    for srv in ("granian", "uvicorn", "hypercorn"):
        with patch("sys.argv", ["prog", "--server", srv]):
            args = parse_args()
        assert args.server == srv  # noqa: S101


def test_parse_args_env_name() -> None:
    """--env sets the environment name."""
    with patch("sys.argv", ["prog", "--env", "staging"]):
        args = parse_args()

    assert args.env == "staging"  # noqa: S101


def test_parse_args_no_telemetry() -> None:
    """--no-telemetry disables telemetry."""
    with patch("sys.argv", ["prog", "--no-telemetry"]):
        args = parse_args()

    assert args.no_telemetry is True  # noqa: S101


def test_parse_args_otel_options() -> None:
    """OTel CLI options are parsed correctly."""
    with patch(
        "sys.argv",
        [
            "prog",
            "--otel-endpoint",
            "http://localhost:4318",
            "--otel-protocol",
            "grpc",
            "--otel-service-name",
            "my-service",
        ],
    ):
        args = parse_args()

    assert args.otel_endpoint == "http://localhost:4318"  # noqa: S101
    assert args.otel_protocol == "grpc"  # noqa: S101
    assert args.otel_service_name == "my-service"  # noqa: S101


def test_parse_args_invalid_framework() -> None:
    """Invalid --framework raises SystemExit."""
    with patch("sys.argv", ["prog", "--framework", "django"]):
        with pytest.raises(SystemExit):
            parse_args()


def test_parse_args_invalid_server() -> None:
    """Invalid --server raises SystemExit."""
    with patch("sys.argv", ["prog", "--server", "gunicorn"]):
        with pytest.raises(SystemExit):
            parse_args()
