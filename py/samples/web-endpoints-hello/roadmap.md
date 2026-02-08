# Roadmap

Planned improvements for the web-endpoints-hello sample. Items are
roughly ordered by priority within each category.

---

## Migrate production modules into Genkit core

The sample currently bundles ~20 production-readiness modules that
every Genkit Python app would need. The long-term goal is to move
the framework-agnostic ones into `genkit` core so that the sample
shrinks to flows + schemas + config only.

### Module dependency graph

```
                        ┌──────────────────────────────────────────────────────────────┐
                        │                     APPLICATION LAYER                        │
                        │                                                              │
                        │   main.py ──────────┬──── config.py (Settings, CLI args)     │
                        │     │               │                                        │
                        │     ├── asgi.py     ├──── sentry_init.py                     │
                        │     │   (app        │                                        │
                        │     │   factory)    ├──── telemetry.py                       │
                        │     │               │                                        │
                        │     ├── server.py   ├──── logging.py                         │
                        │     │   (granian,   │                                        │
                        │     │    uvicorn,   └──── grpc_server.py                     │
                        │     │    hypercorn)       │                                  │
                        │     │                     │                                  │
                        │     └── flows.py ─────────┼── schemas.py (Pydantic models)   │
                        │                           │                                  │
                        └───────────────────────────┼──────────────────────────────────┘
                                                    │
                        ┌───────────────────────────┼──────────────────────────────────┐
                        │            PRODUCTION MIDDLEWARE LAYER                        │
                        │                           │                                  │
                        │   security.py ────────────┤  RequestIdMiddleware             │
                        │     (headers, CORS,       │  SecurityHeadersMiddleware       │
                        │      body-size,           │  MaxBodySizeMiddleware           │
                        │      trusted-host)        │                                  │
                        │                           │                                  │
                        │   rate_limit.py ──────────┤  RateLimitMiddleware (ASGI)      │
                        │     (token bucket)        │  GrpcRateLimitInterceptor        │
                        │                           │                                  │
                        │   cache.py ───────────────┤  FlowCache (TTL + LRU)           │
                        │                           │                                  │
                        │   circuit_breaker.py ─────┤  CircuitBreaker                  │
                        │                           │                                  │
                        │   connection.py ──────────┤  HTTP pool + keep-alive tuning   │
                        │                           │                                  │
                        │   resilience.py ──────────┤  Global cache + breaker singletons│
                        │                           │                                  │
                        └───────────────────────────┼──────────────────────────────────┘
                                                    │
                        ┌───────────────────────────┼──────────────────────────────────┐
                        │               UTILITY LAYER (zero app deps)                  │
                        │                           │                                  │
                        │   util/asgi.py ───────────┤  send_json_error, get_client_ip  │
                        │   util/date.py ───────────┤  utc_now_str, format_utc         │
                        │   util/hash.py ───────────┤  make_cache_key                  │
                        │   util/parse.py ──────────┤  parse_rate, split_comma_list    │
                        │                           │                                  │
                        └──────────────────────────────────────────────────────────────┘
                                                    │
                        ┌───────────────────────────┼──────────────────────────────────┐
                        │                  GENKIT CORE (today)                          │
                        │                                                              │
                        │   genkit.web.manager ─────┤  ServerManager, adapters, ports  │
                        │   genkit.web.typing ──────┤  ASGI type aliases               │
                        │   genkit.core.flows ──────┤  /__health, flow execution       │
                        │   genkit.core.http_client ┤  Per-loop httpx client pool      │
                        │   genkit.core.logging ────┤  structlog typed wrapper         │
                        │   genkit.core.tracing ────┤  OpenTelemetry spans             │
                        │   genkit.core.error ──────┤  GenkitError, status codes       │
                        │                                                              │
                        └──────────────────────────────────────────────────────────────┘
```

### Classification: what stays vs. what moves

The table below classifies every sample module by where it should
live long-term. "Core" means `genkit` package. "Plugin" means a
separate `genkit-plugin-*` package. "Sample" means it stays here.

