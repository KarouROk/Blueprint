"""Tests for the specification assistant (no network: models are scripted or mocked)."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import httpx
import pytest
from fastapi.testclient import TestClient
from typer.testing import CliRunner

from blueprint.api import create_app
from blueprint.assistant import (
    LLMError,
    OpenAICompatibleModel,
    generate_spec,
    model_from_settings,
    stream_generation,
)
from blueprint.assistant.llm import extract_json
from blueprint.cli import app as cli
from blueprint.settings import Settings
from blueprint.spec import WorkflowSpec
from tests.factories import minimal_document
from tests.scripted_model import ScriptedModel


def broken_document() -> dict[str, Any]:
    document = minimal_document()
    document["transitions"][0]["target"] = "onn"
    return document


def test_valid_first_draft_needs_one_attempt() -> None:
    model = ScriptedModel(minimal_document())
    result = generate_spec(model, "A light switch that can break.")
    assert result.spec is not None and result.report.valid
    assert [a.number for a in result.attempts] == [1]
    assert model.calls[0][0]["role"] == "system"
    assert "A light switch" in model.calls[0][1]["content"]


def test_validator_feedback_drives_a_repair() -> None:
    model = ScriptedModel(broken_document(), minimal_document())
    result = generate_spec(model, "A light switch.")
    assert result.report.valid
    assert [(a.errors, a.warnings) for a in result.attempts] == [(1, 3), (0, 0)]
    repair_request = model.calls[1][-1]["content"]
    assert "UNKNOWN_STATE" in repair_request
    assert "Did you mean 'on'?" in repair_request


def test_invalid_json_is_reported_and_retried() -> None:
    model = ScriptedModel("Sure! Here is a spec, but not in JSON.", minimal_document())
    result = generate_spec(model, "A light switch.")
    assert result.report.valid
    assert "INVALID_JSON" in model.calls[1][-1]["content"]


def test_returns_the_best_attempt_when_attempts_run_out() -> None:
    worse = broken_document()
    worse["initial_state"] = "nowhere"
    model = ScriptedModel(broken_document(), worse, "{}")
    result = generate_spec(model, "A light switch.", max_attempts=3)
    assert len(result.attempts) == 3
    assert result.report.errors == 1  # the first, least broken draft
    assert result.spec is not None and result.spec.transitions[0].target == "onn"


def test_refining_reports_a_diff() -> None:
    base = WorkflowSpec.model_validate(minimal_document())
    refined = minimal_document()
    refined["states"].insert(2, {"id": "dimmed"})
    refined["transitions"] += [
        {"id": "dim", "source": "on", "target": "dimmed", "event": "toggle", "guard": "level > 1"},
        {"id": "undim", "source": "dimmed", "target": "on", "event": "smash"},
    ]
    refined["transitions"][1]["guard"] = "level <= 1"
    refined["variables"] = [{"id": "level", "type": "number"}]
    model = ScriptedModel(refined)
    result = generate_spec(model, "Add dimming.", base_spec=base, feedback="Keep ids stable.")
    prompt = model.calls[0][1]["content"]
    assert '"light_switch"' in prompt and "Keep ids stable." in prompt
    assert result.diff is not None
    assert result.diff.states.added == ["dimmed"]
    assert result.diff_summary == "+1 states, +2 ~1 transitions, +1 variables"


@pytest.mark.parametrize(
    "reply",
    [
        '{"a": 1}',
        'Here you go:\n```json\n{"a": 1}\n```',
        'text before {"a": 1} text after',
    ],
)
def test_extract_json(reply: str) -> None:
    assert extract_json(reply) == {"a": 1}


def test_extract_json_rejects_non_objects() -> None:
    with pytest.raises(ValueError, match="JSON object"):
        extract_json("[1, 2]")


def test_openai_compatible_client_sends_a_chat_request() -> None:
    seen: dict[str, Any] = {}

    def handler(request: httpx.Request) -> httpx.Response:
        seen["url"] = str(request.url)
        seen["auth"] = request.headers.get("authorization")
        seen["body"] = json.loads(request.content)
        return httpx.Response(200, json={"choices": [{"message": {"content": "{}"}}]})

    model = OpenAICompatibleModel(
        "http://llm.local/v1/", "test-model", "secret", transport=httpx.MockTransport(handler)
    )
    assert model.complete([{"role": "user", "content": "hi"}]) == "{}"
    assert seen["url"] == "http://llm.local/v1/chat/completions"
    assert seen["auth"] == "Bearer secret"
    assert seen["body"]["model"] == "test-model"
    assert seen["body"]["response_format"] == {"type": "json_object"}


@pytest.mark.parametrize(
    "response",
    [httpx.Response(401, json={"error": "bad key"}), httpx.Response(200, json={"oops": True})],
)
def test_openai_compatible_client_errors(response: httpx.Response) -> None:
    model = OpenAICompatibleModel(
        "http://llm.local/v1", "m", transport=httpx.MockTransport(lambda _: response)
    )
    with pytest.raises(LLMError):
        model.complete([{"role": "user", "content": "hi"}])


def test_model_is_only_built_when_configured() -> None:
    assert model_from_settings(Settings(llm_model=None)) is None
    model = model_from_settings(Settings(llm_model="llama3.1", llm_api_key="k"))
    assert model is not None and model.name == "llama3.1"


def test_api_generate(tmp_path: Path) -> None:
    disabled = TestClient(create_app(Settings(workspace=tmp_path, llm_model=None)))
    assert disabled.get("/api/assistant").json() == {"enabled": False, "model": None}
    assert disabled.post("/api/assistant/generate", json={"requirements": "x"}).status_code == 503

    model = ScriptedModel(minimal_document())
    client = TestClient(create_app(Settings(workspace=tmp_path), chat_model=model))
    assert client.get("/api/assistant").json() == {"enabled": True, "model": "scripted"}
    result = client.post("/api/assistant/generate", json={"requirements": "A switch."}).json()
    assert result["spec"]["id"] == "light_switch"
    assert result["report"]["valid"] is True
    assert list(tmp_path.iterdir()) == []  # proposals are never saved automatically


def test_api_reports_provider_failures(tmp_path: Path) -> None:
    class Failing(ScriptedModel):
        def complete(self, messages: Any) -> str:
            raise LLMError("provider down")

    client = TestClient(create_app(Settings(workspace=tmp_path), chat_model=Failing()))
    response = client.post("/api/assistant/generate", json={"requirements": "x"})
    assert response.status_code == 502


def test_cli_generate_requires_a_model(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("BLUEPRINT_LLM_MODEL", raising=False)
    result = CliRunner().invoke(cli, ["generate", "A switch."])
    assert result.exit_code == 2


def test_cli_generate_saves_after_confirmation(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(
        "blueprint.assistant.model_from_settings", lambda _: ScriptedModel(minimal_document())
    )
    target = tmp_path / "switch.json"
    declined = CliRunner().invoke(cli, ["generate", "A switch.", "--out", str(target)], input="n\n")
    assert declined.exit_code == 0 and not target.exists()
    accepted = CliRunner().invoke(cli, ["generate", "A switch.", "--out", str(target)], input="y\n")
    assert accepted.exit_code == 0
    assert WorkflowSpec.model_validate_json(target.read_text()).id == "light_switch"


def test_stream_generation_reports_each_draft_and_check() -> None:
    model = ScriptedModel(broken_document(), minimal_document())
    events = list(stream_generation(model, "A switch.", max_attempts=3))
    assert [(e.type, e.attempt) for e in events] == [
        ("drafting", 1),
        ("checked", 1),
        ("drafting", 2),
        ("checked", 2),
        ("result", 0),
    ]
    assert events[1].errors == 1 and events[3].errors == 0
    result = events[-1].result
    assert result is not None and result.spec is not None
    assert [a.number for a in result.attempts] == [1, 2]


def test_stream_stops_drafting_when_attempts_run_out() -> None:
    events = list(stream_generation(ScriptedModel(broken_document()), "x", max_attempts=1))
    assert [e.type for e in events] == ["drafting", "checked", "result"]


def test_api_generate_stream(tmp_path: Path) -> None:
    model = ScriptedModel(broken_document(), minimal_document())
    client = TestClient(create_app(Settings(workspace=tmp_path), chat_model=model))
    response = client.post("/api/assistant/generate/stream", json={"requirements": "A switch."})
    assert response.headers["content-type"].startswith("application/x-ndjson")
    lines = [json.loads(line) for line in response.text.splitlines()]
    assert [line["type"] for line in lines] == [
        "drafting",
        "checked",
        "drafting",
        "checked",
        "result",
    ]
    assert lines[-1]["result"]["spec"]["id"] == "light_switch"


def test_api_generate_stream_reports_provider_failures(tmp_path: Path) -> None:
    class Failing(ScriptedModel):
        def complete(self, messages: Any) -> str:
            raise LLMError("provider down")

    client = TestClient(create_app(Settings(workspace=tmp_path), chat_model=Failing()))
    response = client.post("/api/assistant/generate/stream", json={"requirements": "x"})
    lines = [json.loads(line) for line in response.text.splitlines()]
    assert lines[-1] == {"type": "error", "detail": "provider down"}
