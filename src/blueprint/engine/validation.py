"""Deterministic validation: turn a specification into a list of issues.

Every check is a small generator that yields :class:`Issue` objects. Each issue
has a stable ``code``, a severity, the path of the offending field and a hint
on how to fix it, so the same report works for people, the visual editor and
language models repairing their own output.
"""

from __future__ import annotations

import ast
import difflib
from collections import Counter, defaultdict
from collections.abc import Callable, Iterable, Iterator, Mapping, Sequence
from typing import Any, Literal

from pydantic import BaseModel, ValidationError

from blueprint.engine.graph import predecessors, reachable, successors
from blueprint.spec.expressions import ExpressionError, check_expression, parse_expression
from blueprint.spec.expressions import referenced_variables as variables_in
from blueprint.spec.models import WorkflowSpec

Severity = Literal["error", "warning", "info"]

_SEVERITY_ORDER: dict[Severity, int] = {"error": 0, "warning": 1, "info": 2}

_SCHEMA_HINTS = {
    "string_pattern_mismatch": "Identifiers must be lowercase snake_case, e.g. 'pending_payment'.",
    "extra_forbidden": "Remove this field: it is not part of the Blueprint format.",
    "missing": "Add this required field.",
}


class Issue(BaseModel):
    """A single problem found in a specification."""

    code: str
    severity: Severity
    message: str
    path: str = ""
    element: str | None = None
    hint: str = ""


class ValidationReport(BaseModel):
    """The outcome of validating a specification. ``valid`` means no errors."""

    valid: bool
    errors: int
    warnings: int
    infos: int
    issues: list[Issue]

    @classmethod
    def from_issues(cls, issues: Iterable[Issue]) -> ValidationReport:
        ordered = sorted(issues, key=lambda issue: _SEVERITY_ORDER[issue.severity])
        counts = Counter(issue.severity for issue in ordered)
        return cls(
            valid=counts["error"] == 0,
            errors=counts["error"],
            warnings=counts["warning"],
            infos=counts["info"],
            issues=ordered,
        )


def validate_document(document: Mapping[str, Any]) -> tuple[WorkflowSpec | None, ValidationReport]:
    """Validate raw JSON data: the schema first, then the semantic checks.

    Returns the parsed specification (or ``None`` if it does not match the
    schema) together with the report.
    """
    try:
        spec = WorkflowSpec.model_validate(document)
    except ValidationError as error:
        issues = [
            Issue(
                code="SCHEMA_ERROR",
                severity="error",
                message=detail["msg"],
                path=_format_location(detail["loc"]),
                hint=_SCHEMA_HINTS.get(detail["type"], "See `blueprint schema` for the format."),
            )
            for detail in error.errors()
        ]
        return None, ValidationReport.from_issues(issues)
    return spec, validate_spec(spec)


def validate_spec(spec: WorkflowSpec) -> ValidationReport:
    """Run every semantic check on a specification that matches the schema."""
    return ValidationReport.from_issues(issue for check in CHECKS for issue in check(spec))


# --------------------------------------------------------------------------- #
# Checks
# --------------------------------------------------------------------------- #


def check_duplicate_ids(spec: WorkflowSpec) -> Iterator[Issue]:
    collections: dict[str, Sequence[Any]] = {
        "states": spec.states,
        "events": spec.events,
        "transitions": spec.transitions,
        "actors": spec.actors,
        "variables": spec.variables,
        "rules": spec.rules,
    }
    for collection, items in collections.items():
        seen: set[str] = set()
        for index, item in enumerate(items):
            if item.id in seen:
                yield Issue(
                    code="DUPLICATE_ID",
                    severity="error",
                    message=f"The id '{item.id}' is used more than once in {collection}.",
                    path=f"{collection}[{index}].id",
                    element=item.id,
                    hint=f"Give every item in {collection} a unique id.",
                )
            seen.add(item.id)


