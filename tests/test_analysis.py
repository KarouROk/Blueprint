"""Tests for scenario generation, Mermaid export and spec diffs."""

from __future__ import annotations

from blueprint.engine import Step, diff_specs, generate_scenarios, simulate, to_mermaid
from blueprint.spec import State, WorkflowSpec
from tests.factories import minimal_document


def test_scenarios_cover_every_transition(order_spec: WorkflowSpec) -> None:
    suite = generate_scenarios(order_spec)
    assert suite.covered == suite.total == len(order_spec.transitions)
    assert suite.uncovered == []
    assert all(scenario.finished for scenario in suite.scenarios)
    assert len(suite.scenarios) < len(order_spec.transitions)
    assert suite.scenarios[0].name.startswith("Scenario 1: pending_payment -> ")


def test_scenarios_replay_in_the_simulator(order_spec: WorkflowSpec) -> None:
    for scenario in generate_scenarios(order_spec).scenarios:
        result = simulate(order_spec, [Step(event=s.event) for s in scenario.steps])
        # Guards may need data, but structurally every step must be allowed.
        assert all("not allowed" not in step.reason for step in result.steps)


def test_unreachable_transitions_are_listed_as_uncovered() -> None:
    document = minimal_document()
    document["states"].append({"id": "limbo"})
    document["transitions"].append(
        {"id": "escape", "source": "limbo", "target": "off", "event": "toggle"}
    )
    suite = generate_scenarios(WorkflowSpec.model_validate(document))
    assert suite.uncovered == ["escape"]
    assert suite.covered == 3


def test_mermaid_export(order_spec: WorkflowSpec) -> None:
    diagram = to_mermaid(order_spec)
    assert diagram.startswith("stateDiagram-v2\n")
    assert "    [*] --> pending_payment" in diagram
    assert "    refunded --> [*]" in diagram
    assert 'state "Pending payment" as pending_payment' in diagram
    assert "delivered --> refund_requested : request_refund [days_since_delivery #lt;= 30]" in (
        diagram
    )
    assert "[" not in to_mermaid(order_spec, show_guards=False).split("[*]")[1].split("\n")[1]


def test_diff_reports_added_removed_and_changed(order_spec: WorkflowSpec) -> None:
    after = order_spec.model_copy(deep=True)
    after.name = "Orders v2"
    after.states.append(State(id="on_hold"))
    after.states = [s for s in after.states if s.id != "payment_failed"]
    after.transitions[0].guard = "order_total > 0"
    diff = diff_specs(order_spec, after)
    assert diff.fields == ["name"]
    assert diff.states.added == ["on_hold"]
    assert diff.states.removed == ["payment_failed"]
    assert diff.transitions.changed == ["confirm_payment"]
    assert diff.summary() == "changed name, +1 -1 states, ~1 transitions"
    assert not diff.empty


def test_diff_ignores_layout(order_spec: WorkflowSpec) -> None:
    moved = order_spec.model_copy(update={"layout": {"paid": {"x": 1, "y": 2}}})
    diff = diff_specs(order_spec, moved)
    assert diff.empty
    assert diff.summary() == "no changes"
