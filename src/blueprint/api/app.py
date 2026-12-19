"""FastAPI application factory."""

from __future__ import annotations

from collections.abc import Awaitable, Callable

from fastapi import FastAPI, Request, Response
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles

from blueprint import __version__
from blueprint.api.routes import router
from blueprint.assistant import ChatModel, model_from_settings
from blueprint.settings import Settings
from blueprint.workspace import Workspace

_API_PREFIXES = ("/api", "/docs", "/redoc", "/openapi.json")

# The editor only talks to its own origin; React Flow needs inline styles.
_CONTENT_SECURITY_POLICY = (
    "default-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' data:; "
    "connect-src 'self'; frame-ancestors 'none'; base-uri 'self'; form-action 'self'"
)


def create_app(settings: Settings | None = None, chat_model: ChatModel | None = None) -> FastAPI:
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

    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins,
        allow_methods=["GET", "POST", "PUT", "DELETE"],
        allow_headers=["Content-Type"],
    )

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
            response.headers["Content-Security-Policy"] = _CONTENT_SECURITY_POLICY
        return response

    app.include_router(router, prefix="/api")

    ui_dir = settings.resolved_ui_dir()
    if ui_dir is not None:
        app.mount("/", StaticFiles(directory=ui_dir, html=True), name="ui")
    return app
