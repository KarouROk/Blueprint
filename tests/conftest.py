"""Shared fixtures."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest

from blueprint.spec import WorkflowSpec

SPECS_DIR = Path(__file__).resolve().parents[1] / "specs"


@pytest.fixture
def order_document() -> dict[str, Any]:
    data: dict[str, Any] = json.loads((SPECS_DIR / "order_refund.json").read_text())
    return data


@pytest.fixture
def order_spec(order_document: dict[str, Any]) -> WorkflowSpec:
    return WorkflowSpec.model_validate(order_document)
