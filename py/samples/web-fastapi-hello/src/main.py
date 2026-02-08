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

r"""FastAPI + Genkit integration sample.

Demonstrates serving Genkit AI flows via FastAPI endpoints, exercising
several key Genkit capabilities in a real web-server context.

Why FastAPI?
============

FastAPI is ASGI-native (built on Starlette), which means async Genkit flows
work with plain ``await`` — no adapter layer is needed.  This is the key
architectural difference from Flask, which is WSGI-based and requires the
``genkit_flask_handler`` adapter to bridge sync HTTP handling with async
Genkit flows.

Genkit Features Exercised
=========================

.. list-table::
   :header-rows: 1

   * - Feature
     - Genkit API
     - Where
   * - Flows
     - ``@ai.flow()``
     - ``tell_joke``, ``translate_text``, ``describe_image``, etc.
   * - Tools
     - ``@ai.tool()``
     - ``get_current_time`` — model-callable function
   * - Structured output
     - ``Output(schema=...)``
     - ``/translate``, ``/generate-character``
   * - Streaming (raw)
     - ``ai.generate_stream()``
     - ``/tell-joke/stream`` via SSE
   * - Streaming (flow)
     - ``flow.stream()``
     - ``/tell-story/stream`` via SSE
   * - Multimodal input
     - ``Message`` with ``MediaPart``
     - ``/describe-image`` — image URL to text
   * - System prompts
     - ``system=`` parameter
     - ``/chat`` — pirate captain persona
   * - Multi-turn chat
     - ``messages=`` parameter
     - ``/chat`` — 2-turn travel conversation
   * - Traced steps
     - ``ai.run()``
     - ``sanitize-input`` sub-span inside ``translate_text``
   * - uvloop
     - ``uvloop.install()``
     - 2-4× faster async event loop (libuv-based)

Data Flow::

    ┌──────────────────────────────────────────────────────────────────────┐
    │                    FASTAPI + GENKIT INTEGRATION                     │
    │                                                                    │
    │   HTTP Client                                                      │
    │       │                                                            │
    │       │  POST /tell-joke  {"name": "Mittens"}                      │
    │       ▼                                                            │
    │   ┌──────────┐                                                     │
    │   │ FastAPI  │  (uvicorn ASGI server on uvloop)                    │
    │   │  :8080   │                                                     │
    │   └────┬─────┘                                                     │
    │        │                                                           │
    │        ├── /tell-joke ────────▶ tell_joke ─────▶ Gemini ──▶ JSON │
    │        ├── /tell-joke/stream ─▶ generate_stream ▶ Gemini ──▶ SSE │
    │        ├── /tell-story/stream ─▶ flow.stream() ─▶ Gemini ──▶ SSE │
    │        ├── /translate ────────▶ translate_text ─▶ Gemini ──▶ JSON │
    │        ├── /describe-image ──▶ describe_image ─▶ Gemini ──▶ JSON │
    │        ├── /generate-character▶ gen_character ──▶ Gemini ──▶ JSON │
    │        ├── /generate-code ───▶ generate_code ──▶ Gemini ──▶ JSON │
    │        ├── /review-code ─────▶ code_review.prompt▶Gemini ──▶ JSON│
    │        ├── /chat ─────────────▶ pirate_chat ───▶ Gemini ──▶ JSON │
    │        │                          │                               │
    │        │                          ├── ai.run('sanitize-input')    │
    │        │                          └── tool: get_current_time      │
    │        └── /health ──────────▶ {"status": "ok"}                   │
    │                                                                   │
    │   Prompts in prompts/ are auto-loaded at startup.                 │
    │   In dev mode, Genkit DevUI runs on :4000 for debugging flows.    │
    └───────────────────────────────────────────────────────────────────┘

SSE Streaming — Anti-Buffering Headers
======================================

Server-Sent Events require that intermediaries (proxies, CDNs, browsers)
do **not** buffer the response.  Without explicit headers, the following
can silently buffer the entire stream:

- **nginx** buffers by default; ``X-Accel-Buffering: no`` disables it.
- **Browsers/CDNs** may cache; ``Cache-Control: no-cache`` prevents this.
- **HTTP/1.1** needs ``Connection: keep-alive`` to hold the connection open.

The ``/tell-joke/stream`` endpoint sets all three headers on the
``StreamingResponse`` to ensure true token-by-token delivery.

Deployment
==========

This app reads ``PORT`` from the environment (default 8080), making it
compatible with Cloud Run, App Engine, and any Docker-based platform.

Quick Test (curl)::

    # Non-streaming joke (default name "Mittens")
    curl -X POST http://localhost:8080/tell-joke \\
      -H 'Content-Type: application/json' -d '{}'

    # Streaming joke (-N disables curl's output buffering)
    curl -N -X POST http://localhost:8080/tell-joke/stream \\
      -H 'Content-Type: application/json' -d '{"name": "Python"}'

    # Structured translation with tool use
    curl -X POST http://localhost:8080/translate \\
      -H 'Content-Type: application/json' \\
      -d '{"text": "Hello!", "target_language": "Japanese"}'

    # Describe an image (multimodal)
    curl -X POST http://localhost:8080/describe-image \\
      -H 'Content-Type: application/json' \\
      -d '{"image_url": "https://upload.wikimedia.org/wikipedia/commons/4/47/PNG_transparency_demonstration_1.png"}'

    # Generate an RPG character (structured output)
    curl -X POST http://localhost:8080/generate-character \\
      -H 'Content-Type: application/json' -d '{"name": "Luna"}'

    # Chat with a pirate captain (system prompt)
    curl -X POST http://localhost:8080/chat \\
      -H 'Content-Type: application/json' \\
      -d '{"question": "What is the best programming language?"}'

    # Health check
    curl http://localhost:8080/health

See Also:
    - README.md for setup and how-it-works walkthrough.
    - ``Dockerfile`` for container deployment.
    - ``app.yaml`` for Google App Engine deployment.
    - ``web-flask-hello`` sample for the equivalent Flask integration.

CLI Usage::

    python src/main.py                         # granian, .env defaults
    python src/main.py --env staging            # load .env.staging
    python src/main.py --server uvicorn         # uvicorn + uvloop
    python src/main.py --env production --port 9090
    python src/main.py --no-telemetry           # disable all telemetry
"""

