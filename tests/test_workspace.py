"""Tests for the file-based workspace."""

from __future__ import annotations

from pathlib import Path

import pytest

from blueprint.spec import WorkflowSpec
from blueprint.workspace import InvalidSpecIdError, SpecNotFoundError, Workspace


def test_save_load_list_delete(tmp_path: Path, order_spec: WorkflowSpec) -> None:
    workspace = Workspace(tmp_path / "specs")
    assert workspace.list() == []

    path = workspace.save(order_spec)
    assert path == (tmp_path / "specs" / "order_refund.json").resolve()
    assert workspace.load("order_refund") == order_spec
    assert workspace.exists("order_refund")

    [summary] = workspace.list()
    assert summary.id == "order_refund"
    assert summary.valid
    assert summary.states == 9

    workspace.delete("order_refund")
    assert not workspace.exists("order_refund")
    with pytest.raises(SpecNotFoundError):
        workspace.load("order_refund")
    with pytest.raises(SpecNotFoundError):
        workspace.delete("order_refund")


@pytest.mark.parametrize(
    "spec_id", ["../secrets", "..", "a/b", "/etc/passwd", "UPPER", "with space", "x" * 80, ""]
)
def test_ids_cannot_escape_the_workspace(tmp_path: Path, spec_id: str) -> None:
    with pytest.raises(InvalidSpecIdError):
        Workspace(tmp_path).path_for(spec_id)


def test_save_leaves_no_temporary_files(tmp_path: Path, order_spec: WorkflowSpec) -> None:
    workspace = Workspace(tmp_path)
    workspace.save(order_spec)
    workspace.save(order_spec)
    assert [p.name for p in tmp_path.iterdir()] == ["order_refund.json"]


def test_unreadable_files_are_listed_but_flagged(tmp_path: Path) -> None:
    (tmp_path / "broken.json").write_text("{oops")
    (tmp_path / "Not-A-Spec.json").write_text("{}")
    (tmp_path / "notes.txt").write_text("ignored")
    [summary] = Workspace(tmp_path).list()
    assert summary.id == "broken"
    assert not summary.readable
