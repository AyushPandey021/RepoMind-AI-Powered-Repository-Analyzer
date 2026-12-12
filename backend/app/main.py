"""RepoMind FastAPI application factory."""
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api.v1 import assistant_api, auth, intelligence, reports, repositories
from app.core.config import settings
from app.db.session import Base, engine
from app.workers.queue import job_queue


@asynccontextmanager
async def lifespan(app: FastAPI):
    # Ensure the schema exists on any database backend. Alembic migrations
    # remain the upgrade path once they are introduced; create_all is
    # idempotent and only creates missing tables.
    Base.metadata.create_all(bind=engine)
    job_queue.start()
    yield
    # nothing to tear down: queue dies with the loop


def create_app() -> FastAPI:
    app = FastAPI(
        title="RepoMind API",
        version="0.1.0",
        description="AI-powered codebase intelligence platform",
        lifespan=lifespan,
    )
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins,
        allow_credentials=True,
        allow_methods=["GET", "POST", "PUT", "DELETE", "OPTIONS"],
        allow_headers=["Authorization", "Content-Type"],
    )
    app.include_router(auth.router, prefix="/api/v1")
    app.include_router(repositories.router, prefix="/api/v1")
    app.include_router(intelligence.router, prefix="/api/v1")
    app.include_router(assistant_api.router, prefix="/api/v1")
    app.include_router(assistant_api.global_router, prefix="/api/v1")
    app.include_router(reports.router, prefix="/api/v1")

    @app.get("/health", tags=["ops"])
    def health() -> dict:
        return {"status": "ok", "app": settings.app_name}

    return app


app = create_app()
