"""Accounts, organisations and invitations (hosted mode only)."""

from __future__ import annotations

from datetime import datetime
from typing import Annotated, Literal
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Request, Response, status
from pydantic import BaseModel, EmailStr, Field

from blueprint.api.context import current_user
from blueprint.cloud.auth import User
from blueprint.cloud.db import Database, Org

router = APIRouter()


class AuthConfig(BaseModel):
    supabase_url: str
    supabase_key: str


class ClientConfig(BaseModel):
    """What the browser needs to know before anything else."""

    mode: Literal["local", "hosted"]
    auth: AuthConfig | None = None
    billing: bool = False


@router.get("/config")
def config(request: Request) -> ClientConfig:
    settings = request.app.state.settings
    if request.app.state.database is None:
        return ClientConfig(mode="local")
    return ClientConfig(
        mode="hosted",
        auth=AuthConfig(
            supabase_url=settings.supabase_url, supabase_key=settings.supabase_publishable_key or ""
        ),
        billing=bool(getattr(request.app.state, "billing", None)),
    )


def database(request: Request) -> Database:
    db: Database | None = request.app.state.database
    if db is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Accounts exist only in hosted mode.")
    return db


DatabaseDep = Annotated[Database, Depends(database)]
UserDep = Annotated[User, Depends(current_user)]


class OrgOut(BaseModel):
    id: UUID
    name: str
    personal: bool
    plan: str
    role: str
    subscription_status: str | None = None


class Me(BaseModel):
    id: UUID
    email: str
    orgs: list[OrgOut]


def _out(org: Org) -> OrgOut:
    return OrgOut(**org.__dict__)


@router.get("/me")
def me(db: DatabaseDep, user: UserDep) -> Me:
    return Me(id=user.id, email=user.email, orgs=[_out(o) for o in db.orgs_for(user)])


class NewOrg(BaseModel):
    name: str = Field(min_length=1, max_length=120)


@router.post("/orgs", status_code=status.HTTP_201_CREATED)
def create_org(body: NewOrg, db: DatabaseDep, user: UserDep) -> OrgOut:
    return _out(db.create_org(user, body.name.strip()))


class MemberOut(BaseModel):
    user_id: UUID
    email: str
    role: str
    created_at: datetime


class InvitationOut(BaseModel):
    token: str
    email: str
    role: str
    created_at: datetime
    url: str


class Team(BaseModel):
    org: OrgOut
    members: list[MemberOut]
    invitations: list[InvitationOut]


def _invite_url(request: Request, token: str) -> str:
    return f"{request.app.state.settings.public_url.rstrip('/')}/app/?invite={token}"


@router.get("/orgs/{org_id}/team")
def team(org_id: UUID, request: Request, db: DatabaseDep, user: UserDep) -> Team:
    org = db.org(user, org_id)
    invitations = db.invitations(org) if org.role in ("owner", "admin") else []
    return Team(
        org=_out(org),
        members=[MemberOut(**m.__dict__) for m in db.members(org)],
        invitations=[
            InvitationOut(**i.__dict__, url=_invite_url(request, i.token)) for i in invitations
        ],
    )


class NewInvitation(BaseModel):
    email: EmailStr
    role: Literal["admin", "member"] = "member"


@router.post("/orgs/{org_id}/invitations", status_code=status.HTTP_201_CREATED)
def invite(
    org_id: UUID, body: NewInvitation, request: Request, db: DatabaseDep, user: UserDep
) -> InvitationOut:
    invitation = db.invite(db.org(user, org_id), user, body.email, body.role)
    return InvitationOut(**invitation.__dict__, url=_invite_url(request, invitation.token))


@router.delete("/orgs/{org_id}/invitations/{token}", status_code=status.HTTP_204_NO_CONTENT)
def revoke(org_id: UUID, token: str, db: DatabaseDep, user: UserDep) -> Response:
    db.revoke(db.org(user, org_id), token)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.delete("/orgs/{org_id}/members/{member_id}", status_code=status.HTTP_204_NO_CONTENT)
def remove_member(org_id: UUID, member_id: UUID, db: DatabaseDep, user: UserDep) -> Response:
    db.remove_member(db.org(user, org_id), member_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.post("/invitations/{token}/accept")
def accept(token: str, db: DatabaseDep, user: UserDep) -> OrgOut:
    return _out(db.accept(user, token))
