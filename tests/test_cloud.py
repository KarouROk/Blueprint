"""Hosted mode against a real Postgres database.

Set BLUEPRINT_TEST_DATABASE_URL to a database these tests may wipe, for example
postgresql://postgres:postgres@localhost:5432/blueprint_test. Without it they
are skipped. CI runs them with a Postgres service container.
"""

from __future__ import annotations

import os
import time
import uuid
from collections.abc import Iterator
from typing import Any

import jwt
import pytest
from fastapi.testclient import TestClient

from blueprint.api import create_app
from blueprint.cloud.auth import AuthError, TokenVerifier, bearer_token
from blueprint.cloud.db import Database, migrations
from blueprint.settings import Settings
from tests.factories import minimal_document
from tests.scripted_model import ScriptedModel

URL = os.environ.get("BLUEPRINT_TEST_DATABASE_URL")
pytestmark = pytest.mark.skipif(not URL, reason="BLUEPRINT_TEST_DATABASE_URL is not set")

SUPABASE = "https://test.supabase.co"
SECRET = "test-secret-that-is-long-enough-for-hs256"  # noqa: S105 - a test-only key


def token(user_id: uuid.UUID, email: str, **overrides: Any) -> str:
    key = overrides.pop("key", SECRET)
    claims = {
        "sub": str(user_id),
        "email": email,
        "aud": "authenticated",
        "iss": f"{SUPABASE}/auth/v1",
        "exp": int(time.time()) + 600,
        **overrides,
    }
    return jwt.encode(claims, key, algorithm="HS256")


@pytest.fixture(scope="module")
def database() -> Iterator[Database]:
    assert URL
    db = Database(URL)
    with db.tx() as conn:
        conn.execute(
            "drop table if exists spec_versions, specs, invitations, memberships,"
            " organizations, waitlist, blueprint_migrations cascade"
        )
    assert db.migrate() == [name for name, _ in migrations()]
    assert db.migrate() == []  # already applied
    yield db
    db.close()


@pytest.fixture
def db(database: Database) -> Iterator[Database]:
    with database.tx() as conn:
        conn.execute("truncate organizations, waitlist cascade")
    database.enforce_plans = False
    yield database
    database.enforce_plans = False


def settings(tmp_path: Any) -> Settings:
    return Settings(
        workspace=tmp_path,
        data_dir=tmp_path,
        supabase_url=SUPABASE,
        supabase_publishable_key="pk_test",
        supabase_jwt_secret=SECRET,
        public_url="https://blueprint.example",
    )


class Person:
    def __init__(self, client: TestClient, email: str) -> None:
        self.id = uuid.uuid4()
        self.email = email
        self.client = client
        self.headers = {"Authorization": f"Bearer {token(self.id, email)}"}

    def get(self, path: str, org: str | None = None) -> Any:
        return self.client.get(path, headers=self._h(org))

    def post(self, path: str, body: Any = None, org: str | None = None) -> Any:
        return self.client.post(path, json=body, headers=self._h(org))

    def put(self, path: str, body: Any, org: str | None = None) -> Any:
        return self.client.put(path, json=body, headers=self._h(org))

    def delete(self, path: str, org: str | None = None) -> Any:
        return self.client.delete(path, headers=self._h(org))

    def _h(self, org: str | None) -> dict[str, str]:
        return {**self.headers, **({"X-Blueprint-Org": org} if org else {})}


@pytest.fixture
def client(db: Database, tmp_path: Any) -> TestClient:
    return TestClient(create_app(settings(tmp_path), database=db))


def spec(spec_id: str) -> dict[str, Any]:
    return {**minimal_document(), "id": spec_id}


def test_config_tells_the_browser_how_to_sign_in(client: TestClient, tmp_path: Any) -> None:
    assert client.get("/api/config").json() == {
        "mode": "hosted",
        "auth": {"supabase_url": SUPABASE, "supabase_key": "pk_test"},
        "billing": False,
    }
    local = TestClient(create_app(Settings(workspace=tmp_path)))
    assert local.get("/api/config").json()["mode"] == "local"
    assert local.get("/api/me").status_code == 404


def test_hosted_mode_needs_a_supabase_url(db: Database, tmp_path: Any) -> None:
    with pytest.raises(ValueError, match="SUPABASE_URL"):
        create_app(Settings(workspace=tmp_path), database=db)


