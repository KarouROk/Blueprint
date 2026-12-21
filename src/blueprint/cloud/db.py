"""Postgres access for hosted mode: organisations, members, invitations and specs.

Connections come from a small pool. Prepared statements are turned off so the
same code works through Supabase's transaction pooler (port 6543), which is
what free Supabase projects should use: their direct host is IPv6 only.
"""

from __future__ import annotations

import json
import re
import secrets
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import datetime
from importlib import resources
from typing import Any, Literal
from uuid import UUID

from psycopg import Connection
from psycopg.rows import DictRow, dict_row
from psycopg.types.json import Jsonb
from psycopg_pool import ConnectionPool
from pydantic import ValidationError

from blueprint.cloud.auth import User
from blueprint.spec.models import WorkflowSpec
from blueprint.store import (
    InvalidSpecIdError,
    LimitReachedError,
    SpecNotFoundError,
    SpecSummary,
    summarize,
)
from blueprint.waitlist import WaitlistEntry

Role = Literal["owner", "admin", "member"]
Plan = Literal["free", "team", "enterprise"]


class AccessError(Exception):
    """The user is not allowed to do this in this organisation."""


class NotFoundError(Exception):
    pass


@dataclass(frozen=True)
class Org:
    id: UUID
    name: str
    personal: bool
    plan: Plan
    role: Role
    subscription_status: str | None = None


@dataclass(frozen=True)
class Member:
    user_id: UUID
    email: str
    role: Role
    created_at: datetime


@dataclass(frozen=True)
class Invitation:
    token: str
    email: str
    role: Role
    created_at: datetime


# What each plan includes. None means unlimited.
PLAN_LIMITS: dict[str, dict[str, Any]] = {
    "free": {"specs": 3, "members": 1, "assistant": False},
    "team": {"specs": None, "members": None, "assistant": True},
    "enterprise": {"specs": None, "members": None, "assistant": True},
}


def migrations() -> list[tuple[str, str]]:
    """The SQL migrations shipped with the package, oldest first."""
    folder = resources.files("blueprint.cloud").joinpath("migrations")
    files = sorted((f for f in folder.iterdir() if f.name.endswith(".sql")), key=lambda f: f.name)
    return [(f.name, f.read_text(encoding="utf-8")) for f in files]


UNLIMITED: dict[str, Any] = {"specs": None, "members": None, "assistant": True}


