"""Shared fixtures."""

from __future__ import annotations

import json
import shutil
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient

from blueprint.api import create_app
from blueprint.settings import Settings
from blueprint.spec import WorkflowSpec

SPECS_DIR = Path(__file__).resolve().parents[1] / "specs"


@pytest.fixture
def order_document() -> dict[str, Any]:
    data: dict[str, Any] = json.loads((SPECS_DIR / "order_refund.json").read_text())
    return data


@pytest.fixture
def order_spec(order_document: dict[str, Any]) -> WorkflowSpec:
    return WorkflowSpec.model_validate(order_document)


@pytest.fixture
def workspace(tmp_path: Path) -> Path:
    shutil.copy(SPECS_DIR / "order_refund.json", tmp_path)
    return tmp_path


@pytest.fixture
def client(workspace: Path) -> TestClient:
    settings = Settings(workspace=workspace, ui_dir=workspace / "no-ui", max_request_bytes=200_000)
    return TestClient(create_app(settings))
