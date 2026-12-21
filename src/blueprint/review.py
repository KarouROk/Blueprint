"""Review the workflow specifications changed on a branch, for pull request checks.

``changes_since`` asks git which specification files differ from a base revision,
``review`` validates each one and compares it with its previous version, and the
``to_markdown`` / ``to_annotations`` functions turn the result into a pull request
comment and GitHub Actions annotations. Everything except ``changes_since`` is pure.
"""

from __future__ import annotations

import json
import subprocess
from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Literal

from pydantic import BaseModel, ValidationError

from blueprint.engine.diff import SpecDiff, diff_specs
from blueprint.engine.validation import Issue, ValidationReport, validate_document
from blueprint.spec import WorkflowSpec
from blueprint.spec.files import MAX_FILE_BYTES

#: Hidden marker that lets the action find and update its own comment.
COMMENT_MARKER = "<!-- blueprint-review -->"

Status = Literal["added", "modified", "deleted"]


class ReviewError(Exception):
    """Git could not tell what changed, e.g. because the base revision is missing."""


@dataclass(frozen=True)
class FileChange:
    """One specification file before and after the change (``None`` when absent)."""

    path: str
    before: str | None
    after: str | None


class FileReview(BaseModel):
    path: str
    status: Status
    name: str = ""
    report: ValidationReport | None = None
    new_issues: list[Issue] = []
    fixed: int = 0
    diff: SpecDiff | None = None
    #: 1-based line of each issue's element in the new file, for annotations.
    lines: dict[int, int] = {}

    @property
    def errors(self) -> int:
        return self.report.errors if self.report else 0

    @property
    def warnings(self) -> int:
        return self.report.warnings if self.report else 0


class Review(BaseModel):
    files: list[FileReview]

    @property
    def errors(self) -> int:
        return sum(file.errors for file in self.files)

    @property
    def warnings(self) -> int:
        return sum(file.warnings for file in self.files)

    def passed(self, strict: bool = False) -> bool:
        return self.errors == 0 and not (strict and self.warnings)


# --------------------------------------------------------------------------- #
# Reviewing
# --------------------------------------------------------------------------- #


def review(changes: Iterable[FileChange]) -> Review:
    return Review(files=[_review_file(change) for change in changes])


def _review_file(change: FileChange) -> FileReview:
    before = _parse(change.before)
    if change.after is None:
        return FileReview(path=change.path, status="deleted", name=_name(before))
    after = _parse(change.after)
    status: Status = "added" if change.before is None else "modified"
    if after is None:
        issue = Issue(
            code="SCHEMA_ERROR",
            severity="error",
            message="The file is not a JSON object.",
            hint="Fix the JSON syntax; `blueprint validate` shows where it breaks.",
        )
        report = ValidationReport.from_issues([issue])
        return FileReview(path=change.path, status=status, report=report, new_issues=[issue])

    spec, report = validate_document(after)
    old_report = validate_document(before)[1] if before is not None else None
    old_keys = {_key(issue) for issue in old_report.issues} if old_report else set()
    new_keys = {_key(issue) for issue in report.issues}
    return FileReview(
        path=change.path,
        status=status,
        name=_name(after),
        report=report,
        new_issues=[issue for issue in report.issues if _key(issue) not in old_keys],
        fixed=len(old_keys - new_keys),
        diff=_diff(before, spec),
        lines=_lines(change.after, report.issues),
    )


def _parse(text: str | None) -> dict[str, Any] | None:
    if text is None:
        return None
    try:
        data = json.loads(text)
    except json.JSONDecodeError:
        return None
    return data if isinstance(data, dict) else None


def _name(document: dict[str, Any] | None) -> str:
    name = (document or {}).get("name")
    return name if isinstance(name, str) else ""


def _key(issue: Issue) -> tuple[str, str]:
    # Paths hold list positions that shift when items are inserted, so an issue is
    # identified by its element where it has one.
    return issue.code, issue.element or issue.path


def _diff(before: dict[str, Any] | None, after: WorkflowSpec | None) -> SpecDiff | None:
    if before is None or after is None:
        return None
    try:
        return diff_specs(WorkflowSpec.model_validate(before), after)
    except ValidationError:
        return None


def _lines(text: str, issues: Sequence[Issue]) -> dict[int, int]:
    """Find the line declaring each issue's element, e.g. ``"id": "ship"``.

    Ids are only unique within a collection (an event and a transition may share
    one), so the search starts at the collection the issue's path names.
    """
    rows = text.splitlines()
    found: dict[int, int] = {}
    for index, issue in enumerate(issues):
        if not issue.element:
            continue
        collection = json.dumps(issue.path.split("[")[0].split(".")[0])
        start = next(
            (n for n, row in enumerate(rows) if row.lstrip().startswith(collection + ":")), 0
        )
        needle = json.dumps(issue.element)
        for number, row in enumerate(rows[start:], start=start + 1):
            if '"id"' in row and needle in row:
                found[index] = number
                break
    return found


# --------------------------------------------------------------------------- #
# Reading changes from git
# --------------------------------------------------------------------------- #


