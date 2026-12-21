"""Stripe billing: the REST client, webhook signatures and the plan lifecycle.

The lifecycle tests need Postgres (see test_cloud.py); Stripe itself is replaced
by an httpx mock transport, so nothing here reaches the network.
"""

from __future__ import annotations

import hashlib
import hmac
import json
import time
from typing import Any
from urllib.parse import parse_qsl

import httpx
import pytest
from fastapi.testclient import TestClient
from pydantic import SecretStr

from blueprint.api import create_app
from blueprint.cloud.billing import BillingError, SignatureError, Stripe, form, verify_webhook
from blueprint.cloud.db import Database
from tests.test_cloud import URL, Person, settings, spec
from tests.test_cloud import database as database  # pytest fixture
from tests.test_cloud import db as db  # pytest fixture

WHSEC = "whsec_test"


def sign(event: dict[str, Any], secret: str = WHSEC, at: int | None = None) -> tuple[bytes, str]:
    payload = json.dumps(event).encode()
    timestamp = at if at is not None else int(time.time())
    digest = hmac.new(secret.encode(), f"{timestamp}.".encode() + payload, hashlib.sha256)
    return payload, f"t={timestamp},v1={digest.hexdigest()}"


# --------------------------------------------------------------------------- #
# Without a database
# --------------------------------------------------------------------------- #


def test_form_encodes_nested_data_like_stripe() -> None:
    assert form(
        {
            "mode": "subscription",
            "line_items": [{"price": "price_1", "quantity": 3}],
            "metadata": {"org_id": "o"},
            "allow_promotion_codes": True,
            "skipped": None,
        }
    ) == [
        ("mode", "subscription"),
        ("line_items[0][price]", "price_1"),
        ("line_items[0][quantity]", "3"),
        ("metadata[org_id]", "o"),
        ("allow_promotion_codes", "true"),
    ]


def test_webhook_signatures() -> None:
    event = {"type": "ping"}
    payload, header = sign(event)
    assert verify_webhook(payload, header, WHSEC) == event
    # Stripe sends several v1 signatures while a secret is being rolled.
    assert verify_webhook(payload, "v1=00," + header, WHSEC) == event

    with pytest.raises(SignatureError, match="does not match"):
        verify_webhook(payload, sign(event, "whsec_other")[1], WHSEC)
    with pytest.raises(SignatureError, match="does not match"):
        verify_webhook(payload + b" ", header, WHSEC)
    with pytest.raises(SignatureError, match="too old"):
        verify_webhook(*sign(event, at=int(time.time()) - 3600), WHSEC)
    with pytest.raises(SignatureError, match="timestamp"):
        verify_webhook(payload, "v1=abc", WHSEC)
    with pytest.raises(SignatureError, match="JSON object"):
        verify_webhook(*sign([1]), WHSEC)  # type: ignore[arg-type]


def test_stripe_client_reports_errors() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        assert request.headers["authorization"].startswith("Basic ")
        if request.url.path.endswith("/fail"):
            return httpx.Response(402, json={"error": {"message": "Your card was declined."}})
        if request.url.path.endswith("/html"):
            return httpx.Response(502, text="<html>bad gateway</html>")
        if request.url.path.endswith("/down"):
            raise httpx.ConnectError("no route")
        return httpx.Response(200, json={"ok": True})

    stripe = Stripe("sk_test", transport=httpx.MockTransport(handler))
    assert stripe.get("/ok") == {"ok": True}
    with pytest.raises(BillingError, match="declined"):
        stripe.post("/fail", {})
    with pytest.raises(BillingError, match="without JSON"):
        stripe.get("/html")
    with pytest.raises(BillingError, match="could not be reached"):
        stripe.get("/down")


# --------------------------------------------------------------------------- #
# The plan lifecycle, against Postgres
# --------------------------------------------------------------------------- #


class FakeStripe:
    """Answers the handful of Stripe calls Blueprint makes and records them."""

    def __init__(self) -> None:
        self.calls: list[tuple[str, str, dict[str, str]]] = []
        self.quantity = 1

    def __call__(self, request: httpx.Request) -> httpx.Response:
        data = dict(parse_qsl(request.content.decode()))
        path = request.url.path.removeprefix("/v1")
        self.calls.append((request.method, path, data))
        if path == "/customers":
            return httpx.Response(200, json={"id": "cus_1"})
        if path == "/checkout/sessions":
            return httpx.Response(200, json={"url": "https://checkout.stripe.com/c/1"})
        if path == "/billing_portal/sessions":
            return httpx.Response(200, json={"url": "https://billing.stripe.com/p/1"})
        if path == "/subscriptions/sub_1":
            item = {"id": "si_1", "quantity": self.quantity}
            return httpx.Response(200, json={"items": {"data": [item]}})
        if path == "/subscription_items/si_1":
            self.quantity = int(data["quantity"])
            return httpx.Response(200, json={})
        return httpx.Response(404, json={"error": {"message": f"No route {path}"}})

    def paths(self) -> list[str]:
        return [path for _, path, _ in self.calls]


