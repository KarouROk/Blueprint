"""Generate test scenarios that cover every transition of a specification.

Each scenario is a path from the initial state through a given transition and
on to the nearest terminal state. A greedy pass then keeps only the scenarios
needed to cover every reachable transition at least once. The result is a
compact acceptance-test plan that people or coding agents can turn into tests.
"""

from __future__ import annotations

from pydantic import BaseModel

from blueprint.engine.graph import shortest_paths
from blueprint.spec.models import Transition, WorkflowSpec


class ScenarioStep(BaseModel):
    event: str
    transition: str
    source: str
    target: str
    actor: str | None = None
    guard: str | None = None


class Scenario(BaseModel):
    name: str
    steps: list[ScenarioStep]
    final_state: str
    finished: bool


class ScenarioSuite(BaseModel):
    scenarios: list[Scenario]
    covered: int
    total: int
    uncovered: list[str]


def generate_scenarios(spec: WorkflowSpec) -> ScenarioSuite:
    """Build a small set of scenarios that together exercise every reachable transition."""
    reach = shortest_paths(spec)
    terminal = {state.id for state in spec.states if state.terminal}

    candidates: list[list[Transition]] = []
    for transition in spec.transitions:
        if transition.source in reach and spec.state(transition.target) is not None:
            path = [*reach[transition.source], transition]
            candidates.append(path + _path_to_terminal(spec, transition.target, terminal))

    chosen: list[list[Transition]] = []
    covered: set[str] = set()
    while True:
        best = max(candidates, key=lambda path: len({t.id for t in path} - covered), default=None)
        if best is None or not {t.id for t in best} - covered:
            break
        chosen.append(best)
        covered |= {t.id for t in best}

    scenarios = [_to_scenario(path, terminal) for path in chosen]
    for number, scenario in enumerate(scenarios, start=1):
        scenario.name = f"Scenario {number}: {scenario.name}"
    return ScenarioSuite(
        scenarios=scenarios,
        covered=len(covered),
        total=len(spec.transitions),
        uncovered=[t.id for t in spec.transitions if t.id not in covered],
    )


def _path_to_terminal(spec: WorkflowSpec, start: str, terminal: set[str]) -> list[Transition]:
    if start in terminal:
        return []
    paths = shortest_paths(spec, start)
    endings = [
        paths[state.id] for state in spec.states if state.id in terminal and state.id in paths
    ]
    return min(endings, key=len, default=[])


def _to_scenario(path: list[Transition], terminal: set[str]) -> Scenario:
    final_state = path[-1].target
    route = " -> ".join([path[0].source, *(t.target for t in path)])
    return Scenario(
        name=route,
        steps=[
            ScenarioStep(
                event=t.event,
                transition=t.id,
                source=t.source,
                target=t.target,
                actor=t.actor,
                guard=t.guard,
            )
            for t in path
        ],
        final_state=final_state,
        finished=final_state in terminal,
    )
