"""A tiny, normalised sketch of a workflow's shape for thumbnails.

Positions come from the editor's saved layout. States without one are placed
by breadth-first distance from the initial state, which reads well enough at
thumbnail size. Coordinates are scaled into the unit square.
"""

from __future__ import annotations

from collections import deque

from pydantic import BaseModel

from blueprint.spec.models import WorkflowSpec

MAX_PREVIEW_STATES = 60


class PreviewNode(BaseModel):
    x: float
    y: float
    initial: bool = False
    terminal: bool = False


class Preview(BaseModel):
    nodes: list[PreviewNode]
    edges: list[tuple[int, int]]


def _layered_positions(spec: WorkflowSpec) -> dict[str, tuple[float, float]]:
    """Rows by distance from the initial state; unreachable states go last."""
    targets: dict[str, list[str]] = {}
    for transition in spec.transitions:
        targets.setdefault(transition.source, []).append(transition.target)
    depth = {spec.initial_state: 0}
    queue = deque([spec.initial_state])
    while queue:
        state = queue.popleft()
        for target in targets.get(state, []):
            if target not in depth:
                depth[target] = depth[state] + 1
                queue.append(target)
    last = max(depth.values(), default=0) + 1
    rows: dict[int, list[str]] = {}
    for declared in spec.states:
        rows.setdefault(depth.get(declared.id, last), []).append(declared.id)
    positions = {}
    for row, ids in rows.items():
        for column, state_id in enumerate(ids):
            positions[state_id] = (column - (len(ids) - 1) / 2, float(row))
    return positions


def preview_of(spec: WorkflowSpec) -> Preview:
    states = spec.states[:MAX_PREVIEW_STATES]
    layout = spec.layout or {}
    if all(state.id in layout for state in states):
        # Editor positions are in pixels; states are wider than tall.
        raw = {s.id: (layout[s.id].x / 2, layout[s.id].y) for s in states}
    else:
        layered = _layered_positions(spec)
        raw = {s.id: (layered[s.id][0] * 120, layered[s.id][1] * 100) for s in states}

    xs = [x for x, _ in raw.values()] or [0.0]
    ys = [y for _, y in raw.values()] or [0.0]
    span = max(max(xs) - min(xs), max(ys) - min(ys)) or 1.0
    # Centre the shape in the unit square, keeping its proportions.
    offset_x = (1 - (max(xs) - min(xs)) / span) / 2
    offset_y = (1 - (max(ys) - min(ys)) / span) / 2

    index = {state.id: i for i, state in enumerate(states)}
    nodes = [
        PreviewNode(
            x=round(offset_x + (raw[s.id][0] - min(xs)) / span, 3),
            y=round(offset_y + (raw[s.id][1] - min(ys)) / span, 3),
            initial=s.id == spec.initial_state,
            terminal=s.terminal,
        )
        for s in states
    ]
    edges = sorted(
        {
            (index[t.source], index[t.target])
            for t in spec.transitions
            if t.source in index and t.target in index and t.source != t.target
        }
    )
    return Preview(nodes=nodes, edges=edges)
