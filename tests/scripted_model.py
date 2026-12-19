"""A fake chat model that replays canned answers, for tests without network access."""

from __future__ import annotations

import json
from typing import Any

from blueprint.assistant import ChatMessage


class ScriptedModel:
    name = "scripted"

    def __init__(self, *replies: str | dict[str, Any]) -> None:
        self.replies = [r if isinstance(r, str) else json.dumps(r) for r in replies]
        self.calls: list[list[ChatMessage]] = []

    def complete(self, messages: list[ChatMessage]) -> str:
        self.calls.append(messages)
        index = min(len(self.calls), len(self.replies)) - 1
        return self.replies[index]