class Database:
    enforce_plans = False
    """Apply PLAN_LIMITS. Only turned on when billing is configured, so a hosted
    instance without Stripe (a company's own server, say) has no limits."""

    def __init__(self, url: str, *, min_size: int = 1, max_size: int = 5) -> None:
        self.pool: ConnectionPool[Connection[DictRow]] = ConnectionPool(
            url,
            min_size=min_size,
            max_size=max_size,
            kwargs={"prepare_threshold": None, "row_factory": dict_row},
            connection_class=Connection[DictRow],
            open=True,
        )

    def limits(self, org: Org) -> dict[str, Any]:
        return PLAN_LIMITS[org.plan] if self.enforce_plans else UNLIMITED

    def close(self) -> None:
        self.pool.close()

    @contextmanager
    def tx(self) -> Iterator[Connection[DictRow]]:
        with self.pool.connection() as conn, conn.transaction():
            yield conn

    def migrate(self) -> list[str]:
        """Apply the migrations that have not run yet; return their names."""
        applied: list[str] = []
        with self.tx() as conn:
            conn.execute(
                "create table if not exists blueprint_migrations ("
                " name text primary key, applied_at timestamptz not null default now())"
            )
            conn.execute("alter table blueprint_migrations enable row level security")
            done = {r["name"] for r in conn.execute("select name from blueprint_migrations")}
            for name, sql in migrations():
                if name in done:
                    continue
                conn.execute(sql.encode())
                conn.execute("insert into blueprint_migrations (name) values (%s)", (name,))
                applied.append(name)
        return applied

    # ------------------------------------------------------------ organisations

    def orgs_for(self, user: User) -> list[Org]:
        """The user's organisations, creating a personal one on first sign-in."""
        with self.tx() as conn:
            rows = self._orgs(conn, user.id)
            if rows:
                return rows
            row = _one(
                conn.execute(
                    "insert into organizations (name, personal) values (%s, true) returning id",
                    (_personal_name(user),),
                ).fetchone()
            )
            self._add_member(conn, row["id"], user, "owner")
            return self._orgs(conn, user.id)

    def _orgs(self, conn: Connection[DictRow], user_id: UUID) -> list[Org]:
        rows = conn.execute(
            "select o.id, o.name, o.personal, o.plan, o.subscription_status, m.role"
            " from organizations o join memberships m on m.org_id = o.id"
            " where m.user_id = %s order by o.personal desc, o.created_at",
            (user_id,),
        ).fetchall()
        return [Org(**row) for row in rows]

    def org(self, user: User, org_id: UUID | None) -> Org:
        """The organisation a request acts in: the one asked for, or the first one."""
        orgs = self.orgs_for(user)
        if org_id is None:
            return orgs[0]
        for org in orgs:
            if org.id == org_id:
                return org
        raise AccessError("You are not a member of this organisation.")

    def create_org(self, user: User, name: str) -> Org:
        with self.tx() as conn:
            row = _one(
                conn.execute(
                    "insert into organizations (name) values (%s) returning id", (name,)
                ).fetchone()
            )
            self._add_member(conn, row["id"], user, "owner")
        return self.org(user, row["id"])

    def _add_member(self, conn: Connection[DictRow], org_id: UUID, user: User, role: Role) -> None:
        conn.execute(
            "insert into memberships (org_id, user_id, email, role) values (%s, %s, %s, %s)"
            " on conflict (org_id, user_id) do nothing",
            (org_id, user.id, user.email, role),
        )

    def members(self, org: Org) -> list[Member]:
        with self.tx() as conn:
            rows = conn.execute(
                "select user_id, email, role, created_at from memberships"
                " where org_id = %s order by created_at",
                (org.id,),
            ).fetchall()
        return [Member(**row) for row in rows]

    def remove_member(self, org: Org, user_id: UUID) -> None:
        _require_admin(org)
        with self.tx() as conn:
            owners = conn.execute(
                "select user_id from memberships where org_id = %s and role = 'owner'", (org.id,)
            ).fetchall()
            if [r["user_id"] for r in owners] == [user_id]:
                raise AccessError("An organisation needs at least one owner.")
            deleted = conn.execute(
                "delete from memberships where org_id = %s and user_id = %s", (org.id, user_id)
            )
            if deleted.rowcount == 0:
                raise NotFoundError("No such member.")

    # -------------------------------------------------------------- invitations

    def invite(self, org: Org, inviter: User, email: str, role: Role) -> Invitation:
        _require_admin(org)
        if org.personal:
            raise AccessError("Create a team to invite people; personal workspaces are private.")
        limit = self.limits(org)["members"]
        if limit is not None and len(self.members(org)) >= limit:
            raise LimitReachedError(
                f"The {org.plan} plan allows {limit} member(s). Upgrade to invite more people."
            )
        token = secrets.token_urlsafe(24)
        with self.tx() as conn:
            row = _one(
                conn.execute(
                    "insert into invitations (token, org_id, email, role, invited_by)"
                    " values (%s, %s, %s, %s, %s) returning token, email, role, created_at",
                    (token, org.id, email.lower(), role, inviter.id),
                ).fetchone()
            )
        return Invitation(**row)

    def invitations(self, org: Org) -> list[Invitation]:
        with self.tx() as conn:
            rows = conn.execute(
                "select token, email, role, created_at from invitations"
                " where org_id = %s and accepted_at is null order by created_at",
                (org.id,),
            ).fetchall()
        return [Invitation(**row) for row in rows]

    def revoke(self, org: Org, token: str) -> None:
        _require_admin(org)
        with self.tx() as conn:
            conn.execute(
                "delete from invitations where org_id = %s and token = %s", (org.id, token)
            )

    def accept(self, user: User, token: str) -> Org:
        """Join the organisation an invitation is for. Only the invited address may."""
        with self.tx() as conn:
            row = conn.execute(
                "select org_id, email, role, accepted_at from invitations"
                " where token = %s for update",
                (token,),
            ).fetchone()
            if row is None or row["accepted_at"] is not None:
                raise NotFoundError("This invitation does not exist or was already used.")
            if row["email"] != user.email:
                raise AccessError(
                    f"This invitation is for {row['email']}. Sign in with that address to accept."
                )
            self._add_member(conn, row["org_id"], user, row["role"])
            conn.execute(
                "update invitations set accepted_by = %s, accepted_at = now() where token = %s",
                (user.id, token),
            )
        return self.org(user, row["org_id"])

    # ------------------------------------------------------------------- billing

    def set_plan(
        self,
        org_id: UUID,
        *,
        plan: Plan,
        status: str | None,
        customer: str | None = None,
        subscription: str | None = None,
    ) -> None:
        # Enterprise contracts are set by hand and never changed by a webhook.
        with self.tx() as conn:
            conn.execute(
                "update organizations"
                " set plan = case when plan = 'enterprise' then plan else %s end,"
                " subscription_status = %s,"
                " stripe_customer_id = coalesce(%s, stripe_customer_id),"
                " stripe_subscription_id = coalesce(%s, stripe_subscription_id)"
                " where id = %s",
                (plan, status, customer, subscription, org_id),
            )

    def set_customer(self, org_id: UUID, customer: str) -> None:
        with self.tx() as conn:
            conn.execute(
                "update organizations set stripe_customer_id = %s where id = %s",
                (customer, org_id),
            )

    def stripe_subscription(self, org_id: UUID) -> str | None:
        with self.tx() as conn:
            row = conn.execute(
                "select stripe_subscription_id from organizations where id = %s", (org_id,)
            ).fetchone()
        return row["stripe_subscription_id"] if row else None

    def member_count(self, org_id: UUID) -> int:
        with self.tx() as conn:
            row = _one(
                conn.execute(
                    "select count(*) as n from memberships where org_id = %s", (org_id,)
                ).fetchone()
            )
        return int(row["n"])

    def org_by_customer(self, customer: str) -> UUID | None:
        with self.tx() as conn:
            row = conn.execute(
                "select id from organizations where stripe_customer_id = %s", (customer,)
            ).fetchone()
        return row["id"] if row else None

    def stripe_customer(self, org: Org) -> str | None:
        with self.tx() as conn:
            row = conn.execute(
                "select stripe_customer_id from organizations where id = %s", (org.id,)
            ).fetchone()
        return row["stripe_customer_id"] if row else None

    # ------------------------------------------------------------------ waitlist

    def add_to_waitlist(self, entry: WaitlistEntry) -> bool:
        with self.tx() as conn:
            result = conn.execute(
                "insert into waitlist (email, company, role, use_case, created_at)"
                " values (%s, %s, %s, %s, %s) on conflict (email) do nothing",
                (entry.email, entry.company, entry.role, entry.use_case, entry.created_at),
            )
            return result.rowcount == 1

    def waitlist(self) -> list[WaitlistEntry]:
        with self.tx() as conn:
            rows = conn.execute("select * from waitlist order by created_at").fetchall()
        return [WaitlistEntry(**row) for row in rows]


