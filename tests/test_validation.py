"""Tests for the deterministic validation engine."""

from __future__ import annotations

import json
from typing import Any

import pytest

from blueprint.engine import ValidationReport, validate_document
from blueprint.engine.graph import reachable, shortest_paths, successors
from blueprint.spec import WorkflowSpec
from tests.conftest import SPECS_DIR
from tests.factories import minimal_document


def codes(report: ValidationReport) -> list[str]:
    return [issue.code for issue in report.issues]


def validate(document: dict[str, Any]) -> ValidationReport:
    return validate_document(document)[1]


def test_order_example_is_valid(order_document: dict[str, Any]) -> None:
    spec, report = validate_document(order_document)
    assert spec is not None
    assert report.valid
    assert report.errors == report.warnings == 0


def test_minimal_document_is_clean() -> None:
    report = validate(minimal_document())
    assert report.valid
    assert report.issues == []


def test_draft_example_shows_every_kind_of_mistake() -> None:
    document = json.loads((SPECS_DIR / "subscription_draft.json").read_text())
    report = validate(document)
    assert not report.valid
    assert set(codes(report)) >= {
        "UNKNOWN_EVENT",
        "UNKNOWN_ACTOR",
        "INVALID_EXPRESSION",
        "TRANSITION_FROM_TERMINAL",
        "AMBIGUOUS_TRANSITIONS",
        "UNREACHABLE_STATE",
        "DEAD_END_STATE",
        "UNUSED_EVENT",
    }


def test_schema_errors_become_issues() -> None:
    document = minimal_document(id="Not Valid")
    document["transitions"][0]["targett"] = "on"
    spec, report = validate_document(document)
    assert spec is None
    paths = {issue.path: issue for issue in report.issues}
    assert paths["id"].code == "SCHEMA_ERROR"
    assert "snake_case" in paths["id"].hint
    assert "transitions[0].targett" in paths
    assert "Remove this field" in paths["transitions[0].targett"].hint


def test_unknown_references_suggest_close_matches() -> None:
    document = minimal_document(initial_state="of")
    document["transitions"][0]["target"] = "onn"
    document["transitions"][0]["event"] = "togle"
    document["transitions"][0]["actor"] = "nobody"
    report = validate(document)
    by_code = {issue.code: issue for issue in report.issues}
    assert by_code["UNKNOWN_INITIAL_STATE"].hint == "Did you mean 'off'?"
    assert by_code["UNKNOWN_STATE"].hint == "Did you mean 'on'?"
    assert by_code["UNKNOWN_EVENT"].hint == "Did you mean 'toggle'?"
    assert by_code["UNKNOWN_ACTOR"].element == "turn_on"


def test_duplicate_ids_are_errors() -> None:
    document = minimal_document()
    document["states"].append({"id": "on"})
    report = validate(document)
    assert "DUPLICATE_ID" in codes(report)
    assert report.issues[0].path == "states[3].id"


def test_transitions_out_of_terminal_states_are_invalid() -> None:
    document = minimal_document()
    document["transitions"].append(
        {"id": "repair", "source": "broken", "target": "off", "event": "toggle"}
    )
    report = validate(document)
    assert codes(report) == ["TRANSITION_FROM_TERMINAL"]
    assert report.issues[0].element == "repair"


def test_unreachable_and_dead_end_states() -> None:
    document = minimal_document()
    document["states"].append({"id": "limbo"})
    report = validate(document)
    assert report.valid  # warnings do not make a spec invalid
    assert {(i.code, i.element) for i in report.issues} == {
        ("UNREACHABLE_STATE", "limbo"),
        ("DEAD_END_STATE", "limbo"),
    }


def test_loops_without_exit_are_detected() -> None:
    document = minimal_document()
    document["transitions"] = [t for t in document["transitions"] if t["id"] != "break_it"]
    report = validate(document)
    assert ("NO_PATH_TO_TERMINAL", "off") in {(i.code, i.element) for i in report.issues}
    assert ("UNREACHABLE_STATE", "broken") in {(i.code, i.element) for i in report.issues}


def test_missing_terminal_state_is_a_warning() -> None:
    document = minimal_document()
    document["states"][2]["terminal"] = False
    document["transitions"].append(
        {"id": "fix", "source": "broken", "target": "off", "event": "toggle"}
    )
    assert codes(validate(document)) == ["NO_TERMINAL_STATE"]


@pytest.mark.parametrize(
    ("guards", "ambiguous"),
    [
        ((None, None), True),
        (("level > 1", None), True),
        (("level>1", "level > 1"), True),
        (("level > 1", "level <= 1"), False),
    ],
)
def test_ambiguous_transitions(guards: tuple[str | None, str | None], ambiguous: bool) -> None:
    document = minimal_document(variables=[{"id": "level", "type": "number"}])
    document["transitions"] = [
        {"id": "a", "source": "off", "target": "on", "event": "toggle", "guard": guards[0]},
        {"id": "b", "source": "off", "target": "broken", "event": "toggle", "guard": guards[1]},
        {"id": "c", "source": "on", "target": "off", "event": "smash"},
    ]
    assert ("AMBIGUOUS_TRANSITIONS" in codes(validate(document))) is ambiguous


def test_invalid_guards_and_rules_are_reported() -> None:
    document = minimal_document(
        variables=[{"id": "level", "type": "number"}],
        rules=[{"id": "sane", "condition": "level + 1", "states": ["nowhere"]}],
    )
    document["transitions"][0]["guard"] = "level.bit_length() > 1"
    report = validate(document)
    messages = {issue.path: issue.message for issue in report.issues}
    assert "unsupported syntax" in messages["transitions[0].guard"]
    assert "must be a boolean" in messages["rules[0].condition"]
    assert "unknown state 'nowhere'" in messages["rules[0].states"]


def test_unused_declarations_are_reported() -> None:
    document = minimal_document(
        events=[{"id": "toggle"}, {"id": "smash"}, {"id": "unused"}],
        actors=[{"id": "nobody"}],
        variables=[{"id": "spare", "type": "boolean"}],
    )
    report = validate(document)
    assert codes(report) == ["UNUSED_EVENT", "UNUSED_ACTOR", "UNUSED_VARIABLE"]
    assert [issue.severity for issue in report.issues] == ["warning", "info", "info"]


def test_issues_are_sorted_by_severity() -> None:
    document = minimal_document(actors=[{"id": "nobody"}])
    document["states"].append({"id": "limbo"})
    document["transitions"][0]["event"] = "nope"
    severities = [issue.severity for issue in validate(document).issues]
    assert severities == sorted(severities, key=["error", "warning", "info"].index)


def test_graph_helpers(order_spec: WorkflowSpec) -> None:
    graph = successors(order_spec)
    assert graph["delivered"] == {"refund_requested", "completed"}
    assert "refunded" in reachable(graph, ["pending_payment"])
    path = shortest_paths(order_spec)["refunded"]
    assert [t.id for t in path] == [
        "confirm_payment",
        "ship_order",
        "deliver_order",
        "request_refund",
        "approve_refund",
    ]