def test_requests_without_a_valid_token_are_refused(client: TestClient) -> None:
    assert client.get("/api/specs").status_code == 401
    bad = {"Authorization": "Bearer not-a-jwt"}
    assert client.get("/api/specs", headers=bad).status_code == 401
    # Public endpoints stay public.
    assert client.get("/api/templates").status_code == 200
    assert client.post("/api/validate", json=minimal_document()).status_code == 200


def test_first_sign_in_creates_a_personal_workspace(client: TestClient) -> None:
    ada = Person(client, "ada@example.com")
    me = ada.get("/api/me").json()
    assert me["email"] == "ada@example.com"
    [org] = me["orgs"]
    assert org["personal"] and org["role"] == "owner" and org["plan"] == "free"
    assert ada.get("/api/me").json()["orgs"] == [org]  # only created once


def test_specs_are_private_to_their_organisation(client: TestClient, db: Database) -> None:
    ada, bob = Person(client, "ada@example.com"), Person(client, "bob@example.com")
    assert ada.put("/api/specs/light_switch", spec("light_switch")).status_code == 200
    assert ada.put("/api/specs/light_switch", spec("light_switch")).status_code == 200
    [summary] = ada.get("/api/specs").json()
    assert summary["id"] == "light_switch" and summary["valid"] and summary["preview"]
    assert ada.get("/api/specs/light_switch").json()["initial_state"] == "off"

    assert bob.get("/api/specs").json() == []
    assert bob.get("/api/specs/light_switch").status_code == 404
    assert bob.delete("/api/specs/light_switch").status_code == 404
    adas_org = ada.get("/api/me").json()["orgs"][0]["id"]
    assert bob.get("/api/specs/x", org=adas_org).status_code == 403
    assert bob.get("/api/specs", org="not-a-uuid").status_code == 403

    assert ada.delete("/api/specs/light_switch").status_code == 204
    assert ada.get("/api/specs").json() == []
    with db.tx() as conn:
        rows = conn.execute("select deleted from spec_versions order by version_id").fetchall()
    assert [r["deleted"] for r in rows] == [False, False, True]


def test_unreadable_rows_are_listed_but_flagged(client: TestClient, db: Database) -> None:
    ada = Person(client, "ada@example.com")
    org = ada.get("/api/me").json()["orgs"][0]["id"]
    with db.tx() as conn:
        conn.execute(
            "insert into specs (org_id, id, body) values (%s, 'broken', '{\"id\": 1}')", (org,)
        )
    [summary] = ada.get("/api/specs").json()
    assert summary == {**summary, "id": "broken", "readable": False}
    assert ada.get("/api/specs/broken").status_code == 404
    assert ada.get("/api/specs/BAD").status_code == 400


def test_teams_invitations_and_members(client: TestClient) -> None:
    ada, bob, eve = (Person(client, f"{n}@example.com") for n in ("ada", "bob", "eve"))
    personal = ada.get("/api/me").json()["orgs"][0]["id"]
    refused = ada.post(f"/api/orgs/{personal}/invitations", {"email": "bob@example.com"})
    assert refused.status_code == 403

    team = ada.post("/api/orgs", {"name": "Acme"}).json()
    assert team["role"] == "owner" and not team["personal"]
    invitation = ada.post(f"/api/orgs/{team['id']}/invitations", {"email": "Bob@Example.com"})
    assert invitation.status_code == 201
    invite = invitation.json()
    assert invite["url"] == f"https://blueprint.example/app/?invite={invite['token']}"

    assert eve.post(f"/api/invitations/{invite['token']}/accept").status_code == 403
    joined = bob.post(f"/api/invitations/{invite['token']}/accept")
    assert joined.status_code == 200 and joined.json()["role"] == "member"
    assert bob.post(f"/api/invitations/{invite['token']}/accept").status_code == 404

    # Bob now works in the team, which shares its specs with Ada.
    assert bob.put("/api/specs/shared", spec("shared"), org=team["id"]).status_code == 200
    assert [s["id"] for s in ada.get("/api/specs", org=team["id"]).json()] == ["shared"]

    roster = ada.get(f"/api/orgs/{team['id']}/team").json()
    assert [m["email"] for m in roster["members"]] == ["ada@example.com", "bob@example.com"]
    assert roster["invitations"] == []
    assert bob.get(f"/api/orgs/{team['id']}/team").status_code == 200
    assert bob.post(f"/api/orgs/{team['id']}/invitations", {"email": "x@y.co"}).status_code == 403
    assert eve.get(f"/api/orgs/{team['id']}/team").status_code == 403

    pending = ada.post(f"/api/orgs/{team['id']}/invitations", {"email": "eve@example.com"}).json()
    assert len(ada.get(f"/api/orgs/{team['id']}/team").json()["invitations"]) == 1
    assert ada.delete(f"/api/orgs/{team['id']}/invitations/{pending['token']}").status_code == 204
    assert eve.post(f"/api/invitations/{pending['token']}/accept").status_code == 404

    assert ada.delete(f"/api/orgs/{team['id']}/members/{ada.id}").status_code == 403  # last owner
    assert ada.delete(f"/api/orgs/{team['id']}/members/{bob.id}").status_code == 204
    assert ada.delete(f"/api/orgs/{team['id']}/members/{bob.id}").status_code == 404
    assert bob.get("/api/specs", org=team["id"]).status_code == 403


