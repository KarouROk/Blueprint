"""Tests for the workflow simulator."""

from __future__ import annotations

import pytest

from blueprint.engine import SimulationInputError, Step, simulate
from blueprint.spec import WorkflowSpec
from tests.factories import minimal_document

HAPPY_PATH = ["payment_succeeded", "ship", "deliver", "close"]


def steps(*events: str) -> list[Step]:
    return [Step(event=event) for event in events]


def test_happy_path_reaches_a_terminal_state(order_spec: WorkflowSpec) -> None:
    result = simulate(
        order_spec,
        [*steps(*HAPPY_PATH[:3]), Step(event="close", data={"days_since_delivery": 31})],
        context={"order_total": 120},
    )
    assert result.status == "completed"
    assert result.final_state == "completed"
    assert result.finished
    assert [s.transition for s in result.steps] == [
        "confirm_payment",
        "ship_order",
        "deliver_order",
        "close_order",
    ]
    assert result.violations == []
    assert result.available == []


def test_disallowed_event_is_rejected_with_alternatives(order_spec: WorkflowSpec) -> None:
    result = simulate(order_spec, steps("ship"))
    assert result.status == "rejected"
    assert result.final_state == "pending_payment"
    reason = result.steps[0].reason
    assert "not allowed in state 'pending_payment'" in reason
    assert "cancel, payment_declined, payment_succeeded" in reason


def test_guards_decide_which_transition_fires(order_spec: WorkflowSpec) -> None:
    to_delivery = steps("payment_succeeded", "ship", "deliver")
    late = simulate(
        order_spec,
        [*to_delivery, Step(event="request_refund", data={"days_since_delivery": 45})],
        context={"order_total": 50},
    )
    assert late.status == "rejected"
    assert "no guard holds" in late.message

    on_time = simulate(
        order_spec,
        [
            *to_delivery,
            Step(event="request_refund", data={"days_since_delivery": 3, "refund_amount": 20}),
            Step(event="approve_refund", actor="support_agent"),
        ],
        context={"order_total": 50},
    )
    assert on_time.status == "completed"
    assert on_time.final_state == "refunded"
    assert on_time.context["refund_amount"] == 20


def test_actor_permissions_are_enforced(order_spec: WorkflowSpec) -> None:
    result = simulate(order_spec, [Step(event="payment_succeeded", actor="customer")])
    assert result.status == "rejected"
    assert "actor 'customer' may not trigger" in result.message


def test_rule_violations_are_reported(order_spec: WorkflowSpec) -> None:
    result = simulate(order_spec, steps("payment_succeeded"))
    assert result.status == "completed"
    assert [v.rule for v in result.violations] == ["paid_orders_have_a_total"]
    assert "but 1 rule check(s) failed" in result.message


def test_events_after_a_terminal_state_are_rejected(order_spec: WorkflowSpec) -> None:
    result = simulate(order_spec, steps("cancel", "payment_succeeded"))
    assert result.steps[0].accepted
    assert result.status == "rejected"
    assert "already finished" in result.steps[1].reason


def test_available_events_reflect_guards(order_spec: WorkflowSpec) -> None:
    result = simulate(
        order_spec, steps("payment_succeeded", "ship", "deliver"), context={"order_total": 10}
    )
    enabled = {a.event: a.enabled for a in result.available}
    assert enabled == {"request_refund": True, "close": False}


def test_runtime_ambiguity_is_rejected() -> None:
    document = minimal_document(variables=[{"id": "level", "type": "number"}])
    document["transitions"] = [
        {"id": "a", "source": "off", "target": "on", "event": "toggle", "guard": "level > 1"},
        {"id": "b", "source": "off", "target": "broken", "event": "toggle", "guard": "level > 2"},
        {"id": "c", "source": "on", "target": "broken", "event": "smash"},
    ]
    spec = WorkflowSpec.model_validate(document)
    assert simulate(spec, [Step(event="toggle", data={"level": 2})]).final_state == "on"
    result = simulate(spec, [Step(event="toggle", data={"level": 5})])
    assert result.status == "rejected"
    assert "ambiguous" in result.message


def test_invalid_specs_are_not_simulated() -> None:
    document = minimal_document()
    document["transitions"][0]["target"] = "nowhere"
    result = simulate(WorkflowSpec.model_validate(document), steps("toggle"))
    assert result.status == "invalid"
    assert result.issues[0].code == "UNKNOWN_STATE"


@pytest.mark.parametrize(
    ("context", "message"),
    [({"unknown": 1}, "not a declared variable"), ({"order_total": "1"}, "must be a number")],
)
def test_context_is_type_checked(
    order_spec: WorkflowSpec, context: dict[str, str | int], message: str
) -> None:
    with pytest.raises(SimulationInputError, match=message):
        simulate(order_spec, [], context=context)
