"""LangGraph workflow that drafts a specification and repairs it until it validates.

    START -> draft -> validate --(problems left and attempts left)--> draft
                         |
                         +--(clean, or out of attempts)--> END

The language model only proposes. The deterministic validator decides whether
a draft is acceptable and its issues are fed back to the model. The best draft
is returned for a person to review and accept; nothing is saved automatically.
"""

from __future__ import annotations

import operator
from collections.abc import Iterator
from typing import Annotated, Any, Literal, TypedDict

from langgraph.graph import END, START, StateGraph
from langgraph.graph.state import CompiledStateGraph
from pydantic import BaseModel, ValidationError

from blueprint.assistant.llm import ChatMessage, ChatModel, extract_json
from blueprint.assistant.prompts import SYSTEM_PROMPT, draft_prompt, repair_prompt
from blueprint.engine.diff import SpecDiff, diff_specs
from blueprint.engine.validation import Issue, ValidationReport, validate_document
from blueprint.spec.models import WorkflowSpec


class Attempt(BaseModel):
    number: int
    errors: int
    warnings: int


class AssistantState(TypedDict, total=False):
    requirements: str
    base_spec: dict[str, Any] | None
    feedback: str
    max_attempts: int
    messages: list[ChatMessage]
    reply: str
    document: dict[str, Any] | None
    report: ValidationReport
    attempts: Annotated[list[Attempt], operator.add]
    best_document: dict[str, Any] | None
    best_report: ValidationReport | None


class GenerationResult(BaseModel):
    """What the assistant proposes, for a person to review."""

    spec: WorkflowSpec | None
    report: ValidationReport
    attempts: list[Attempt]
    diff: SpecDiff | None = None
    diff_summary: str = ""
    model: str = ""


def build_assistant(model: ChatModel) -> CompiledStateGraph[Any, Any, Any, Any]:
    """Compile the draft -> validate -> repair graph for ``model``."""

    def draft(state: AssistantState) -> AssistantState:
        messages = state.get("messages")
        if not messages:
            messages = [
                {"role": "system", "content": SYSTEM_PROMPT},
                {
                    "role": "user",
                    "content": draft_prompt(
                        state["requirements"], state.get("base_spec"), state.get("feedback", "")
                    ),
                },
            ]
        else:
            messages = [
                *messages,
                {"role": "assistant", "content": state["reply"]},
                {"role": "user", "content": repair_prompt(state["reply"], state["report"])},
            ]
        return {"messages": messages, "reply": model.complete(messages)}

    def validate(state: AssistantState) -> AssistantState:
        document: dict[str, Any] | None
        try:
            parsed = extract_json(state["reply"])
        except ValueError as error:
            document = None
            report = ValidationReport.from_issues(
                [
                    Issue(
                        code="INVALID_JSON",
                        severity="error",
                        message=str(error),
                        hint="Reply with one JSON object only.",
                    )
                ]
            )
        else:
            document, report = parsed, validate_document(parsed)[1]

        attempt = Attempt(
            number=len(state.get("attempts", [])) + 1,
            errors=report.errors,
            warnings=report.warnings,
        )
        update: AssistantState = {"document": document, "report": report, "attempts": [attempt]}
        best = state.get("best_report")
        if document is not None and (best is None or _score(report) < _score(best)):
            update["best_document"] = document
            update["best_report"] = report
        return update

    def next_step(state: AssistantState) -> str:
        report = state["report"]
        if report.errors == 0 and report.warnings == 0:
            return END
        if len(state.get("attempts", [])) >= state.get("max_attempts", 3):
            return END
        return "draft"

    graph = StateGraph(AssistantState)
    graph.add_node("draft", draft)
    graph.add_node("validate", validate)
    graph.add_edge(START, "draft")
    graph.add_edge("draft", "validate")
    graph.add_conditional_edges("validate", next_step, {"draft": "draft", END: END})
    return graph.compile()


class Progress(BaseModel):
    """One step of a generation, streamed to the editor while the assistant works."""

    type: Literal["drafting", "checked", "result"]
    attempt: int = 0
    max_attempts: int = 0
    errors: int = 0
    warnings: int = 0
    result: GenerationResult | None = None


def generate_spec(
    model: ChatModel,
    requirements: str,
    *,
    base_spec: WorkflowSpec | None = None,
    feedback: str = "",
    max_attempts: int = 3,
) -> GenerationResult:
    """Draft (or refine) a specification and repair it with validator feedback."""
    for progress in stream_generation(
        model, requirements, base_spec=base_spec, feedback=feedback, max_attempts=max_attempts
    ):
        if progress.result is not None:
            return progress.result
    raise AssertionError("the assistant graph ended without a result")  # pragma: no cover


def stream_generation(
    model: ChatModel,
    requirements: str,
    *,
    base_spec: WorkflowSpec | None = None,
    feedback: str = "",
    max_attempts: int = 3,
) -> Iterator[Progress]:
    """Like :func:`generate_spec`, but report each draft and check as it happens.

    Yields ``drafting`` before each call to the model, ``checked`` after the
    validator has scored a draft, and finally one ``result``.
    """
    base = base_spec.model_dump(mode="json", exclude_defaults=True) if base_spec else None
    limit = max(1, max_attempts)
    initial: AssistantState = {
        "requirements": requirements,
        "base_spec": base,
        "feedback": feedback,
        "max_attempts": limit,
        "attempts": [],
    }
    final: AssistantState = dict(initial)  # type: ignore[assignment]
    yield Progress(type="drafting", attempt=1, max_attempts=limit)
    for update in build_assistant(model).stream(initial, stream_mode="updates"):
        for node, changes in update.items():
            for key, value in (changes or {}).items():
                if key == "attempts":
                    final["attempts"] = [*final.get("attempts", []), *value]
                else:
                    final[key] = value  # type: ignore[literal-required]
            if node == "validate":
                [attempt] = changes["attempts"]
                yield Progress(
                    type="checked",
                    attempt=attempt.number,
                    max_attempts=limit,
                    errors=attempt.errors,
                    warnings=attempt.warnings,
                )
                report = changes["report"]
                if (report.errors or report.warnings) and attempt.number < limit:
                    yield Progress(type="drafting", attempt=attempt.number + 1, max_attempts=limit)
    yield Progress(type="result", result=_result(model, base_spec, final))


def _result(
    model: ChatModel, base_spec: WorkflowSpec | None, final: AssistantState
) -> GenerationResult:
    document = final.get("best_document")
    report = final.get("best_report") or final["report"]
    spec = _parse_if_possible(document) if document else None
    diff = diff_specs(base_spec, spec) if base_spec and spec else None
    return GenerationResult(
        spec=spec,
        report=report,
        attempts=final.get("attempts", []),
        diff=diff,
        diff_summary=diff.summary() if diff else "",
        model=model.name,
    )


def _score(report: ValidationReport) -> tuple[int, int]:
    return (report.errors, report.warnings)


def _parse_if_possible(document: dict[str, Any]) -> WorkflowSpec | None:
    """Keep drafts with semantic errors so a person can still fix them in the editor."""
    try:
        return WorkflowSpec.model_validate(document)
    except ValidationError:
        return None