import argparse
import json
import os
from collections.abc import AsyncGenerator
from datetime import datetime, timezone
from typing import Literal

import structlog
import uvicorn
import uvloop
from fastapi import FastAPI, Header
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field
from pydantic_settings import BaseSettings, SettingsConfigDict

from genkit.ai import Genkit
from genkit.blocks.interfaces import Output
from genkit.core.action import ActionRunContext
from genkit.plugins.google_genai import GoogleAI
from genkit.plugins.google_genai.models.gemini import GoogleAIGeminiVersion
from genkit.types import Media, MediaPart, Message, Part, Role, TextPart
from samples.shared.logging import setup_sample

logger = structlog.get_logger(__name__)


# ── Settings ─────────────────────────────────────────────────────────────
#
# Configuration is loaded with the following priority (highest wins):
#   1. CLI arguments (--port, --server)
#   2. Environment variables (export GEMINI_API_KEY=...)
#   3. .env.{env} file (e.g. .env.staging)
#   4. .env file (shared defaults)
#   5. Defaults defined below
#
# This means GEMINI_API_KEY can come from:
#   - `export GEMINI_API_KEY=...`           (shell / CI)
#   - `.env` or `.env.local`                 (local dev)
#   - Docker `-e` / Cloud Run env vars       (deployed)
#   - Platform secrets manager               (production)


def _build_env_files(env: str | None) -> tuple[str, ...]:
    """Build the list of .env files to load, most specific last.

    pydantic-settings loads files left-to-right, with later files
    overriding earlier ones. We always load `.env` as shared defaults,
    then layer the environment-specific file on top.
    """
    files: list[str] = ['.env']
    if env:
        files.append(f'.env.{env}')
    return tuple(files)


class Settings(BaseSettings):
    """Application settings loaded from env vars and .env files.

    Fields are read from environment variables and/or ``.env`` files.
    The ``model_config`` is set dynamically by ``_make_settings()``.
    """

    model_config = SettingsConfigDict(
        env_file_encoding='utf-8',
        extra='ignore',
    )

    gemini_api_key: str = ''
    port: int = 8080
    server: Literal['granian', 'uvicorn'] = 'granian'
    log_level: str = 'info'
    telemetry_disabled: bool = False


def _make_settings(env: str | None = None) -> Settings:
    """Create Settings with the appropriate .env files for the environment."""
    env_files = _build_env_files(env)
    return Settings(_env_file=env_files)  # type: ignore[call-arg]


