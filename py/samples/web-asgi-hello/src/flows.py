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

"""Genkit tools and flows.

Tools give LLMs access to external data. When registered with
``@ai.tool()``, the tool's name, description, and input schema are
sent to the model as part of the generation request.

Flows are the orchestration layer — they call models, tools, and
sub-flows, and their execution is fully traced in the Genkit DevUI.
"""

from datetime import datetime, timezone

from genkit.blocks.interfaces import Output
from genkit.core.action import ActionRunContext
from genkit.types import Media, MediaPart, Message, Part, Role, TextPart

from .app_init import ai
from .schemas import (
    CharacterInput,
    ChatInput,
    CodeInput,
    CodeOutput,
    CodeReviewInput,
    ImageInput,
    JokeInput,
    RpgCharacter,
    StoryInput,
    TranslateInput,
    TranslationResult,
)


@ai.tool()
def get_current_time() -> str:
    """Get the current date and time in UTC.

    The model can call this tool to include real-time information
    in its responses — e.g. "As of 2026-02-07 22:15 UTC ...".

    This is a sync tool (no async needed) since ``datetime.now()``
    is non-blocking.  Genkit supports both sync and async tools.
    """
    return datetime.now(tz=timezone.utc).strftime('%Y-%m-%d %H:%M UTC')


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
