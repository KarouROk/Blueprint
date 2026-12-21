"""A folder of specification files, as used by the API and the MCP server.

Each specification is stored as ``<id>.json``. Spec ids are validated against
a strict pattern and every resolved path is checked to stay inside the
workspace folder, so a crafted id such as ``../../etc/passwd`` cannot escape.
Writes go to a temporary file first and are then renamed into place, so a
crash never leaves a half-written spec behind.
"""

from __future__ import annotations

import os
import re
import tempfile
from datetime import UTC, datetime
from pathlib import Path

from pydantic import BaseModel, ValidationError

from blueprint.engine.validation import validate_spec
from blueprint.preview import Preview, preview_of
from blueprint.spec.files import SpecFileError, load_spec
from blueprint.spec.models import WorkflowSpec

_SPEC_ID = re.compile(r"^[a-z][a-z0-9_]{0,63}$")


class WorkspaceError(Exception):
    """Base class for workspace errors."""


class SpecNotFoundError(WorkspaceError):
    pass


class InvalidSpecIdError(WorkspaceError):
    pass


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


class Workspace:
    """Read and write specifications in a single directory."""

    def __init__(self, root: Path) -> None:
        self.root = root.resolve()

    def ensure_exists(self) -> None:
        self.root.mkdir(parents=True, exist_ok=True)

    def path_for(self, spec_id: str) -> Path:
        if not _SPEC_ID.fullmatch(spec_id):
            raise InvalidSpecIdError(f"'{spec_id}' is not a valid spec id")
        path = (self.root / f"{spec_id}.json").resolve()
        if path.parent != self.root:  # defence in depth against path traversal
            raise InvalidSpecIdError(f"'{spec_id}' points outside the workspace")
        return path

    def exists(self, spec_id: str) -> bool:
        return self.path_for(spec_id).is_file()

    def list(self) -> list[SpecSummary]:
        if not self.root.is_dir():
            return []
        summaries = []
        for path in sorted(self.root.glob("*.json")):
            if not _SPEC_ID.fullmatch(path.stem):
                continue
            updated_at = datetime.fromtimestamp(path.stat().st_mtime, tz=UTC)
            try:
                spec = load_spec(path)
            except (SpecFileError, ValidationError):
                summaries.append(
                    SpecSummary(id=path.stem, name=path.stem, readable=False, updated_at=updated_at)
                )
                continue
            report = validate_spec(spec)
            summaries.append(
                SpecSummary(
                    id=path.stem,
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
            )
        return summaries

    def load(self, spec_id: str) -> WorkflowSpec:
        path = self.path_for(spec_id)
        if not path.is_file():
            raise SpecNotFoundError(f"spec '{spec_id}' does not exist")
        return load_spec(path)

    def save(self, spec: WorkflowSpec) -> Path:
        """Write ``spec`` to ``<spec.id>.json`` atomically."""
        path = self.path_for(spec.id)
        self.ensure_exists()
        handle, temporary = tempfile.mkstemp(dir=self.root, prefix=".", suffix=".tmp")
        try:
            with os.fdopen(handle, "w", encoding="utf-8") as file:
                file.write(spec.to_json())
            os.replace(temporary, path)
        except BaseException:
            Path(temporary).unlink(missing_ok=True)
            raise
        return path

    def delete(self, spec_id: str) -> None:
        path = self.path_for(spec_id)
        if not path.is_file():
            raise SpecNotFoundError(f"spec '{spec_id}' does not exist")
        path.unlink()
