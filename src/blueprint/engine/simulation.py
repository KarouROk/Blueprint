"""Run a specification step by step against a sequence of events.

The simulator is the executable meaning of a spec. For every event it finds
the transitions leaving the current state, evaluates their guards against the
context, checks who triggered the event, moves to the next state and verifies
the rules that apply there. It stops at the first event that cannot be applied
and explains why, including which events would have been accepted instead.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from typing import Literal

from pydantic import BaseModel, Field

from blueprint.engine.validation import Issue, validate_spec
from blueprint.spec.expressions import EvaluationError, Value, evaluate_expression, type_of
from blueprint.spec.models import Identifier, Transition, WorkflowSpec

MAX_STEPS = 1000

Status = Literal["completed", "rejected", "invalid"]


class Step(BaseModel):
    """One event fed to the simulator, with optional data and the actor triggering it."""

    event: Identifier
    data: dict[Identifier, Value] = Field(default_factory=dict)
    actor: Identifier | None = None


class RuleViolation(BaseModel):
    rule: str
    state: str
    message: str


class StepResult(BaseModel):
    index: int
    event: str
    source: str
    target: str | None = None
    transition: str | None = None
    accepted: bool
    reason: str = ""
    context: dict[str, Value]
    violations: list[RuleViolation] = Field(default_factory=list)


class AvailableEvent(BaseModel):
    """An event that has a transition out of the current state."""

    event: str
    transition: str
    target: str
    actor: str | None
    guard: str | None
    enabled: bool


class SimulationResult(BaseModel):
    status: Status
    message: str
    initial_state: str
    final_state: str
    finished: bool
    context: dict[str, Value]
    steps: list[StepResult] = Field(default_factory=list)
    violations: list[RuleViolation] = Field(default_factory=list)
    available: list[AvailableEvent] = Field(default_factory=list)
    issues: list[Issue] = Field(default_factory=list)


class SimulationInputError(ValueError):
    """The context or event data does not match the declared variables."""


def simulate(
    spec: WorkflowSpec,
    steps: Sequence[Step],
    context: Mapping[str, Value] | None = None,
) -> SimulationResult:
    """Apply ``steps`` one by one, starting from the initial state."""
    report = validate_spec(spec)
    if not report.valid:
        errors = [issue for issue in report.issues if issue.severity == "error"]
        return SimulationResult(
            status="invalid",
            message=f"The specification has {len(errors)} error(s); fix them before simulating.",
            initial_state=spec.initial_state,
            final_state=spec.initial_state,
            finished=False,
            context={},
            issues=errors,
        )
    if len(steps) > MAX_STEPS:
        raise SimulationInputError(f"a simulation is limited to {MAX_STEPS} steps")

    state = spec.initial_state
    values = {**spec.default_context(), **_checked(spec, context or {}, "context")}
    violations = check_rules(spec, state, values)
    results: list[StepResult] = []
    status: Status = "completed"
    message = "All events were applied."

    for index, step in enumerate(steps):
        candidate = {**values, **_checked(spec, step.data, f"step {index + 1} data")}
        transition, reason = _select_transition(spec, state, step, candidate)
        if transition is None:
            results.append(
                StepResult(
                    index=index,
                    event=step.event,
                    source=state,
                    accepted=False,
                    reason=reason,
                    context=candidate,
                )
            )
            status, message = "rejected", f"Step {index + 1} was rejected: {reason}"
            break
        values = candidate
        new_violations = check_rules(spec, transition.target, values)
        violations.extend(new_violations)
        results.append(
            StepResult(
                index=index,
                event=step.event,
                source=state,
                target=transition.target,
                transition=transition.id,
                accepted=True,
                context=values,
                violations=new_violations,
            )
        )
        state = transition.target

    if status == "completed" and violations:
        message = f"All events were applied, but {len(violations)} rule check(s) failed."
    final = spec.state(state)
    return SimulationResult(
        status=status,
        message=message,
        initial_state=spec.initial_state,
        final_state=state,
        finished=bool(final and final.terminal),
        context=values,
        steps=results,
        violations=violations,
        available=available_events(spec, state, values),
    )


def available_events(
    spec: WorkflowSpec, state: str, context: Mapping[str, Value]
) -> list[AvailableEvent]:
    """List the transitions out of ``state`` and whether their guard currently holds."""
    return [
        AvailableEvent(
            event=transition.event,
            transition=transition.id,
            target=transition.target,
            actor=transition.actor,
            guard=transition.guard,
            enabled=_guard_holds(transition, context),
        )
        for transition in spec.outgoing(state)
    ]


def check_rules(
    spec: WorkflowSpec, state: str, context: Mapping[str, Value]
) -> list[RuleViolation]:
    """Return the rules that apply to ``state`` and do not hold for ``context``."""
    violations = []
    for rule in spec.rules:
        if not rule.applies_to(state):
            continue
        try:
            holds = bool(evaluate_expression(rule.condition, context))
            detail = f"'{rule.condition}' is false"
        except EvaluationError as error:
            holds, detail = False, str(error)
        if not holds:
            violations.append(
                RuleViolation(rule=rule.id, state=state, message=f"Rule '{rule.id}': {detail}.")
            )
    return violations


def _select_transition(
    spec: WorkflowSpec, state: str, step: Step, context: Mapping[str, Value]
) -> tuple[Transition | None, str]:
    """Pick the single transition that ``step`` fires, or explain why there is none."""
    current = spec.state(state)
    if current is not None and current.terminal:
        return None, f"'{state}' is a terminal state; the workflow has already finished."

    outgoing = spec.outgoing(state)
    matching = [transition for transition in outgoing if transition.event == step.event]
    if not matching:
        allowed = sorted({transition.event for transition in outgoing})
        hint = f" Allowed events: {', '.join(allowed)}." if allowed else ""
        return None, f"event '{step.event}' is not allowed in state '{state}'.{hint}"

    if step.actor is not None:
        permitted = [t for t in matching if t.actor in (None, step.actor)]
        if not permitted:
            actors = sorted({t.actor for t in matching if t.actor})
            return None, (
                f"actor '{step.actor}' may not trigger '{step.event}' in state '{state}' "
                f"(allowed: {', '.join(actors)})."
            )
        matching = permitted

    try:
        enabled = [t for t in matching if _guard_holds(t, context, strict=True)]
    except EvaluationError as error:
        return None, f"a guard could not be evaluated: {error}."
    if not enabled:
        guards = "; ".join(f"{t.id}: {t.guard}" for t in matching)
        return None, f"no guard holds for event '{step.event}' in state '{state}' ({guards})."
    if len(enabled) > 1:
        ids = ", ".join(t.id for t in enabled)
        return None, f"event '{step.event}' is ambiguous: several guards hold ({ids})."
    return enabled[0], ""


def _guard_holds(
    transition: Transition, context: Mapping[str, Value], *, strict: bool = False
) -> bool:
    if transition.guard is None:
        return True
    try:
        return bool(evaluate_expression(transition.guard, context))
    except EvaluationError:
        if strict:
            raise
        return False


def _checked(spec: WorkflowSpec, values: Mapping[str, Value], label: str) -> dict[str, Value]:
    """Make sure supplied values name declared variables and have the right types."""
    types = spec.variable_types()
    for name, value in values.items():
        if name not in types:
            raise SimulationInputError(f"{label}: '{name}' is not a declared variable")
        if type_of(value) != types[name]:
            raise SimulationInputError(f"{label}: '{name}' must be a {types[name]}, got {value!r}")
    return dict(values)
