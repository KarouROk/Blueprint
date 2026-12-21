"""AI assistant that drafts specifications, checked by the deterministic engine."""

from blueprint.assistant.graph import (
    GenerationResult,
    Progress,
    build_assistant,
    generate_spec,
    stream_generation,
)
from blueprint.assistant.llm import (
    ChatMessage,
    ChatModel,
    LLMError,
    OpenAICompatibleModel,
    model_from_settings,
)

__all__ = [
    "ChatMessage",
    "ChatModel",
    "GenerationResult",
    "LLMError",
    "OpenAICompatibleModel",
    "Progress",
    "build_assistant",
    "generate_spec",
    "model_from_settings",
    "stream_generation",
]
