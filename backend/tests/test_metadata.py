"""Deterministic metadata, dependency extraction and factual assistant routing."""
import pytest

from app.ai.assistant import _factual_answer
from app.models.models import (
    JobStatus,
    Repository,
    RepositoryFile,
    RepositoryVersion,
    User,
)
from app.scanner.dependencies import detect_test_frameworks, extract_dependencies


class TestDependencyExtraction:
    def test_package_json_versions(self):
        files = [{"path": "package.json", "content":
                  '{"dependencies": {"react": "^18.3.1"}, "devDependencies": {"jest": "^29.0.0"}}'}]
        deps = extract_dependencies(files)
        assert deps["package.json"] == {"react": "^18.3.1", "jest": "^29.0.0"}

    def test_requirements_txt(self):
        files = [{"path": "requirements.txt", "content":
                  "fastapi==0.115.0\n# comment\nsqlalchemy>=2.0\n\n"}]
        deps = extract_dependencies(files)
        assert deps["requirements.txt"]["fastapi"] == "0.115.0"
        assert deps["requirements.txt"]["sqlalchemy"] == "2.0"

    def test_malformed_json_is_ignored(self):
        files = [{"path": "package.json", "content": "{not json"}]
        assert extract_dependencies(files) == {}

    def test_go_mod_and_cargo(self):
        files = [
            {"path": "go.mod", "content": "module x\nrequire github.com/gin-gonic/gin v1.9.1\n"},
            {"path": "Cargo.toml", "content": "[dependencies]\nserde = \"1.0\"\n"},
        ]
        deps = extract_dependencies(files)
        assert deps["go.mod"]["github.com/gin-gonic/gin"] == "v1.9.1"
        assert deps["Cargo.toml"]["serde"] == "1.0"

    def test_test_framework_detection(self):
        files = [
            {"path": "package.json", "content": '{"devDependencies": {"vitest": "^2.1.0"}}'},
            {"path": "playwright.config.ts", "content": "export default {}"},
        ]
        assert sorted(detect_test_frameworks(files)) == ["Playwright", "Vitest"]

    def test_no_frameworks_detected(self):
        files = [{"path": "package.json", "content": '{"dependencies": {"react": "^18.0.0"}}'}]
        assert detect_test_frameworks(files) == []


@pytest.fixture
def repo_with_github_facts(client, db_session):
    r = client.post("/api/v1/auth/register",
                    json={"email": "meta@example.com", "password": "supersecret1"})
    if r.status_code == 409:
        client.post("/api/v1/auth/login",
                    json={"email": "meta@example.com", "password": "supersecret1"})
    user = db_session.query(User).filter_by(email="meta@example.com").first()
    from datetime import UTC, datetime
    from uuid import uuid4

    name = f"t-{uuid4().hex[:8]}"
    repo = Repository(
        owner_id=user.id, github_url=f"https://github.com/t/{name}", repo_owner="t", repo_name=name,
        cloud_ai_allowed=False, description="A demo repo",
        github_created_at=datetime(2022, 2, 25, tzinfo=UTC),
        github_pushed_at=datetime(2024, 6, 1, tzinfo=UTC),
        stars=123, license="MIT", default_branch="main",
    )
    db_session.add(repo)
    db_session.flush()
    version = RepositoryVersion(repository_id=repo.id, status=JobStatus.ready,
                                branch="main", dependencies={"package.json": {"react": "^18.0.0"}})
    db_session.add(version)
    db_session.flush()
    db_session.add(RepositoryFile(version_id=version.id, path="app.py", language="python",
                                  content="print('hi')\n"))
    db_session.commit()
    return repo, version.id


class TestFactualRouting:
    def test_owner_answer_is_deterministic(self, db_session, repo_with_github_facts):
        repo, version_id = repo_with_github_facts
        answer = _factual_answer(db_session, repo, version_id, "Who owns this repository?")
        assert answer is not None
        assert "t/t" in answer
        assert "not verified" in answer  # creator is never claimed
        assert "koolkishan" not in answer

    def test_created_date_from_github_metadata(self, db_session, repo_with_github_facts):
        repo, version_id = repo_with_github_facts
        answer = _factual_answer(db_session, repo, version_id, "When was this repo created?")
        assert answer is not None
        assert "2022-02-25" in answer

    def test_counts_are_deterministic(self, db_session, repo_with_github_facts):
        repo, version_id = repo_with_github_facts
        answer = _factual_answer(db_session, repo, version_id, "How many files does it have?")
        assert answer is not None
        assert "Files: **1**" in answer

    def test_non_factual_question_returns_none(self, db_session, repo_with_github_facts):
        repo, version_id = repo_with_github_facts
        assert _factual_answer(db_session, repo, version_id,
                               "How does authentication work in this app?") is None


class TestMetadataEndpoint:
    def test_metadata_endpoint_returns_deterministic_facts(self, client, auth_headers,
                                                           repo_with_github_facts):
        repo, _ = repo_with_github_facts
        r = client.get(f"/api/v1/repos/{repo.id}/metadata", headers=auth_headers)
        assert r.status_code == 200
        body = r.json()
        assert body["identity"]["owner"] == "t"
        assert body["identity"]["license"] == "MIT"
        assert body["identity"]["stars"] == 123
        assert body["dates"]["created_at"].startswith("2022-02-25")
        assert "not verified" in body["dates"]["note"]
        assert body["dependencies"] == {"package.json": {"react": "^18.0.0"}}
        assert body["counts"]["files"] == 1

    def test_metadata_requires_auth(self, client, repo_with_github_facts):
        repo, _ = repo_with_github_facts
        assert client.get(f"/api/v1/repos/{repo.id}/metadata").status_code in (401, 403)

    def test_metadata_unknown_repo_404(self, client, auth_headers):
        r = client.get("/api/v1/repos/nonexistent/metadata", headers=auth_headers)
        assert r.status_code == 404
