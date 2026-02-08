# web-endpoints-hello — Sample Guidelines

## Overview

This is a **self-contained, template-ready** Genkit endpoints sample. It
demonstrates all the ways to expose Genkit flows: REST (ASGI) and gRPC.
It can be copied out of the monorepo and used as a standalone project starter.

## Self-Contained Design

All scripts and dependencies are local — the sample does **not** reference
files outside its directory:

- `scripts/_common.sh` — Shared shell utilities (local copy)
- `scripts/jaeger.sh` — Jaeger container management (auto-installs podman)
- `scripts/generate_proto.sh` — Regenerate gRPC stubs from proto definition
- `setup.sh` — Installs all development tools (uv, just, podman, genkit CLI)
- `deploy_*.sh` — Platform-specific deployment scripts
- `run.sh` — Main entry point for running the app (REST + gRPC)

### Using as a Template

```bash
cp -r web-endpoints-hello my-project
cd my-project
./setup.sh             # Install tools + Python deps
just dev               # Start app + Jaeger
```

## Development Workflow

The dev workflow is designed to be seamless:

1. `./setup.sh` — One-time setup: installs uv, just, podman, genkit CLI
2. `just dev` — Auto-starts Jaeger (installs podman if needed), then the app
3. `just stop` — Kills all services (app, DevUI, Jaeger)

### Key Commands

| Command | What it does |
|---------|-------------|
| `just dev` | Start app + Jaeger (with tracing) |
| `just dev-litestar` | Same, with Litestar framework |
| `just dev-quart` | Same, with Quart framework |
| `just stop` | Stop all services |
| `just test` | Run pytest |
| `./run.sh` | Start app only (no Jaeger) |

## Architecture

```
src/
├── __init__.py         # Package docstring
├── app_init.py         # Genkit instance + cloud telemetry
├── config.py           # Settings via pydantic-settings + CLI args
├── flows.py            # Genkit flow definitions
├── generated/          # Protobuf + gRPC stubs (auto-generated)
├── grpc_server.py      # gRPC service implementation
├── main.py             # Entry point: create app → start servers (REST + gRPC)
├── server.py           # ASGI server helpers (granian/uvicorn/hypercorn)
├── telemetry.py        # OpenTelemetry setup + framework instrumentation
└── frameworks/
    ├── fastapi_app.py  # FastAPI adapter
    ├── litestar_app.py # Litestar adapter
    └── quart_app.py    # Quart adapter
protos/
└── genkit_sample.proto # gRPC service definition
```

## Frameworks & Servers

- **REST Frameworks**: FastAPI (default), Litestar, Quart — selected via `--framework`
- **ASGI Servers**: granian (default), uvicorn, hypercorn — selected via `--server`
- **gRPC Server**: runs in parallel on `:50051` (disable with `--no-grpc`)
- Each framework adapter in `src/frameworks/` provides a `create_app(ai)` factory

## Tracing

OpenTelemetry is a **required** dependency (not optional). `just dev` auto-starts
Jaeger and passes `--otel-endpoint http://localhost:4318` so every request
produces a trace visible at `http://localhost:16686`.

## Testing

Tests live in `tests/` and require `pythonpath = ["."]` in `pyproject.toml`
(already configured) so `from src.* import ...` works from any working directory.

```bash
just test               # Run all tests
uv run pytest tests/    # Same, without just
```

## Code Quality

`pyproject.toml` includes full linter and type checker configs — they work
both inside the monorepo and when the sample is copied out as a standalone
project:

| Tool | Purpose |
|------|---------|
| **Ruff** | Linting + formatting (isort, security, async, type annotations) |
| **ty** | Astral's type checker (strict, blocks on errors) |
| **Pyright** | Microsoft's type checker (basic mode) |
| **Pyrefly** | Meta's type checker (strict, warnings-as-errors) |

```bash
ruff check src/ tests/   # Lint
ruff format src/ tests/  # Format
ty check                 # Type check (ty)
pyright                  # Type check (pyright)
pyrefly check            # Type check (pyrefly)
```
