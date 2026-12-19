"""Tests for the evaluation harness."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest
from typer.testing import CliRunner

from blueprint.assistant import LLMError
from blueprint.cli import app as cli
from blueprint.evaluation import EvalCase, ExpectedState, load_cases, run_evaluation, score_case
from blueprint.spec import WorkflowSpec
from tests.conftest import SPECS_DIR
from tests.scripted_model import ScriptedModel

CASES_FILE = Path(__file__).resolve().parents[1] / "evals" / "cases.json"


def order_case() -> EvalCase:
    return next(case for case in load_cases(CASES_FILE) if case.id == "order_refund")


def test_cases_file_is_well_formed() -> None:
    cases = load_cases(CASES_FILE)
    assert len(cases) >= 4
    for case in cases:
        ids = {state.id for state in case.states}
        assert all(source in ids and target in ids for source, target in case.transitions)


def test_reference_spec_scores_perfectly(order_spec: WorkflowSpec) -> None:
    assert score_case(order_case(), order_spec) == (1.0, 1.0)


def test_states_match_by_alias_or_name(order_spec: WorkflowSpec) -> None:
    case = EvalCase(
        id="x",
        requirements="",
        states=[
            ExpectedState(id="awaiting_payment", aliases=["pending_payment"]),
            ExpectedState(id="refund_requested_state", aliases=["Refund requested"]),
            ExpectedState(id="lost_in_transit"),
        ],
        transitions=[("awaiting_payment", "lost_in_transit")],
    )
    states, transitions = score_case(case, order_spec)
    assert states == pytest.approx(2 / 3)
    assert transitions == 0.0


def test_run_evaluation_aggregates_results(order_document: dict[str, Any]) -> None:
    broken = {**order_document, "initial_state": "nowhere"}
    model = ScriptedModel(order_document, broken, broken, broken)
    report = run_evaluation(model, [order_case(), order_case()], max_attempts=3)
    first, second = report.cases
    assert first.valid and first.score == 1.0 and first.attempts == 1
    assert not second.valid and second.attempts == 3
    assert report.validity_rate == 0.5
    assert report.model == "scripted"


def test_provider_failures_are_recorded() -> None:
    class Down(ScriptedModel):
        def complete(self, messages: Any) -> str:
            raise LLMError("timeout")

    report = run_evaluation(Down(), [order_case()])
    assert report.cases[0].failure == "timeout"
    assert report.score == 0.0


def test_cli_eval_writes_a_report(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    document = json.loads((SPECS_DIR / "order_refund.json").read_text())
    monkeypatch.setattr(
        "blueprint.assistant.model_from_settings", lambda _: ScriptedModel(document)
    )
    out = tmp_path / "report.json"
    result = CliRunner().invoke(cli, ["eval", str(CASES_FILE), "--out", str(out)])
    assert result.exit_code == 0, result.output
    report = json.loads(out.read_text())
    assert report["cases"][0]["score"] == 1.0
    assert len(report["cases"]) == len(load_cases(CASES_FILE))
