# FastAPI + Genkit Integration Sample

This sample demonstrates how to serve Genkit AI flows via
[FastAPI](https://fastapi.tiangolo.com/), exercising several core Genkit
capabilities in a real web-server context.

## Genkit Features Demonstrated

| Feature | API | Where |
|---------|-----|-------|
| **Flows** | `@ai.flow()` | `tell_joke`, `translate_text`, `describe_image`, etc. |
| **Tools** | `@ai.tool()` | `get_current_time` — model-callable function |
| **Structured output** | `Output(schema=...)` | `/translate`, `/generate-character`, `/generate-code` |
| **Streaming (raw)** | `ai.generate_stream()` | `/tell-joke/stream` via SSE |
| **Streaming (flow)** | `flow.stream()` | `/tell-story/stream` via SSE |
| **Multimodal input** | `Message` + `MediaPart` | `/describe-image` — image URL → text |
| **System prompts** | `system=` parameter | `/chat` — pirate captain persona |
| **Dotprompt** | `ai.prompt()` | `/review-code` — .prompt file with template + schema |
| **Traced steps** | `ai.run()` | `sanitize-input` sub-span inside `translate_text` |
| **ASGI server** | `--server` CLI | granian (default, Rust) or uvicorn + uvloop |

## Architecture

```
┌──────────────┐         ┌──────────────┐         ┌──────────────┐
│  HTTP Client │───POST─▶│   FastAPI    │────────▶│  Genkit Flow │
│  (curl, etc.)│         │    :8080     │         │  ai.generate │
└──────────────┘         └──────┬───────┘         └──────┬───────┘
                                │                        │
                                │  prompts/ auto-loaded  ▼
                                │                 ┌──────────────┐
                                │                 │  Gemini API  │
                                │                 └──────────────┘
                                │
                         ┌──────┴───────┐
                         │  Genkit DevUI│  (dev mode only)
                         │    :4000     │  flows, traces, debugging
                         └──────────────┘
```

## Endpoints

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
| `GET`  | `/docs` | Swagger UI (auto-generated, auto-opened) |
| `GET`  | `/redoc` | ReDoc (auto-generated) |

## Setup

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
# .env.local (git-ignored, local development)
GEMINI_API_KEY=AIza...

# .env.staging
GEMINI_API_KEY=AIza_staging_key...

# .env.production
GEMINI_API_KEY=AIza_prod_key...
```

```bash
# Load a specific environment
dotenvx run -f .env.staging -- ./run.sh
```

For deployed environments, use the platform's native secrets instead
(see [Secrets Management](#secrets-management) below).

## Run Locally (Dev Mode)

```bash
./run.sh
```

This starts:
- **FastAPI** (via granian) on `http://localhost:8080` — your API server
- **Genkit DevUI** on `http://localhost:4000` — flow debugging
- **Swagger UI** auto-opens in your browser at `http://localhost:8080/docs`

### CLI Options

```
python src/main.py [OPTIONS]
```

| Option | Default | Description |
|--------|---------|-------------|
| `--env ENV` | *(none)* | Load `.env.ENV` on top of `.env` (e.g. `--env staging`) |
| `--server {granian,uvicorn}` | `granian` | ASGI server to use |
| `--port PORT` | `$PORT` or `8080` | Port to listen on |

**Configuration priority** (highest wins):

1. CLI arguments (`--port`, `--server`)
2. Environment variables (`export GEMINI_API_KEY=...`)
3. `.env.{env}` file (via `--env`)
4. `.env` file (shared defaults)
5. Settings defaults

**Examples:**

```bash
# Default: granian on port 8080, load .env
python src/main.py

# Load staging config (.env + .env.staging)
python src/main.py --env staging

# Production with uvicorn on custom port
python src/main.py --env production --server uvicorn --port 9090
```

### Server Comparison

| Server | Language | Event loop | Best for |
|--------|----------|-----------|----------|
| **granian** (default) | Rust | Built-in | Production throughput |
| **uvicorn** | Python | uvloop (libuv) | Ecosystem compatibility |

## Production Mode

In production, set `GENKIT_ENV` to anything other than `dev` (or leave it
unset — it defaults to production). This disables the Genkit DevUI
reflection server entirely:

```bash
# Production: only FastAPI runs, no DevUI on :4000
GENKIT_ENV=prod python src/main.py

# In Docker/Cloud Run/etc., GENKIT_ENV is not set → production by default
python src/main.py
```

| Mode | `GENKIT_ENV` | Servers |
|------|-------------|----------|
| Development | `dev` | FastAPI `:8080` + DevUI `:4000` |
| Production | unset / any other value | FastAPI `:8080` only |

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

### Swagger UI

Open [http://localhost:8080/docs](http://localhost:8080/docs) in your browser
to explore the API interactively. The `run.sh` script auto-opens this for you.

### Via DevUI

Open [http://localhost:4000](http://localhost:4000) and run any of the flows
directly.

### Run all tests

With the server running, exercise all endpoints at once:

```bash
./test_endpoints.sh
```

Test against a deployed instance:

```bash
BASE_URL=https://my-app.run.app ./test_endpoints.sh
```

## Deploy

Each platform has a ready-to-use deployment script. All require
`GEMINI_API_KEY` to be set in your environment.

A [`justfile`](https://github.com/casey/just) is included for convenience.
Run `just` to see all available commands:

```
just                    # Show all commands
just dev                # Start dev server with hot reload
just test               # Run integration tests
just build              # Build container image
just run-container      # Run container locally
just deploy-cloudrun    # Deploy to Cloud Run
just deploy-appengine   # Deploy to App Engine
just deploy-firebase    # Deploy via Firebase Hosting + Cloud Run
just deploy-flyio       # Deploy to Fly.io
just deploy-aws         # Deploy to AWS App Runner
just deploy-azure       # Deploy to Azure Container Apps
just lint               # Shellcheck all scripts
just fmt                # Format Python code
just clean              # Remove build artifacts
```

### Container (podman or docker)

```bash
# Build the image (podman preferred; replace with `docker` if needed)
podman build -t genkit-fastapi .

# Run locally
podman run -p 8080:8080 -e GEMINI_API_KEY=$GEMINI_API_KEY genkit-fastapi

# Push to a registry (e.g. Google Artifact Registry)
podman tag genkit-fastapi us-docker.pkg.dev/PROJECT/REPO/genkit-fastapi
podman push us-docker.pkg.dev/PROJECT/REPO/genkit-fastapi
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
gcloud run deploy genkit-fastapi \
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
|----------|------------|--------------------------|
| **Local dev** | `export GEMINI_API_KEY=...` | Use [dotenvx](https://dotenvx.com/) with `.env.local` |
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
gcloud run deploy genkit-fastapi \
  --source . \
  --set-secrets GEMINI_API_KEY=gemini-api-key:latest \
  --allow-unauthenticated
```

**App Engine Flex with Secret Manager**:

```yaml
# app.yaml — reference a Secret Manager secret
env_variables:
  GEMINI_API_KEY: sm://gemini-api-key/versions/latest
```

> **Tip:** The deploy scripts use plaintext env vars for quick demos.
> For production, always use your platform's native secrets manager.

## Telemetry

The app auto-detects the cloud platform at startup and enables the
appropriate telemetry plugin:

| Cloud | Detection env var | Plugin | Data sent to |
|-------|------------------|--------|--------------|
| **GCP** (Cloud Run, GCE, GKE) | `K_SERVICE`, `GOOGLE_CLOUD_PROJECT` | `genkit-plugin-google-cloud` | Cloud Trace + Monitoring |
| **AWS** (App Runner, ECS) | `AWS_EXECUTION_ENV`, `ECS_CONTAINER_METADATA_URI` | `genkit-plugin-amazon-bedrock` | AWS X-Ray |
| **Azure** (Container Apps, App Service) | `CONTAINER_APP_NAME`, `WEBSITE_SITE_NAME` | `genkit-plugin-microsoft-foundry` | Application Insights |
| **Generic OTLP** | `OTEL_EXPORTER_OTLP_ENDPOINT` | `genkit-plugin-observability` | Any OTLP collector |
| **Local dev** | (none of the above) | (none) | Nothing |

### Installing Telemetry Plugins

```bash
# GCP telemetry
pip install "web-fastapi-hello[gcp]"

# AWS telemetry
pip install "web-fastapi-hello[aws]"

# Azure telemetry
pip install "web-fastapi-hello[azure]"

# Generic OTLP (Honeycomb, Datadog, Jaeger, etc.)
pip install "web-fastapi-hello[observability]"
```

### Disabling Telemetry

Telemetry can be disabled entirely via either:

```bash
# Environment variable
export GENKIT_TELEMETRY_DISABLED=1
python src/main.py

# CLI flag
python src/main.py --no-telemetry
```

### Deployment Feasibility

| Platform | Fit | Notes |
|----------|-----|-------|
| **Google Cloud Run** | ⭐⭐⭐⭐⭐ | Native Docker, async, auto-scales to zero, sets `PORT` automatically |
| **App Engine Flex** | ⭐⭐⭐⭐ | `app.yaml` included, health checks, managed TLS |
| **Firebase Hosting + Cloud Run** | ⭐⭐⭐⭐ | Proxy via `rewrites` in `firebase.json`, best of both worlds |
| **AWS App Runner** | ⭐⭐⭐⭐ | Docker-based, auto-scales, simple CLI deploy |
| **Azure Container Apps** | ⭐⭐⭐⭐ | Docker-based, scale-to-zero, managed TLS |
| **Fly.io / Railway** | ⭐⭐⭐⭐ | Docker-based, simple CLI deploy, global edge |
| **Firebase Cloud Functions** | ⭐⭐ | Sync Flask-based, needs adapter, no `onCallGenkit` for Python |
| **Cloudflare Workers** | ⭐ | Runs Python via Pyodide/WASM (beta), no `uvloop`, C-extension limits |

#### Why not Cloudflare Workers?

Cloudflare Workers supports Python via [Pyodide](https://pyodide.org/)
(compiled to WebAssembly) with built-in ASGI support for FastAPI. However,
several constraints make it impractical for Genkit apps today:

- **No C extensions** — `uvloop`, `orjson`, and other optimized packages
  won't work in the WASM sandbox.
- **Limited networking** — Genkit's `httpx.AsyncClient` calls to the Gemini
  API may not work reliably in Pyodide's networking layer.
- **Still in beta** — No subprocess, multithreading, or WebSocket support.
- **Package compatibility** — `genkit` and its plugins haven't been tested
  or validated for Pyodide/WASM.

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
   async iterator + future. Each chunk is forwarded as an SSE event via
   `StreamingResponse`. Three response headers prevent buffering:

   | Header | Why |
   |--------|-----|
   | `Cache-Control: no-cache` | Prevents browser/CDN caching |
   | `Connection: keep-alive` | Keeps the HTTP connection open for SSE |
   | `X-Accel-Buffering: no` | Disables nginx proxy buffering |

   Without these, intermediaries may buffer the entire stream and deliver
   it as a single payload. On the client side, `curl -N` is also needed
   to disable curl's own output buffering.

8. **ASGI server selection** — The `--server` CLI flag lets you choose
   between granian (default, Rust-powered) and uvicorn + uvloop. Granian
   has its own optimized event loop; uvloop is only installed for uvicorn.

9. **Start both servers** — The ASGI server starts FastAPI on :8080, while
   `ai.run_main()` starts the Genkit reflection server alongside it.

10. **Cloud-ready** — The app reads `PORT` from the environment (default
    8080), making it compatible with Cloud Run, App Engine, and any
    Docker-based platform.

The key insight is that Genkit flows are just async functions — you can
`await` them from any ASGI framework. FastAPI's native async support makes
the integration seamless, with no adapter layer needed.
