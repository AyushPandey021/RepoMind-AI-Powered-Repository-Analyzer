"""Shared fixtures: isolated SQLite DB per test session, API client, GitHub mocks."""
import io
import os
import tarfile
import tempfile
from pathlib import Path

# Isolated DB + workspace BEFORE any app import reads settings.
_TMP = Path(tempfile.mkdtemp(prefix="repomind_test_"))
os.environ["DATABASE_URL"] = f"sqlite:///{(_TMP / 'test.db').as_posix()}"
os.environ["WORKSPACE_DIR"] = str(_TMP / "workspace")
os.environ["CLOUD_AI_ENABLED"] = "false"

import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402
from respx import MockRouter  # noqa: E402

from app.db.session import engine  # noqa: E402
from app.main import app  # noqa: E402
from app.models.models import Base  # noqa: E402


@pytest.fixture(scope="session", autouse=True)
def _create_schema():
    Base.metadata.create_all(bind=engine)
    yield


@pytest.fixture
def client():
    with TestClient(app) as c:
        yield c


@pytest.fixture
def auth_headers(client):
    payload = {"email": "dev@example.com", "password": "supersecret1"}
    r = client.post("/api/v1/auth/register", json=payload)
    if r.status_code == 409:
        r = client.post("/api/v1/auth/login", json=payload)
    assert r.status_code in (200, 201), r.text
    token = r.json()["access_token"]
    return {"Authorization": f"Bearer {token}"}


def make_tarball(files: dict[str, str]) -> bytes:
    """Build an in-memory GitHub-style tarball with a top-level {repo}-{ref} dir."""
    buf = io.BytesIO()
    with tarfile.open(fileobj=buf, mode="w:gz") as tar:
        for path, content in files.items():
            data = content.encode("utf-8")
            info = tarfile.TarInfo(name=f"repo-main/{path}")
            info.size = len(data)
            tar.addfile(info, io.BytesIO(data))
    return buf.getvalue()


@pytest.fixture
def mock_github():
    with MockRouter() as mock:
        yield mock


@pytest.fixture
def db_session():
    from sqlalchemy.orm import sessionmaker

    factory = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)
    db = factory()
    try:
        yield db
    finally:
        db.close()


def make_hashable_file(path: str, content: str, language: str = "python"):
    """A minimal stand-in for a RepositoryFile row with an id."""
    from types import SimpleNamespace

    return SimpleNamespace(id=path, path=path, content=content, language=language)


__all__ = ["make_tarball", "db_session"]