| Module | Current | Target | Rationale |
|--------|---------|--------|-----------|
| `security.py` | Sample | **Core** | Every ASGI Genkit app needs request-ID, security headers, body-size limits. Generic, framework-agnostic. |
| `rate_limit.py` | Sample | **Core** | Rate limiting is table-stakes for any public API. The ASGI middleware + gRPC interceptor pair is reusable. |
| `cache.py` | Sample | **Core** | Flow-level response caching is Genkit-specific (keyed on flow name + input). Belongs next to `ai.flow()`. |
| `circuit_breaker.py` | Sample | **Core** | LLM APIs fail; every Genkit app needs a breaker. Wrapping `ai.generate()` calls is Genkit-specific. |
| `connection.py` | Sample | **Core** | HTTP pool tuning and `HttpOptions` for the Google GenAI SDK should be framework defaults, not boilerplate. |
| `logging.py` | Sample | **Core** | Production (JSON) vs. dev (Rich) logging is a universal need. Core already has a structlog wrapper but lacks the prod/dev auto-switch. |
| `telemetry.py` | Sample | **Plugin** | Platform-specific OTEL setup belongs in `genkit-plugin-google-cloud`, `genkit-plugin-aws`, etc. The generic OTLP export could be in core. |
| `sentry_init.py` | Sample | **Plugin** | Error-tracker integration is optional. Ship as `genkit-plugin-sentry`. |
| `server.py` | Sample | **Core** | Server helpers for granian/uvicorn/hypercorn duplicate what `genkit.web.manager` partially provides. Merge. |
| `config.py` | Sample | Sample | App-specific settings (API keys, feature flags) stay in the app. Core could provide a base `GenkitSettings` class. |
| `flows.py` | Sample | Sample | Application-specific LLM flows are always user code. |
| `schemas.py` | Sample | Sample | Application-specific Pydantic schemas are always user code. |
| `grpc_server.py` | Sample | **Core** | gRPC flow serving is generic: map `ai.flow()` to unary/streaming RPCs. Core should provide `serve_grpc()`. |
| `asgi.py` | Sample | Sample | App factory wiring is app-specific, but becomes trivial once middleware and server are in core. |
| `main.py` | Sample | Sample | CLI entry point is app-specific. |
| `resilience.py` | Sample | **Core** | If cache + breaker move to core, the wiring singletons go with them. |
| `util/asgi.py` | Sample | **Core** | Pure ASGI helpers (error responses, header extraction) are generic. Merge into `genkit.web`. |
| `util/date.py` | Sample | Sample | Trivial; not Genkit-specific. |
| `util/hash.py` | Sample | **Core** | Deterministic cache-key generation is tied to `FlowCache`. Moves with it. |
| `util/parse.py` | Sample | **Core** | `parse_rate` is tied to rate-limiter config. Moves with it. |

### What the sample looks like after migration

Once the above modules move to core/plugins, the sample reduces to:

```
src/
  __init__.py
  __main__.py
  main.py            <-- ~30 lines: parse args, ai.serve()
  config.py           <-- app-specific settings
  flows.py            <-- LLM flows (user code)
  schemas.py          <-- Pydantic models (user code)
  frameworks/         <-- 3 one-file adapters (FastAPI, Litestar, Quart)
```

Everything else comes from `genkit` core or plugins:

```python
from genkit.web.security import apply_security_middleware
from genkit.web.rate_limit import RateLimitMiddleware
from genkit.cache import FlowCache
from genkit.resilience import CircuitBreaker
```

### Existing open-source libraries (avoid duplicating)

Before building into core, evaluate whether wrapping an existing
library is better than reimplementing. The table below maps each
module to established OSS alternatives.