def changes_since(
    base: str, pathspecs: Sequence[str] = (), cwd: Path | None = None
) -> list[FileChange]:
    """Specification files that differ between ``base`` and the working tree.

    The comparison starts from the merge base, so commits added to the base branch
    after the work started do not show up as changes. Only JSON objects with
    ``states`` and ``initial_state`` count as specifications.
    """
    root = Path(_git(["rev-parse", "--show-toplevel"], cwd).strip())
    start = _git(["merge-base", base, "HEAD"], root).strip()
    listing = _git(
        ["diff", "--name-status", "--no-renames", "-z", start, "--", *(pathspecs or ["*.json"])],
        root,
    )
    fields = listing.split("\0")
    changes = []
    for status, path in zip(fields[0::2], fields[1::2], strict=False):
        if not path.endswith(".json"):
            continue
        before = None if status == "A" else _show(start, path, root)
        after = None if status == "D" else _read(root / path)
        if _is_spec(before) or _is_spec(after):
            changes.append(FileChange(path, before, after))
    return changes


def _git(args: list[str], cwd: Path | None) -> str:
    try:
        result = subprocess.run(  # noqa: S603 - fixed program, arguments are not shell-parsed
            ["git", *args],  # noqa: S607 - git is looked up on PATH on purpose
            cwd=cwd,
            capture_output=True,
            text=True,
            check=True,
        )
    except FileNotFoundError as error:
        raise ReviewError("git is not installed") from error
    except subprocess.CalledProcessError as error:
        raise ReviewError(error.stderr.strip() or f"git {args[0]} failed") from error
    return result.stdout


def _show(revision: str, path: str, root: Path) -> str | None:
    try:
        return _git(["show", f"{revision}:{path}"], root)
    except ReviewError:
        return None


def _read(path: Path) -> str | None:
    try:
        if path.stat().st_size > MAX_FILE_BYTES:
            return None
        return path.read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError):
        return None


def _is_spec(text: str | None) -> bool:
    data = _parse(text)
    return data is not None and "states" in data and "initial_state" in data


# --------------------------------------------------------------------------- #
# Reports
# --------------------------------------------------------------------------- #

_ICONS = {"error": "🔴", "warning": "🟡", "info": "🔵"}


def to_markdown(result: Review, strict: bool = False) -> str:
    """A pull request comment: a verdict, one row per workflow, then the details."""
    lines = [COMMENT_MARKER, "## Blueprint review", ""]
    if not result.files:
        lines.append("No workflow specifications changed.")
        return "\n".join(lines) + "\n"

    count = len(result.files)
    failing = [file for file in result.files if file.errors or (strict and file.warnings)]
    if failing:
        lines.append(f"**{len(failing)} of {count} changed workflows need fixes before merging.**")
    else:
        lines.append(f"**{_plural(count, 'changed workflow')} checked, no errors.**")
    lines += ["", "| Workflow | Result | What changed |", "| --- | --- | --- |"]
    for file in result.files:
        title = f"`{file.path}`" + (f"<br>{_cell(file.name)}" if file.name else "")
        lines.append(f"| {title} | {_verdict(file)} | {_changes(file)} |")

    for file in result.files:
        if not file.report or not file.report.issues:
            continue
        new = {_key(issue) for issue in file.new_issues}
        lines += [
            "",
            f"### `{file.path}`",
            "",
            "| | Code | Where | Problem |",
            "| --- | --- | --- | --- |",
        ]
        for issue in file.report.issues:
            tag = " **new**" if _key(issue) in new and file.status == "modified" else ""
            problem = _cell(issue.message) + (f"<br>_{_cell(issue.hint)}_" if issue.hint else "")
            lines.append(
                f"| {_ICONS[issue.severity]} {issue.severity}{tag} | `{issue.code}` "
                f"| `{issue.path or '-'}` | {problem} |"
            )
    lines += ["", "<sub>Checked by Blueprint. Run `blueprint review` to see this locally.</sub>"]
    return "\n".join(lines) + "\n"


def _verdict(file: FileReview) -> str:
    if file.status == "deleted":
        return "Removed"
    parts = []
    if file.errors:
        parts.append(f"🔴 {_plural(file.errors, 'error')}")
    if file.warnings:
        parts.append(f"🟡 {_plural(file.warnings, 'warning')}")
    verdict = ", ".join(parts) if parts else "✅ Valid"
    if file.status == "modified" and file.fixed:
        verdict += f"<br>{file.fixed} fixed"
    return verdict


def _changes(file: FileReview) -> str:
    if file.status == "added":
        return "New workflow"
    if file.status == "deleted":
        return "-"
    if file.diff is None:
        return "Not comparable: one version does not match the format"
    return "No structural change" if file.diff.empty else _cell(file.diff.summary())


def to_annotations(result: Review) -> list[str]:
    """GitHub Actions workflow commands that pin each problem to its file and line."""
    commands = []
    for file in result.files:
        if not file.report:
            continue
        for index, issue in enumerate(file.report.issues):
            level = "notice" if issue.severity == "info" else issue.severity
            props = {
                "file": file.path,
                "title": f"{issue.code} ({issue.path})" if issue.path else issue.code,
            }
            if index in file.lines:
                props["line"] = str(file.lines[index])
            message = issue.message + (f"\n{issue.hint}" if issue.hint else "")
            joined = ",".join(f"{key}={_escape(value, True)}" for key, value in props.items())
            commands.append(f"::{level} {joined}::{_escape(message)}")
    return commands


def _escape(value: str, property_: bool = False) -> str:
    value = value.replace("%", "%25").replace("\r", "%0D").replace("\n", "%0A")
    return value.replace(":", "%3A").replace(",", "%2C") if property_ else value


def _cell(text: str) -> str:
    return text.replace("|", "\\|").replace("\n", " ")


def _plural(count: int, word: str) -> str:
    return f"{count} {word}{'' if count == 1 else 's'}"
