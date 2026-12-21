"""HTTP endpoints. Each one is a thin wrapper around an engine function."""

from __future__ import annotations

import json
from collections.abc import Iterator
from typing import Annotated, Any

from fastapi import APIRouter, Body, HTTPException, Request, Response, status
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field

from blueprint import __version__
from blueprint.api.context import ContextDep, get_context
from blueprint.assistant import (
    ChatModel,
    GenerationResult,
    LLMError,
    generate_spec,
    stream_generation,
)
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
from blueprint.store import InvalidSpecIdError, LimitReachedError, SpecNotFoundError, SpecSummary
from blueprint.templates import (
    TemplateNotFoundError,
    TemplateSummary,
    get_template,
    list_templates,
)
from blueprint.waitlist import WaitlistSignup, WaitlistStore, entry_from

router = APIRouter()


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
def list_specs(context: ContextDep) -> list[SpecSummary]:
    return context.store.list()


@router.get("/specs/{spec_id}")
def get_spec(spec_id: str, context: ContextDep) -> WorkflowSpec:
    try:
        return context.store.load(spec_id)
    except InvalidSpecIdError as error:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, str(error)) from error
    except SpecNotFoundError as error:
        raise HTTPException(status.HTTP_404_NOT_FOUND, str(error)) from error


@router.put("/specs/{spec_id}")
def save_spec(spec_id: str, spec: WorkflowSpec, context: ContextDep) -> SaveResult:
    """Save a spec. Drafts with semantic errors are allowed; the report lists them."""
    if spec.id != spec_id:
        raise HTTPException(
            status.HTTP_400_BAD_REQUEST,
            f"the URL id '{spec_id}' does not match spec id '{spec.id}'",
        )
    try:
        context.store.save(spec)
    except InvalidSpecIdError as error:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, str(error)) from error
    return SaveResult(spec=spec, report=validate_spec(spec))


@router.delete("/specs/{spec_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_spec(spec_id: str, context: ContextDep) -> Response:
    try:
        context.store.delete(spec_id)
    except InvalidSpecIdError as error:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, str(error)) from error
    except SpecNotFoundError as error:
        raise HTTPException(status.HTTP_404_NOT_FOUND, str(error)) from error
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.get("/templates")
def templates() -> list[TemplateSummary]:
    return list_templates()


@router.get("/templates/{template_id}")
def template(template_id: str) -> WorkflowSpec:
    try:
        return get_template(template_id)
    except TemplateNotFoundError as error:
        raise HTTPException(
            status.HTTP_404_NOT_FOUND, f"template '{template_id}' does not exist"
        ) from error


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


class AssistantStatus(BaseModel):
    enabled: bool
    model: str | None = None


class GenerateRequest(BaseModel):
    requirements: str = Field(min_length=1, max_length=8000)
    base_spec: WorkflowSpec | None = None
    feedback: str = Field(default="", max_length=4000)


@router.get("/assistant")
def assistant_status(request: Request) -> AssistantStatus:
    model: ChatModel | None = request.app.state.chat_model
    return AssistantStatus(enabled=model is not None, model=model.name if model else None)


def _require_model(request: Request) -> ChatModel:
    if request.app.state.database is not None:
        # Hosted: model calls cost money, so only signed-in members of a paid plan get them.
        context = get_context(request)
        if (
            context.org is not None
            and not request.app.state.database.limits(context.org)["assistant"]
        ):
            raise LimitReachedError("The assistant is part of the Team plan. Upgrade to use it.")
    model: ChatModel | None = request.app.state.chat_model
    if model is None:
        raise HTTPException(
            status.HTTP_503_SERVICE_UNAVAILABLE,
            "The assistant is not configured. Set BLUEPRINT_LLM_MODEL (and an endpoint/key).",
        )
    return model


@router.post("/assistant/generate")
def assistant_generate(body: GenerateRequest, request: Request) -> GenerationResult:
    """Draft or refine a spec with the configured model. The result is a proposal: the
    client shows it to a person, who decides whether to apply and save it."""
    model = _require_model(request)
    try:
        return generate_spec(
            model,
            body.requirements,
            base_spec=body.base_spec,
            feedback=body.feedback,
            max_attempts=request.app.state.settings.llm_max_attempts,
        )
    except LLMError as error:
        raise HTTPException(status.HTTP_502_BAD_GATEWAY, str(error)) from error


@router.post("/assistant/generate/stream")
def assistant_generate_stream(body: GenerateRequest, request: Request) -> StreamingResponse:
    """The same as /assistant/generate, reported as it happens: one JSON object per line
    (``drafting``, ``checked``, then ``result``, or ``error`` if the model fails)."""
    model = _require_model(request)
    max_attempts = request.app.state.settings.llm_max_attempts

    def lines() -> Iterator[str]:
        try:
            for progress in stream_generation(
                model,
                body.requirements,
                base_spec=body.base_spec,
                feedback=body.feedback,
                max_attempts=max_attempts,
            ):
                yield progress.model_dump_json(exclude_none=True) + "\n"
        except LLMError as error:
            yield json.dumps({"type": "error", "detail": str(error)}) + "\n"

    return StreamingResponse(lines(), media_type="application/x-ndjson")


@router.post("/waitlist", status_code=status.HTTP_201_CREATED)
def join_waitlist(signup: WaitlistSignup, request: Request) -> dict[str, bool]:
    """Join the waitlist for the hosted version. The answer is the same whether or not
    the address was already on the list, so it cannot be used to probe for members."""
    client = request.client.host if request.client else "unknown"
    if not request.app.state.signup_limit.allow(client):
        raise HTTPException(status.HTTP_429_TOO_MANY_REQUESTS, "Too many sign-ups. Try again soon.")
    if not signup.website:  # the hidden field is only ever filled by bots
        store: WaitlistStore = request.app.state.waitlist
        store.add(entry_from(signup))
    return {"ok": True}