def test_plan_limits_apply_when_enforced(client: TestClient, db: Database) -> None:
    db.enforce_plans = True
    ada = Person(client, "ada@example.com")
    for index in range(3):
        assert ada.put(f"/api/specs/s{index}", spec(f"s{index}")).status_code == 200
    assert ada.put("/api/specs/s0", spec("s0")).status_code == 200  # updating is fine
    limited = ada.put("/api/specs/s3", spec("s3"))
    assert limited.status_code == 402 and "Upgrade" in limited.json()["detail"]

    team = ada.post("/api/orgs", {"name": "Acme"}).json()
    full = ada.post(f"/api/orgs/{team['id']}/invitations", {"email": "bob@example.com"})
    assert full.status_code == 402

    org = ada.get("/api/me").json()["orgs"][0]["id"]
    db.set_plan(uuid.UUID(org), plan="team", status="active", customer="cus_1")
    assert ada.put("/api/specs/s3", spec("s3")).status_code == 200
    assert db.org_by_customer("cus_1") == uuid.UUID(org)


def test_assistant_needs_a_paid_plan_when_enforced(db: Database, tmp_path: Any) -> None:
    model = ScriptedModel(minimal_document())
    client = TestClient(create_app(settings(tmp_path), chat_model=model, database=db))
    ada = Person(client, "ada@example.com")
    assert client.post("/api/assistant/generate", json={"requirements": "x"}).status_code == 401
    assert ada.post("/api/assistant/generate", {"requirements": "A switch."}).status_code == 200
    db.enforce_plans = True
    assert ada.post("/api/assistant/generate", {"requirements": "A switch."}).status_code == 402


def test_waitlist_goes_to_postgres(client: TestClient, db: Database) -> None:
    assert client.post("/api/waitlist", json={"email": "ada@example.com"}).status_code == 201
    assert client.post("/api/waitlist", json={"email": "ada@example.com"}).status_code == 201
    assert [e.email for e in db.waitlist()] == ["ada@example.com"]


def test_token_checks() -> None:
    verifier = TokenVerifier(SUPABASE, SECRET)
    user_id = uuid.uuid4()
    assert verifier.verify(token(user_id, "Ada@Example.com")).email == "ada@example.com"
    for bad in (
        token(user_id, "a@b.co", exp=int(time.time()) - 10),
        token(user_id, "a@b.co", aud="anon"),
        token(user_id, "a@b.co", iss="https://evil.example/auth/v1"),
        token(user_id, "a@b.co", key="another-secret-that-is-long-enough!!"),
        token(user_id, "a@b.co", sub="not-a-uuid"),
    ):
        with pytest.raises(AuthError):
            verifier.verify(bad)
    with pytest.raises(AuthError):
        bearer_token(None)
    assert bearer_token("Bearer abc") == "abc"


def test_cli_migrate(database: Database, monkeypatch: pytest.MonkeyPatch) -> None:
    from typer.testing import CliRunner

    from blueprint.cli import app as cli

    monkeypatch.setenv("BLUEPRINT_DATABASE_URL", URL or "")
    result = CliRunner().invoke(cli, ["db", "migrate"])
    assert result.exit_code == 0 and "up to date" in result.output