setup_sample()

# Settings are created later in __main__ after CLI parsing. For module-
# level initialization (Genkit, FastAPI), we use environment variables
# directly since the Google AI plugin reads GEMINI_API_KEY from os.environ.

if 'GEMINI_API_KEY' not in os.environ:
    os.environ['GEMINI_API_KEY'] = input('Please enter your GEMINI_API_KEY: ')

ai = Genkit(
    plugins=[GoogleAI()],
    model=f'googleai/{GoogleAIGeminiVersion.GEMINI_3_FLASH_PREVIEW}',
)

# Auto-enable platform-specific telemetry unless explicitly disabled.
# Checks GENKIT_TELEMETRY_DISABLED env var; CLI --no-telemetry is applied later.
if os.environ.get('GENKIT_TELEMETRY_DISABLED', '').lower() not in ('1', 'true', 'yes'):
    _telemetry_enabled = False

    # GCP: Cloud Run sets K_SERVICE; GCE/GKE set GOOGLE_CLOUD_PROJECT.
    if os.environ.get('K_SERVICE') or os.environ.get('GOOGLE_CLOUD_PROJECT'):
        try:
            from genkit.plugins.google_cloud import add_gcp_telemetry

            add_gcp_telemetry()
            _telemetry_enabled = True
            logger.info(
                'GCP telemetry enabled (Cloud Trace + Monitoring)',
                service=os.environ.get('K_SERVICE', 'unknown'),
            )
        except ImportError:
            logger.warning(
                'genkit-plugin-google-cloud not installed, skipping GCP telemetry. '
                'Install with: pip install genkit-plugin-google-cloud'
            )

    # AWS: ECS/App Runner set AWS_EXECUTION_ENV or ECS_CONTAINER_METADATA_URI.
    elif os.environ.get('AWS_EXECUTION_ENV') or os.environ.get('ECS_CONTAINER_METADATA_URI'):
        try:
            from genkit.plugins.amazon_bedrock import add_aws_telemetry

            add_aws_telemetry()
            _telemetry_enabled = True
            logger.info(
                'AWS telemetry enabled (X-Ray)',
                env=os.environ.get('AWS_EXECUTION_ENV', 'unknown'),
            )
        except ImportError:
            logger.warning(
                'genkit-plugin-amazon-bedrock not installed, skipping AWS telemetry. '
                'Install with: pip install genkit-plugin-amazon-bedrock'
            )

    # Azure: Container Apps set CONTAINER_APP_NAME; App Service sets WEBSITE_SITE_NAME.
    elif os.environ.get('CONTAINER_APP_NAME') or os.environ.get('WEBSITE_SITE_NAME'):
        try:
            from genkit.plugins.microsoft_foundry import add_azure_telemetry

            add_azure_telemetry()
            _telemetry_enabled = True
            logger.info(
                'Azure telemetry enabled (Application Insights)',
                app=os.environ.get('CONTAINER_APP_NAME', os.environ.get('WEBSITE_SITE_NAME', 'unknown')),
            )
        except ImportError:
            logger.warning(
                'genkit-plugin-microsoft-foundry not installed, skipping Azure telemetry. '
                'Install with: pip install genkit-plugin-microsoft-foundry'
            )

    # Generic OTLP: if OTEL_EXPORTER_OTLP_ENDPOINT is set, use the observability plugin.
    if not _telemetry_enabled and os.environ.get('OTEL_EXPORTER_OTLP_ENDPOINT'):
        try:
            from genkit.plugins.observability import configure_telemetry

            configure_telemetry(backend='otlp')
            logger.info(
                'Generic OTLP telemetry enabled',
                endpoint=os.environ.get('OTEL_EXPORTER_OTLP_ENDPOINT'),
            )
        except ImportError:
            logger.warning(
                'genkit-plugin-observability not installed, skipping generic telemetry. '
                'Install with: pip install genkit-plugin-observability'
            )
else:
    logger.info('Telemetry disabled via GENKIT_TELEMETRY_DISABLED env var')

app = FastAPI(
    title='Genkit + FastAPI Demo',
    description=(
        'Genkit AI flows via FastAPI — tools, structured output, '
        'streaming, multimodal, system prompts, and traced steps.'
    ),
    version='0.1.0',
)


# ── Pydantic models ──────────────────────────────────────────────────────
# Shared between FastAPI request validation AND Genkit flow schemas.


