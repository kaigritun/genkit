#!/usr/bin/env bash
# Copyright 2026 Google LLC
# SPDX-License-Identifier: Apache-2.0

# Setup script for the web-endpoints-hello sample
# =================================================
#
# Installs all development tools needed to run this sample:
#   - uv (Python package manager)
#   - just (command runner)
#   - podman (container runtime for Jaeger)
#   - genkit CLI (Genkit Developer UI)
#   - grpcurl + grpcui (gRPC testing tools)
#
# Usage:
#   ./setup.sh          # Install everything
#   ./setup.sh --check  # Check what's installed without installing
#
# After setup, run:
#   just dev            # Start app + Jaeger tracing

set -euo pipefail
cd "$(dirname "$0")"

# Colors
RED='\033[0;31m'
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
BLUE='\033[0;34m'
NC='\033[0m'

CHECK_ONLY=false
if [[ "${1:-}" == "--check" ]]; then
    CHECK_ONLY=true
fi

_is_installed() {
    command -v "$1" &>/dev/null
}

_install_brew_package() {
    local cmd="$1"
    local package="${2:-$1}"
    local cask="${3:-false}"

    if _is_installed "$cmd"; then
        echo -e "  ${GREEN}✓${NC} $cmd ($(command -v "$cmd"))"
        return 0
    fi

    if $CHECK_ONLY; then
        echo -e "  ${YELLOW}✗${NC} $cmd — not installed"
        return 1
    fi

    if ! _is_installed brew; then
        echo -e "  ${RED}✗${NC} $cmd — brew not available for auto-install"
        return 1
    fi

    echo -e "  ${BLUE}→${NC} Installing $package..."
    if [[ "$cask" == "true" ]]; then
        brew install --cask "$package"
    else
        brew install "$package"
    fi
    echo -e "  ${GREEN}✓${NC} $cmd installed"
}

_install_uv() {
    if _is_installed uv; then
        echo -e "  ${GREEN}✓${NC} uv ($(uv --version 2>/dev/null || echo 'installed'))"
        return 0
    fi

    if $CHECK_ONLY; then
        echo -e "  ${YELLOW}✗${NC} uv — not installed"
        return 1
    fi

    echo -e "  ${BLUE}→${NC} Installing uv..."
    curl -LsSf https://astral.sh/uv/install.sh | sh
    echo -e "  ${GREEN}✓${NC} uv installed"
}

_install_genkit() {
    if _is_installed genkit; then
        echo -e "  ${GREEN}✓${NC} genkit CLI ($(command -v genkit))"
        return 0
    fi

    if $CHECK_ONLY; then
        echo -e "  ${YELLOW}✗${NC} genkit CLI — not installed"
        return 1
    fi

    echo -e "  ${BLUE}→${NC} Installing genkit CLI..."
    if _is_installed npm; then
        npm install -g genkit-cli
    else
        echo -e "  ${YELLOW}!${NC} npm not found — install genkit CLI manually:"
        echo "       npm install -g genkit-cli"
        echo "       Or: curl -sL cli.genkit.dev | bash"
        return 1
    fi
    echo -e "  ${GREEN}✓${NC} genkit CLI installed"
}

# ── Main ──────────────────────────────────────────────────────────────

echo ""
echo -e "${BLUE}web-endpoints-hello — Development Setup${NC}"
echo "━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━"
echo ""

if $CHECK_ONLY; then
    echo "Checking installed tools..."
else
    echo "Installing development tools..."
fi
echo ""

all_ok=true

# 1. uv — Python package manager
_install_uv || all_ok=false

# 2. just — command runner
_install_brew_package just || all_ok=false

# 3. podman — container runtime (for Jaeger)
_install_brew_package podman || all_ok=false

# 4. genkit CLI — Developer UI
_install_genkit || all_ok=false

# 5. shellcheck — script linting (optional)
_install_brew_package shellcheck || true

# 6. grpcurl — gRPC CLI testing tool (optional)
_install_brew_package grpcurl || true

# 7. grpcui — gRPC web UI testing tool (optional)
_install_brew_package grpcui || true

echo ""

# Install Python dependencies
if ! $CHECK_ONLY; then
    echo -e "${BLUE}Installing Python dependencies...${NC}"
    uv sync
    echo -e "  ${GREEN}✓${NC} Python dependencies installed"
    echo ""
fi

# Copy .env if needed
if [[ ! -f local.env ]]; then
    if [[ -f local.env.example ]]; then
        cp local.env.example local.env
        echo -e "${YELLOW}Created local.env from local.env.example${NC}"
        echo "Edit local.env to set your GEMINI_API_KEY"
        echo ""
    fi
fi

if $all_ok; then
    echo -e "${GREEN}All tools installed!${NC}"
    echo ""
    echo "Next steps:"
    echo "  1. Set your API key:  export GEMINI_API_KEY=your-key"
    echo "  2. Start developing:  just dev"
    echo ""
else
    echo -e "${YELLOW}Some tools could not be installed.${NC}"
    echo "Install them manually and re-run ./setup.sh --check"
    echo ""
fi
