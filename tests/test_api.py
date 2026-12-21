"""Tests for the HTTP API."""

from __future__ import annotations

import base64
import hashlib
from pathlib import Path
from typing import Any

from fastapi.testclient import TestClient

from blueprint.api import create_app
from blueprint.settings import Settings


def test_health_and_security_headers(client: TestClient) -> None:
    response = client.get("/api/health")
    assert response.json()["status"] == "ok"
    assert response.headers["x-content-type-options"] == "nosniff"
    assert response.headers["x-frame-options"] == "DENY"


def test_list_and_get_specs(client: TestClient) -> None:
    [summary] = client.get("/api/specs").json()
    assert summary["id"] == "order_refund"
    assert summary["updated_at"]
    assert len(summary["preview"]["nodes"]) == summary["states"]
    spec = client.get("/api/specs/order_refund").json()
    assert spec["initial_state"] == "pending_payment"
    assert client.get("/api/specs/missing").status_code == 404
    assert client.get("/api/specs/..%2F..%2Fetc").status_code in (400, 404)
    assert client.get("/api/specs/BAD").status_code == 400


def test_save_and_delete(
    client: TestClient, workspace: Path, order_document: dict[str, Any]
) -> None:
    order_document["id"] = "order_copy"
    order_document["states"].append({"id": "limbo"})
    response = client.put("/api/specs/order_copy", json=order_document)
    assert response.status_code == 200
    report = response.json()["report"]
    assert report["valid"] and report["warnings"] == 2
    assert (workspace / "order_copy.json").is_file()

    assert client.delete("/api/specs/order_copy").status_code == 204
    assert not (workspace / "order_copy.json").exists()
    assert client.delete("/api/specs/order_copy").status_code == 404


def test_save_rejects_mismatched_or_malformed_specs(
    client: TestClient, order_document: dict[str, Any]
) -> None:
    assert client.put("/api/specs/other", json=order_document).status_code == 400
    order_document["states"] = "nope"
    assert client.put("/api/specs/order_refund", json=order_document).status_code == 422


def test_validate_returns_schema_errors_as_issues(client: TestClient) -> None:
    report = client.post("/api/validate", json={"id": "x"}).json()
    assert not report["valid"]
    assert {issue["code"] for issue in report["issues"]} == {"SCHEMA_ERROR"}


def test_simulate(client: TestClient, order_document: dict[str, Any]) -> None:
    body = {
        "spec": order_document,
        "steps": [{"event": "payment_succeeded"}, {"event": "ship"}],
        "context": {"order_total": 30},
    }
    result = client.post("/api/simulate", json=body).json()
    assert result["status"] == "completed"
    assert result["final_state"] == "shipped"

    body["context"] = {"order_total": "thirty"}
    assert client.post("/api/simulate", json=body).status_code == 422


def test_scenarios_mermaid_and_diff(client: TestClient, order_document: dict[str, Any]) -> None:
    suite = client.post("/api/scenarios", json=order_document).json()
    assert suite["covered"] == suite["total"]
    mermaid = client.post("/api/export/mermaid", json=order_document).json()["mermaid"]
    assert mermaid.startswith("stateDiagram-v2")
    after = {**order_document, "name": "Renamed"}
    diff = client.post("/api/diff", json={"before": order_document, "after": after}).json()
    assert diff["fields"] == ["name"]


def test_large_bodies_are_rejected(client: TestClient) -> None:
    response = client.post("/api/validate", json={"padding": "x" * 300_000})
    assert response.status_code == 413


def test_cors_only_allows_configured_origins(client: TestClient) -> None:
    allowed = client.options(
        "/api/specs",
        headers={"Origin": "http://localhost:3000", "Access-Control-Request-Method": "GET"},
    )
    assert allowed.headers["access-control-allow-origin"] == "http://localhost:3000"
    denied = client.options(
        "/api/specs",
        headers={"Origin": "https://evil.example", "Access-Control-Request-Method": "GET"},
    )
    assert "access-control-allow-origin" not in denied.headers


def test_serves_the_built_editor_with_a_csp(tmp_path: Path) -> None:
    ui = tmp_path / "ui"
    ui.mkdir()
    (ui / "index.html").write_text(
        "<!doctype html><title>Blueprint</title>"
        '<script src="/app.js" async></script><script>start()</script>'
    )
    client = TestClient(create_app(Settings(workspace=tmp_path, ui_dir=ui)))
    response = client.get("/")
    assert "Blueprint" in response.text
    policy = response.headers["content-security-policy"]
    assert "default-src 'self'" in policy
    assert "content-security-policy" not in client.get("/api/health").headers

    # Only the inline script that is part of the build may run, pinned by its hash.
    digest = base64.b64encode(hashlib.sha256(b"start()").digest()).decode()
    script_src = policy.split("script-src ")[1].split(";")[0]
    assert script_src == f"'self' 'sha256-{digest}'"
    assert "unsafe-inline" not in script_src


def test_the_csp_lets_the_page_reach_supabase_only_when_configured() -> None:
    from blueprint.api.app import content_security_policy

    assert "connect-src 'self';" in content_security_policy(None)
    hosted = content_security_policy(None, ("https://abc.supabase.co",))
    assert "connect-src 'self' https://abc.supabase.co;" in hosted
