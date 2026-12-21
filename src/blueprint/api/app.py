"""FastAPI application factory."""

from __future__ import annotations

import base64
import hashlib
import re
from collections.abc import Awaitable, Callable
from pathlib import Path

from fastapi import FastAPI, Request, Response
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles

from blueprint import __version__
from blueprint.api.cloud_routes import router as cloud_router
from blueprint.api.routes import router
from blueprint.assistant import ChatModel, model_from_settings
from blueprint.cloud.auth import AuthError, TokenVerifier
from blueprint.cloud.billing import Billing, BillingError, SignatureError, Stripe
from blueprint.cloud.db import AccessError, Database, NotFoundError, PostgresWaitlist
from blueprint.settings import Settings
from blueprint.store import LimitReachedError
from blueprint.waitlist import FileWaitlist, RateLimiter
from blueprint.workspace import Workspace

_API_PREFIXES = ("/api", "/docs", "/redoc", "/openapi.json")

# An inline <script> element (one without a src attribute) and its contents.
_INLINE_SCRIPT = re.compile(r"<script(?![^>]*\ssrc=)[^>]*>(.*?)</script>", re.DOTALL)


def content_security_policy(ui_dir: Path | None, connect: tuple[str, ...] = ()) -> str:
    """A Content Security Policy that only lets the editor run its own code.

    The Next.js export contains a few inline scripts (the page's React payload).
    Instead of allowing every inline script, the policy pins the SHA-256 hash of
    each one found in the built pages, so an injected script would still be blocked.
    React Flow positions elements with inline styles, so those are allowed.
    ``connect`` lists other origins the page may call, such as the Supabase project
    that signs people in when Blueprint is hosted.
    """
    hashes: set[str] = set()
    if ui_dir is not None:
        for page in ui_dir.rglob("*.html"):
            for script in _INLINE_SCRIPT.findall(page.read_text(encoding="utf-8")):
                digest = hashlib.sha256(script.encode()).digest()
                hashes.add(f"'sha256-{base64.b64encode(digest).decode()}'")
    script_src = " ".join(["'self'", *sorted(hashes)])
    connect_src = " ".join(["'self'", *connect])
    return (
        f"default-src 'self'; script-src {script_src}; style-src 'self' 'unsafe-inline'; "
        f"img-src 'self' data:; connect-src {connect_src}; frame-ancestors 'none'; "
        "base-uri 'self'; form-action 'self'"
    )


def _billing(settings: Settings, database: Database) -> Billing | None:
    """Stripe billing, and with it the free plan's limits, when it is configured."""
    if not (settings.stripe_secret_key and settings.stripe_webhook_secret):
        return None
    if not settings.stripe_price_team:
        return None
    database.enforce_plans = True
    return Billing(
        Stripe(settings.stripe_secret_key.get_secret_value()),
        database,
        price=settings.stripe_price_team,
        webhook_secret=settings.stripe_webhook_secret.get_secret_value(),
        public_url=settings.public_url,
    )


def create_app(
    settings: Settings | None = None,
    chat_model: ChatModel | None = None,
    database: Database | None = None,
) -> FastAPI:
    """Build the API (and, if it has been built, the web editor) for a workspace."""
    settings = settings or Settings()
    app = FastAPI(
        title="Blueprint",
        version=__version__,
        summary="Validate, simulate and analyse workflow specifications.",
    )
    app.state.settings = settings
    app.state.workspace = Workspace(settings.workspace)
    app.state.chat_model = chat_model or model_from_settings(settings)
    app.state.waitlist = FileWaitlist(settings.data_dir / "waitlist.jsonl")
    app.state.database = None
    app.state.verifier = None
    app.state.billing = None
    if settings.hosted or database is not None:
        if not settings.supabase_url:
            raise ValueError("BLUEPRINT_SUPABASE_URL is required with BLUEPRINT_DATABASE_URL")
        if database is None:
            assert settings.database_url is not None  # noqa: S101 - implied by settings.hosted
            database = Database(settings.database_url.get_secret_value())
        secret = settings.supabase_jwt_secret
        app.state.database = database
        app.state.verifier = TokenVerifier(
            settings.supabase_url, secret.get_secret_value() if secret else None
        )
        app.state.waitlist = PostgresWaitlist(database)
        app.state.billing = _billing(settings, database)
    app.state.signup_limit = RateLimiter(limit=5, window=60)
    ui_dir = settings.resolved_ui_dir()
    origins = (settings.supabase_url.rstrip("/"),) if settings.supabase_url else ()
    policy = content_security_policy(ui_dir, origins)

    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins,
        allow_methods=["GET", "POST", "PUT", "DELETE"],
        allow_headers=["Content-Type", "Authorization", "X-Blueprint-Org"],
    )

    # Hosted-mode errors map onto plain HTTP answers wherever they are raised.
    errors: list[tuple[type[Exception], int]] = [
        (AuthError, 401),
        (LimitReachedError, 402),
        (AccessError, 403),
        (NotFoundError, 404),
        (SignatureError, 400),
        (BillingError, 502),
    ]
    for error_type, code in errors:

        def handler(_: Request, error: Exception, code: int = code) -> JSONResponse:
            return JSONResponse({"detail": str(error)}, status_code=code)

        app.add_exception_handler(error_type, handler)

    @app.middleware("http")
    async def limit_body_and_add_headers(
        request: Request, call_next: Callable[[Request], Awaitable[Response]]
    ) -> Response:
        length = request.headers.get("content-length")
        if length is not None and (
            not length.isdigit() or int(length) > settings.max_request_bytes
        ):
            return JSONResponse({"detail": "request body too large"}, status_code=413)
        response = await call_next(request)
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["Referrer-Policy"] = "no-referrer"
        response.headers["X-Frame-Options"] = "DENY"
        if not request.url.path.startswith(_API_PREFIXES):
            response.headers["Content-Security-Policy"] = policy
        return response

    app.include_router(router, prefix="/api")
    app.include_router(cloud_router, prefix="/api")

    if ui_dir is not None and not settings.landing:

        @app.get("/", include_in_schema=False)
        def open_app() -> RedirectResponse:
            return RedirectResponse("/app/")

    if ui_dir is not None:
        app.mount("/", StaticFiles(directory=ui_dir, html=True), name="ui")
    return app