needs_db = pytest.mark.skipif(not URL, reason="BLUEPRINT_TEST_DATABASE_URL is not set")


@pytest.fixture
def stripe() -> FakeStripe:
    return FakeStripe()


@pytest.fixture
def client(db: Database, tmp_path: Any, stripe: FakeStripe) -> TestClient:
    configured = settings(tmp_path).model_copy(
        update={
            "stripe_secret_key": SecretStr("sk_test"),
            "stripe_webhook_secret": SecretStr(WHSEC),
            "stripe_price_team": "price_team",
        }
    )
    app = create_app(configured, database=db)
    app.state.billing.stripe = Stripe("sk_test", transport=httpx.MockTransport(stripe))
    return TestClient(app)


def webhook(client: TestClient, event: dict[str, Any], secret: str = WHSEC) -> Any:
    payload, header = sign(event, secret)
    return client.post(
        "/api/billing/webhook",
        content=payload,
        headers={"Stripe-Signature": header, "Content-Type": "application/json"},
    )


def plan_of(person: Person, org: str) -> tuple[str, str | None]:
    found = next(o for o in person.get("/api/me").json()["orgs"] if o["id"] == org)
    return found["plan"], found["subscription_status"]


@needs_db
def test_free_plan_limits_apply_once_billing_is_configured(client: TestClient) -> None:
    assert client.get("/api/config").json()["billing"] is True
    ada = Person(client, "ada@example.com")
    org = ada.post("/api/orgs", {"name": "Acme"}).json()["id"]

    for n in range(3):
        assert ada.put(f"/api/specs/s{n}", spec(f"s{n}"), org).status_code == 200
    over = ada.put("/api/specs/s3", spec("s3"), org)
    assert over.status_code == 402
    assert "Upgrade" in over.json()["detail"]
    # Saving an existing workflow again is still allowed.
    assert ada.put("/api/specs/s0", spec("s0"), org).status_code == 200

    invite = ada.post(f"/api/orgs/{org}/invitations", {"email": "bob@example.com"}, org)
    assert invite.status_code == 402


@needs_db
def test_subscribing_upgrades_the_team_and_tracks_seats(
    client: TestClient, stripe: FakeStripe
) -> None:
    ada = Person(client, "ada@example.com")
    org = ada.post("/api/orgs", {"name": "Acme"}).json()["id"]

    first = ada.post(f"/api/orgs/{org}/billing/checkout", org=org)
    assert first.json() == {"url": "https://checkout.stripe.com/c/1"}
    _, _, customer = stripe.calls[0]
    assert customer["email"] == "ada@example.com"
    assert customer["metadata[org_id]"] == org
    _, _, session = stripe.calls[1]
    assert session["customer"] == "cus_1"
    assert session["client_reference_id"] == org
    assert session["line_items[0][price]"] == "price_team"
    assert session["line_items[0][quantity]"] == "1"
    assert session["success_url"] == "https://blueprint.example/app/team/?billing=success"

    # A second attempt reuses the Stripe customer.
    ada.post(f"/api/orgs/{org}/billing/checkout", org=org)
    assert stripe.paths().count("/customers") == 1

    completed = {
        "type": "checkout.session.completed",
        "data": {
            "object": {
                "mode": "subscription",
                "client_reference_id": org,
                "customer": "cus_1",
                "subscription": "sub_1",
            }
        },
    }
    assert webhook(client, completed).json() == {"received": "checkout.session.completed"}
    assert plan_of(ada, org) == ("team", "active")

    # Paying teams can invite; each new member adds a seat.
    link = ada.post(f"/api/orgs/{org}/invitations", {"email": "bob@example.com"}, org).json()
    bob = Person(client, "bob@example.com")
    assert bob.post(f"/api/invitations/{link['token']}/accept").status_code == 200
    assert stripe.quantity == 2
    assert bob.post(f"/api/orgs/{org}/billing/checkout", org=org).status_code == 403

    # Checkout for a team that already pays opens the portal instead.
    again = ada.post(f"/api/orgs/{org}/billing/checkout", org=org).json()
    assert again == {"url": "https://billing.stripe.com/p/1"}
    _, _, portal = stripe.calls[-1]
    assert portal == {"customer": "cus_1", "return_url": "https://blueprint.example/app/team/"}

    assert ada.delete(f"/api/orgs/{org}/members/{bob.id}", org).status_code == 204
    assert stripe.quantity == 1


