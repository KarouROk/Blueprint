"""Where specifications are kept: a folder of files, or a Postgres database.

Both stores answer the same questions, so the API does not care which one a
request is served from.
"""

from __future__ import annotations

from datetime import datetime
from typing import Protocol

from pydantic import BaseModel

from blueprint.engine.validation import validate_spec
from blueprint.preview import Preview, preview_of
from blueprint.spec.models import WorkflowSpec


class StoreError(Exception):
    """Base class for store errors."""


class SpecNotFoundError(StoreError):
    pass


class InvalidSpecIdError(StoreError):
    pass


class LimitReachedError(StoreError):
    """The organisation's plan does not allow another specification."""


class SpecSummary(BaseModel):
    id: str
    name: str
    description: str = ""
    states: int = 0
    transitions: int = 0
    valid: bool = False
    errors: int = 0
    warnings: int = 0
    readable: bool = True
    updated_at: datetime | None = None
    preview: Preview | None = None


def summarize(spec_id: str, spec: WorkflowSpec | None, updated_at: datetime | None) -> SpecSummary:
    """A summary for the dashboard; ``spec`` is None when the stored document is unreadable."""
    if spec is None:
        return SpecSummary(id=spec_id, name=spec_id, readable=False, updated_at=updated_at)
    report = validate_spec(spec)
    return SpecSummary(
        id=spec_id,
        name=spec.name,
        description=spec.description,
        states=len(spec.states),
        transitions=len(spec.transitions),
        valid=report.valid,
        errors=report.errors,
        warnings=report.warnings,
        updated_at=updated_at,
        preview=preview_of(spec),
    )


class SpecStore(Protocol):
    def list(self) -> list[SpecSummary]: ...

    def load(self, spec_id: str) -> WorkflowSpec: ...

    def save(self, spec: WorkflowSpec) -> object: ...

    def delete(self, spec_id: str) -> None: ...
