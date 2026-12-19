"""Read and write specification files (JSON)."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from blueprint.spec.models import WorkflowSpec

MAX_FILE_BYTES = 1_000_000


class SpecFileError(ValueError):
    """The file is missing, too large or not a JSON object."""


def read_document(path: Path) -> dict[str, Any]:
    """Read a JSON object from ``path`` without checking it against the schema."""
    try:
        if path.stat().st_size > MAX_FILE_BYTES:
            raise SpecFileError(f"{path} is larger than {MAX_FILE_BYTES} bytes")
        data = json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError as error:
        raise SpecFileError(f"{path} does not exist") from error
    except (OSError, UnicodeDecodeError, json.JSONDecodeError) as error:
        raise SpecFileError(f"{path} is not readable JSON: {error}") from error
    if not isinstance(data, dict):
        raise SpecFileError(f"{path} must contain a JSON object")
    return data


def load_spec(path: Path) -> WorkflowSpec:
    """Read and parse a specification file. Raises ``pydantic.ValidationError`` on bad shape."""
    return WorkflowSpec.model_validate(read_document(path))
