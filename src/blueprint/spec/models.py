"""Pydantic models for a Blueprint workflow specification.

A specification is a state machine extended with typed context variables:

* **states** are the stages a workflow can be in; terminal states end it,
* **events** are the things that can happen,
* **transitions** say which event moves the workflow from one state to
  another, who may trigger it, and under which guard condition,
* **variables** are the typed data that guards and rules can read,
* **rules** are invariants that must hold while the workflow is in given states.

These models only check the *shape* of a document (types, identifier format,
size limits). Cross-references such as unknown or unreachable states are
checked by :mod:`blueprint.engine.validation`, so that every problem can be
reported at once instead of stopping at the first one.
"""

from __future__ import annotations

from typing import Annotated

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    StringConstraints,
    field_validator,
    model_validator,
)

from blueprint.spec.expressions import RESERVED_NAMES, Value, ValueType, type_of

Identifier = Annotated[str, StringConstraints(pattern=r"^[a-z][a-z0-9_]*$", max_length=64)]
"""Lowercase snake_case machine name, safe to use in code, file names and expressions."""

ShortText = Annotated[str, StringConstraints(max_length=120)]
LongText = Annotated[str, StringConstraints(max_length=2000)]
ExpressionText = Annotated[str, StringConstraints(min_length=1, max_length=500)]

# Generous limits that keep a single document cheap to analyse.
MAX_STATES = 200
MAX_TRANSITIONS = 1000
MAX_ITEMS = 200

TYPE_DEFAULTS: dict[ValueType, Value] = {"number": 0, "boolean": False, "string": ""}


class _Model(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


class State(_Model):
    """A stage of the workflow."""

    id: Identifier
    name: ShortText | None = None
    description: LongText = ""
    terminal: bool = False


class Event(_Model):
    """Something that happens and may move the workflow to another state."""

    id: Identifier
    description: LongText = ""


class Actor(_Model):
    """A person, team or system allowed to trigger transitions."""

    id: Identifier
    name: ShortText | None = None
    description: LongText = ""


class Variable(_Model):
    """A typed piece of workflow data that guards and rules can read."""

    id: Identifier
    type: ValueType
    default: bool | int | float | str | None = None
    description: LongText = ""

    @field_validator("id")
    @classmethod
    def _not_reserved(cls, value: str) -> str:
        if value in RESERVED_NAMES:
            raise ValueError(f"'{value}' is a reserved word and cannot name a variable")
        return value

    @model_validator(mode="after")
    def _default_matches_type(self) -> Variable:
        if self.default is not None and type_of(self.default) != self.type:
            raise ValueError(f"default value {self.default!r} is not a {self.type}")
        return self

    @property
    def initial_value(self) -> Value:
        return self.default if self.default is not None else TYPE_DEFAULTS[self.type]


class Transition(_Model):
    """A move from ``source`` to ``target`` when ``event`` happens and ``guard`` holds."""

    id: Identifier
    source: Identifier
    target: Identifier
    event: Identifier
    actor: Identifier | None = None
    guard: ExpressionText | None = None
    description: LongText = ""


class Rule(_Model):
    """An invariant that must be true while the workflow is in one of ``states``.

    An empty ``states`` list means the rule applies to every state.
    """

    id: Identifier
    condition: ExpressionText
    states: list[Identifier] = Field(default_factory=list, max_length=MAX_STATES)
    description: LongText = ""

    def applies_to(self, state_id: str) -> bool:
        return not self.states or state_id in self.states


class Position(_Model):
    """Where the visual editor draws a state. Ignored by the engine."""

    x: float
    y: float


class WorkflowSpec(_Model):
    """A complete workflow specification."""

    id: Identifier
    name: ShortText
    version: ShortText = "0.1.0"
    description: LongText = ""
    initial_state: Identifier
    states: list[State] = Field(min_length=1, max_length=MAX_STATES)
    events: list[Event] = Field(default_factory=list, max_length=MAX_ITEMS)
    transitions: list[Transition] = Field(default_factory=list, max_length=MAX_TRANSITIONS)
    actors: list[Actor] = Field(default_factory=list, max_length=MAX_ITEMS)
    variables: list[Variable] = Field(default_factory=list, max_length=MAX_ITEMS)
    rules: list[Rule] = Field(default_factory=list, max_length=MAX_ITEMS)
    layout: dict[Identifier, Position] = Field(default_factory=dict, max_length=MAX_STATES)

    def state(self, state_id: str) -> State | None:
        return next((state for state in self.states if state.id == state_id), None)

    def outgoing(self, state_id: str) -> list[Transition]:
        return [transition for transition in self.transitions if transition.source == state_id]

    def variable_types(self) -> dict[str, ValueType]:
        return {variable.id: variable.type for variable in self.variables}

    def default_context(self) -> dict[str, Value]:
        return {variable.id: variable.initial_value for variable in self.variables}

    def to_json(self) -> str:
        """Serialise to the compact, diff-friendly JSON used for files on disk."""
        return self.model_dump_json(indent=2, exclude_defaults=True) + "\n"
