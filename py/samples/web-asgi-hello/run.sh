#!/usr/bin/env bash
# Copyright 2026 Google LLC
# SPDX-License-Identifier: Apache-2.0

# ASGI Integration Demo (FastAPI / Litestar / Quart)
# ===========================================
#
# Demonstrates integrating Genkit with ASGI web frameworks.
#
# Prerequisites:
#   - GEMINI_API_KEY environment variable set
#
# Usage:
#   ./run.sh                          # Start with FastAPI (default)
#   ./run.sh --framework litestar     # Start with Litestar
#   ./run.sh --framework quart        # Start with Quart
#   ./run.sh --server uvicorn         # Use uvicorn instead of granian
#   ./run.sh --help                   # Show this help message

set -euo pipefail
cd "$(dirname "$0")"

# shellcheck source=scripts/_common.sh
source "$(dirname "$0")/scripts/_common.sh"

print_help() {
    print_banner "ASGI Integration Demo" "⚡"
    echo "Usage: ./run.sh [options]"
    echo ""
    echo "Options:"
    echo "  --framework fastapi|litestar|quart  ASGI framework (default: fastapi)"
    echo "  --server granian|uvicorn      ASGI server (default: granian)"
    echo "  --port PORT                   Server port (default: 8080)"
    echo "  --env ENV                     Load .<ENV>.env file"
    echo "  --no-telemetry                Disable telemetry"
    echo "  --help                        Show this help message"
    echo ""
    echo "Environment Variables:"
    echo "  GEMINI_API_KEY    Required. Your Gemini API key"
    echo ""
    echo "Get an API key from: https://aistudio.google.com/apikey"
    print_help_footer
}

case "${1:-}" in
    --help|-h)
        print_help
        exit 0
        ;;
esac

print_banner "ASGI Integration Demo" "⚡"

check_env_var "GEMINI_API_KEY" "https://aistudio.google.com/apikey" || true

install_deps

# Auto-open Swagger UI once the server is ready.
(
    sleep 3
    echo -e "${GREEN}Opening Swagger UI...${NC}"
    open_browser_for_url "http://localhost:8080/docs"
) &

genkit_start_with_browser -- \
    uv tool run --from watchdog watchmedo auto-restart \
        -d src \
        -d ../../packages \
        -d ../../plugins \
        -p '*.py;*.prompt;*.json' \
        -R \
        -- uv run python -m src "$@"
