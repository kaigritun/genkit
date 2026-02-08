# Genkit Endpoints Sample (REST + gRPC)

A kitchen-sink sample that shows **all the ways** to expose Genkit AI flows
as network endpoints:

- **REST** via ASGI frameworks —
  [FastAPI](https://fastapi.tiangolo.com/),
  [Litestar](https://docs.litestar.dev/), or
  [Quart](https://quart.palletsprojects.com/)
- **gRPC** via [grpcio](https://grpc.io/docs/languages/python/) with
  server reflection (compatible with
  [grpcui](https://github.com/fullstorydev/grpcui) and
  [grpcurl](https://github.com/fullstorydev/grpcurl))

Both servers run in parallel: REST on `:8080`, gRPC on `:50051`.

**This sample is designed to be self-contained and copyable as a template
for your own Genkit projects.**

## Genkit Features Demonstrated

| Feature | API | Where |
|---------|-----|-------|
| **Flows** | `@ai.flow()` | `tell_joke`, `translate_text`, `describe_image`, etc. |
| **Tools** | `@ai.tool()` | `get_current_time` — model-callable function |
| **Structured output** | `Output(schema=...)` | `/translate`, `/generate-character`, `/generate-code` |
| **Streaming (REST)** | `ai.generate_stream()` | `/tell-joke/stream` via SSE |
| **Streaming (flow)** | `flow.stream()` | `/tell-story/stream` via SSE |
| **Streaming (gRPC)** | server-side streaming | `TellStory` RPC → `stream StoryChunk` |
| **Multimodal input** | `Message` + `MediaPart` | `/describe-image` — image URL → text |
| **System prompts** | `system=` parameter | `/chat` — pirate captain persona |
| **Dotprompt** | `ai.prompt()` | `/review-code` — .prompt file with template + schema |
| **Traced steps** | `ai.run()` | `sanitize-input` sub-span inside `translate_text` |
| **ASGI server** | `--server` CLI | granian (default, Rust) or uvicorn + uvloop |
| **Framework choice** | `--framework` CLI | FastAPI (default), Litestar, or Quart |
| **gRPC server** | `grpc.aio` | All flows exposed as gRPC RPCs with reflection |

## Architecture

```
                        ┌──────────────┐
                   ┌───▶│   FastAPI    │───┐
┌──────────────┐   │    └──────────────┘   │
│  HTTP Client │───┤    ┌──────────────┐   │    ┌──────────────┐
│  (curl, etc.)│   └───▶│   Litestar   │───┼───▶│  Genkit Flow │
└──────────────┘        └──────────────┘   │    │  ai.generate │
                     --framework selects   │    └──────┬───────┘
                     one REST adapter      │           │
┌──────────────┐                           │    ┌──────┴───────┐
│  gRPC Client │───────────────────────────┘    │  Gemini API  │
│  (grpcurl,   │    gRPC server :50051          └──────────────┘
│   grpcui)    │    (reflection enabled)
└──────────────┘
                        ┌──────────────┐
                        │  Genkit DevUI│
                        │    :4000     │  (dev mode only)
                        └──────────────┘
```

Both REST and gRPC endpoints call the **same** Genkit flows, so traces,
metrics, and the DevUI work identically regardless of protocol.

## Module Structure

```
src/
├── __init__.py          — Package marker
├── __main__.py          — python -m src entry point
├── app_init.py          — Genkit singleton, platform telemetry
├── config.py            — Settings, env-file handling, CLI parsing
├── flows.py             — Genkit tools and flows
├── frameworks/
│   ├── __init__.py      — Framework adapter package
│   ├── fastapi_app.py   — FastAPI app factory + routes
│   ├── litestar_app.py  — Litestar app factory + routes
│   └── quart_app.py     — Quart app factory + routes
├── generated/           — Protobuf + gRPC stubs (auto-generated)
│   ├── genkit_sample_pb2.py
│   └── genkit_sample_pb2_grpc.py
├── grpc_server.py       — gRPC service implementation
├── logging.py           — Structured logging (Rich + structlog)
├── main.py              — CLI entry point
├── schemas.py           — Pydantic input/output models
├── server.py            — ASGI server helpers (uvicorn / granian)
└── telemetry.py         — OpenTelemetry OTLP instrumentation
protos/
└── genkit_sample.proto  — gRPC service definition
```

## REST Endpoints (`:8080`)

| Method | Path | Description |
|--------|------|-------------|
| `POST` | `/tell-joke` | Non-streaming joke — returns full JSON |
| `POST` | `/tell-joke/stream` | SSE streaming via `ai.generate_stream()` |
| `POST` | `/tell-story/stream` | SSE streaming via `flow.stream()` |
| `POST` | `/translate` | Structured translation with tool use |
| `POST` | `/describe-image` | Multimodal — describe an image from URL |
| `POST` | `/generate-character` | Structured RPG character generation |
| `POST` | `/generate-code` | Generate code from a description (structured output) |
| `POST` | `/review-code` | Code review via Dotprompt (.prompt file) |
| `POST` | `/chat` | Pirate captain persona (system prompt) |
| `GET`  | `/health` | Health check |
| `GET`  | `/docs` | Swagger UI (FastAPI), Schema (Litestar), or N/A (Quart) |

## gRPC Endpoints (`:50051`)

Every gRPC RPC calls the same Genkit flow as the REST endpoint above.
The service is defined in `protos/genkit_sample.proto`.

| RPC | Type | Description |
|-----|------|-------------|
| `Health` | Unary | Health check |
| `TellJoke` | Unary | Generate a joke |
| `TranslateText` | Unary | Structured translation with tool use |
| `DescribeImage` | Unary | Multimodal — describe an image from URL |
| `GenerateCharacter` | Unary | Structured RPG character generation |
| `PirateChat` | Unary | Pirate captain persona (system prompt) |
| `TellStory` | Server streaming | Stream a story chunk-by-chunk |
| `GenerateCode` | Unary | Generate code (structured output) |
| `ReviewCode` | Unary | Code review via Dotprompt |

gRPC reflection is enabled, so `grpcui` and `grpcurl` can discover
methods without a `.proto` file.

## Setup

### Prerequisites

The `./setup.sh` script auto-detects your OS and installs all tools:

```bash
./setup.sh           # Install everything
./setup.sh --check   # Just check what's installed
```

| Tool | macOS | Debian / Ubuntu | Fedora |
|------|-------|-----------------|--------|
| **uv** | curl installer | curl installer | curl installer |
| **just** | `brew install just` | `apt install just` (24.04+) or official installer | `dnf install just` (39+) or official installer |
| **podman** | `brew install podman` | `apt install podman` | `dnf install podman` |
| **genkit CLI** | `npm install -g genkit-cli` | `npm install -g genkit-cli` | `npm install -g genkit-cli` |
| **grpcurl** | `brew install grpcurl` | `go install .../grpcurl@latest` or prebuilt binary | `go install .../grpcurl@latest` or prebuilt binary |
| **grpcui** | `brew install grpcui` | `go install .../grpcui@latest` | `go install .../grpcui@latest` |
| **shellcheck** | `brew install shellcheck` | `apt install shellcheck` | `dnf install ShellCheck` |

### Get a Gemini API Key

1. Visit [Google AI Studio](https://aistudio.google.com/apikey)
2. Create an API key

```bash
export GEMINI_API_KEY=<your-api-key>
```

### Per-Environment Secrets (optional)

For local dev / staging / prod separation, use
[dotenvx](https://dotenvx.com/) or a `.env` file:

```bash
# .local.env (git-ignored, local development)
GEMINI_API_KEY=AIza...

# .staging.env
GEMINI_API_KEY=AIza_staging_key...

# .production.env
GEMINI_API_KEY=AIza_prod_key...
```

```bash
# Load a specific environment
dotenvx run -f .staging.env -- ./run.sh
```

For deployed environments, use the platform's native secrets instead
(see [Secrets Management](#secrets-management) below).

## Run Locally (Dev Mode)

```bash
./run.sh                            # FastAPI + granian + gRPC (default)
./run.sh --framework litestar       # Litestar + granian + gRPC
./run.sh --framework quart          # Quart + granian + gRPC
./run.sh --server uvicorn           # FastAPI + uvicorn + gRPC
./run.sh --server hypercorn         # FastAPI + hypercorn + gRPC
./run.sh --no-grpc                  # REST only, no gRPC server
./run.sh --grpc-port 50052          # Custom gRPC port
```

This starts:
- **REST API** (via granian) on `http://localhost:8080` — your ASGI server
- **gRPC server** on `localhost:50051` — reflection enabled for grpcui/grpcurl
- **Genkit DevUI** on `http://localhost:4000` — flow debugging
- **Swagger UI** auto-opens in your browser at `http://localhost:8080/docs`

### CLI Options

```
python -m src [OPTIONS]
```

| Option | Default | Description |
|--------|---------|-------------|
| `--framework {fastapi,litestar,quart}` | `fastapi` | ASGI framework to use |
| `--server {granian,uvicorn,hypercorn}` | `granian` | ASGI server to use |
| `--env ENV` | *(none)* | Load `.<ENV>.env` on top of `.env` (e.g. `--env staging`) |
| `--port PORT` | `$PORT` or `8080` | REST API port |
| `--grpc-port PORT` | `$GRPC_PORT` or `50051` | gRPC server port |
| `--no-grpc` | *(off)* | Disable the gRPC server (REST only) |
| `--no-telemetry` | *(off)* | Disable all telemetry export |
| `--otel-endpoint URL` | *(none)* | OpenTelemetry collector endpoint |
| `--otel-protocol` | `http/protobuf` | OTLP export protocol |
| `--otel-service-name` | `genkit-endpoints-hello` | Service name in traces |

**Configuration priority** (highest wins):

1. CLI arguments (`--port`, `--server`, `--framework`)
2. Environment variables (`export GEMINI_API_KEY=...`)
3. `.<env>.env` file (via `--env`)
4. `.env` file (shared defaults)
5. Settings defaults

**Examples:**

```bash
# Default: FastAPI + granian on port 8080, load .env
python -m src

# Litestar with staging config (.env + .staging.env)
python -m src --framework litestar --env staging

# Production with uvicorn on custom port
python -m src --env production --server uvicorn --port 9090
```

### Server Comparison

| Server | Language | Event Loop | HTTP/2 | WebSocket | Best For |
|--------|----------|-----------|--------|-----------|----------|
| **granian** (default) | Rust | tokio (built-in) | ✅ | ✅ | Production throughput — fastest in benchmarks |
| **uvicorn** | Python | uvloop (libuv) | ❌ | ✅ | Ecosystem compatibility — most popular |
| **hypercorn** | Python | anyio (asyncio/trio) | ✅ | ✅ | Quart users, HTTP/2 — same author as Quart |
| **daphne** *(not included)* | Python | Twisted | ✅ | ✅ | Django Channels only |

### Framework Comparison

| Feature | **FastAPI** (default) | **Litestar** | **Quart** |
|---------|----------------------|-------------|-----------|
| **API style** | Decorator + type hints | Decorator + type hints | Flask-style decorators |
| **Auto API docs** | ✅ Swagger UI + ReDoc | ✅ Built-in schema UI | ❌ Manual (Flask-like) |
| **Pydantic models** | ✅ Native (v1 + v2) | ✅ Native (v2 + attrs + msgspec) | ⚠️ Manual `.model_dump()` |
| **SSE streaming** | ✅ `StreamingResponse` | ✅ `Stream` | ✅ `Response` generator |
| **Dependency injection** | ✅ `Depends()` | ✅ Built-in DI container | ❌ Manual / Flask extensions |
| **Middleware** | ✅ Starlette-based | ✅ Own middleware stack | ✅ Flask-style `before_request` |
| **OpenTelemetry** | ✅ `opentelemetry-instrumentation-fastapi` | ✅ Built-in `litestar.contrib.opentelemetry` | ✅ Generic ASGI middleware |
| **WebSocket** | ✅ Native | ✅ Native | ✅ Native |
| **Ecosystem** | ⭐⭐⭐⭐⭐ Largest | ⭐⭐⭐ Growing | ⭐⭐⭐ Flask ecosystem |
| **Best for** | New async projects | Performance-critical APIs | **Migrating from Flask** |
| **Django** *(not included)* | — | — | — |

> **Why not Django?** Django supports ASGI since 3.0+, but it's a full-stack
> framework (ORM, admin, settings module, etc.) with a fundamentally different
> project structure. Django users should integrate Genkit into their existing
> Django project rather than starting from this template.

## Production Mode

In production, set `GENKIT_ENV` to anything other than `dev` (or leave it
unset — it defaults to production). This disables the Genkit DevUI
reflection server entirely:

```bash
# Production: only the ASGI app runs, no DevUI on :4000
GENKIT_ENV=prod python -m src

# In Docker/Cloud Run/etc., GENKIT_ENV is not set → production by default
python -m src
```

| Mode | `GENKIT_ENV` | Servers |
|------|-------------|----------|
| Development | `dev` | REST `:8080` + gRPC `:50051` + DevUI `:4000` |
| Production | unset / any other value | REST `:8080` + gRPC `:50051` |

## Test the API

### Non-streaming joke

```bash
# Default name ("Mittens")
curl -X POST http://localhost:8080/tell-joke \
  -H "Content-Type: application/json" \
  -d '{}'

# Custom name
curl -X POST http://localhost:8080/tell-joke \
  -H "Content-Type: application/json" \
  -d '{"name": "Banana"}'

# With authorization context
curl -X POST http://localhost:8080/tell-joke \
  -H "Content-Type: application/json" \
  -H "Authorization: Alice" \
  -d '{"name": "Waffles"}'
```

### Streaming joke (SSE)

> **Important:** The `-N` flag disables curl's output buffering. Without it,
> curl will buffer the entire response and dump it all at once, making it
> look like streaming isn't working.

```bash
curl -N -X POST http://localhost:8080/tell-joke/stream \
  -H "Content-Type: application/json" \
  -d '{"name": "Python"}'
```

You should see tokens arrive one-by-one:
```
data: {"chunk": "Why"}
data: {"chunk": " did"}
data: {"chunk": " Python"}
...
data: {"done": true, "joke": "Why did Python..."}
```

### Streaming story via `flow.stream()` (SSE)

This endpoint demonstrates the *idiomatic* Genkit approach: the flow itself
calls `ctx.send_chunk()`, and the HTTP handler uses `flow.stream()` to
consume chunks. Compare with the joke stream above, which uses
`ai.generate_stream()` directly in the handler.

```bash
curl -N -X POST http://localhost:8080/tell-story/stream \
  -H "Content-Type: application/json" \
  -d '{"topic": "a robot learning to paint"}'
```

### Structured translation (with tool use)

```bash
curl -X POST http://localhost:8080/translate \
  -H "Content-Type: application/json" \
  -d '{"text": "Hello, how are you?", "target_language": "Japanese"}'
```

Returns structured JSON:
```json
{
  "original_text": "Hello, how are you?",
  "translated_text": "こんにちは、お元気ですか？",
  "target_language": "Japanese",
  "confidence": "high"
}
```

### Describe an image (multimodal)

```bash
curl -X POST http://localhost:8080/describe-image \
  -H "Content-Type: application/json" \
  -d '{"image_url": "https://upload.wikimedia.org/wikipedia/commons/4/47/PNG_transparency_demonstration_1.png"}'
```

### Generate an RPG character (structured output)

```bash
curl -X POST http://localhost:8080/generate-character \
  -H "Content-Type: application/json" \
  -d '{"name": "Luna"}'
```

### Chat with a pirate captain (system prompt)

```bash
curl -X POST http://localhost:8080/chat \
  -H "Content-Type: application/json" \
  -d '{"question": "What is the best programming language?"}'
```

### Generate code

```bash
curl -X POST http://localhost:8080/generate-code \
  -H "Content-Type: application/json" \
  -d '{"description": "a function that reverses a linked list", "language": "python"}'
```

### Review code (Dotprompt)

This endpoint uses a `.prompt` file for the template, model config, and output
schema — no prompt engineering in Python code:

```bash
curl -X POST http://localhost:8080/review-code \
  -H "Content-Type: application/json" \
  -d '{"code": "def add(a, b):\n    return a + b", "language": "python"}'
```

### Health check

```bash
curl http://localhost:8080/health
```

### Run REST tests

With the server running, exercise all REST endpoints at once:

```bash
./test_endpoints.sh
```

Test against a deployed instance:

```bash
BASE_URL=https://my-app.run.app ./test_endpoints.sh
```

### Test gRPC endpoints

Install `grpcurl` and `grpcui`:

```bash
# macOS
brew install grpcurl grpcui

# Linux (via Go)
go install github.com/fullstorydev/grpcurl/cmd/grpcurl@latest
go install github.com/fullstorydev/grpcui/cmd/grpcui@latest

# Or run setup.sh to auto-install everything
./setup.sh
```

**Interactive web UI** (like Swagger UI, but for gRPC):

```bash
grpcui -plaintext localhost:50051
```

**CLI testing** with `grpcurl`:

```bash
# List services
grpcurl -plaintext localhost:50051 list

# Describe the service
grpcurl -plaintext localhost:50051 describe genkit.sample.v1.GenkitService

# Call a unary RPC
grpcurl -plaintext -d '{"name": "Waffles"}' \
  localhost:50051 genkit.sample.v1.GenkitService/TellJoke

# Server-streaming RPC
grpcurl -plaintext -d '{"topic": "a robot learning to paint"}' \
  localhost:50051 genkit.sample.v1.GenkitService/TellStory
```

**Run all gRPC tests** (automated):

```bash
./test_grpc_endpoints.sh
```

**Run both REST + gRPC tests:**

```bash
just test-all
```

## Deploy

Each platform has a ready-to-use deployment script. All require
`GEMINI_API_KEY` to be set in your environment.

A [`justfile`](https://github.com/casey/just) is included for convenience.
Run `just` to see all available commands:

```
just                        # Show all commands
just dev                    # Start app + Jaeger (auto-installs podman)
just dev-litestar           # Same, with Litestar framework
just dev-quart              # Same, with Quart framework
just stop                   # Stop everything (app, gRPC, DevUI, Jaeger)
just test                   # Run pytest (unit + telemetry)
just test-endpoints         # REST integration tests
just test-grpc-endpoints    # gRPC integration tests
just test-all               # Both REST + gRPC tests
just proto                  # Regenerate gRPC stubs from .proto
just grpcui                 # Open grpcui web UI
just grpc-list              # List gRPC services via reflection
just deploy-cloudrun        # Deploy to Cloud Run
just deploy-appengine       # Deploy to App Engine
just deploy-firebase        # Deploy via Firebase Hosting + Cloud Run
just deploy-flyio           # Deploy to Fly.io
just deploy-aws             # Deploy to AWS App Runner
just deploy-azure           # Deploy to Azure Container Apps
just lint                   # Shellcheck all scripts
just fmt                    # Format Python code
just clean                  # Remove build artifacts
```

### Container (podman or docker)

```bash
# Build the image (podman preferred; replace with `docker` if needed)
podman build -t genkit-endpoints .

# Run locally (expose both REST and gRPC ports)
podman run -p 8080:8080 -p 50051:50051 -e GEMINI_API_KEY=$GEMINI_API_KEY genkit-endpoints

# Push to a registry (e.g. Google Artifact Registry)
podman tag genkit-endpoints us-docker.pkg.dev/PROJECT/REPO/genkit-endpoints
podman push us-docker.pkg.dev/PROJECT/REPO/genkit-endpoints
```

### Google Cloud Run

Cloud Run is the **recommended** deployment target. It supports containers,
auto-scales to zero, and sets `PORT` automatically.

```bash
./deploy_cloudrun.sh                          # Interactive project
./deploy_cloudrun.sh --project=my-project     # Explicit project
./deploy_cloudrun.sh --region=europe-west1    # Non-default region
```

Or manually:

```bash
gcloud run deploy genkit-asgi \
  --source . \
  --region us-central1 \
  --set-env-vars GEMINI_API_KEY=$GEMINI_API_KEY \
  --allow-unauthenticated
```

### Google App Engine (Flex)

Uses the `app.yaml` in this directory:

```bash
./deploy_appengine.sh                        # Interactive project
./deploy_appengine.sh --project=my-project   # Explicit project
```

### Firebase Hosting + Cloud Run

Deploys to Cloud Run, then sets up Firebase Hosting to proxy all traffic
to the Cloud Run service. This is the recommended workaround since
`firebase-functions-python` does not yet support `onCallGenkit`.

```bash
./deploy_firebase_hosting.sh --project=my-project
./deploy_firebase_hosting.sh --project=my-project --region=europe-west1
```

> **Note:** Firebase Cloud Functions for Python (via `firebase-functions`)
> does not yet have a Genkit integration equivalent to the JS SDK's
> `onCallGenkit`. The Python SDK is Flask-based (sync) with no async
> roadmap yet ([issue #135](https://github.com/firebase/firebase-functions-python/issues/135)).

### Fly.io

Fly.io provides global edge deployment with auto-scaling:

```bash
./deploy_flyio.sh                          # Default app name + region
./deploy_flyio.sh --app=my-genkit-app      # Custom app name
./deploy_flyio.sh --region=lhr             # Deploy to London
```

The script generates a `fly.toml` on first run and sets `GEMINI_API_KEY`
as a Fly.io secret (not stored in config files).

### AWS App Runner

App Runner deploys containers directly from Amazon ECR with auto-scaling:

```bash
./deploy_aws.sh                              # Interactive setup
./deploy_aws.sh --region=us-east-1           # Explicit region
./deploy_aws.sh --service=my-genkit-app      # Custom service name
```

The script auto-detects and installs the AWS CLI, creates an ECR repository,
builds and pushes the container, and creates or updates the App Runner service.

### Azure Container Apps

Container Apps provide serverless containers on Azure with scale-to-zero:

```bash
./deploy_azure.sh                                  # Interactive setup
./deploy_azure.sh --resource-group=my-rg            # Explicit resource group
./deploy_azure.sh --location=westeurope             # Non-default location
./deploy_azure.sh --app=my-genkit-app               # Custom app name
```

The script auto-detects and installs the Azure CLI, creates a resource group
and ACR, builds the container via ACR Build, and creates or updates the
Container App.

### Secrets Management

Each platform has its own way to provide `GEMINI_API_KEY` securely:

| Platform | Quick start | Production recommendation |
|----------|------------|-----------------------------|
| **Local dev** | `export GEMINI_API_KEY=...` | Use [dotenvx](https://dotenvx.com/) with `.local.env` |
| **Docker** | `docker run -e GEMINI_API_KEY=... ` | Mount from vault / CI secret |
| **Cloud Run** | `--set-env-vars GEMINI_API_KEY=...` | [Secret Manager](https://cloud.google.com/run/docs/configuring/services/secrets) |
| **App Engine Flex** | `env_variables` in `app.yaml` | [Secret Manager](https://cloud.google.com/appengine/docs/flexible/reference/app-yaml#secrets) |
| **Firebase + Cloud Run** | Same as Cloud Run | Same as Cloud Run |
| **Fly.io** | `flyctl secrets set GEMINI_API_KEY=...` | Fly.io secrets (already encrypted) |
| **AWS App Runner** | `--set-env-vars GEMINI_API_KEY=...` | [Systems Manager Parameter Store](https://docs.aws.amazon.com/apprunner/latest/dg/manage-configure.html) |
| **Azure Container Apps** | `--env-vars GEMINI_API_KEY=...` | [Key Vault](https://learn.microsoft.com/azure/container-apps/manage-secrets) |

**Cloud Run with Secret Manager** (recommended for production):

```bash
# 1. Create the secret
echo -n "$GEMINI_API_KEY" | gcloud secrets create gemini-api-key --data-file=-

# 2. Deploy with the secret mounted as an env var
gcloud run deploy genkit-asgi \
  --source . \
  --set-secrets GEMINI_API_KEY=gemini-api-key:latest \
  --allow-unauthenticated
```

> **Tip:** The deploy scripts use plaintext env vars for quick demos.
> For production, always use your platform's native secrets manager.

## Telemetry

The app auto-detects the cloud platform at startup and enables the
appropriate telemetry plugin. All three frameworks (FastAPI, Litestar,
Quart) are instrumented via OpenTelemetry:

| Cloud | Detection env var | Plugin | Data sent to |
|-------|------------------|--------|--------------||
| **GCP** (Cloud Run, GCE, GKE) | `K_SERVICE`, `GOOGLE_CLOUD_PROJECT` | `genkit-plugin-google-cloud` | Cloud Trace + Monitoring |
| **AWS** (App Runner, ECS) | `AWS_EXECUTION_ENV`, `ECS_CONTAINER_METADATA_URI` | `genkit-plugin-amazon-bedrock` | AWS X-Ray |
| **Azure** (Container Apps, App Service) | `CONTAINER_APP_NAME`, `WEBSITE_SITE_NAME` | `genkit-plugin-microsoft-foundry` | Application Insights |
| **Generic OTLP** | `OTEL_EXPORTER_OTLP_ENDPOINT` | `genkit-plugin-observability` | Any OTLP collector |
| **Local dev** | (none of the above) | (none) | Nothing |

### Installing Telemetry Plugins

```bash
# GCP telemetry
pip install "web-endpoints-hello[gcp]"

# AWS telemetry
pip install "web-endpoints-hello[aws]"

# Azure telemetry
pip install "web-endpoints-hello[azure]"

# Generic OTLP (Honeycomb, Datadog, Jaeger, etc.)
pip install "web-endpoints-hello[observability]"
```

### Local Tracing with Jaeger

`just dev` **automatically starts Jaeger** for local trace visualization.
If podman isn't installed, it will be installed via Homebrew (macOS) or
your system package manager (Linux). The podman machine is initialized
and started automatically on macOS.

```bash
just dev                    # installs podman → starts Jaeger → starts app
```

After startup:
- **App** → `http://localhost:8080`
- **Jaeger UI** → `http://localhost:16686` (traces appear here)
- **Genkit DevUI** → `http://localhost:4000`

**Stop everything** (app, DevUI, Jaeger):
```bash
just stop
```

If you want to run **without tracing**, use `./run.sh` directly:
```bash
./run.sh                    # app only, no Jaeger
```

**Manual Jaeger management:**
```bash
just jaeger-start     # Start Jaeger container
just jaeger-stop      # Stop Jaeger container
just jaeger-status    # Show Jaeger ports and status
just jaeger-open      # Open Jaeger UI in browser
just jaeger-logs      # Tail Jaeger container logs
```

### Disabling Telemetry

Telemetry can be disabled entirely via either:

```bash
# Environment variable
export GENKIT_TELEMETRY_DISABLED=1
python -m src

# CLI flag
python -m src --no-telemetry

# Via run.sh
./run.sh --no-telemetry
```

## Using as a Template

This sample is designed to be self-contained. To use it as a starting point:

```bash
# Copy the sample
cp -r web-endpoints-hello my-project
cd my-project

# Update pyproject.toml with your project name
# Update the Genkit flows in src/flows.py
# Update schemas in src/schemas.py
# Update routes in src/frameworks/fastapi_app.py or litestar_app.py
# Update protos/genkit_sample.proto and regenerate stubs:
#   ./scripts/generate_proto.sh

# Install dependencies and run
uv sync
./run.sh
```

All dependencies are declared in `pyproject.toml` — no external imports
from the genkit repo are required.

## How It Works

1. **Define tools** — `@ai.tool()` registers `get_current_time` so the model
   can call it during generation. Tools are the primary way to give models
   access to real-world data.

2. **Define flows** — `@ai.flow()` registers flows with the Genkit runtime
   (visible in DevUI, traced, replayable).

3. **Structured output** — `Output(schema=TranslationResult)` tells Gemini to
   return JSON matching the Pydantic model. No manual parsing needed.

4. **Traced steps** — `ai.run('sanitize-input', ...)` creates a sub-span
   visible in the DevUI trace viewer, making complex flows auditable.

5. **Multimodal input** — `Message` with `MediaPart` sends both text and
   images to Gemini in a single request (see `/describe-image`).

6. **System prompts** — `system=` sets the model's persona before generation
   (see `/chat` with the pirate captain).

7. **Streaming with anti-buffering** — `ai.generate_stream()` returns an
   async iterator + future. Each chunk is forwarded as an SSE event.
   Three response headers prevent buffering:

   | Header | Why |
   |--------|-----|
   | `Cache-Control: no-cache` | Prevents browser/CDN caching |
   | `Connection: keep-alive` | Keeps the HTTP connection open for SSE |
   | `X-Accel-Buffering: no` | Disables nginx proxy buffering |

8. **Framework selection** — `--framework` selects FastAPI or Litestar.
   Both frameworks use the same Genkit flows and schemas — only the HTTP
   adapter layer differs. This is done via a `create_app(ai)` factory
   pattern in `src/frameworks/`.

9. **ASGI server selection** — `--server` selects granian (default, Rust)
   or uvicorn + uvloop. Both serve any ASGI application.

10. **Cloud-ready** — The app reads `PORT` from the environment (default
    8080), making it compatible with Cloud Run, App Engine, and any
    Docker-based platform.

11. **gRPC server** — A parallel `grpc.aio` server exposes the same flows
    as gRPC RPCs (defined in `protos/genkit_sample.proto`). Each RPC
    method in `src/grpc_server.py` converts the protobuf request to
    a Pydantic model, calls the flow, and converts the result back.
    Server-side streaming (`TellStory`) yields `StoryChunk` messages
    as the flow streams chunks via `ctx.send_chunk()`.

12. **gRPC reflection** — The server registers with the gRPC reflection
    service, so tools like `grpcui` (web UI) and `grpcurl` (CLI) can
    discover and test all RPCs without needing the `.proto` file.

The key insight is that Genkit flows are just async functions — you can
`await` them from any framework, whether ASGI or gRPC. The framework
adapter pattern (`src/frameworks/`) and `src/grpc_server.py` are thin
wrappers around the same flow functions in `src/flows.py`.
