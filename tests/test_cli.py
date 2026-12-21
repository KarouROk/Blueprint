"""Tests for the command-line interface."""

from __future__ import annotations

import json
from pathlib import Path

import pytest
from typer.testing import CliRunner

from blueprint.cli import app
from tests.conftest import SPECS_DIR

runner = CliRunner()
ORDER = str(SPECS_DIR / "order_refund.json")
DRAFT = str(SPECS_DIR / "subscription_draft.json")


def test_version() -> None:
    result = runner.invoke(app, ["--version"])
    assert result.exit_code == 0
    assert result.output.startswith("blueprint ")


def test_validate_passes_for_a_valid_spec() -> None:
    result = runner.invoke(app, ["validate", ORDER])
    assert result.exit_code == 0
    assert "is valid" in result.output


def test_validate_fails_for_a_spec_with_errors() -> None:
    result = runner.invoke(app, ["validate", ORDER, DRAFT, "--json"])
    assert result.exit_code == 1
    reports = json.loads(result.output)
    assert reports[ORDER]["valid"] is True
    assert reports[DRAFT]["valid"] is False


def test_strict_mode_fails_on_warnings(tmp_path: Path) -> None:
    document = json.loads(Path(ORDER).read_text())
    document["events"].append({"id": "never_used"})
    spec_file = tmp_path / "spec.json"
    spec_file.write_text(json.dumps(document))
    assert runner.invoke(app, ["validate", str(spec_file)]).exit_code == 0
    assert runner.invoke(app, ["validate", "--strict", str(spec_file)]).exit_code == 1


def test_unreadable_files_exit_with_status_2(tmp_path: Path) -> None:
    broken = tmp_path / "broken.json"
    broken.write_text("{not json")
    assert runner.invoke(app, ["validate", str(broken)]).exit_code == 2
    assert runner.invoke(app, ["validate", str(tmp_path / "missing.json")]).exit_code == 2
    assert runner.invoke(app, ["mermaid", str(broken)]).exit_code == 2


def test_simulate_reports_the_final_state() -> None:
    result = runner.invoke(
        app,
        ["simulate", ORDER, "-e", "payment_succeeded,ship", "--context", '{"order_total": 5}'],
    )
    assert result.exit_code == 0
    assert "Final state: shipped" in result.output


def test_simulate_fails_when_an_event_is_rejected() -> None:
    result = runner.invoke(app, ["simulate", ORDER, "-e", "ship", "--json"])
    assert result.exit_code == 1
    assert json.loads(result.output)["status"] == "rejected"


def test_simulate_reads_steps_from_a_file(tmp_path: Path) -> None:
    steps = tmp_path / "steps.json"
    steps.write_text(json.dumps([{"event": "cancel", "actor": "customer"}]))
    result = runner.invoke(app, ["simulate", ORDER, "--steps", str(steps), "--json"])
    assert json.loads(result.output)["final_state"] == "cancelled"


def test_simulate_rejects_bad_context() -> None:
    result = runner.invoke(app, ["simulate", ORDER, "--context", '{"nope": 1}'])
    assert result.exit_code == 2


def test_scenarios_and_mermaid() -> None:
    scenarios = runner.invoke(app, ["scenarios", ORDER])
    assert "12/12 transitions covered" in scenarios.output
    mermaid = runner.invoke(app, ["mermaid", ORDER])
    assert mermaid.output.startswith("stateDiagram-v2")


def test_diff(tmp_path: Path) -> None:
    document = json.loads(Path(ORDER).read_text())
    document["states"].append({"id": "on_hold"})
    newer = tmp_path / "newer.json"
    newer.write_text(json.dumps(document))
    result = runner.invoke(app, ["diff", ORDER, str(newer)])
    assert result.output.strip() == "+1 states"


def test_schema_is_valid_json() -> None:
    schema = json.loads(runner.invoke(app, ["schema"]).output)
    assert schema["title"] == "WorkflowSpec"
    assert "initial_state" in schema["required"]


def test_db_migrate_needs_a_database_url(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("BLUEPRINT_DATABASE_URL", raising=False)
    result = CliRunner().invoke(app, ["db", "migrate"])
    assert result.exit_code == 2