class JokeInput(BaseModel):
    """Input for the joke endpoint."""

    name: str = Field(default='Mittens', description='Subject of the joke')
    username: str | None = Field(default=None, description='Username for personalization')


class JokeResponse(BaseModel):
    """Response from the joke endpoint."""

    joke: str = Field(description='AI-generated joke')
    username: str | None = Field(default=None, description='Username from Authorization header')


class TranslateInput(BaseModel):
    """Input for the translation endpoint."""

    text: str = Field(description='Text to translate')
    target_language: str = Field(default='French', description='Target language')


class TranslationResult(BaseModel):
    """Structured translation output — the model returns this directly."""

    original_text: str = Field(description='Original input text')
    translated_text: str = Field(description='Translated text')
    target_language: str = Field(description='Language translated into')
    confidence: str = Field(description='Confidence level: high, medium, or low')


class ImageInput(BaseModel):
    """Input for the image description endpoint."""

    image_url: str = Field(
        default='https://upload.wikimedia.org/wikipedia/commons/4/47/PNG_transparency_demonstration_1.png',
        description='URL of the image to describe',
    )


class ImageResponse(BaseModel):
    """Response from the image description endpoint."""

    description: str = Field(description='Textual description of the image')
    image_url: str = Field(description='URL of the image that was described')


class CharacterInput(BaseModel):
    """Input for RPG character generation."""

    name: str = Field(default='Luna', description='Character name')


class Skills(BaseModel):
    """Core character stats for an RPG character."""

    strength: int = Field(description='Strength (0-100)')
    charisma: int = Field(description='Charisma (0-100)')
    endurance: int = Field(description='Endurance (0-100)')


class RpgCharacter(BaseModel):
    """Structured RPG character — returned directly by the model."""

    name: str = Field(description='Name of the character')
    back_story: str = Field(description='Character backstory', alias='backStory')
    abilities: list[str] = Field(description='List of abilities (3-4)')
    skills: Skills


class ChatInput(BaseModel):
    """Input for the chat endpoint."""

    question: str = Field(
        default='What is the best programming language?',
        description='Question to ask the AI',
    )


class ChatResponse(BaseModel):
    """Response from the chat endpoint."""

    answer: str = Field(description='AI-generated answer')
    persona: str = Field(default='pirate captain', description='Active persona')


class StoryInput(BaseModel):
    """Input for the streaming story endpoint."""

    topic: str = Field(default='a brave cat', description='Topic for the story')


class CodeInput(BaseModel):
    """Input for the code generation endpoint."""

    description: str = Field(
        default='a Python function that checks if a number is prime',
        description='Natural language description of the code to generate',
    )
    language: str = Field(
        default='python',
        description='Programming language (e.g. python, javascript, go, rust)',
    )


class CodeOutput(BaseModel):
    """Structured output from code generation."""

    code: str = Field(description='The generated source code')
    language: str = Field(description='Programming language used')
    explanation: str = Field(description='Brief explanation of the code')
    filename: str = Field(description='Suggested filename (e.g. prime.py)')


class CodeReviewInput(BaseModel):
    """Input for the code review endpoint."""

    code: str = Field(
        default='def add(a, b):\n    return a + b',
        description='Source code to review',
    )
    language: str | None = Field(
        default=None,
        description='Programming language (auto-detected if omitted)',
    )


# ── Genkit tools ──────────────────────────────────────────────────────────
# Tools are the primary mechanism for giving LLMs access to external data.
# When registered with @ai.tool(), the tool's name, description, and input
# schema are sent to the model as part of the generation request.


@ai.tool()
def get_current_time() -> str:
    """Get the current date and time in UTC.

    The model can call this tool to include real-time information
    in its responses — e.g. "As of 2026-02-07 22:15 UTC ...".

    This is a sync tool (no async needed) since ``datetime.now()``
    is non-blocking.  Genkit supports both sync and async tools.
    """
    return datetime.now(tz=timezone.utc).strftime('%Y-%m-%d %H:%M UTC')


# ── Genkit flows ──────────────────────────────────────────────────────────


@ai.flow()
async def tell_joke(input: JokeInput) -> str:
    """Generate a joke about the given name using Gemini.

    The ``username`` field in the input allows personalization when
    called from a FastAPI route that forwards the Authorization header.
    """
    username = input.username or 'anonymous'
    response = await ai.generate(
        prompt=f'Tell a medium-length joke about {input.name} for user {username}.',
    )
    return response.text


