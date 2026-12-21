"""Who is asking and where their specifications live, for each request.

Locally there are no accounts: every request uses the workspace folder. In
hosted mode the request must carry a Supabase access token, and acts in the
organisation named by the ``X-Blueprint-Org`` header (or the user's first one).
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Annotated
from uuid import UUID

from fastapi import Depends, Request

from blueprint.cloud.auth import TokenVerifier, User, bearer_token
from blueprint.cloud.db import AccessError, Database, Org, PostgresSpecStore
from blueprint.store import SpecStore


@dataclass(frozen=True)
class Context:
    store: SpecStore
    user: User | None = None
    org: Org | None = None


def current_user(request: Request) -> User:
    verifier: TokenVerifier = request.app.state.verifier
    return verifier.verify(bearer_token(request.headers.get("authorization")))


def requested_org(request: Request) -> UUID | None:
    header = request.headers.get("x-blueprint-org")
    if not header:
        return None
    try:
        return UUID(header)
    except ValueError as error:
        raise AccessError("X-Blueprint-Org is not an organisation id.") from error


def get_context(request: Request) -> Context:
    database: Database | None = request.app.state.database
    if database is None:
        return Context(store=request.app.state.workspace)
    user = current_user(request)
    org = database.org(user, requested_org(request))
    return Context(store=PostgresSpecStore(database, org, user), user=user, org=org)


ContextDep = Annotated[Context, Depends(get_context)]
