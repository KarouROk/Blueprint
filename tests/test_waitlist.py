"""The landing page waitlist."""

from __future__ import annotations

from datetime import UTC, datetime
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from typer.testing import CliRunner

from blueprint.api import create_app
from blueprint.cli import app as cli
from blueprint.settings import Settings
from blueprint.waitlist import FileWaitlist, RateLimiter, WaitlistEntry


@pytest.fixture
def app_client(tmp_path: Path) -> tuple[TestClient, Path]:
    settings = Settings(workspace=tmp_path / "specs", data_dir=tmp_path / "data")
    return TestClient(create_app(settings)), tmp_path / "data" / "waitlist.jsonl"


def test_signup_is_stored_once(app_client: tuple[TestClient, Path]) -> None:
    client, path = app_client
    body = {
        "email": "Ada@Example.com",
        "company": "Acme",
        "role": "engineer",
        "use_case": "Refunds",
    }
    assert client.post("/api/waitlist", json=body).status_code == 201
    # Signing up again answers the same, but stores nothing new.
    assert client.post("/api/waitlist", json=body).json() == {"ok": True}
    [entry] = FileWaitlist(path).entries()
    assert entry.email == "ada@example.com" and entry.company == "Acme"


def test_signup_validation_and_honeypot(app_client: tuple[TestClient, Path]) -> None:
    client, path = app_client
    assert client.post("/api/waitlist", json={"email": "not-an-email"}).status_code == 422
    assert client.post("/api/waitlist", json={"email": "a@b.co", "role": "x"}).status_code == 422
    bot = {"email": "bot@spam.example", "website": "http://spam.example"}
    assert client.post("/api/waitlist", json=bot).status_code == 201
    assert not path.exists()


def test_signups_are_rate_limited(app_client: tuple[TestClient, Path]) -> None:
    client, _ = app_client
    codes = [
        client.post("/api/waitlist", json={"email": f"p{i}@example.com"}).status_code
        for i in range(7)
    ]
    assert codes[:5] == [201] * 5 and codes[5:] == [429, 429]


def test_rate_limiter_window() -> None:
    limiter = RateLimiter(limit=1, window=0)
    assert limiter.allow("a") and limiter.allow("a")


def test_cli_lists_the_waitlist(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("BLUEPRINT_DATA_DIR", str(tmp_path))
    FileWaitlist(tmp_path / "waitlist.jsonl").add(
        WaitlistEntry(email="ada@example.com", company="Acme", created_at=datetime.now(UTC))
    )
    result = CliRunner().invoke(cli, ["waitlist", "--csv"])
    assert result.exit_code == 0
    assert result.output.splitlines()[1].startswith("ada@example.com,Acme,other")
    assert "1 sign-up" in CliRunner().invoke(cli, ["waitlist"]).output


def test_landing_can_be_turned_off(tmp_path: Path) -> None:
    ui = tmp_path / "ui"
    ui.mkdir()
    (ui / "index.html").write_text("<p>landing</p>")
    settings = Settings(workspace=tmp_path, ui_dir=ui, landing=False)
    client = TestClient(create_app(settings), follow_redirects=False)
    response = client.get("/")
    assert response.status_code == 307 and response.headers["location"] == "/app/"
    assert TestClient(create_app(Settings(workspace=tmp_path, ui_dir=ui))).get("/").text == (
        "<p>landing</p>"
    )
