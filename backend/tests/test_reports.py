"""Tests for test-intelligence and documentation endpoints."""
from uuid import uuid4

import pytest

from app.models.models import (
    CodeDependency,
    JobStatus,
    Repository,
    RepositoryFile,
    RepositoryVersion,
    User,
)


@pytest.fixture
def indexed_repo(client, db_session):
    """Ready repo with: app/auth.py imported by tests/test_auth.py; app/orphan.py untouched."""
    user = db_session.query(User).filter_by(email="dev@example.com").first()
    repo = Repository(owner_id=user.id, github_url="https://github.com/t/ti",
                      repo_owner="t", repo_name=f"ti-{uuid4().hex[:8]}", cloud_ai_allowed=False,
                      primary_language="Python", languages={"Python": 500},
                      frameworks=["FastAPI"])
    db_session.add(repo)
    db_session.flush()
    version = RepositoryVersion(repository_id=repo.id, status=JobStatus.ready, branch="main")
    db_session.add(version)
    db_session.flush()

    def add_file(path, content, language="python", is_test=False, layer="backend"):
        f = RepositoryFile(version_id=version.id, path=path, language=language,
                           content=content, is_test=is_test, layer=layer)
        db_session.add(f)
        db_session.flush()
        return f

    add_file("app/auth.py", "def login(user, password):\n    return True\n")
    add_file("app/orphan.py", "def lonely():\n    return 1\n")
    test = add_file("tests/test_auth.py",
                    "from app.auth import login\n\ndef test_login():\n    assert login(1, 2)\n",
                    is_test=True, layer="other")
    db_session.add(CodeDependency(
        version_id=version.id, source_file_id=test.id, target_path="app/auth.py",
        target_symbol="", dep_kind="import"))
    db_session.commit()
    return repo, version.id


class TestTestIntelligence:
    def test_inventory_maps_tests_to_sources(self, client, auth_headers, indexed_repo):
        repo, _ = indexed_repo
        r = client.get(f"/api/v1/repos/{repo.id}/tests", headers=auth_headers)
        assert r.status_code == 200
        body = r.json()
        assert body["total"] == 1
        assert body["test_files"][0]["path"] == "tests/test_auth.py"
        assert body["test_files"][0]["exercises"] == ["app/auth.py"]

    def test_coverage_gaps_flag_untested_files(self, client, auth_headers, indexed_repo):
        repo, _ = indexed_repo
        r = client.get(f"/api/v1/repos/{repo.id}/tests", headers=auth_headers)
        gaps = {g["path"] for g in r.json()["coverage_gaps"]}
        assert "app/orphan.py" in gaps
        assert "app/auth.py" not in gaps
        assert "tests/test_auth.py" not in gaps

    def test_recommendations_degrade_without_providers(self, client, auth_headers,
                                                       indexed_repo, monkeypatch):
        from app.ai.router.model_router import model_router

        # Force "no providers configured" even if a local Ollama is running.
        monkeypatch.setattr(model_router, "_key_configured", lambda name: False)
        repo, _ = indexed_repo
        r = client.get(
            f"/api/v1/repos/{repo.id}/tests/recommendations",
            params={"file_path": "app/auth.py"}, headers=auth_headers)
        assert r.status_code == 200
        body = r.json()
        assert body["recommendation"] == ""
        assert "unavailable" in body["uncertainty_note"].lower()

    def test_recommendations_unknown_file_404(self, client, auth_headers, indexed_repo):
        repo, _ = indexed_repo
        r = client.get(
            f"/api/v1/repos/{repo.id}/tests/recommendations",
            params={"file_path": "nope.py"}, headers=auth_headers)
        assert r.status_code == 404


class TestDocs:
    def test_generates_all_sections(self, client, auth_headers, indexed_repo):
        repo, _ = indexed_repo
        r = client.get(f"/api/v1/repos/{repo.id}/docs", headers=auth_headers)
        assert r.status_code == 200
        titles = [s["title"] for s in r.json()["sections"]]
        assert "Repository overview" in titles
        assert "Architecture" in titles
        assert "Testing" in titles
        assert "Developer onboarding" in titles

    def test_overview_contains_indexed_facts(self, client, auth_headers, indexed_repo):
        repo, _ = indexed_repo
        r = client.get(f"/api/v1/repos/{repo.id}/docs", headers=auth_headers)
        overview = next(s for s in r.json()["sections"]
                        if s["title"] == "Repository overview")
        assert "FastAPI" in overview["markdown"]
        assert "Python" in overview["markdown"]

    def test_testing_section_names_test_file(self, client, auth_headers, indexed_repo):
        repo, _ = indexed_repo
        r = client.get(f"/api/v1/repos/{repo.id}/docs", headers=auth_headers)
        testing = next(s for s in r.json()["sections"] if s["title"] == "Testing")
        assert "tests/test_auth.py" in testing["markdown"]


class TestImpactExplanation:
    def test_explain_degrades_without_providers(self, client, auth_headers, indexed_repo,
                                                monkeypatch):
        from app.ai.router.model_router import model_router

        # Force "no providers configured" even if a local Ollama is running.
        monkeypatch.setattr(model_router, "_key_configured", lambda name: False)
        repo, _ = indexed_repo
        r = client.get(f"/api/v1/repos/{repo.id}/impact/app/auth.py",
                       params={"explain": "true"}, headers=auth_headers)
        assert r.status_code == 200
        body = r.json()
        # static evidence intact, LLM narration explicitly unavailable
        assert body["direct_dependents"] == ["tests/test_auth.py"]
        assert body["ai_explanation"] == ""
        assert "unavailable" in body["uncertainty_note"].lower()