@ai.flow()
async def translate_text(
    input: TranslateInput,
    ctx: ActionRunContext | None = None,
) -> TranslationResult:
    """Translate text using Gemini with structured output.

    This flow demonstrates three Genkit features in one:

    1. **Structured output** — ``Output(schema=TranslationResult)`` tells
       the model to return JSON matching the Pydantic schema.
    2. **Tool use** — the ``get_current_time`` tool is available so the model
       can note *when* the translation was produced.
    3. **Traced steps** — ``ai.run()`` wraps a pre-processing step as a
       discrete sub-span visible in the Genkit DevUI traces.
    """
    # ai.run() creates a traced sub-span visible in the Genkit DevUI,
    # useful for breaking complex flows into auditable chunks.
    sanitized_text = await ai.run(
        'sanitize-input',
        input.text,
        lambda text: text.strip()[:2000],
    )

    response = await ai.generate(
        prompt=(
            f'Translate the following text to {input.target_language}. '
            f'Use the get_current_time tool to note when the translation was done.\n\n'
            f'Text: {sanitized_text}'
        ),
        tools=['get_current_time'],
        output=Output(schema=TranslationResult),
    )
    return response.output


@ai.flow()
async def describe_image(input: ImageInput) -> str:
    """Describe an image using multimodal generation.

    Sends both a text prompt and an image URL to Gemini in a single
    message, demonstrating multimodal input via ``MediaPart``.
    """
    response = await ai.generate(
        messages=[
            Message(
                role=Role.USER,
                content=[
                    Part(root=TextPart(text='Describe this image in detail.')),
                    Part(root=MediaPart(media=Media(url=input.image_url, content_type='image/jpeg'))),
                ],
            )
        ],
    )
    return response.text


@ai.flow()
async def generate_character(input: CharacterInput) -> RpgCharacter:
    """Generate an RPG character with structured output.

    Uses ``Output(schema=RpgCharacter)`` to get the model to return
    a fully-typed Pydantic object with name, backstory, abilities,
    and skill stats — no manual JSON parsing needed.
    """
    result = await ai.generate(
        prompt=f'Generate a creative RPG character named {input.name}. Output ONLY the JSON object.',
        output=Output(schema=RpgCharacter),
    )
    return result.output


@ai.flow()
async def pirate_chat(input: ChatInput) -> str:
    """Answer a question as a pirate captain using a system prompt.

    The ``system=`` parameter sets the model's persona before
    generation. This is how you control tone, style, and behavior
    without modifying the user's prompt.
    """
    response = await ai.generate(
        prompt=input.question,
        system=(
            'You are a pirate captain from the 18th century. '
            'Always respond in character, using pirate slang and nautical terminology.'
        ),
    )
    return response.text


@ai.flow()
async def tell_story(
    input: StoryInput,
    ctx: ActionRunContext | None = None,
) -> str:
    """Generate a short story with Genkit-native streaming.

    Uses ``on_chunk`` + ``ctx.send_chunk()`` so callers can invoke
    this flow via ``tell_story.stream()`` and receive chunks through
    Genkit's action streaming infrastructure.

    This is different from ``ai.generate_stream()`` (used in
    ``/tell-joke/stream``). Here, the *flow itself* is the streaming
    source — chunks are emitted via ``ctx.send_chunk()`` and consumed
    via ``flow.stream()``.
    """
    stream, result = ai.generate_stream(
        prompt=f'Write a short story (3-4 paragraphs) about {input.topic}.',
    )
    async for chunk in stream:
        if ctx is not None:
            ctx.send_chunk(chunk.text)
    return (await result).text


@ai.flow()
async def generate_code(input: CodeInput) -> CodeOutput:
    """Generate code from a natural language description.

    Uses structured output to return the code, language, explanation,
    and a suggested filename — all enforced by a Pydantic schema.
    """
    result = await ai.generate(
        prompt=(
            f'Generate {input.language} code for: {input.description}\n\n'
            'Requirements:\n'
            '- Write clean, idiomatic, production-quality code\n'
            '- Include docstrings/comments where helpful\n'
            '- Follow language conventions and best practices\n'
            '- Suggest an appropriate filename\n'
            '- Explain what the code does briefly'
        ),
        output=Output(schema=CodeOutput),
    )
    return result.output


