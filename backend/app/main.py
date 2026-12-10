"""FastAPI application entry point for ConfiRoute."""

from contextlib import asynccontextmanager
import logging
import os
from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from backend.app.config import get_settings
from backend.app.database import init_db
from backend.app.routes import admin, auth, cases, dashboard, review, system
from backend.app.services.model_service import get_model_bundle
from backend.app.services.provisioning_service import provision_initial_accounts

logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(_app: FastAPI):
    settings = get_settings()
    if settings.APP_ENV.strip().lower() == "production" and (
        not settings.JWT_SECRET_KEY or settings.JWT_SECRET_KEY == "dev-only-insecure-change-me-in-env"
    ):
        logger.warning("Production environment detected with default JWT_SECRET_KEY. Set a strong secret in Render!")
    init_db()
    provision_initial_accounts()
    get_model_bundle()
    yield


def create_app() -> FastAPI:
    settings = get_settings()
    app = FastAPI(
        title="ConfiRoute API",
        description=(
            "Confidence-Aware Medical Question Answering Using Intelligent AI Routing "
            "and Human-in-the-Loop Verification (Academic Educational Prototype)."
        ),
        version="1.0.0",
        docs_url="/docs",
        redoc_url="/redoc",
        lifespan=lifespan,
    )

    configured_origins = {
        origin.strip().rstrip("/")
        for origin in settings.FRONTEND_ORIGIN.split(",")
        if origin.strip()
    }
    allowed_origins = configured_origins | {
        "https://confiroute-miniproject.vercel.app",
        "http://localhost:5173",
        "http://127.0.0.1:5173",
        "http://localhost:4173",
    }
    app.add_middleware(
        CORSMiddleware,
        allow_origins=list(allowed_origins),
        allow_origin_regex=r"^https://[a-zA-Z0-9-]+\.vercel\.app$",
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    @app.middleware("http")
    async def security_headers_middleware(request: Request, call_next):
        response = await call_next(request)
        response.headers.setdefault("X-Content-Type-Options", "nosniff")
        response.headers.setdefault("X-Frame-Options", "DENY")
        response.headers.setdefault("Referrer-Policy", "strict-origin-when-cross-origin")
        return response

    @app.exception_handler(Exception)
    async def unhandled_exception_handler(_request: Request, exc: Exception):
        logger.exception("Unhandled server exception: %s", exc)
        return JSONResponse(
            status_code=500,
            content={"detail": "An internal server error occurred."},
        )

    app.include_router(auth.router)
    app.include_router(cases.router)
    app.include_router(review.router)
    app.include_router(dashboard.router)
    app.include_router(admin.router)
    app.include_router(system.router)
    return app


app = create_app()


if __name__ == "__main__":
    import uvicorn

    port = int(os.getenv("PORT", "8000"))
    uvicorn.run("backend.app.main:app", host="0.0.0.0", port=port)
