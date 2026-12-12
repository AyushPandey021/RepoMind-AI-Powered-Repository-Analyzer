"""RepoMind FastAPI application factory."""
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy import text

from app.api.v1 import assistant_api, auth, intelligence, reports, repositories
from app.core.config import settings
from app.db.session import Base, engine
from app.workers.queue import job_queue

# Columns added after the initial schema. create_all only creates missing
# tables, so existing databases need these idempotent ALTERs. The JSON type
# is dialect-specific (JSONB on PostgreSQL). Replaced by Alembic once real
# migrations are introduced.
_ADDED_COLUMNS: dict[str, list[tuple[str, str, str]]] = {
    # table: [(column, postgres_type, sqlite_type)]
    "repositories": [
        ("github_created_at", "TIMESTAMPTZ", "TIMESTAMP"),
        ("github_updated_at", "TIMESTAMPTZ", "TIMESTAMP"),
        ("github_pushed_at", "TIMESTAMPTZ", "TIMESTAMP"),
        ("stars", "INTEGER DEFAULT 0", "INTEGER DEFAULT 0"),
        ("open_issues", "INTEGER DEFAULT 0", "INTEGER DEFAULT 0"),
        ("license", "VARCHAR(100) DEFAULT ''", "VARCHAR(100) DEFAULT ''"),
    ],
    "repository_versions": [
        ("dependencies", "JSONB DEFAULT '{}'::jsonb", "JSON DEFAULT '{}'"),
    ],
}


def _migrate_added_columns() -> None:
    is_sqlite = engine.dialect.name == "sqlite"
    with engine.connect() as conn:
        for table, columns in _ADDED_COLUMNS.items():
            for name, pg_type, sqlite_type in columns:
                column_type = sqlite_type if is_sqlite else pg_type
                try:
                    conn.execute(text(
                        f"ALTER TABLE {table} ADD COLUMN {name} {column_type}"
                    ))
                    conn.commit()
                except Exception:  # noqa: BLE001 - column already exists
                    conn.rollback()


@asynccontextmanager
async def lifespan(app: FastAPI):
    # Ensure the schema exists on any database backend. Alembic migrations
    # remain the upgrade path once they are introduced; create_all is
    # idempotent and only creates missing tables.
    Base.metadata.create_all(bind=engine)
    try:
        _migrate_added_columns()
    except Exception:  # noqa: BLE001 - SQLite test DBs lack IF NOT EXISTS variants
        pass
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
