"""HTTP endpoints. Each one is a thin wrapper around an engine function."""

from __future__ import annotations

from typing import Annotated, Any

from fastapi import APIRouter, Body, Depends, HTTPException, Request, Response, status
from pydantic import BaseModel, Field

from blueprint import __version__
from blueprint.engine import (
    ScenarioSuite,
    SimulationInputError,
    SimulationResult,
    SpecDiff,
    Step,
    ValidationReport,
    diff_specs,
    generate_scenarios,
    simulate,
    to_mermaid,
    validate_document,
    validate_spec,
)
from blueprint.engine.simulation import MAX_STEPS
from blueprint.spec import Value, WorkflowSpec
from blueprint.workspace import (
    InvalidSpecIdError,
    SpecNotFoundError,
    SpecSummary,
    Workspace,
)

router = APIRouter()


def get_workspace(request: Request) -> Workspace:
    workspace: Workspace = request.app.state.workspace
    return workspace


WorkspaceDep = Annotated[Workspace, Depends(get_workspace)]


class SaveResult(BaseModel):
    spec: WorkflowSpec
    report: ValidationReport


class SimulateRequest(BaseModel):
    spec: WorkflowSpec
    steps: list[Step] = Field(default_factory=list, max_length=MAX_STEPS)
    context: dict[str, Value] = Field(default_factory=dict)


class DiffRequest(BaseModel):
    before: WorkflowSpec
    after: WorkflowSpec


class MermaidResult(BaseModel):
    mermaid: str


@router.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok", "version": __version__}


@router.get("/schema")
def schema() -> dict[str, Any]:
    """JSON Schema of the specification format."""
    return WorkflowSpec.model_json_schema()


@router.get("/specs")
def list_specs(workspace: WorkspaceDep) -> list[SpecSummary]:
    return workspace.list()


@router.get("/specs/{spec_id}")
def get_spec(spec_id: str, workspace: WorkspaceDep) -> WorkflowSpec:
    try:
        return workspace.load(spec_id)
    except InvalidSpecIdError as error:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, str(error)) from error
    except SpecNotFoundError as error:
        raise HTTPException(status.HTTP_404_NOT_FOUND, str(error)) from error


@router.put("/specs/{spec_id}")
def save_spec(spec_id: str, spec: WorkflowSpec, workspace: WorkspaceDep) -> SaveResult:
    """Save a spec. Drafts with semantic errors are allowed; the report lists them."""
    if spec.id != spec_id:
        raise HTTPException(
            status.HTTP_400_BAD_REQUEST,
            f"the URL id '{spec_id}' does not match spec id '{spec.id}'",
        )
    try:
        workspace.save(spec)
    except InvalidSpecIdError as error:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, str(error)) from error
    return SaveResult(spec=spec, report=validate_spec(spec))


@router.delete("/specs/{spec_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_spec(spec_id: str, workspace: WorkspaceDep) -> Response:
    try:
        workspace.delete(spec_id)
    except InvalidSpecIdError as error:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, str(error)) from error
    except SpecNotFoundError as error:
        raise HTTPException(status.HTTP_404_NOT_FOUND, str(error)) from error
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.post("/validate")
def validate(document: Annotated[dict[str, Any], Body()]) -> ValidationReport:
    """Validate any JSON document. Schema problems are returned as issues, not as a 422."""
    return validate_document(document)[1]


@router.post("/simulate")
def run_simulation(request: SimulateRequest) -> SimulationResult:
    try:
        return simulate(request.spec, request.steps, request.context)
    except SimulationInputError as error:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, str(error)) from error


@router.post("/scenarios")
def scenarios(spec: WorkflowSpec) -> ScenarioSuite:
    return generate_scenarios(spec)


@router.post("/export/mermaid")
def export_mermaid(spec: WorkflowSpec) -> MermaidResult:
    return MermaidResult(mermaid=to_mermaid(spec))


@router.post("/diff")
def diff(request: DiffRequest) -> SpecDiff:
    return diff_specs(request.before, request.after)
