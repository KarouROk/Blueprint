"""The template gallery: every template must be a clean, valid specification."""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from blueprint.engine import validate_spec
from blueprint.templates import CATEGORIES, TemplateNotFoundError, get_template, list_templates


@pytest.mark.parametrize("template_id", list(CATEGORIES))
def test_every_template_is_valid_without_warnings(template_id: str) -> None:
    spec = get_template(template_id)
    report = validate_spec(spec)
    assert report.valid, report.issues
    assert report.warnings == 0, report.issues
    assert spec.id == template_id


def test_list_templates_in_gallery_order() -> None:
    summaries = list_templates()
    assert [s.id for s in summaries] == list(CATEGORIES)
    assert all(s.description and s.states > 2 and s.actors for s in summaries)


def test_get_template_returns_a_copy() -> None:
    first = get_template("support_ticket")
    first.states.clear()
    assert get_template("support_ticket").states


def test_unknown_template() -> None:
    with pytest.raises(TemplateNotFoundError):
        get_template("nope")


def test_template_endpoints(client: TestClient) -> None:
    summaries = client.get("/api/templates").json()
    assert {s["id"] for s in summaries} == set(CATEGORIES)
    spec = client.get("/api/templates/purchase_approval").json()
    assert spec["initial_state"] == "draft"
    assert client.get("/api/templates/missing").status_code == 404
