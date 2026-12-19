"""Tests for the specification models."""

from __future__ import annotations

from typing import Any

import pytest
from pydantic import ValidationError

from blueprint.spec import Variable, WorkflowSpec
from tests.factories import minimal_document


def test_example_spec_loads(order_spec: WorkflowSpec) -> None:
    assert order_spec.initial_state == "pending_payment"
    assert order_spec.state("refunded") is not None
    assert {t.id for t in order_spec.outgoing("delivered")} == {"request_refund", "close_order"}
    assert order_spec.default_context()["order_total"] == 0


def test_json_round_trip_is_lossless(order_spec: WorkflowSpec) -> None:
    assert WorkflowSpec.model_validate_json(order_spec.to_json()) == order_spec


def test_file_format_omits_default_values(order_spec: WorkflowSpec) -> None:
    text = order_spec.model_copy(update={"layout": {}}).to_json()
    assert '"terminal": false' not in text
    assert '"layout"' not in text


@pytest.mark.parametrize("bad_id", ["Order", "1st", "has space", "dash-ed", "", "a" * 65])
def test_identifiers_are_snake_case(bad_id: str) -> None:
    with pytest.raises(ValidationError):
        WorkflowSpec.model_validate(minimal_document(id=bad_id))


def test_unknown_fields_are_rejected() -> None:
    document: dict[str, Any] = minimal_document()
    document["transitions"][0]["targett"] = "on"
    with pytest.raises(ValidationError, match="targett"):
        WorkflowSpec.model_validate(document)


def test_a_spec_needs_at_least_one_state() -> None:
    with pytest.raises(ValidationError):
        WorkflowSpec.model_validate(minimal_document(states=[]))


@pytest.mark.parametrize("name", ["true", "and", "not", "class"])
def test_variables_cannot_use_reserved_words(name: str) -> None:
    with pytest.raises(ValidationError, match="reserved word"):
        Variable(id=name, type="number")


@pytest.mark.parametrize(
    ("variable_type", "default"),
    [("number", "ten"), ("number", True), ("boolean", 1), ("string", 3.5)],
)
def test_variable_default_must_match_type(variable_type: str, default: object) -> None:
    with pytest.raises(ValidationError, match="is not a"):
        Variable.model_validate({"id": "value", "type": variable_type, "default": default})


def test_variables_fall_back_to_type_defaults() -> None:
    assert Variable(id="count", type="number").initial_value == 0
    assert Variable(id="flag", type="boolean").initial_value is False
    assert Variable(id="label", type="string", default="x").initial_value == "x"
