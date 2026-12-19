"""MCP server that gives AI coding agents access to Blueprint specifications.

Agents connect over stdio (``blueprint mcp``) and get tools to read the
specs in a workspace, check a draft, ask which events are allowed in a state,
run scenarios and fetch test plans. All answers come from the deterministic
engine, so an agent can verify its understanding instead of guessing.
"""

from __future__ import annotations

import json
from typing import Any

from mcp.server.mcpserver import MCPServer
from mcp.server.mcpserver.exceptions import ResourceError, ToolError
from pydantic import ValidationError

from blueprint import __version__
from blueprint.engine import (
    ScenarioSuite,
    SimulationInputError,
    SimulationResult,
    Step,
    ValidationReport,
    available_events,
    generate_scenarios,
    simulate,
    to_mermaid,
    validate_document,
)
from blueprint.engine.simulation import AvailableEvent
from blueprint.spec import WorkflowSpec
from blueprint.workspace import SpecSummary, Workspace, WorkspaceError

INSTRUCTIONS = """\
Blueprint holds the specifications (state machines with guards and rules) that
describe how this project's workflows must behave. Treat them as the contract:
before implementing or changing a workflow, read its spec with `get_spec`, use
`allowed_events` and `simulate` to check behaviour, and use
`generate_test_scenarios` to derive tests. Validate drafts with `validate_spec`
before saving them with `save_spec`.
"""


def create_mcp_server(workspace: Workspace) -> MCPServer:
    """Build an MCP server exposing ``workspace``."""
    server = MCPServer("blueprint", version=__version__, instructions=INSTRUCTIONS)

    def load(spec_id: str) -> WorkflowSpec:
        try:
            return workspace.load(spec_id)
        except (WorkspaceError, ValidationError, ValueError) as error:
            raise ToolError(str(error)) from error

    @server.tool()
    def list_specs() -> list[SpecSummary]:
        """List the specifications in the workspace with their validation status."""
        return workspace.list()

    @server.tool()
    def get_spec(spec_id: str) -> WorkflowSpec:
        """Return the full specification: states, events, transitions, guards and rules."""
        return load(spec_id)

    @server.tool()
    def validate_spec(spec: dict[str, Any]) -> ValidationReport:
        """Validate a draft specification and return every issue with a fix hint."""
        return validate_document(spec)[1]

    @server.tool()
    def save_spec(spec: dict[str, Any]) -> ValidationReport:
        """Save a specification to the workspace. Specs with errors are refused."""
        parsed, report = validate_document(spec)
        if parsed is None or not report.valid:
            raise ToolError(
                "The spec has errors and was not saved: "
                + "; ".join(issue.message for issue in report.issues if issue.severity == "error")
            )
        workspace.save(parsed)
        return report

    @server.tool()
    def allowed_events(
        spec_id: str, state: str, context: dict[str, Any] | None = None
    ) -> list[AvailableEvent]:
        """List the events that can happen in a state, where they lead and whether their
        guard holds for the given variable values."""
        spec = load(spec_id)
        if spec.state(state) is None:
            raise ToolError(f"'{state}' is not a state of '{spec_id}'")
        return available_events(spec, state, {**spec.default_context(), **(context or {})})

    @server.tool(name="simulate")
    def simulate_tool(
        spec_id: str,
        events: list[str | dict[str, Any]],
        context: dict[str, Any] | None = None,
    ) -> SimulationResult:
        """Run events through a spec. Each event is a name or an object like
        {"event": "request_refund", "data": {"refund_amount": 20}, "actor": "customer"}."""
        spec = load(spec_id)
        try:
            steps = [
                Step(event=item) if isinstance(item, str) else Step.model_validate(item)
                for item in events
            ]
            return simulate(spec, steps, context)
        except (ValidationError, SimulationInputError) as error:
            raise ToolError(f"Invalid simulation input: {error}") from error

    @server.tool()
    def generate_test_scenarios(spec_id: str) -> ScenarioSuite:
        """Return event sequences that together cover every transition: a test plan."""
        return generate_scenarios(load(spec_id))

    @server.tool()
    def export_mermaid(spec_id: str) -> str:
        """Return the spec as a Mermaid state diagram for docs or pull requests."""
        return to_mermaid(load(spec_id))

    @server.resource("blueprint://specs/{spec_id}", mime_type="application/json")
    def spec_resource(spec_id: str) -> str:
        """A specification document."""
        try:
            return workspace.load(spec_id).model_dump_json(indent=2)
        except (WorkspaceError, ValidationError, ValueError) as error:
            raise ResourceError(str(error)) from error

    @server.prompt()
    def implement_workflow(spec_id: str, language: str = "Python") -> str:
        """Ask the agent to implement a workflow faithfully, with tests from the spec."""
        spec = load(spec_id)
        return (
            f"Implement the '{spec.name}' workflow in {language}.\n\n"
            "Follow the Blueprint specification below exactly: only the listed transitions "
            "are allowed, guards must be enforced, terminal states accept no events and the "
            "rules must hold in their states. Call `generate_test_scenarios` and turn every "
            "scenario into a test, plus one test per rejected event. Use `simulate` whenever "
            "you are unsure how the workflow should behave.\n\n"
            f"```json\n{json.dumps(spec.model_dump(mode='json', exclude_defaults=True), indent=2)}"
            "\n```"
        )

    return server