class PostgresWaitlist:
    def __init__(self, db: Database) -> None:
        self.db = db

    def add(self, entry: WaitlistEntry) -> bool:
        return self.db.add_to_waitlist(entry)

    def entries(self) -> list[WaitlistEntry]:
        return self.db.waitlist()


class PostgresSpecStore:
    """The specifications of one organisation, as seen by one user."""

    def __init__(self, db: Database, org: Org, user: User) -> None:
        self.db, self.org, self.user = db, org, user

    def list(self) -> list[SpecSummary]:
        with self.db.tx() as conn:
            rows = conn.execute(
                "select id, body, updated_at from specs where org_id = %s order by id",
                (self.org.id,),
            ).fetchall()
        return [summarize(r["id"], _parse(r["body"]), r["updated_at"]) for r in rows]

    def load(self, spec_id: str) -> WorkflowSpec:
        _check_id(spec_id)
        with self.db.tx() as conn:
            row = conn.execute(
                "select body from specs where org_id = %s and id = %s", (self.org.id, spec_id)
            ).fetchone()
        spec = _parse(row["body"]) if row else None
        if spec is None:
            raise SpecNotFoundError(f"spec '{spec_id}' does not exist")
        return spec

    def save(self, spec: WorkflowSpec) -> None:
        _check_id(spec.id)
        body = Jsonb(json.loads(spec.to_json()))
        with self.db.tx() as conn:
            limit = self.db.limits(self.org)["specs"]
            if limit is not None:
                # Lock the organisation row so two saves cannot both pass the check.
                conn.execute("select 1 from organizations where id = %s for update", (self.org.id,))
                count = _one(
                    conn.execute(
                        "select count(*) as n, coalesce(bool_or(id = %s), false) as exists"
                        " from specs where org_id = %s",
                        (spec.id, self.org.id),
                    ).fetchone()
                )
                if not count["exists"] and count["n"] >= limit:
                    raise LimitReachedError(
                        f"The free plan holds {limit} workflows. Upgrade to Team for unlimited."
                    )
            conn.execute(
                "insert into specs (org_id, id, body, updated_by) values (%s, %s, %s, %s)"
                " on conflict (org_id, id) do update"
                " set body = excluded.body, updated_at = now(), updated_by = excluded.updated_by",
                (self.org.id, spec.id, body, self.user.id),
            )
            conn.execute(
                "insert into spec_versions (org_id, spec_id, body, created_by)"
                " values (%s, %s, %s, %s)",
                (self.org.id, spec.id, body, self.user.id),
            )

    def delete(self, spec_id: str) -> None:
        _check_id(spec_id)
        with self.db.tx() as conn:
            deleted = conn.execute(
                "delete from specs where org_id = %s and id = %s", (self.org.id, spec_id)
            )
            if deleted.rowcount == 0:
                raise SpecNotFoundError(f"spec '{spec_id}' does not exist")
            conn.execute(
                "insert into spec_versions (org_id, spec_id, deleted, created_by)"
                " values (%s, %s, true, %s)",
                (self.org.id, spec_id, self.user.id),
            )


def _check_id(spec_id: str) -> None:
    if not re.fullmatch(r"[a-z][a-z0-9_]{0,63}", spec_id):
        raise InvalidSpecIdError(f"'{spec_id}' is not a valid spec id")


def _one(row: DictRow | None) -> DictRow:
    if row is None:  # pragma: no cover - INSERT ... RETURNING always returns a row
        raise RuntimeError("the database returned no row")
    return row


def _parse(body: Any) -> WorkflowSpec | None:
    try:
        return WorkflowSpec.model_validate(body)
    except ValidationError:
        return None


def _require_admin(org: Org) -> None:
    if org.role not in ("owner", "admin"):
        raise AccessError("Only owners and admins can do this.")


def _personal_name(user: User) -> str:
    local = user.email.split("@")[0] if user.email else "My"
    return f"{local}'s workspace"[:120]
