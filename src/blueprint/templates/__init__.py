"""Ready-made workflows that a new specification can start from.

Each template is an ordinary specification file shipped with the package. The
test suite checks that every one of them validates without errors.
"""

from __future__ import annotations

import json
from functools import cache
from importlib import resources

from pydantic import BaseModel

from blueprint.preview import Preview, preview_of
from blueprint.spec.models import WorkflowSpec

# Shown on the template gallery; the order is the gallery's order.
CATEGORIES: dict[str, str] = {
    "order_refund": "Commerce",
    "subscription_billing": "Billing",
    "purchase_approval": "Approvals",
    "support_ticket": "Operations",
    "kyc_onboarding": "Compliance",
}


class TemplateNotFoundError(KeyError):
    pass


class TemplateSummary(BaseModel):
    id: str
    name: str
    description: str
    category: str
    states: int
    transitions: int
    actors: list[str]
    preview: Preview


@cache
def _load_all() -> dict[str, WorkflowSpec]:
    folder = resources.files(__package__)
    templates = {}
    for template_id in CATEGORIES:
        text = folder.joinpath(f"{template_id}.json").read_text(encoding="utf-8")
        templates[template_id] = WorkflowSpec.model_validate(json.loads(text))
    return templates


def list_templates() -> list[TemplateSummary]:
    return [
        TemplateSummary(
            id=template_id,
            name=spec.name,
            description=spec.description,
            category=CATEGORIES[template_id],
            states=len(spec.states),
            transitions=len(spec.transitions),
            actors=[actor.name or actor.id for actor in spec.actors],
            preview=preview_of(spec),
        )
        for template_id, spec in _load_all().items()
    ]


def get_template(template_id: str) -> WorkflowSpec:
    try:
        # A copy, so callers can never change the cached template.
        return _load_all()[template_id].model_copy(deep=True)
    except KeyError as error:
        raise TemplateNotFoundError(template_id) from error
