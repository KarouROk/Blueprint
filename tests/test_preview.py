"""Thumbnail previews of a workflow's shape."""

from __future__ import annotations

from blueprint.preview import preview_of
from blueprint.spec import WorkflowSpec


def test_preview_uses_the_saved_layout(order_spec: WorkflowSpec) -> None:
    preview = preview_of(order_spec)
    assert len(preview.nodes) == len(order_spec.states)
    assert all(0 <= n.x <= 1 and 0 <= n.y <= 1 for n in preview.nodes)
    first = preview.nodes[0]
    assert first.initial and not first.terminal
    assert any(n.terminal for n in preview.nodes)
    # Parallel transitions (the same two states) collapse into one line.
    assert len(preview.edges) == len(set(preview.edges))


def test_preview_without_layout_is_layered(order_spec: WorkflowSpec) -> None:
    spec = order_spec.model_copy(update={"layout": {}})
    preview = preview_of(spec)
    ys = {state.id: node.y for state, node in zip(spec.states, preview.nodes, strict=True)}
    assert ys["pending_payment"] < ys["paid"] < ys["shipped"] < ys["delivered"]


def test_preview_of_a_single_state() -> None:
    spec = WorkflowSpec.model_validate(
        {"id": "one", "name": "One", "initial_state": "a", "states": [{"id": "a"}]}
    )
    [node] = preview_of(spec).nodes
    assert (node.x, node.y) == (0.5, 0.5)