def check_references(spec: WorkflowSpec) -> Iterator[Issue]:
    states = [state.id for state in spec.states]
    events = [event.id for event in spec.events]
    actors = [actor.id for actor in spec.actors]

    if spec.initial_state not in states:
        yield Issue(
            code="UNKNOWN_INITIAL_STATE",
            severity="error",
            message=f"The initial state '{spec.initial_state}' is not a declared state.",
            path="initial_state",
            hint=_suggest(spec.initial_state, states, "Set it to one of the declared states."),
        )

    for index, transition in enumerate(spec.transitions):
        path = f"transitions[{index}]"
        for field in ("source", "target"):
            state = getattr(transition, field)
            if state not in states:
                yield Issue(
                    code="UNKNOWN_STATE",
                    severity="error",
                    message=f"Transition '{transition.id}' has unknown {field} state '{state}'.",
                    path=f"{path}.{field}",
                    element=transition.id,
                    hint=_suggest(state, states, "Declare the state or fix the reference."),
                )
        if transition.event not in events:
            yield Issue(
                code="UNKNOWN_EVENT",
                severity="error",
                message=f"Transition '{transition.id}' uses undeclared event '{transition.event}'.",
                path=f"{path}.event",
                element=transition.id,
                hint=_suggest(transition.event, events, "Add the event to `events`."),
            )
        if transition.actor is not None and transition.actor not in actors:
            yield Issue(
                code="UNKNOWN_ACTOR",
                severity="error",
                message=f"Transition '{transition.id}' names unknown actor '{transition.actor}'.",
                path=f"{path}.actor",
                element=transition.id,
                hint=_suggest(transition.actor, actors, "Add the actor to `actors`."),
            )

    for index, rule in enumerate(spec.rules):
        for state in rule.states:
            if state not in states:
                yield Issue(
                    code="UNKNOWN_STATE",
                    severity="error",
                    message=f"Rule '{rule.id}' refers to unknown state '{state}'.",
                    path=f"rules[{index}].states",
                    element=rule.id,
                    hint=_suggest(state, states, "Declare the state or fix the reference."),
                )


def check_expressions(spec: WorkflowSpec) -> Iterator[Issue]:
    variables = spec.variable_types()
    hint = "Use a boolean expression over declared variables, e.g. `amount <= limit`."
    for index, transition in enumerate(spec.transitions):
        if transition.guard is None:
            continue
        try:
            check_expression(transition.guard, variables)
        except ExpressionError as error:
            yield Issue(
                code="INVALID_EXPRESSION",
                severity="error",
                message=f"Guard of transition '{transition.id}' is invalid: {error}.",
                path=f"transitions[{index}].guard",
                element=transition.id,
                hint=hint,
            )
    for index, rule in enumerate(spec.rules):
        try:
            check_expression(rule.condition, variables)
        except ExpressionError as error:
            yield Issue(
                code="INVALID_EXPRESSION",
                severity="error",
                message=f"Condition of rule '{rule.id}' is invalid: {error}.",
                path=f"rules[{index}].condition",
                element=rule.id,
                hint=hint,
            )


def check_terminal_states(spec: WorkflowSpec) -> Iterator[Issue]:
    terminal = {state.id for state in spec.states if state.terminal}
    for index, transition in enumerate(spec.transitions):
        if transition.source in terminal:
            yield Issue(
                code="TRANSITION_FROM_TERMINAL",
                severity="error",
                message=(
                    f"Transition '{transition.id}' leaves terminal state '{transition.source}'."
                ),
                path=f"transitions[{index}].source",
                element=transition.id,
                hint="Terminal states end the workflow: remove the transition or make the "
                "state non-terminal.",
            )
    if not terminal:
        yield Issue(
            code="NO_TERMINAL_STATE",
            severity="warning",
            message="No state is marked as terminal, so the workflow can never finish.",
            path="states",
            hint='Mark final states with "terminal": true.',
        )


def check_ambiguous_transitions(spec: WorkflowSpec) -> Iterator[Issue]:
    """Flag transitions that can fire for the same event in the same state at once.

    Two transitions sharing a source and an event are ambiguous when one of them
    has no guard or when their guards are identical. Guards that differ might
    still overlap; the simulator reports that case when it happens.
    """
    groups: defaultdict[tuple[str, str], list[int]] = defaultdict(list)
    for index, transition in enumerate(spec.transitions):
        groups[(transition.source, transition.event)].append(index)

    for (source, event), indexes in groups.items():
        if len(indexes) < 2:
            continue
        guards = [_normalise_guard(spec.transitions[i].guard) for i in indexes]
        if None not in guards and len(set(guards)) == len(guards):
            continue
        ids = ", ".join(f"'{spec.transitions[i].id}'" for i in indexes)
        yield Issue(
            code="AMBIGUOUS_TRANSITIONS",
            severity="error",
            message=f"In state '{source}', event '{event}' can fire several transitions: {ids}.",
            path=f"transitions[{indexes[1]}]",
            element=spec.transitions[indexes[1]].id,
            hint="Give each transition a mutually exclusive guard or use different events.",
        )