@ai.flow()
async def review_code(input: CodeReviewInput) -> dict:
    """Review code using a Dotprompt loaded from prompts/code_review.prompt.

    This demonstrates the prompt management system:
    1. Genkit auto-loads .prompt files from the ``prompts/`` directory
    2. ``ai.prompt('code_review')`` retrieves the loaded prompt by name
    3. The prompt template, model config, and output schema are all
       defined in the .prompt file — not in Python code
    4. Calling the prompt executes it and returns structured output
    """
    code_review_prompt = ai.prompt('code_review')
    response = await code_review_prompt(
        input={'code': input.code, 'language': input.language or ''},
    )
    return response.output


# ── FastAPI route handlers ────────────────────────────────────────────────


@app.post('/tell-joke', response_model=JokeResponse)
async def handle_tell_joke(
    body: JokeInput,
    authorization: str | None = Header(default=None),
) -> JokeResponse:
    r"""Non-streaming joke endpoint.

    Invokes the ``tell_joke`` Genkit flow and returns the full response.
    The Authorization header is forwarded as ``username`` so the flow
    can personalize the joke.

    Test::

        # Default name ("Mittens")
        curl -X POST http://localhost:8080/tell-joke \\
          -H 'Content-Type: application/json' -d '{}'

        # Custom name with authorization context
        curl -X POST http://localhost:8080/tell-joke \\
          -H 'Content-Type: application/json' \\
          -H 'Authorization: Alice' \\
          -d '{"name": "Waffles"}'
    """
    result = await tell_joke(
        JokeInput(name=body.name, username=authorization),
    )
    return JokeResponse(joke=result, username=authorization)


@app.post('/tell-joke/stream')
async def handle_tell_joke_stream(
    body: JokeInput,
    authorization: str | None = Header(default=None),
) -> StreamingResponse:
    r"""Streaming joke endpoint using Server-Sent Events (SSE).

    Uses ``ai.generate_stream()`` which returns a ``(stream, future)``
    tuple.  The stream is an ``AsyncIterator`` of chunks; the future
    resolves to the complete ``GenerateResponseWrapper`` once the model
    finishes.

    Anti-buffering headers are required for true SSE streaming:

    - ``Cache-Control: no-cache`` — prevents browser/CDN caching.
    - ``Connection: keep-alive`` — keeps the HTTP connection open.
    - ``X-Accel-Buffering: no`` — disables nginx proxy buffering.

    Without these headers, intermediaries may buffer the entire response
    and deliver it as a single payload, defeating the purpose of streaming.

    Test::

        # -N disables curl's output buffering so you see tokens arrive
        curl -N -X POST http://localhost:8080/tell-joke/stream \\
          -H 'Content-Type: application/json' \\
          -d '{"name": "Python"}'

    Expected output (tokens arrive one-by-one)::

        data: {"chunk": "Why"}
        data: {"chunk": " did"}
        data: {"chunk": " Python"}
        ...
        data: {"done": true, "joke": "Why did Python..."}
    """

    async def event_generator() -> AsyncGenerator[str, None]:
        stream, response_future = ai.generate_stream(
            prompt=f'Tell a medium-length joke about {body.name} for user {authorization or "anonymous"}.',
        )
        async for chunk in stream:
            yield f'data: {json.dumps({"chunk": chunk.text})}\n\n'
        final = await response_future
        yield f'data: {json.dumps({"done": True, "joke": final.text})}\n\n'

    # SSE anti-buffering headers — without these, intermediaries silently
    # buffer the entire stream and deliver it as a single payload.
    return StreamingResponse(
        event_generator(),
        media_type='text/event-stream',
        headers={
            'Cache-Control': 'no-cache',  # Prevent browser/CDN caching
            'Connection': 'keep-alive',  # Keep HTTP connection open for SSE
            'X-Accel-Buffering': 'no',  # Disable nginx proxy buffering
        },
    )


