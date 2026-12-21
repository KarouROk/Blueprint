"""The ``blueprint`` command-line interface.

The CLI is a thin layer over the engine. Its main use is automation: for
example ``blueprint validate specs/*.json`` exits with status 1 when a spec
has errors, so it can guard a CI pipeline.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Annotated, Any

import typer
from pydantic import ValidationError
from rich.console import Console
from rich.table import Table

from blueprint import __version__
from blueprint.engine import (
    SimulationInputError,
    Step,
    ValidationReport,
    diff_specs,
    generate_scenarios,
    simulate,
    to_mermaid,
    validate_document,
)
from blueprint.spec import WorkflowSpec
from blueprint.spec.files import SpecFileError, load_spec, read_document

app = typer.Typer(
    help="Blueprint: specification-driven development for humans and AI coding agents.",
    no_args_is_help=True,
    add_completion=False,
)
console = Console()
errors = Console(stderr=True)

SpecPath = Annotated[Path, typer.Argument(help="Path to a specification JSON file.")]
JsonFlag = Annotated[bool, typer.Option("--json", help="Print machine-readable JSON.")]

_STYLES = {"error": "bold red", "warning": "yellow", "info": "cyan"}


def _version(value: bool) -> None:
    if value:
        console.print(f"blueprint {__version__}")
        raise typer.Exit


@app.callback()
def main(
    version: Annotated[
        bool, typer.Option("--version", callback=_version, is_eager=True, help="Show the version.")
    ] = False,
) -> None:
    """Blueprint: specification-driven development for humans and AI coding agents."""


@app.command()
def validate(
    paths: Annotated[list[Path], typer.Argument(help="One or more specification files.")],
    strict: Annotated[bool, typer.Option(help="Treat warnings as failures too.")] = False,
    as_json: JsonFlag = False,
) -> None:
    """Check specifications and report every problem found."""
    failed = False
    reports: dict[str, Any] = {}
    for path in paths:
        report = validate_document(_read(path))[1]
        failed |= not report.valid or (strict and report.warnings > 0)
        if as_json:
            reports[str(path)] = report.model_dump(mode="json")
        else:
            _print_report(path, report)
    if as_json:
        console.print_json(data=reports)
    if failed:
        raise typer.Exit(1)


@app.command(name="simulate")
def simulate_command(
    path: SpecPath,
    events: Annotated[
        str, typer.Option("--events", "-e", help="Comma-separated events, e.g. 'pay,ship'.")
    ] = "",
    steps_file: Annotated[
        Path | None,
        typer.Option("--steps", help='JSON file with steps: [{"event": ..., "data": {...}}].'),
    ] = None,
    context: Annotated[
        str, typer.Option(help="Initial values as JSON, e.g. '{\"order_total\": 50}'.")
    ] = "{}",
    as_json: JsonFlag = False,
) -> None:
    """Run a sequence of events through a specification."""
    spec = _load(path)
    try:
        if steps_file is not None:
            raw_steps = json.loads(steps_file.read_text(encoding="utf-8"))
            steps = [Step.model_validate(item) for item in raw_steps]
        else:
            steps = [Step(event=name.strip()) for name in events.split(",") if name.strip()]
        result = simulate(spec, steps, json.loads(context))
    except (OSError, json.JSONDecodeError, ValidationError, SimulationInputError) as error:
        errors.print(f"[red]Invalid simulation input:[/red] {error}")
        raise typer.Exit(2) from error

    if as_json:
        console.print_json(result.model_dump_json())
    else:
        table = Table(title=f"Simulation of {spec.name}", show_lines=False)
        for column in ("#", "event", "from", "to", "result"):
            table.add_column(column)
        for step in result.steps:
            outcome = "[green]ok[/green]" if step.accepted else f"[red]{step.reason}[/red]"
            table.add_row(str(step.index + 1), step.event, step.source, step.target or "-", outcome)
        console.print(table)
        for violation in result.violations:
            console.print(
                f"[yellow]rule violated in '{violation.state}':[/yellow] {violation.message}"
            )
        style = "green" if result.status == "completed" else "red"
        console.print(
            f"[{style}]{result.message}[/{style}] Final state: [bold]{result.final_state}"
        )
        if result.available:
            names = ", ".join(sorted({a.event for a in result.available if a.enabled}))
            console.print(f"Next possible events: {names or 'none (all guards are false)'}")
    if result.status != "completed":
        raise typer.Exit(1)


@app.command()
def scenarios(path: SpecPath, as_json: JsonFlag = False) -> None:
    """Generate test scenarios that cover every transition."""
    suite = generate_scenarios(_load(path))
    if as_json:
        console.print_json(suite.model_dump_json())
        return
    console.print(f"[bold]{suite.covered}/{suite.total}[/bold] transitions covered")
    for scenario in suite.scenarios:
        console.print(f"\n[bold]{scenario.name}[/bold]")
        for number, step in enumerate(scenario.steps, start=1):
            guard = f"  [dim]requires {step.guard}[/dim]" if step.guard else ""
            console.print(f"  {number}. {step.event}: {step.source} -> {step.target}{guard}")
    if suite.uncovered:
        console.print(f"\n[yellow]Unreachable transitions:[/yellow] {', '.join(suite.uncovered)}")


@app.command()
def mermaid(
    path: SpecPath,
    guards: Annotated[bool, typer.Option(help="Show guards on transition labels.")] = True,
) -> None:
    """Print the specification as a Mermaid state diagram."""
    print(to_mermaid(_load(path), show_guards=guards), end="")  # plain text, no Rich markup


@app.command()
def diff(
    before: Annotated[Path, typer.Argument(help="The older specification.")],
    after: Annotated[Path, typer.Argument(help="The newer specification.")],
    as_json: JsonFlag = False,
) -> None:
    """Show what changed between two versions of a specification."""
    result = diff_specs(_load(before), _load(after))
    if as_json:
        console.print_json(result.model_dump_json())
    else:
        console.print(result.summary())


@app.command()
def review(
    paths: Annotated[
        list[str] | None,
        typer.Argument(help="Only look at these files or folders (git pathspecs)."),
    ] = None,
    base: Annotated[
        str, typer.Option(help="Branch or commit to compare with, e.g. origin/main.")
    ] = "origin/main",
    output: Annotated[
        str, typer.Option("--format", help="text, markdown or github (annotations).")
    ] = "text",
    out: Annotated[Path | None, typer.Option(help="Also write the Markdown report here.")] = None,
    strict: Annotated[bool, typer.Option(help="Treat warnings as failures too.")] = False,
) -> None:
    """Check every workflow specification changed since a base branch.

    Exits with 1 when a changed specification has errors, so it can gate a pull request.
    """
    from blueprint.review import ReviewError, changes_since, to_annotations, to_markdown
    from blueprint.review import review as review_changes

    if output not in ("text", "markdown", "github"):
        errors.print("[red]--format must be text, markdown or github.[/red]")
        raise typer.Exit(2)
    try:
        result = review_changes(changes_since(base, paths or ()))
    except ReviewError as error:
        errors.print(f"[red]Could not compare with {base}:[/red] {error}")
        raise typer.Exit(2) from error

    markdown = to_markdown(result, strict=strict)
    if out:
        out.write_text(markdown, encoding="utf-8")
    if output == "markdown":
        print(markdown, end="")
    elif output == "github":
        for command in to_annotations(result):
            print(command)
    elif not result.files:
        console.print(f"No workflow specifications changed since {base}.")
    for file in result.files if output == "text" else ():
        changes = "" if file.diff is None else f" [dim]({file.diff.summary()})[/dim]"
        if file.report is None:
            console.print(f"[dim]-[/dim] {file.path} was removed")
        else:
            _print_report(Path(file.path), file.report)
            if changes:
                console.print(f"  {file.status}{changes}")
    if not result.passed(strict):
        raise typer.Exit(1)


@app.command()
def schema() -> None:
    """Print the JSON Schema of the specification format."""
    print(json.dumps(WorkflowSpec.model_json_schema(), indent=2))


@app.command()
def serve(
    workspace: Annotated[Path, typer.Option(help="Folder with specification files.")] = Path(
        "specs"
    ),
    host: Annotated[str, typer.Option(help="Interface to bind.")] = "127.0.0.1",
    port: Annotated[int, typer.Option(help="Port to listen on.")] = 8000,
) -> None:
    """Start the API and the visual editor."""
    import uvicorn

    from blueprint.api import create_app
    from blueprint.settings import Settings

    settings = Settings(workspace=workspace)
    if host not in ("127.0.0.1", "localhost", "::1") and not settings.hosted:
        errors.print(
            "[yellow]Warning:[/yellow] the API has no authentication. Only expose it on a "
            "trusted network, or set BLUEPRINT_DATABASE_URL for hosted mode with sign-in."
        )
    if settings.resolved_ui_dir() is None:
        console.print("Editor not built: run `npm run build` in frontend/ or use `npm run dev`.")
    console.print(f"Blueprint is running on http://{host}:{port} (API docs at /docs)")
    uvicorn.run(create_app(settings), host=host, port=port, log_level="warning")


@app.command()
def mcp(
    workspace: Annotated[Path, typer.Option(help="Folder with specification files.")] = Path(
        "specs"
    ),
) -> None:
    """Run the MCP server over stdio so coding agents can use Blueprint's tools."""
    from blueprint.mcp_server import create_mcp_server
    from blueprint.workspace import Workspace

    create_mcp_server(Workspace(workspace)).run()