def check_graph(spec: WorkflowSpec) -> Iterator[Issue]:
    """Reachability analysis: unreachable states, dead ends and endless loops."""
    forward = successors(spec)
    terminal = {state.id for state in spec.states if state.terminal}
    known_initial = spec.initial_state in forward
    reached = reachable(forward, [spec.initial_state]) if known_initial else set(forward)
    can_finish = reachable(predecessors(spec), terminal)

    for index, state in enumerate(spec.states):
        if state.id not in reached:
            yield Issue(
                code="UNREACHABLE_STATE",
                severity="warning",
                message=f"State '{state.id}' can never be reached from the initial state.",
                path=f"states[{index}]",
                element=state.id,
                hint=f"Add a transition into '{state.id}' or remove the state.",
            )
        if state.terminal:
            continue
        if not forward[state.id]:
            yield Issue(
                code="DEAD_END_STATE",
                severity="warning",
                message=f"Non-terminal state '{state.id}' has no way out: the workflow gets "
                "stuck there.",
                path=f"states[{index}]",
                element=state.id,
                hint=f"Add a transition out of '{state.id}' or mark it as terminal.",
            )
        elif terminal and state.id in reached and state.id not in can_finish:
            yield Issue(
                code="NO_PATH_TO_TERMINAL",
                severity="warning",
                message=f"No terminal state can be reached from '{state.id}': the workflow "
                "can loop forever.",
                path=f"states[{index}]",
                element=state.id,
                hint=f"Add a path from '{state.id}' to a terminal state.",
            )


def check_unused(spec: WorkflowSpec) -> Iterator[Issue]:
    used_events = {transition.event for transition in spec.transitions}
    for index, event in enumerate(spec.events):
        if event.id not in used_events:
            yield Issue(
                code="UNUSED_EVENT",
                severity="warning",
                message=f"Event '{event.id}' is declared but no transition uses it.",
                path=f"events[{index}]",
                element=event.id,
                hint="Use the event in a transition or remove it.",
            )

    used_actors = {transition.actor for transition in spec.transitions}
    for index, actor in enumerate(spec.actors):
        if actor.id not in used_actors:
            yield Issue(
                code="UNUSED_ACTOR",
                severity="info",
                message=f"Actor '{actor.id}' does not trigger any transition.",
                path=f"actors[{index}]",
                element=actor.id,
            )

    expressions = [t.guard for t in spec.transitions if t.guard] + [
        rule.condition for rule in spec.rules
    ]
    used_variables: set[str] = set()
    for expression in expressions:
        try:
            used_variables |= variables_in(expression)
        except ExpressionError:
            continue  # already reported by check_expressions
    for index, variable in enumerate(spec.variables):
        if variable.id not in used_variables:
            yield Issue(
                code="UNUSED_VARIABLE",
                severity="info",
                message=f"Variable '{variable.id}' is not read by any guard or rule.",
                path=f"variables[{index}]",
                element=variable.id,
            )


CHECKS: list[Callable[[WorkflowSpec], Iterable[Issue]]] = [
    check_duplicate_ids,
    check_references,
    check_expressions,
    check_terminal_states,
    check_ambiguous_transitions,
    check_graph,
    check_unused,
]


# --------------------------------------------------------------------------- #
# Helpers
# --------------------------------------------------------------------------- #


def _format_location(location: Sequence[int | str]) -> str:
    """Turn a Pydantic error location such as ('states', 0, 'id') into 'states[0].id'."""
    path = ""
    for part in location:
        if isinstance(part, int):
            path += f"[{part}]"
        else:
            path += f".{part}" if path else str(part)
    return path


def _suggest(value: str, candidates: Sequence[str], fallback: str) -> str:
    matches = difflib.get_close_matches(value, candidates, n=1)
    return f"Did you mean '{matches[0]}'?" if matches else fallback


def _normalise_guard(guard: str | None) -> str | None:
    """Compare guards by their syntax tree so 'a<b' and 'a < b' count as equal."""
    if guard is None:
        return None
    try:
        return ast.dump(parse_expression(guard))
    except ExpressionError:
        return guard
