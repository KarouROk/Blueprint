"""Measure how well the assistant turns requirements into specifications.

Each benchmark case pairs a requirements text with the states and transitions
a correct spec must contain. Generated specs are scored deterministically:

* **valid**: the validator found no errors,
* **state recall**: share of expected states present (matched by id, name or alias),
* **transition recall**: share of expected moves between those states present,
* **score**: 0.4 x valid + 0.3 x state recall + 0.3 x transition recall.

Running the same cases against different models or prompts turns "this prompt
feels better" into numbers.
"""

from __future__ import annotations

import re
import time
from collections.abc import Callable, Sequence
from pathlib import Path

from pydantic import BaseModel, Field, TypeAdapter

from blueprint.assistant import ChatModel, LLMError, generate_spec
from blueprint.spec.models import WorkflowSpec


class ExpectedState(BaseModel):
    id: str
    aliases: list[str] = Field(default_factory=list)


class EvalCase(BaseModel):
    id: str
    requirements: str
    states: list[ExpectedState]
    transitions: list[tuple[str, str]] = Field(
        default_factory=list, description="(source, target) pairs of expected state ids."
    )


class CaseResult(BaseModel):
    case: str
    valid: bool = False
    errors: int = 0
    warnings: int = 0
    attempts: int = 0
    state_recall: float = 0.0
    transition_recall: float = 0.0
    score: float = 0.0
    seconds: float = 0.0
    failure: str | None = None


class EvalReport(BaseModel):
    model: str
    cases: list[CaseResult]
    validity_rate: float
    state_recall: float
    transition_recall: float
    mean_attempts: float
    score: float


def load_cases(path: Path) -> list[EvalCase]:
    return TypeAdapter(list[EvalCase]).validate_json(path.read_text(encoding="utf-8"))


def match_states(case: EvalCase, spec: WorkflowSpec) -> dict[str, str]:
    """Map expected state ids to the ids used in ``spec``."""
    lookup: dict[str, str] = {}
    for state in spec.states:
        for label in (state.id, state.name or ""):
            if label:
                lookup.setdefault(_normalise(label), state.id)
    found: dict[str, str] = {}
    for expected in case.states:
        for label in (expected.id, *expected.aliases):
            if _normalise(label) in lookup:
                found[expected.id] = lookup[_normalise(label)]
                break
    return found


def score_case(case: EvalCase, spec: WorkflowSpec) -> tuple[float, float]:
    """Return (state recall, transition recall) of ``spec`` against ``case``."""
    mapping = match_states(case, spec)
    state_recall = len(mapping) / len(case.states) if case.states else 1.0
    edges = {(t.source, t.target) for t in spec.transitions}
    hits = sum(
        1
        for source, target in case.transitions
        if (mapping.get(source), mapping.get(target)) in edges
    )
    transition_recall = hits / len(case.transitions) if case.transitions else 1.0
    return state_recall, transition_recall


def run_evaluation(
    model: ChatModel,
    cases: Sequence[EvalCase],
    *,
    max_attempts: int = 3,
    on_result: Callable[[CaseResult], None] | None = None,
) -> EvalReport:
    results = []
    for case in cases:
        started = time.perf_counter()
        result = CaseResult(case=case.id)
        try:
            generation = generate_spec(model, case.requirements, max_attempts=max_attempts)
        except LLMError as error:
            result.failure = str(error)
        else:
            result.attempts = len(generation.attempts)
            result.errors = generation.report.errors
            result.warnings = generation.report.warnings
            result.valid = generation.spec is not None and generation.report.valid
            if generation.spec is not None:
                result.state_recall, result.transition_recall = score_case(case, generation.spec)
            else:
                result.failure = "no parseable specification"
            result.score = round(
                0.4 * result.valid + 0.3 * result.state_recall + 0.3 * result.transition_recall, 3
            )
        result.seconds = round(time.perf_counter() - started, 2)
        results.append(result)
        if on_result is not None:
            on_result(result)

    def mean(values: list[float]) -> float:
        return round(sum(values) / len(values), 3) if values else 0.0

    return EvalReport(
        model=model.name,
        cases=results,
        validity_rate=mean([float(r.valid) for r in results]),
        state_recall=mean([r.state_recall for r in results]),
        transition_recall=mean([r.transition_recall for r in results]),
        mean_attempts=mean([float(r.attempts) for r in results]),
        score=mean([r.score for r in results]),
    )


def _normalise(label: str) -> str:
    return re.sub(r"[^a-z0-9]", "", label.lower())
