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

# Multi-stage Dockerfile for deploying the Genkit endpoints sample (REST + gRPC).
#
# Usage (podman preferred, docker also works):
#   podman build -t genkit-endpoints .
#   podman run -p 8080:8080 -p 50051:50051 -e GEMINI_API_KEY=<key> genkit-endpoints
#
# The app listens on $PORT (default 8080), which is the convention for
# Cloud Run, App Engine Flex, and other PaaS platforms.

FROM python:3.12-slim AS base

# Prevent Python from writing .pyc files and enable unbuffered stdout/stderr
# so that logs appear immediately in Cloud Logging / docker logs.
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1

WORKDIR /app

FROM base AS builder

# Install uv for fast dependency resolution.
COPY --from=ghcr.io/astral-sh/uv:latest /uv /usr/local/bin/uv

# Copy only dependency files first for better layer caching.
COPY pyproject.toml ./

# Install dependencies into a virtual environment.
RUN uv venv /app/.venv && \
    uv pip install --python /app/.venv/bin/python -r pyproject.toml

FROM base AS runtime

# Copy the virtual environment from the builder stage.
COPY --from=builder /app/.venv /app/.venv

# Add the venv to PATH so `python` resolves to the venv's Python.
ENV PATH="/app/.venv/bin:$PATH"

# Copy application code, prompt files, and proto definitions.
COPY src/ ./src/
COPY prompts/ ./prompts/
COPY protos/ ./protos/

# Cloud Run / App Engine set PORT; default to 8080.
ENV PORT=8080
ENV GRPC_PORT=50051

EXPOSE 8080 50051

# Run the application. Defaults to granian; use --server uvicorn for uvicorn.
CMD ["python", "src/main.py"]
