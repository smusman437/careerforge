"""FastAPI app factory."""

from __future__ import annotations

import logging
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from starlette.exceptions import HTTPException as StarletteHTTPException

from app.api import applications, evals, health, kb, prefs, runs, testing
from app.api.common import ApiError, error_body
from app.config import Settings, get_settings
from app.context import AppContext, build_context
from app.logging_setup import setup_logging
from app.ui import pages

CSP = "default-src 'self'; img-src 'self' data:; style-src 'self'; script-src 'self'; frame-ancestors 'none'"
STATIC_DIR = Path(__file__).parent / "static"
log = logging.getLogger(__name__)


def create_app(settings: Settings | None = None, ctx: AppContext | None = None) -> FastAPI:
    settings = settings or (ctx.settings if ctx else get_settings())
    setup_logging()

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        if getattr(app.state, "ctx", None) is None:
            app.state.ctx = build_context(settings)
        log.info("CareerForge started", extra={"data": settings.public_dict()})
        yield
        await app.state.ctx.runner.wait_all()

    app = FastAPI(title="CareerForge", version="1.0.0", lifespan=lifespan)
    if ctx is not None:
        app.state.ctx = ctx

    @app.middleware("http")
    async def security_headers(request: Request, call_next):
        response = await call_next(request)
        response.headers["Content-Security-Policy"] = CSP
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["Referrer-Policy"] = "no-referrer"
        return response

    @app.exception_handler(ApiError)
    async def api_error(_: Request, exc: ApiError):
        return JSONResponse(error_body(exc.code, exc.message), status_code=exc.status)

    @app.exception_handler(RequestValidationError)
    async def validation_error(_: Request, exc: RequestValidationError):
        first = exc.errors()[0] if exc.errors() else {}
        loc = ".".join(str(x) for x in first.get("loc", []) if x != "body")
        msg = (
            f"{loc}: {first.get('msg', 'invalid input')}"
            if loc
            else first.get("msg", "invalid input")
        )
        return JSONResponse(error_body("validation_error", msg), status_code=422)

    @app.exception_handler(StarletteHTTPException)
    async def http_error(request: Request, exc: StarletteHTTPException):
        if request.url.path.startswith("/api") or exc.status_code != 404:
            return JSONResponse(
                error_body(f"http_{exc.status_code}", str(exc.detail)), status_code=exc.status_code
            )
        return pages.not_found(request)

    for r in (
        health.router,
        kb.router,
        runs.router,
        applications.router,
        prefs.router,
        evals.router,
    ):
        app.include_router(r, prefix="/api")
    if settings.is_test:
        app.include_router(testing.router, prefix="/api")
    app.include_router(pages.router)

    @app.get("/favicon.ico", include_in_schema=False)
    def favicon():
        return FileResponse(STATIC_DIR / "favicon.svg", media_type="image/svg+xml")

    app.mount("/static", StaticFiles(directory=STATIC_DIR), name="static")
    return app


app = create_app()