| Module | OSS library | PyPI | Notes |
|--------|-------------|------|-------|
| **Rate limiting** | [SlowAPI](https://slowapi.readthedocs.io/) | `slowapi` | FastAPI/Starlette decorator-based. Uses `limits` under the hood with Redis/memcached backends. Well-maintained. |
| | [asgi-ratelimit](https://github.com/abersheeran/asgi-ratelimit) | `asgi-ratelimit` | Pure ASGI middleware with regex rules and Redis backend. More generic than SlowAPI. Last updated 2022. |
| | [limits](https://limits.readthedocs.io/) | `limits` | Backend-agnostic rate limit strategies (fixed-window, sliding-window, token-bucket). SlowAPI uses this internally. |
| **Circuit breaker** | [PyBreaker](https://github.com/danielfm/pybreaker) | `pybreaker` | Mature (v1.4, 2025). Configurable thresholds, listeners, Redis-backed state. Thread-safe. |
| | [Tenacity](https://tenacity.readthedocs.io/) | `tenacity` | Retry library with exponential backoff, jitter, custom predicates. Complements (not replaces) a breaker. |
| | [resilient-circuit](https://resilient-circuit.readthedocs.io/) | `resilient-circuit` | Newer (2025). Composable breaker + retry policies. PostgreSQL-backed distributed state. |
| **Caching** | [aiocache](https://github.com/aio-libs/aiocache) | `aiocache` | aio-libs maintained. Memory, Redis, Memcached backends. TTL support. Serializers. |
| | [cashews](https://github.com/krukas/cashews) | `cashews` | Decorator-based async cache. TTL strings ("2h5m"), Redis + disk backends. Active (2025). |
| **Security headers** | [secure.py](https://secure.readthedocs.io/) | `secure` | Lightweight, multi-framework. HSTS, CSP, X-Frame, Referrer-Policy, Permissions-Policy. |
| | [Secweb](https://github.com/tmotagam/Secweb) | `Secweb` | 16 OWASP-aligned security middlewares for Starlette/FastAPI. Active (Jan 2026). No external deps. |
| **Request ID** | [asgi-correlation-id](https://github.com/snok/asgi-correlation-id) | `asgi-correlation-id` | Reads/generates X-Request-ID, injects into structlog context. 630+ stars, production-stable. |
| **Error tracking** | [sentry-sdk](https://docs.sentry.io/platforms/python/) | `sentry-sdk` | Official SDK with built-in ASGI, FastAPI, gRPC integrations. Auto-discovers frameworks. |
| **Logging** | [structlog](https://www.structlog.org/) | `structlog` | Already used. Provides JSON renderer, dev console, context vars. Core should ship a pre-configured setup. |
| **HTTP resilience** | [httpx](https://www.python-httpx.org/) | `httpx` | Already used by Google GenAI SDK. Built-in connection pooling, timeouts, retries. |

### Recommended approach per module

| Module | Recommendation |
|--------|---------------|
| `rate_limit.py` | Wrap **`limits`** (strategy layer) in a Genkit-specific ASGI middleware + gRPC interceptor. Supports in-memory + Redis out of the box. Drop custom `TokenBucket`. |
| `circuit_breaker.py` | Wrap **`pybreaker`**. It already supports listeners (for metrics), Redis state (for multi-instance), and configurable thresholds. Add a `genkit.resilience.circuit_breaker()` helper that returns a configured `CircuitBreaker`. |
| `cache.py` | Wrap **`aiocache`** or **`cashews`**. Provide a `FlowCache` adapter that handles Genkit-specific cache-key generation (flow name + Pydantic input hashing) on top of the pluggable backend. |
| `security.py` | Wrap **`secure.py`** for security headers (tiny, no deps). Keep custom `MaxBodySizeMiddleware` and `RequestIdMiddleware` (or adopt **`asgi-correlation-id`** for the latter). Bundle as `genkit.web.security`. |
| `sentry_init.py` | Thin wrapper around **`sentry-sdk`** auto-discovery. Ship as `genkit-plugin-sentry` with a `setup_sentry(dsn=..., genkit_instance=ai)` one-liner. |
| `logging.py` | Extend `genkit.core.logging` with a `setup_logging(env="auto")` that auto-detects TTY vs production and configures **`structlog`** with JSON or Rich accordingly. |
| `connection.py` | Merge into core's `genkit.core.http_client`. Add `HttpOptions` defaults and `HTTPX_*` env-var tuning as part of `Genkit.__init__()`. |
| `server.py` | Merge into `genkit.web.manager`. Add Hypercorn adapter alongside existing Uvicorn + Granian adapters. |
| `grpc_server.py` | Add `genkit.web.grpc` module. Auto-generate servicer from registered flows. Provide `ai.serve_grpc(port=50051)` alongside existing `ai.serve()`. |

---

## Build systems

- [ ] **Bazel support** — Add `BUILD.bazel` files for hermetic,
  reproducible builds. Useful for monorepo integration and CI caching.
  Includes `py_binary`, `py_library`, `py_test` targets for the Python
  code, and `proto_library` / `grpc_py_library` for protobuf codegen.
  Would replace `scripts/generate_proto.sh` with a Bazel rule.

- [ ] **Makefile** — Evaluate whether a `Makefile` is needed alongside
  `justfile`. Current assessment: **not needed**. The `justfile` already
  covers all workflows (dev, test, build, deploy, lint, audit, security).
  A Makefile would duplicate functionality. Reconsider only if consumers
  strongly prefer Make over just.

## gRPC

- [ ] **Streaming TellJoke RPC** — The REST side has `/tell-joke/stream`
  (SSE) but the gRPC service only exposes `TellJoke` as a unary RPC.
  Add a `TellJokeStream` server-streaming RPC to the proto definition
  and implement it in `grpc_server.py`.

- [ ] **gRPC-Web proxy** — Add an Envoy or grpc-web proxy configuration
  so browser clients can call gRPC endpoints directly.

## Security

- [ ] **Redis-backed rate limiting** — The current token-bucket rate
  limiter is in-memory (single-process). Add an optional Redis backend
  via `RATE_LIMIT_REDIS_URL` for multi-instance deployments. If wrapping
  the `limits` library, this comes for free.

- [ ] **mTLS for gRPC** — Support mutual TLS on the gRPC server for
  production service-to-service authentication.

- [ ] **API key authentication** — Add optional API key middleware for
  REST and a gRPC interceptor, configurable via environment variable.

- [ ] **Google Checks integration** — Add middleware that integrates
  with [Google Checks](https://checks.google.com/) for automated
  compliance analysis. Covers three Checks products:
  - **AI Safety** — Validate generative AI inputs/outputs against
    custom policies and responsible AI principles before and after
    LLM generation.
  - **Code Compliance** — Monitor how code and SDK changes impact
    privacy, wired into the CI/CD pipeline via `just` targets.
  - **App Compliance** — Track data sharing practices and regulatory
    compliance for deployed instances.
  Implement as optional middleware (REST + gRPC interceptor) that gates
  flow execution on Checks policy evaluation, configurable via
  environment variables.

- [ ] **TensorFlow-based content filtering and sanitization** — Add
  optional input/output filtering using TensorFlow models for content
  safety. Candidates:
  - [**Jigsaw Perspective API**](https://perspectiveapi.com/) — Toxicity,
    profanity, threat, and identity-attack scoring via the Perspective
    API (cloud) or the underlying TF models locally.
  - [**TensorFlow Text Toxicity model**](https://www.tensorflow.org/lite/examples/text_classification/overview)
    — On-device TF Lite classifier for offline toxicity detection
    (no network calls, low latency).
  - **Custom TF SavedModel** — Allow users to plug in their own
    trained TF content-safety model via a configurable model path.
  Implement as ASGI middleware + gRPC interceptor that scores flow
  inputs before LLM generation and flow outputs before returning to
  the client. Configurable thresholds via `CONTENT_FILTER_THRESHOLD`
  (default: `0.8`). Requests exceeding the threshold get 422 (REST)
  or `INVALID_ARGUMENT` (gRPC) with a structured error explaining
  which policy was violated. Install via an optional `[safety]` extra
  to avoid pulling TensorFlow into the default dependency tree.

## Performance

- [ ] **Redis-backed response cache** — The current flow cache is
  in-memory (per-process). Add an optional Redis backend via
  `CACHE_REDIS_URL` for shared caching across multi-instance
  deployments. If wrapping `aiocache` or `cashews`, this comes for free.

- [ ] **Adaptive circuit breaker** — The current circuit breaker uses
  a fixed failure threshold. Add sliding-window failure rate tracking
  and adaptive thresholds based on error percentage rather than
  absolute count. `pybreaker` supports listeners for custom metrics.

- [ ] **Response streaming cache** — Cache streamed responses by
  collecting chunks and storing the assembled result for subsequent
  identical requests.

## Observability

- [ ] **Prometheus metrics endpoint** — Expose `/metrics` with request
  count, latency histograms, and rate-limit rejection counts.

- [ ] **Structured audit logging** — Log all request metadata (client IP,
  method, path, status, duration) in a machine-parseable format suitable
  for SIEM ingestion.

## Testing

- [ ] **Load testing with Locust** — Add a `locustfile.py` for
  performance benchmarking of REST and gRPC endpoints.

- [ ] **Contract tests** — Add proto-based contract tests that verify the
  gRPC service matches the `.proto` definition at test time.

## Deployment

- [ ] **Kubernetes manifests** — Add `k8s/` directory with Deployment,
  Service, HPA, and NetworkPolicy manifests.

- [ ] **Terraform / Pulumi** — Infrastructure-as-code for Cloud Run, App
  Runner, or Container Apps deployment.

- [x] **GitHub Actions CI** — `.github/workflows/` with lint, test,
  build, and deploy pipelines (6 cloud platforms + CI).