@app.command()
def generate(
    requirements: Annotated[str, typer.Argument(help="What the workflow should do, in prose.")],
    base: Annotated[
        Path | None, typer.Option("--from", help="Refine this existing spec instead.")
    ] = None,
    out: Annotated[Path | None, typer.Option(help="Where to write the accepted spec.")] = None,
    yes: Annotated[bool, typer.Option("--yes", "-y", help="Save without asking.")] = False,
) -> None:
    """Draft a specification with the configured language model, then review it."""
    from blueprint.assistant import LLMError, generate_spec, model_from_settings
    from blueprint.settings import Settings

    settings = Settings()
    model = model_from_settings(settings)
    if model is None:
        errors.print("[red]No model configured.[/red] Set BLUEPRINT_LLM_MODEL (see .env.example).")
        raise typer.Exit(2)
    base_spec = _load(base) if base else None
    with console.status(f"Drafting with {model.name}..."):
        try:
            result = generate_spec(
                model,
                requirements,
                base_spec=base_spec,
                max_attempts=settings.llm_max_attempts,
            )
        except LLMError as error:
            errors.print(f"[red]{error}[/red]")
            raise typer.Exit(1) from error

    rounds = ", ".join(f"#{a.number}: {a.errors}E/{a.warnings}W" for a in result.attempts)
    console.print(f"Attempts: {rounds}")
    if result.diff_summary:
        console.print(f"Changes: {result.diff_summary}")
    if result.spec is None:
        _print_report(Path("draft"), result.report)
        errors.print("[red]The model did not produce a usable specification.[/red]")
        raise typer.Exit(1)
    _print_report(Path(f"{result.spec.id}.json"), result.report)
    target = out or Path("specs") / f"{result.spec.id}.json"
    if yes or typer.confirm(f"Save to {target}?", default=False):
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(result.spec.to_json(), encoding="utf-8")
        console.print(f"[green]Saved {target}[/green]")