@needs_db
def test_subscription_changes_follow_stripe(client: TestClient) -> None:
    ada = Person(client, "ada@example.com")
    org = ada.post("/api/orgs", {"name": "Acme"}).json()["id"]
    ada.post(f"/api/orgs/{org}/billing/checkout", org=org)  # creates the customer

    def subscription(kind: str, status: str, metadata: dict[str, str]) -> dict[str, Any]:
        obj = {"id": "sub_1", "customer": "cus_1", "status": status, "metadata": metadata}
        return {"type": f"customer.subscription.{kind}", "data": {"object": obj}}

    webhook(client, subscription("created", "active", {"org_id": org}))
    assert plan_of(ada, org) == ("team", "active")
    # Found through the customer when the metadata is missing.
    webhook(client, subscription("updated", "past_due", {}))
    assert plan_of(ada, org) == ("team", "past_due")
    webhook(client, subscription("updated", "unpaid", {}))
    assert plan_of(ada, org) == ("free", "unpaid")
    webhook(client, subscription("deleted", "active", {}))
    assert plan_of(ada, org) == ("free", "canceled")

    unknown = subscription("updated", "active", {})
    unknown["data"]["object"]["customer"] = "cus_unknown"
    assert webhook(client, unknown).status_code == 200
    assert webhook(client, {"type": "invoice.paid", "data": {"object": {}}}).status_code == 200
    assert webhook(client, {"type": "x"}, secret="whsec_forged").status_code  # noqa: S106 == 400


@needs_db
def test_enterprise_contracts_are_not_changed_by_webhooks(
    client: TestClient,
    db: Database,
) -> None:
    ada = Person(client, "ada@example.com")
    org = ada.post("/api/orgs", {"name": "Acme"}).json()["id"]
    with db.tx() as conn:
        conn.execute("update organizations set plan = 'enterprise' where id = %s", (org,))
    event = {"id": "sub_9", "customer": "cus_9", "status": "canceled", "metadata": {"org_id": org}}
    webhook(client, {"type": "customer.subscription.deleted", "data": {"object": event}})
    assert plan_of(ada, org)[0] == "enterprise"


@needs_db
def test_the_portal_needs_a_billing_account(client: TestClient) -> None:
    ada = Person(client, "ada@example.com")
    org = ada.post("/api/orgs", {"name": "Acme"}).json()["id"]
    assert ada.post(f"/api/orgs/{org}/billing/portal", org=org).status_code == 404


@needs_db
def test_stripe_failures_are_reported(client: TestClient, stripe: FakeStripe) -> None:
    ada = Person(client, "ada@example.com")
    org = ada.post("/api/orgs", {"name": "Acme"}).json()["id"]
    client.app.state.billing.price = "price_missing"  # type: ignore[attr-defined]
    stripe_routes = stripe.__call__

    def failing(request: httpx.Request) -> httpx.Response:
        if request.url.path.endswith("/checkout/sessions"):
            return httpx.Response(400, json={"error": {"message": "No such price"}})
        return stripe_routes(request)

    client.app.state.billing.stripe = Stripe(  # type: ignore[attr-defined]
        "sk_test", transport=httpx.MockTransport(failing)
    )
    answer = ada.post(f"/api/orgs/{org}/billing/checkout", org=org)
    assert answer.status_code == 502
    assert answer.json()["detail"] == "No such price"


@needs_db
def test_billing_routes_are_absent_without_stripe(
    db: Database,
    tmp_path: Any,
) -> None:
    plain = TestClient(create_app(settings(tmp_path), database=db))
    ada = Person(plain, "ada@example.com")
    org = ada.post("/api/orgs", {"name": "Acme"}).json()["id"]
    assert ada.post(f"/api/orgs/{org}/billing/checkout", org=org).status_code == 404
    # Without billing there are no plan limits.
    for n in range(4):
        assert ada.put(f"/api/specs/s{n}", spec(f"s{n}"), org).status_code == 200
