"""A minimal, provider-agnostic chat model client.

Blueprint talks to language models through the OpenAI-compatible
``/chat/completions`` HTTP API, which most providers and local runtimes
(Ollama, LM Studio, vLLM, llama.cpp server, OpenRouter, ...) implement. Any
object with a ``complete(messages) -> str`` method can be used instead, which
is how the tests run without network access.
"""

from __future__ import annotations

import json
import re
from typing import Any, Literal, Protocol, TypedDict

import httpx

from blueprint.settings import Settings


class ChatMessage(TypedDict):
    role: Literal["system", "user", "assistant"]
    content: str


class ChatModel(Protocol):
    """Anything that turns a conversation into a reply."""

    name: str

    def complete(self, messages: list[ChatMessage]) -> str: ...


class LLMError(RuntimeError):
    """The model provider could not be reached or returned an unusable answer."""


class OpenAICompatibleModel:
    """Calls ``POST {base_url}/chat/completions``."""

    def __init__(
        self,
        base_url: str,
        model: str,
        api_key: str | None = None,
        *,
        timeout: float = 120.0,
        json_mode: bool = True,
        transport: httpx.BaseTransport | None = None,
    ) -> None:
        self.name = model
        self._url = base_url.rstrip("/") + "/chat/completions"
        self._api_key = api_key
        self._timeout = timeout
        self._json_mode = json_mode
        self._transport = transport

    def complete(self, messages: list[ChatMessage]) -> str:
        headers = {"Content-Type": "application/json"}
        if self._api_key:
            headers["Authorization"] = f"Bearer {self._api_key}"
        payload: dict[str, Any] = {"model": self.name, "messages": messages, "temperature": 0.2}
        if self._json_mode:
            payload["response_format"] = {"type": "json_object"}
        try:
            with httpx.Client(timeout=self._timeout, transport=self._transport) as client:
                response = client.post(self._url, headers=headers, json=payload)
        except httpx.HTTPError as error:
            raise LLMError(f"could not reach the model provider: {error}") from error
        if response.status_code >= 400:
            raise LLMError(f"model provider returned HTTP {response.status_code}")
        try:
            content = response.json()["choices"][0]["message"]["content"]
        except (ValueError, KeyError, IndexError, TypeError) as error:
            raise LLMError("unexpected response format from the model provider") from error
        if not isinstance(content, str):
            raise LLMError("the model returned an empty answer")
        return content


def model_from_settings(settings: Settings) -> ChatModel | None:
    """Build the configured model, or return ``None`` when no model is configured."""
    if not settings.llm_model:
        return None
    api_key = settings.llm_api_key.get_secret_value() if settings.llm_api_key else None
    return OpenAICompatibleModel(
        settings.llm_base_url,
        settings.llm_model,
        api_key,
        timeout=settings.llm_timeout,
        json_mode=settings.llm_json_mode,
    )


_FENCE = re.compile(r"```(?:json)?\s*(.*?)```", re.DOTALL)


def extract_json(text: str) -> dict[str, Any]:
    """Pull a JSON object out of a model reply, tolerating code fences and chatter."""
    candidates = [text, *_FENCE.findall(text)]
    start, end = text.find("{"), text.rfind("}")
    if 0 <= start < end:
        candidates.append(text[start : end + 1])
    for candidate in candidates:
        try:
            data = json.loads(candidate)
        except json.JSONDecodeError:
            continue
        if isinstance(data, dict):
            return data
    raise ValueError("the reply does not contain a JSON object")
