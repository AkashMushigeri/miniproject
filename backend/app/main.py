"""FastAPI application entry point for ConfiRoute."""

from contextlib import asynccontextmanager
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from backend.app.config import get_settings
from backend.app.database import init_db
from backend.app.routes import admin, auth, cases, dashboard, review, system
from backend.app.services.model_service import get_model_bundle


@asynccontextmanager
async def lifespan(_app: FastAPI):
    init_db()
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

    app.include_router(auth.router)
    app.include_router(cases.router)
    app.include_router(review.router)
    app.include_router(dashboard.router)
    app.include_router(admin.router)
    app.include_router(system.router)
    return app


app = create_app()
