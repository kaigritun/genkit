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

"""OpenTelemetry instrumentation setup.

Configures OTLP trace export and instruments the ASGI app so that
every incoming HTTP request creates a trace span.  Supports both
FastAPI (via ``opentelemetry-instrumentation-fastapi``) and Litestar
(via ``litestar.contrib.opentelemetry``).

The resulting traces flow:
  HTTP request → ASGI middleware → Genkit flow → model call.
"""

from typing import Any

import structlog

logger = structlog.get_logger(__name__)


def _create_provider(
    endpoint: str,
    protocol: str,
    service_name: str,
) -> Any:
    """Create and register a TracerProvider with an OTLP exporter.

    Returns:
        The configured ``TracerProvider``, or ``None`` if dependencies
        are missing.
    """
    try:
        from opentelemetry import trace  # noqa: PLC0415
        from opentelemetry.exporter.otlp.proto.http.trace_exporter import (  # noqa: PLC0415
            OTLPSpanExporter as HTTPSpanExporter,
        )
        from opentelemetry.sdk.resources import SERVICE_NAME, Resource  # noqa: PLC0415
        from opentelemetry.sdk.trace import TracerProvider  # noqa: PLC0415
        from opentelemetry.sdk.trace.export import BatchSpanProcessor  # noqa: PLC0415
    except ImportError:
        logger.warning(
            'OpenTelemetry packages not installed. Install with:\n'
            '  pip install opentelemetry-api opentelemetry-sdk '
            'opentelemetry-exporter-otlp-proto-http'
        )
        return None

    resource = Resource(attributes={SERVICE_NAME: service_name})
    provider = TracerProvider(resource=resource)

    if protocol == 'grpc':
        try:
            from opentelemetry.exporter.otlp.proto.grpc.trace_exporter import (  # noqa: PLC0415
                OTLPSpanExporter as GRPCSpanExporter,
            )

            exporter = GRPCSpanExporter(endpoint=endpoint)
        except ImportError:
            logger.warning(
                'gRPC OTLP exporter not installed, falling back to HTTP. '
                'Install with: pip install opentelemetry-exporter-otlp-proto-grpc'
            )
            exporter = HTTPSpanExporter(endpoint=f'{endpoint}/v1/traces')
    else:
        exporter = HTTPSpanExporter(endpoint=f'{endpoint}/v1/traces')

    provider.add_span_processor(BatchSpanProcessor(exporter))
    trace.set_tracer_provider(provider)
    return provider


def _instrument_fastapi(app: Any) -> bool:
    """Instrument a FastAPI app with OpenTelemetry.

    Returns:
        ``True`` if instrumentation succeeded.
    """
    try:
        from opentelemetry.instrumentation.fastapi import FastAPIInstrumentor  # noqa: PLC0415

        FastAPIInstrumentor.instrument_app(app)
        return True
    except ImportError:
        logger.warning(
            'FastAPI OTel instrumentation not installed. Install with:\n'
            '  pip install opentelemetry-instrumentation-fastapi'
        )
        return False


def _instrument_litestar(app: Any) -> bool:
    """Instrument a Litestar app with OpenTelemetry.

    Litestar has built-in OTel support via its middleware. Since the app
    is already created, we add the ASGI middleware directly.

    Returns:
        ``True`` if instrumentation succeeded.
    """
    try:
        from opentelemetry.instrumentation.asgi import OpenTelemetryMiddleware  # noqa: PLC0415

        app.asgi_handler = OpenTelemetryMiddleware(app.asgi_handler)
        return True
    except ImportError:
        logger.warning(
            'ASGI OTel instrumentation not installed. Install with:\n'
            '  pip install opentelemetry-instrumentation-asgi'
        )
        return False


def setup_otel_instrumentation(
    app: Any,
    endpoint: str,
    protocol: str,
    service_name: str,
) -> None:
    """Configure OpenTelemetry tracing with OTLP export.

    Detects the framework type (FastAPI or Litestar) and applies the
    appropriate instrumentation so every incoming request creates a
    trace span.

    Args:
        app: The ASGI application to instrument.
        endpoint: OTLP collector endpoint (e.g. ``http://localhost:4318``).
        protocol: Export protocol — ``'grpc'`` or ``'http/protobuf'``.
        service_name: Service name that appears in traces.
    """
    provider = _create_provider(endpoint, protocol, service_name)
    if provider is None:
        return

    # Detect framework and apply appropriate instrumentation.
    app_type = type(app).__name__
    instrumented = False

    if app_type == 'FastAPI':
        instrumented = _instrument_fastapi(app)
    elif app_type == 'Litestar':
        instrumented = _instrument_litestar(app)
    else:
        logger.warning('Unknown ASGI framework, skipping instrumentation', app_type=app_type)

    if instrumented:
        logger.info(
            'OpenTelemetry tracing enabled',
            endpoint=endpoint,
            protocol=protocol,
            service_name=service_name,
            framework=app_type,
        )
