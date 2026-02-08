# web-endpoints-hello — Sample Guidelines

## Overview

This is a **self-contained, template-ready** Genkit endpoints sample. It
demonstrates all the ways to expose Genkit flows: REST (ASGI) and gRPC.
It can be copied out of the monorepo and used as a standalone project starter.

## Self-Contained Design

All scripts and dependencies are local — the sample does **not** reference
files outside its directory:

- `scripts/_common.sh` — Shared shell utilities (local copy)
- `scripts/jaeger.sh` — Jaeger container management (podman preferred, docker fallback)
- `scripts/generate_proto.sh` — Regenerate gRPC stubs from proto definition
- `setup.sh` — Installs all development tools (uv, just, podman/docker, genkit CLI)
- `Containerfile` — Distroless container image (multi-stage, nonroot)
- `deploy_*.sh` — Platform-specific deployment scripts
- `run.sh` — Main entry point for running the app (REST + gRPC)

### Using as a Template

```bash
cp -r web-endpoints-hello my-project
cd my-project
```

**Important:** Inside the monorepo, `genkit` and `genkit-plugin-*`
dependencies resolve to local workspace packages. After copying, edit
`pyproject.toml` to pin them to a release version so they install from
PyPI:

```toml
# Change from (no version):
"genkit",
"genkit-plugin-google-genai",

# To (pinned to release):
"genkit>=0.5.0",
"genkit-plugin-google-genai>=0.5.0",
```

Then install and run:

```bash
./setup.sh             # Install tools + Python deps
just dev               # Start app + Jaeger
```

## Development Workflow

The dev workflow is designed to be seamless:

1. `./setup.sh` — One-time setup: installs uv, just, podman/docker, genkit CLI
2. `just dev` — Auto-starts Jaeger (uses podman or docker), then the app
3. `just stop` — Kills all services (app, DevUI, Jaeger)

### Key Commands

| Command | What it does |
|---------|-------------|
| `just dev` | Start app + Jaeger (with tracing) |
| `just dev-litestar` | Same, with Litestar framework |
| `just dev-quart` | Same, with Quart framework |
| `just prod` | Multi-worker production server (gunicorn) |
| `just stop` | Stop all services |
| `just test` | Run pytest |
| `./run.sh` | Start app only (no Jaeger) |

## Architecture

```
src/
├── __init__.py          # Package docstring
├── app_init.py          # Genkit instance + cloud telemetry
├── asgi.py              # ASGI app factory for gunicorn (multi-worker)
├── cache.py             # TTL + LRU response cache for idempotent flows
├── circuit_breaker.py   # Circuit breaker for LLM API failure protection
├── config.py            # Settings via pydantic-settings + CLI args
├── connection.py        # Connection pool / keep-alive tuning
├── flows.py             # Genkit flow definitions (with cache + breaker)
├── generated/           # Protobuf + gRPC stubs (auto-generated)
├── grpc_server.py       # gRPC service + logging/rate-limit interceptors
├── logging.py           # Structured logging (Rich/JSON + structlog)
├── main.py              # Entry point: resilience → security → start servers
├── rate_limit.py        # Token-bucket rate limiting (ASGI + gRPC)
├── resilience.py        # Shared cache + circuit breaker singletons
├── schemas.py           # Pydantic models with Field constraints
├── security.py          # Security headers + body size + request ID middleware
├── sentry_init.py       # Optional Sentry error tracking
├── server.py            # ASGI server helpers (granian/uvicorn/hypercorn)
├── telemetry.py         # OpenTelemetry setup + framework instrumentation
└── frameworks/
    ├── fastapi_app.py   # FastAPI adapter
    ├── litestar_app.py  # Litestar adapter
    └── quart_app.py     # Quart adapter
gunicorn.conf.py         # Gunicorn config for multi-worker production
protos/
└── genkit_sample.proto  # gRPC service definition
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

## Performance & Resilience

- **Response cache** — In-memory TTL + LRU cache for idempotent flows (`src/cache.py`). Avoids redundant LLM calls. Configurable via `CACHE_TTL`, `CACHE_MAX_SIZE`, `CACHE_ENABLED`.
- **Circuit breaker** — Protects against cascading LLM API failures (`src/circuit_breaker.py`). States: CLOSED → OPEN → HALF_OPEN. Configurable via `CB_FAILURE_THRESHOLD`, `CB_RECOVERY_TIMEOUT`.
- **Connection tuning** — Keep-alive (75s) exceeds LB idle timeout (60s) to prevent 502s. LLM timeout (120s) prevents indefinite hangs. Pool sizes tuned via env vars.
- **Multi-worker** — `gunicorn.conf.py` + `src/asgi.py` for multi-process production deployments. `just prod` shortcut. Worker recycling prevents memory leaks.
- **Request ID** — `X-Request-ID` header on every request/response, bound to structlog context for log correlation (`src/security.py`).
- **JSON logging** — `LOG_FORMAT=json` for production log aggregators (`src/logging.py`).
- **Readiness probe** — Separate `/ready` endpoint for k8s readiness probes.

## Security

The sample includes comprehensive security hardening:

- **Security headers** — OWASP-recommended headers on every response (`src/security.py`)
- **CORS** — Configurable via `CORS_ALLOWED_ORIGINS` (default: `*`)
- **Rate limiting** — Token-bucket per client IP for REST and gRPC (`src/rate_limit.py`)
- **Body size limit** — 413 on oversized payloads (`MAX_BODY_SIZE`, default: 1 MB)
- **Input validation** — Pydantic `Field` constraints on all input models (`src/schemas.py`)
- **gRPC interceptors** — Logging + rate limiting + max message size (`src/grpc_server.py`)
- **Sentry** — Optional error tracking (`SENTRY_DSN`, `src/sentry_init.py`)
- **License checks** — `just licenses` validates dependency licenses
- **Vulnerability scanning** — `just audit` checks for known CVEs
- **Distroless container** — No shell, nonroot, minimal attack surface

All middleware is framework-agnostic (pure ASGI) and applied in `main.py`.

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