@app.post('/tell-story/stream')
async def handle_tell_story_stream(
    body: StoryInput,
) -> StreamingResponse:
    r"""Streaming story endpoint using ``flow.stream()``.

    Unlike ``/tell-joke/stream`` which uses ``ai.generate_stream()``
    directly, this endpoint uses ``tell_story.stream()`` — the
    idiomatic way to consume a Genkit flow that emits chunks via
    ``ctx.send_chunk()``.

    This approach keeps streaming logic *inside* the flow (reusable
    from DevUI, other flows, and HTTP handlers) instead of coupling
    it to the HTTP handler.

    Test::

        curl -N -X POST http://localhost:8080/tell-story/stream \
          -H 'Content-Type: application/json' \
          -d '{"topic": "a robot learning to paint"}
    """

    async def event_generator() -> AsyncGenerator[str, None]:
        stream, future = tell_story.stream(input=body)
        async for chunk in stream:
            yield f'data: {json.dumps({"chunk": chunk})}\n\n'
        final = await future
        yield f'data: {json.dumps({"done": True, "story": final.response})}\n\n'

    return StreamingResponse(
        event_generator(),
        media_type='text/event-stream',
        headers={
            'Cache-Control': 'no-cache',  # Prevent browser/CDN caching
            'Connection': 'keep-alive',  # Keep HTTP connection open for SSE
            'X-Accel-Buffering': 'no',  # Disable nginx proxy buffering
        },
    )


@app.post('/translate', response_model=TranslationResult)
async def handle_translate(body: TranslateInput) -> TranslationResult:
    r"""Structured translation endpoint.

    Returns a ``TranslationResult`` with original text, translated text,
    target language, and confidence — all enforced by a Pydantic schema
    that Gemini fills in via constrained JSON output.

    Test::

        curl -X POST http://localhost:8080/translate \\
          -H 'Content-Type: application/json' \\
          -d '{"text": "Hello, how are you?", "target_language": "Japanese"}'

    Expected output::

        {
          "original_text": "Hello, how are you?",
          "translated_text": "こんにちは、お元気ですか？",
          "target_language": "Japanese",
          "confidence": "high"
        }
    """
    return await translate_text(body)


@app.post('/describe-image', response_model=ImageResponse)
async def handle_describe_image(body: ImageInput) -> ImageResponse:
    r"""Multimodal image description endpoint.

    Sends an image URL to Gemini and returns a textual description,
    demonstrating multimodal input via ``MediaPart``.

    Test::

        curl -X POST http://localhost:8080/describe-image \\
          -H 'Content-Type: application/json' \\
          -d '{"image_url": "https://upload.wikimedia.org/wikipedia/commons/4/47/PNG_transparency_demonstration_1.png"}'
    """
    description = await describe_image(body)
    return ImageResponse(description=description, image_url=body.image_url)


@app.post('/generate-character', response_model=RpgCharacter)
async def handle_generate_character(body: CharacterInput) -> RpgCharacter:
    r"""Structured RPG character generation endpoint.

    Returns a fully-typed ``RpgCharacter`` with name, backstory,
    abilities, and skill stats — all enforced by a Pydantic schema.

    Test::

        curl -X POST http://localhost:8080/generate-character \\
          -H 'Content-Type: application/json' \\
          -d '{"name": "Luna"}'
    """
    return await generate_character(body)


@app.post('/chat', response_model=ChatResponse)
async def handle_chat(body: ChatInput) -> ChatResponse:
    r"""Chat endpoint with a pirate captain persona.

    Uses ``system=`` to set the model's persona. The model answers
    the question in character, demonstrating system prompt usage.

    Test::

        curl -X POST http://localhost:8080/chat \\
          -H 'Content-Type: application/json' \\
          -d '{"question": "What is the best programming language?"}'
    """
    answer = await pirate_chat(body)
    return ChatResponse(answer=answer)


@app.post('/generate-code', response_model=CodeOutput)
async def handle_generate_code(body: CodeInput) -> CodeOutput:
    r"""Code generation endpoint.

    Generates code from a natural language description using structured
    output. Returns the code, language, explanation, and suggested filename.

    Test::

        curl -X POST http://localhost:8080/generate-code \\
          -H 'Content-Type: application/json' \\
          -d '{"description": "a function that reverses a linked list", "language": "python"}'

        curl -X POST http://localhost:8080/generate-code \\
          -H 'Content-Type: application/json' \\
          -d '{"description": "an HTTP server that serves static files", "language": "go"}'
    """
    return await generate_code(body)


@app.post('/review-code')
async def handle_review_code(body: CodeReviewInput) -> dict:
    r"""Code review endpoint using a Dotprompt.

    Loads and executes ``prompts/code_review.prompt`` to analyze code
    for bugs, style issues, and security vulnerabilities. The prompt
    template, model, and output schema are all defined in the .prompt
    file — this endpoint just passes the input through.

    Test::

        curl -X POST http://localhost:8080/review-code \\
          -H 'Content-Type: application/json' \\
          -d '{"code": "def add(a, b):\\n    return a + b", "language": "python"}'

        curl -X POST http://localhost:8080/review-code \\
          -H 'Content-Type: application/json' \\
          -d '{"code": "SELECT * FROM users WHERE id = \\"\\" + user_input"}'
    """
    return await review_code(body)