@app.command(name="eval")
def evaluate(
    cases: Annotated[Path, typer.Argument(help="Benchmark cases (JSON).")] = Path(
        "evals/cases.json"
    ),
    out: Annotated[Path | None, typer.Option(help="Also write the report as JSON.")] = None,
) -> None:
    """Score the assistant on benchmark cases with the configured model."""
    from blueprint.assistant import model_from_settings
    from blueprint.evaluation import load_cases, run_evaluation
    from blueprint.settings import Settings

    settings = Settings()
    model = model_from_settings(settings)
    if model is None:
        errors.print("[red]No model configured.[/red] Set BLUEPRINT_LLM_MODEL (see .env.example).")
        raise typer.Exit(2)

    report = run_evaluation(
        model,
        load_cases(cases),
        max_attempts=settings.llm_max_attempts,
        on_result=lambda r: console.print(f"  {r.case}: score {r.score:.2f} ({r.seconds}s)"),
    )
    table = Table(title=f"Evaluation of {report.model}")
    for column in ("case", "valid", "states", "transitions", "attempts", "score"):
        table.add_column(column)
    for r in report.cases:
        table.add_row(
            r.case,
            "yes" if r.valid else f"[red]no[/red] {r.failure or f'{r.errors} errors'}",
            f"{r.state_recall:.0%}",
            f"{r.transition_recall:.0%}",
            str(r.attempts),
            f"{r.score:.2f}",
        )
    console.print(table)
    console.print(
        f"validity {report.validity_rate:.0%} | state recall {report.state_recall:.0%} | "
        f"transition recall {report.transition_recall:.0%} | "
        f"mean attempts {report.mean_attempts} | [bold]score {report.score:.2f}[/bold]"
    )
    if out is not None:
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(report.model_dump_json(indent=2), encoding="utf-8")


