"""Paid plans through Stripe: Checkout to subscribe, the customer portal to manage
the subscription, and webhooks that keep each organisation's plan in step.

Only three Stripe calls are needed, so this talks to the REST API with httpx
instead of pulling in the SDK. Webhook signatures are checked as Stripe
documents: an HMAC-SHA256 of ``"{timestamp}.{payload}"`` with the endpoint secret.
"""

from __future__ import annotations

import hashlib
import hmac
import json
import logging
import time
from collections.abc import Mapping
from typing import Any
from uuid import UUID

import httpx

from blueprint.cloud.auth import User
from blueprint.cloud.db import AccessError, Database, NotFoundError, Org

log = logging.getLogger(__name__)

#: Subscription statuses that keep the paid plan. ``past_due`` keeps it while
#: Stripe retries the payment, so a declined card does not lock a team out at once.
PAYING = frozenset({"active", "trialing", "past_due"})


class BillingError(Exception):
    """Stripe refused a request or could not be reached."""


class SignatureError(BillingError):
    """A webhook did not come from Stripe, or is too old to trust."""


class Stripe:
    """A minimal client for the Stripe REST API."""

    def __init__(
        self,
        secret_key: str,
        *,
        base_url: str = "https://api.stripe.com/v1",
        transport: httpx.BaseTransport | None = None,
    ) -> None:
        self.http = httpx.Client(
            base_url=base_url, auth=(secret_key, ""), timeout=20.0, transport=transport
        )

    def get(self, path: str) -> dict[str, Any]:
        return self._send("GET", path)

    def post(self, path: str, data: Mapping[str, Any]) -> dict[str, Any]:
        return self._send("POST", path, form(data))

    def _send(
        self, method: str, path: str, data: list[tuple[str, str]] | None = None
    ) -> dict[str, Any]:
        try:
            response = self.http.request(method, path, data=dict(data) if data else None)
        except httpx.HTTPError as error:
            raise BillingError(f"Stripe could not be reached: {error}") from error
        try:
            body = response.json() if response.content else {}
        except ValueError:
            body = None
        if not isinstance(body, dict):
            raise BillingError(f"Stripe answered {response.status_code} without JSON")
        if response.is_error:
            message = body.get("error", {}).get("message")
            raise BillingError(message or f"Stripe answered {response.status_code}")
        return body


def form(data: Mapping[str, Any], prefix: str = "") -> list[tuple[str, str]]:
    """Flatten nested data into Stripe's bracket form encoding, e.g. ``a[0][b]=c``."""
    pairs: list[tuple[str, str]] = []
    for key, value in data.items():
        name = f"{prefix}[{key}]" if prefix else str(key)
        if isinstance(value, Mapping):
            pairs += form(value, name)
        elif isinstance(value, list | tuple):
            pairs += form({str(i): item for i, item in enumerate(value)}, name)
        elif isinstance(value, bool):
            pairs.append((name, "true" if value else "false"))
        elif value is not None:
            pairs.append((name, str(value)))
    return pairs


def verify_webhook(
    payload: bytes, header: str, secret: str, *, tolerance: int = 300, now: float | None = None
) -> dict[str, Any]:
    """Check a ``Stripe-Signature`` header and return the event it signs."""
    parts: dict[str, list[str]] = {}
    for item in header.split(","):
        key, _, value = item.strip().partition("=")
        parts.setdefault(key, []).append(value)
    try:
        timestamp = int(parts["t"][0])
    except (KeyError, ValueError) as error:
        raise SignatureError("The signature header has no timestamp.") from error
    signed = f"{timestamp}.".encode() + payload
    expected = hmac.new(secret.encode(), signed, hashlib.sha256).hexdigest()
    if not any(hmac.compare_digest(expected, given) for given in parts.get("v1", [])):
        raise SignatureError("The signature does not match.")
    if abs((now if now is not None else time.time()) - timestamp) > tolerance:
        raise SignatureError("The event is too old.")
    event = json.loads(payload)
    if not isinstance(event, dict):
        raise SignatureError("The event is not a JSON object.")
    return event