@app.get('/health')
async def health() -> dict[str, str]:
    """Health check endpoint.

    Test::

        curl http://localhost:8080/health
    """
    return {'status': 'ok'}


# Two servers run concurrently:
#   1. An ASGI server (granian or uvicorn) serves the FastAPI app on $PORT
#   2. ai.run_main() starts the Genkit reflection server on :4000 (dev only)


def parse_args() -> argparse.Namespace:
    """Parse command-line arguments.

    Configuration priority (highest wins)::

        1. CLI arguments      (--port, --server)
        2. Environment vars    (export GEMINI_API_KEY=...)
        3. .env.{env} file     (e.g. .env.staging via --env)
        4. .env file           (shared defaults)
        5. Settings defaults   (port=8080, server=granian)
    """
    parser = argparse.ArgumentParser(
        description='FastAPI + Genkit demo server',
    )
    parser.add_argument(
        '--env',
        default=None,
        metavar='ENV',
        help=('Environment name — loads .env.ENV on top of .env (e.g. --env staging loads .env.staging)'),
    )
    parser.add_argument(
        '--server',
        choices=['granian', 'uvicorn'],
        default=None,
        help='ASGI server override (default from settings: granian)',
    )
    parser.add_argument(
        '--port',
        type=int,
        default=None,
        help='Port override (default from settings: $PORT or 8080)',
    )
    parser.add_argument(
        '--no-telemetry',
        action='store_true',
        default=None,
        help='Disable all telemetry export (traces, metrics)',
    )
    return parser.parse_args()


async def _serve_uvicorn(port: int, log_level: str) -> None:
    """Start FastAPI via uvicorn."""
    config = uvicorn.Config(
        app,
        host='0.0.0.0',  # noqa: S104 - bind to all interfaces for container/dev use
        port=port,
        log_level=log_level,
    )
    server = uvicorn.Server(config)
    await server.serve()


async def _serve_granian(port: int, log_level: str) -> None:
    """Start FastAPI via granian's embedded async server.

    Granian is a Rust-powered ASGI server that provides high throughput
    with its own optimized event loop. The embed API runs the server
    as an asyncio task, compatible with ai.run_main().
    """
    try:
        from granian.constants import Interfaces  # noqa: PLC0415
        from granian.server.embed import Server  # noqa: PLC0415
    except ImportError as err:
        raise SystemExit(
            'granian is not installed. Install it with:\n'
            '  pip install granian\n'
            'Or add "granian>=1.0.0" to your pyproject.toml dependencies.'
        ) from err

    server = Server(
        app,
        address='0.0.0.0',  # noqa: S104 - bind to all interfaces for container/dev use
        port=port,
        interface=Interfaces.ASGI,
    )
    await server.serve()


if __name__ == '__main__':
    args = parse_args()

    # Load settings: .env (shared) + .env.{env} (environment-specific).
    # CLI args override settings values.
    settings = _make_settings(env=args.env)
    port = args.port or settings.port
    server_choice = args.server or settings.server
    log_level = settings.log_level

    # Honour --no-telemetry by setting the env var so the module-level
    # telemetry setup (already executed) is the only activation point.
    # For a fresh restart with telemetry disabled, the env var takes effect.
    if args.no_telemetry:
        os.environ['GENKIT_TELEMETRY_DISABLED'] = '1'
        logger.info('Telemetry disabled via --no-telemetry flag')

    if args.env:
        logger.info('Loaded settings for environment: %s', args.env)

    # Export GEMINI_API_KEY from settings to os.environ if it came from
    # a .env file (the Google AI plugin reads from os.environ directly).
    if settings.gemini_api_key and 'GEMINI_API_KEY' not in os.environ:
        os.environ['GEMINI_API_KEY'] = settings.gemini_api_key

    if server_choice == 'granian':
        # Granian has its own Rust event loop — skip uvloop.
        ai.run_main(_serve_granian(port, log_level))
    else:
        # uvloop gives 2-4× faster I/O for uvicorn.
        uvloop.install()
        ai.run_main(_serve_uvicorn(port, log_level))
