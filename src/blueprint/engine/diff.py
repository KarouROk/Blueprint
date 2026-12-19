"""Compare two versions of a specification.

Used to review what an assistant changed before accepting it, and to see what
moved between two revisions of a spec file.
"""

from __future__ import annotations

from collections.abc import Sequence
from typing import Any

from pydantic import BaseModel, Field

from blueprint.spec.models import WorkflowSpec

_COLLECTIONS = ("states", "events", "transitions", "actors", "variables", "rules")
_FIELDS = ("id", "name", "version", "description", "initial_state")


class CollectionDiff(BaseModel):
    added: list[str] = Field(default_factory=list)
    removed: list[str] = Field(default_factory=list)
    changed: list[str] = Field(default_factory=list)

    @property
    def empty(self) -> bool:
        return not (self.added or self.removed or self.changed)


class SpecDiff(BaseModel):
    fields: list[str] = Field(default_factory=list)
    states: CollectionDiff = Field(default_factory=CollectionDiff)
    events: CollectionDiff = Field(default_factory=CollectionDiff)
    transitions: CollectionDiff = Field(default_factory=CollectionDiff)
    actors: CollectionDiff = Field(default_factory=CollectionDiff)
    variables: CollectionDiff = Field(default_factory=CollectionDiff)
    rules: CollectionDiff = Field(default_factory=CollectionDiff)

    @property
    def empty(self) -> bool:
        return not self.fields and all(getattr(self, name).empty for name in _COLLECTIONS)

    def summary(self) -> str:
        """A one-line, human-readable summary such as '+2 states, ~1 transitions'."""
        parts = [f"changed {', '.join(self.fields)}"] if self.fields else []
        for name in _COLLECTIONS:
            part: CollectionDiff = getattr(self, name)
            counts = [
                f"{sign}{len(items)}"
                for sign, items in (("+", part.added), ("-", part.removed), ("~", part.changed))
                if items
            ]
            if counts:
                parts.append(f"{' '.join(counts)} {name}")
        return ", ".join(parts) if parts else "no changes"


def diff_specs(before: WorkflowSpec, after: WorkflowSpec) -> SpecDiff:
    """Describe what changed from ``before`` to ``after``. Editor layout is ignored."""
    diff = SpecDiff(fields=[f for f in _FIELDS if getattr(before, f) != getattr(after, f)])
    for name in _COLLECTIONS:
        setattr(diff, name, _diff_items(getattr(before, name), getattr(after, name)))
    return diff


def _diff_items(before: Sequence[Any], after: Sequence[Any]) -> CollectionDiff:
    old = {item.id: item for item in before}
    new = {item.id: item for item in after}
    return CollectionDiff(
        added=[key for key in new if key not in old],
        removed=[key for key in old if key not in new],
        changed=[key for key in new if key in old and new[key] != old[key]],
    )
