"""Tests for the pull request review: git discovery, comparison and reports."""

from __future__ import annotations

import json
import subprocess
from pathlib import Path
from typing import Any

import pytest
from typer.testing import CliRunner

from blueprint.cli import app
from blueprint.review import (
    COMMENT_MARKER,
    FileChange,
    ReviewError,
    changes_since,
    review,
    to_annotations,
    to_markdown,
)
from tests.conftest import SPECS_DIR

ORDER = json.loads((SPECS_DIR / "order_refund.json").read_text())


def _text(document: dict[str, Any]) -> str:
    return json.dumps(document, indent=2) + "\n"


def _broken() -> dict[str, Any]:
    document: dict[str, Any] = json.loads(json.dumps(ORDER))
    document["transitions"][2]["event"] = "teleport"
    return document


def test_a_valid_change_passes_and_reports_what_changed() -> None:
    after = json.loads(json.dumps(ORDER))
    after["states"].append({"id": "on_hold", "name": "On hold", "terminal": True})
    after["transitions"].append(
        {"id": "hold", "source": "payment_failed", "target": "on_hold", "event": "ship"}
    )
    result = review([FileChange("specs/order.json", _text(ORDER), _text(after))])
    assert result.passed()
    file = result.files[0]
    assert file.status == "modified"
    assert file.diff is not None
    assert file.diff.states.added == ["on_hold"]
    assert "+1 states" in to_markdown(result)


def test_new_errors_fail_and_are_marked_as_new() -> None:
    result = review([FileChange("specs/order.json", _text(ORDER), _text(_broken()))])
    assert not result.passed()
    file = result.files[0]
    # The event is no longer used, so that is a second, new problem.
    assert [issue.code for issue in file.new_issues] == ["UNKNOWN_EVENT", "UNUSED_EVENT"]
    markdown = to_markdown(result)
    assert markdown.startswith(COMMENT_MARKER)
    assert "1 of 1 changed workflows need fixes" in markdown
    assert "🔴 error **new** | `UNKNOWN_EVENT`" in markdown


def test_fixing_an_error_is_counted() -> None:
    result = review([FileChange("specs/order.json", _text(_broken()), _text(ORDER))])
    assert result.passed()
    assert result.files[0].fixed == 2
    assert "2 fixed" in to_markdown(result)


def test_strict_mode_fails_on_warnings() -> None:
    after = json.loads(json.dumps(ORDER))
    after["states"].append({"id": "orphan", "name": "Orphan", "terminal": True})
    result = review([FileChange("a.json", None, _text(after))])
    assert result.passed()
    assert not result.passed(strict=True)
    assert "New workflow" in to_markdown(result)


def test_unreadable_and_deleted_files() -> None:
    result = review(
        [
            FileChange("broken.json", _text(ORDER), "{ not json"),
            FileChange("gone.json", _text(ORDER), None),
        ]
    )
    broken, gone = result.files
    assert broken.errors == 1
    assert gone.status == "deleted"
    assert gone.name == "Order and refund"
    markdown = to_markdown(result)
    assert "Removed" in markdown
    assert "Not comparable" in markdown


def test_no_changes() -> None:
    assert "No workflow specifications changed." in to_markdown(review([]))


def test_annotations_point_at_the_element_in_its_own_collection() -> None:
    document = _broken()
    # An event and a transition share the id 'retry_payment'; the unused event must
    # be pinned to the events list, not to the transition.
    document["transitions"][2]["event"] = "pay"
    text = _text(document)
    result = review([FileChange("specs/a,b.json", _text(ORDER), text)])
    commands = to_annotations(result)
    unused = next(command for command in commands if "UNUSED_EVENT" in command)
    line = int(unused.split("line=")[1].split("::")[0].split(",")[0])
    rows = text.splitlines()
    events_start = next(n for n, row in enumerate(rows) if row.strip().startswith('"events"'))
    transitions_start = next(
        n for n, row in enumerate(rows) if row.strip().startswith('"transitions"')
    )
    assert events_start < line <= transitions_start
    assert unused.startswith("::warning file=specs/a%2Cb.json,")
    assert "%0A" in unused  # the hint is on its own line


# --------------------------------------------------------------------------- #
# Against a real git repository
# --------------------------------------------------------------------------- #


def _git(repo: Path, *args: str) -> None:
    subprocess.run(["git", *args], cwd=repo, check=True, capture_output=True)  # noqa: S603, S607


@pytest.fixture
def repo(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    _git(tmp_path, "init", "-q", "-b", "main")
    _git(tmp_path, "config", "user.email", "test@example.com")
    _git(tmp_path, "config", "user.name", "Test")
    (tmp_path / "specs").mkdir()
    (tmp_path / "specs" / "order.json").write_text(_text(ORDER))
    (tmp_path / "package.json").write_text('{"name": "not-a-spec"}\n')
    _git(tmp_path, "add", ".")
    _git(tmp_path, "commit", "-q", "-m", "base")
    _git(tmp_path, "checkout", "-q", "-b", "feature")
    monkeypatch.chdir(tmp_path)
    return tmp_path


def test_changes_since_finds_only_changed_specifications(repo: Path) -> None:
    (repo / "specs" / "order.json").write_text(_text(_broken()))
    (repo / "package.json").write_text('{"name": "changed"}\n')
    (repo / "specs" / "notes.txt").write_text("not json")
    _git(repo, "add", ".")
    _git(repo, "commit", "-q", "-m", "change")
    changes = changes_since("main")
    assert [change.path for change in changes] == ["specs/order.json"]
    assert changes[0].before == _text(ORDER)


def test_changes_since_rejects_an_unknown_base(repo: Path) -> None:
    with pytest.raises(ReviewError):
        changes_since("no-such-branch")


def test_review_command(repo: Path) -> None:
    runner = CliRunner()
    clean = runner.invoke(app, ["review", "--base", "main"])
    assert clean.exit_code == 0
    assert "No workflow specifications changed" in clean.output

    (repo / "specs" / "order.json").write_text(_text(_broken()))
    report = repo / "review.md"
    failed = runner.invoke(app, ["review", "--base", "main", "--out", str(report)])
    assert failed.exit_code == 1
    assert "UNKNOWN_EVENT" in failed.output
    assert report.read_text().startswith(COMMENT_MARKER)

    github = runner.invoke(app, ["review", "specs", "--base", "main", "--format", "github"])
    assert github.output.startswith("::error file=specs/order.json,")

    markdown = runner.invoke(app, ["review", "--base", "main", "--format", "markdown"])
    assert "## Blueprint review" in markdown.output

    assert runner.invoke(app, ["review", "--format", "xml"]).exit_code == 2
    assert runner.invoke(app, ["review", "--base", "nope"]).exit_code == 2
