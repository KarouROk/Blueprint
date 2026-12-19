"""Graph helpers over the transitions of a specification.

States are nodes and transitions are directed edges. Guards are ignored here,
which over-approximates what can happen at runtime: if a state is unreachable
in this graph, it is unreachable for every possible input.
"""

from __future__ import annotations

from collections import deque
from collections.abc import Iterable, Mapping

from blueprint.spec.models import Transition, WorkflowSpec


def successors(spec: WorkflowSpec) -> dict[str, set[str]]:
    """Map every state to the states it can move to in one step."""
    graph: dict[str, set[str]] = {state.id: set() for state in spec.states}
    for transition in spec.transitions:
        if transition.source in graph and transition.target in graph:
            graph[transition.source].add(transition.target)
    return graph


def predecessors(spec: WorkflowSpec) -> dict[str, set[str]]:
    """Map every state to the states that can move into it in one step."""
    graph: dict[str, set[str]] = {state.id: set() for state in spec.states}
    for source, targets in successors(spec).items():
        for target in targets:
            graph[target].add(source)
    return graph


def reachable(graph: Mapping[str, Iterable[str]], start: Iterable[str]) -> set[str]:
    """Return every node reachable from ``start`` (inclusive) with a breadth-first search."""
    seen = set(start)
    queue = deque(seen)
    while queue:
        node = queue.popleft()
        for neighbour in graph.get(node, ()):
            if neighbour not in seen:
                seen.add(neighbour)
                queue.append(neighbour)
    return seen


def shortest_paths(spec: WorkflowSpec, start: str | None = None) -> dict[str, list[Transition]]:
    """For every reachable state, return a shortest list of transitions leading to it.

    The search starts at ``start`` (the initial state by default) and explores
    transitions in document order, so the result is deterministic.
    """
    origin = start or spec.initial_state
    known = {state.id for state in spec.states}
    if origin not in known:
        return {}
    paths: dict[str, list[Transition]] = {origin: []}
    queue = deque([origin])
    while queue:
        state = queue.popleft()
        for transition in spec.outgoing(state):
            if transition.target in known and transition.target not in paths:
                paths[transition.target] = [*paths[state], transition]
                queue.append(transition.target)
    return paths