# --------------------------------------------------------------------------- #
# Helpers
# --------------------------------------------------------------------------- #


def _read(path: Path) -> dict[str, Any]:
    try:
        return read_document(path)
    except SpecFileError as error:
        errors.print(f"[red]{error}[/red]")
        raise typer.Exit(2) from error


def _load(path: Path) -> WorkflowSpec:
    try:
        return load_spec(path)
    except SpecFileError as error:
        errors.print(f"[red]{error}[/red]")
        raise typer.Exit(2) from error
    except ValidationError as error:
        errors.print(
            f"[red]{path} does not match the Blueprint format.[/red] Run `blueprint "
            f"validate {path}` for details."
        )
        raise typer.Exit(2) from error


def _print_report(path: Path, report: ValidationReport) -> None:
    if not report.issues:
        console.print(f"[green]✓[/green] {path} is valid")
        return
    verdict = "[green]valid[/green]" if report.valid else "[red]invalid[/red]"
    console.print(
        f"{path} is {verdict}: {report.errors} error(s), {report.warnings} warning(s), "
        f"{report.infos} note(s)"
    )
    table = Table(show_header=True, header_style="bold", box=None, pad_edge=False)
    table.add_column("severity")
    table.add_column("code", no_wrap=True)
    table.add_column("where", no_wrap=True)
    table.add_column("message")
    for issue in report.issues:
        message = issue.message + (f"\n[dim]{issue.hint}[/dim]" if issue.hint else "")
        style = _STYLES[issue.severity]
        table.add_row(f"[{style}]{issue.severity}[/{style}]", issue.code, issue.path, message)
    console.print(table)


@app.command("waitlist")
def waitlist_command(
    as_csv: Annotated[
        bool, typer.Option("--csv", help="Print CSV, e.g. for a spreadsheet.")
    ] = False,
) -> None:
    """List the people who joined the waitlist from the landing page."""
    import csv
    import sys

    from blueprint.settings import Settings
    from blueprint.waitlist import FileWaitlist, to_csv_rows

    entries = FileWaitlist(Settings().data_dir / "waitlist.jsonl").entries()
    if as_csv:
        csv.writer(sys.stdout).writerows(to_csv_rows(entries))
        return
    table = Table("joined", "email", "company", "role", "first workflow")
    for entry in entries:
        table.add_row(
            entry.created_at.date().isoformat(),
            entry.email,
            entry.company,
            entry.role,
            entry.use_case[:60],
        )
    console.print(table)
    console.print(f"{len(entries)} sign-up(s)")


db_app = typer.Typer(help="Manage the hosted-mode Postgres database.", no_args_is_help=True)
app.add_typer(db_app, name="db")


@db_app.command("migrate")
def db_migrate() -> None:
    """Create or update the tables, using BLUEPRINT_DATABASE_URL.

    On Supabase you can instead run `supabase db push`: the same SQL is linked
    from supabase/migrations.
    """
    from blueprint.cloud.db import Database
    from blueprint.settings import Settings

    settings = Settings()
    if settings.database_url is None:
        errors.print("Set BLUEPRINT_DATABASE_URL first.")
        raise typer.Exit(2)
    database = Database(settings.database_url.get_secret_value())
    try:
        applied = database.migrate()
    finally:
        database.close()
    console.print(f"Applied {len(applied)} migration(s)." if applied else "Already up to date.")
    for name in applied:
        console.print(f"  {name}")
