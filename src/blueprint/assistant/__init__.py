"""AI assistant that drafts specifications, checked by the deterministic engine."""

from blueprint.assistant.graph import GenerationResult, build_assistant, generate_spec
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
    "build_assistant",
    "generate_spec",
    "model_from_settings",
]