class Billing:
    """Connects organisations to Stripe customers and subscriptions."""

    def __init__(
        self,
        stripe: Stripe,
        database: Database,
        *,
        price: str,
        webhook_secret: str,
        public_url: str,
    ) -> None:
        self.stripe = stripe
        self.db = database
        self.price = price
        self.webhook_secret = webhook_secret
        self.public_url = public_url.rstrip("/")

    def checkout(self, org: Org, user: User) -> str:
        """A Stripe Checkout page that subscribes ``org`` to the Team plan, one seat
        per member. Organisations that already pay are sent to the portal instead."""
        _require_admin(org)
        if org.plan != "free" and org.subscription_status in PAYING:
            return self.portal(org)
        customer = self.db.stripe_customer(org)
        if customer is None:
            created = self.stripe.post(
                "/customers",
                {"email": user.email, "name": org.name, "metadata": {"org_id": str(org.id)}},
            )
            customer = str(created["id"])
            self.db.set_customer(org.id, customer)
        session = self.stripe.post(
            "/checkout/sessions",
            {
                "mode": "subscription",
                "customer": customer,
                "client_reference_id": str(org.id),
                "line_items": [{"price": self.price, "quantity": self._seats(org)}],
                "subscription_data": {"metadata": {"org_id": str(org.id)}},
                "allow_promotion_codes": True,
                "success_url": f"{self.public_url}/app/team/?billing=success",
                "cancel_url": f"{self.public_url}/app/team/?billing=cancelled",
            },
        )
        return str(session["url"])

    def portal(self, org: Org) -> str:
        """Stripe's customer portal, where admins change cards, seats or cancel."""
        _require_admin(org)
        customer = self.db.stripe_customer(org)
        if customer is None:
            raise NotFoundError("This organisation has no billing account yet.")
        session = self.stripe.post(
            "/billing_portal/sessions",
            {"customer": customer, "return_url": f"{self.public_url}/app/team/"},
        )
        return str(session["url"])

    def handle(self, payload: bytes, signature: str) -> str:
        """Apply a webhook event. Returns its type; unknown types are ignored."""
        event = verify_webhook(payload, signature, self.webhook_secret)
        kind = str(event.get("type", ""))
        data: dict[str, Any] = event.get("data", {}).get("object", {})
        if kind == "checkout.session.completed" and data.get("mode") == "subscription":
            self.db.set_plan(
                UUID(data["client_reference_id"]),
                plan="team",
                status="active",
                customer=data.get("customer"),
                subscription=data.get("subscription"),
            )
        elif kind.startswith("customer.subscription."):
            org_id = self._org_of(data)
            if org_id is None:
                log.warning("Stripe subscription %s matches no organisation", data.get("id"))
                return kind
            status = "canceled" if kind.endswith(".deleted") else str(data.get("status"))
            self.db.set_plan(
                org_id,
                plan="team" if status in PAYING else "free",
                status=status,
                customer=data.get("customer"),
                subscription=data.get("id"),
            )
        return kind

    def sync_seats(self, org: Org) -> None:
        """Match the subscription's quantity to the member count, prorated."""
        subscription = self.db.stripe_subscription(org.id)
        if subscription is None:
            return
        items = self.stripe.get(f"/subscriptions/{subscription}")["items"]["data"]
        if not items:
            return
        seats = self._seats(org)
        if items[0].get("quantity") != seats:
            self.stripe.post(
                f"/subscription_items/{items[0]['id']}",
                {"quantity": seats, "proration_behavior": "create_prorations"},
            )

    def _seats(self, org: Org) -> int:
        return max(1, self.db.member_count(org.id))

    def _org_of(self, subscription: Mapping[str, Any]) -> UUID | None:
        org_id = subscription.get("metadata", {}).get("org_id")
        if org_id:
            return UUID(org_id)
        customer = subscription.get("customer")
        return self.db.org_by_customer(str(customer)) if customer else None


def _require_admin(org: Org) -> None:
    if org.role not in ("owner", "admin"):
        raise AccessError("Only owners and admins can manage billing.")
