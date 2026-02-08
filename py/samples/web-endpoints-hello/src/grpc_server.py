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

"""gRPC server that delegates every RPC to a Genkit flow.

Each method is a thin async wrapper: it converts the protobuf request
into the corresponding Pydantic model, calls the flow, and maps the
result back to a protobuf response.

The server enables **gRPC reflection** so tools like ``grpcui`` and
``grpcurl`` can introspect the service without a ``.proto`` file.

Usage::

    from src.grpc_server import serve_grpc

    # In an asyncio context (run alongside the ASGI server):
    await serve_grpc(port=50051)
"""

import asyncio
import json

import grpc
import structlog
from grpc_reflection.v1alpha import reflection

from .flows import (
    describe_image,
    generate_character,
    generate_code,
    pirate_chat,
    review_code,
    tell_joke,
    tell_story,
    translate_text,
)
from .generated import genkit_sample_pb2, genkit_sample_pb2_grpc
from .schemas import (
    CharacterInput,
    ChatInput,
    CodeInput,
    CodeReviewInput,
    ImageInput,
    JokeInput,
    StoryInput,
    TranslateInput,
)

logger = structlog.get_logger(__name__)


class GenkitServiceServicer(genkit_sample_pb2_grpc.GenkitServiceServicer):
    """Implements the GenkitService gRPC interface.

    Every RPC delegates to the same Genkit flow used by the REST endpoints,
    so traces, metrics, and the DevUI work identically regardless of protocol.
    """

    async def Health(  # noqa: N802 — matches generated stub
        self,
        request: genkit_sample_pb2.HealthRequest,
        context: grpc.aio.ServicerContext,
    ) -> genkit_sample_pb2.HealthResponse:
        """Health check — always returns ``ok``."""
        return genkit_sample_pb2.HealthResponse(status='ok')

    async def TellJoke(  # noqa: N802
        self,
        request: genkit_sample_pb2.JokeRequest,
        context: grpc.aio.ServicerContext,
    ) -> genkit_sample_pb2.JokeResponse:
        """Generate a joke by calling the ``tell_joke`` flow."""
        result = await tell_joke(
            JokeInput(name=request.name or 'Mittens', username=request.username or None),
        )
        return genkit_sample_pb2.JokeResponse(
            joke=result,
            username=request.username,
        )

    async def TranslateText(  # noqa: N802
        self,
        request: genkit_sample_pb2.TranslateRequest,
        context: grpc.aio.ServicerContext,
    ) -> genkit_sample_pb2.TranslationResponse:
        """Translate text by calling the ``translate_text`` flow."""
        result = await translate_text(
            TranslateInput(
                text=request.text,
                target_language=request.target_language or 'French',
            ),
        )
        return genkit_sample_pb2.TranslationResponse(
            original_text=result.original_text,
            translated_text=result.translated_text,
            target_language=result.target_language,
            confidence=result.confidence,
        )

    async def DescribeImage(  # noqa: N802
        self,
        request: genkit_sample_pb2.ImageRequest,
        context: grpc.aio.ServicerContext,
    ) -> genkit_sample_pb2.ImageResponse:
        """Describe an image by calling the ``describe_image`` flow."""
        image_url = (
            request.image_url
            or 'https://upload.wikimedia.org/wikipedia/commons/4/47/PNG_transparency_demonstration_1.png'
        )
        description = await describe_image(ImageInput(image_url=image_url))
        return genkit_sample_pb2.ImageResponse(
            description=description,
            image_url=image_url,
        )

    async def GenerateCharacter(  # noqa: N802
        self,
        request: genkit_sample_pb2.CharacterRequest,
        context: grpc.aio.ServicerContext,
    ) -> genkit_sample_pb2.RpgCharacter:
        """Generate an RPG character by calling the ``generate_character`` flow."""
        result = await generate_character(
            CharacterInput(name=request.name or 'Luna'),
        )
        return genkit_sample_pb2.RpgCharacter(
            name=result.name,
            back_story=result.back_story,
            abilities=list(result.abilities),
            skills=genkit_sample_pb2.Skills(
                strength=result.skills.strength,
                charisma=result.skills.charisma,
                endurance=result.skills.endurance,
            ),
        )

    async def PirateChat(  # noqa: N802
        self,
        request: genkit_sample_pb2.ChatRequest,
        context: grpc.aio.ServicerContext,
    ) -> genkit_sample_pb2.ChatResponse:
        """Chat with a pirate captain by calling the ``pirate_chat`` flow."""
        answer = await pirate_chat(
            ChatInput(question=request.question or 'What is the best programming language?'),
        )
        return genkit_sample_pb2.ChatResponse(
            answer=answer,
            persona='pirate captain',
        )

    async def TellStory(  # noqa: N802
        self,
        request: genkit_sample_pb2.StoryRequest,
        context: grpc.aio.ServicerContext,
    ) -> None:
        """Stream a story by calling the ``tell_story`` flow with server-side streaming."""
        stream, future = tell_story.stream(
            input=StoryInput(topic=request.topic or 'a brave cat'),
        )
        async for chunk in stream:
            yield genkit_sample_pb2.StoryChunk(text=chunk)
        # Await the future to ensure the flow completes cleanly.
        await future

    async def GenerateCode(  # noqa: N802
        self,
        request: genkit_sample_pb2.CodeRequest,
        context: grpc.aio.ServicerContext,
    ) -> genkit_sample_pb2.CodeResponse:
        """Generate code by calling the ``generate_code`` flow."""
        result = await generate_code(
            CodeInput(
                description=request.description or 'a Python function that checks if a number is prime',
                language=request.language or 'python',
            ),
        )
        return genkit_sample_pb2.CodeResponse(
            code=result.code,
            language=result.language,
            explanation=result.explanation,
            filename=result.filename,
        )

    async def ReviewCode(  # noqa: N802
        self,
        request: genkit_sample_pb2.CodeReviewRequest,
        context: grpc.aio.ServicerContext,
    ) -> genkit_sample_pb2.CodeReviewResponse:
        """Review code by calling the ``review_code`` flow."""
        result = await review_code(
            CodeReviewInput(
                code=request.code or 'def add(a, b):\n    return a + b',
                language=request.language or None,
            ),
        )
        return genkit_sample_pb2.CodeReviewResponse(
            review=json.dumps(result) if isinstance(result, dict) else str(result),
        )


async def serve_grpc(port: int = 50051) -> None:
    """Start the async gRPC server with reflection enabled.

    The server runs until cancelled (e.g. via ``asyncio.CancelledError``
    or a keyboard interrupt).

    Args:
        port: TCP port to listen on (default: 50051).
    """
    server = grpc.aio.server()
    genkit_sample_pb2_grpc.add_GenkitServiceServicer_to_server(
        GenkitServiceServicer(), server,
    )

    # Enable gRPC reflection so grpcui / grpcurl can introspect the service.
    service_names = (
        genkit_sample_pb2.DESCRIPTOR.services_by_name['GenkitService'].full_name,
        reflection.SERVICE_NAME,
    )
    reflection.enable_server_reflection(service_names, server)

    listen_addr = f'0.0.0.0:{port}'  # noqa: S104 — bind to all interfaces for container/dev use
    server.add_insecure_port(listen_addr)
    await server.start()

    logger.info('gRPC server started', port=port, reflection=True)
    logger.info(
        'Test with grpcui',
        command=f'grpcui -plaintext localhost:{port}',
    )

    try:
        await server.wait_for_termination()
    except asyncio.CancelledError:
        logger.info('gRPC server shutting down...')
        await server.stop(grace=5)
