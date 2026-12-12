"""AI provider layer tests: router guardrails + mocked cloud adapters + citation validation."""
import pytest

from app.ai.assistant import validate_citations
from app.ai.providers.base import ChatMessage, ProviderConfig
from app.ai.providers.openai_compat import GroqProvider, OpenAIProvider
from app.core.config import settings
from app.models.models import JobStatus, Repository, RepositoryFile, RepositoryVersion, User


class TestRouterGuardrails:
    def test_cloud_blocked_when_disabled(self):
        from app.ai.router.model_router import model_router

        assert settings.cloud_ai_enabled is False
        decision = model_router.select("architecture_summary", repo_allows_cloud=False)
        # gemini/openai are preferred for architecture but blocked -> no cloud fallback allowed
        # ollama is never configured in tests, so nothing may be eligible except ollama itself
        assert decision.provider is None or not decision.provider.is_cloud

    def test_no_provider_raises_helpful_error(self, monkeypatch):
        from app.ai.router.model_router import ProviderUnavailable, model_router

        # Force "no providers configured" even if a local Ollama is running.
        monkeypatch.setattr(model_router, "_key_configured", lambda name: False)
        with pytest.raises(ProviderUnavailable) as exc:
            model_router.complete("assistant", [ChatMessage(role="user", content="hi")],
                                  repo_allows_cloud=False)
        assert "provider" in str(exc.value).lower()


class TestOpenAICompatibleAdapters:
    def test_missing_key_fails_cleanly(self):
        provider = OpenAIProvider(ProviderConfig(api_key="", base_url="https://api.openai.com/v1",
                                                 model="gpt-4o-mini"))
        resp = provider.complete([ChatMessage(role="user", content="hello")])
        assert not resp.ok
        assert "key" in resp.error.lower()

    def test_groq_mocked_success(self, respx_mock):
        provider = GroqProvider(ProviderConfig(api_key="test-key",
                                               base_url="https://api.groq.com/openai/v1",
                                               model="llama-3.3-70b-versatile"))
        respx_mock.post("https://api.groq.com/openai/v1/chat/completions").respond(200, json={
            "choices": [{"message": {"content": "mocked answer"}}],
            "usage": {"prompt_tokens": 10, "completion_tokens": 5},
        })
        resp = provider.complete([ChatMessage(role="user", content="hello")])
        assert resp.ok
        assert resp.text == "mocked answer"
        assert resp.prompt_tokens == 10

    def test_groq_mocked_429(self, respx_mock):
        provider = GroqProvider(ProviderConfig(api_key="test-key", max_retries=0,
                                               base_url="https://api.groq.com/openai/v1",
                                               model="llama-3.3-70b-versatile"))
        respx_mock.post("https://api.groq.com/openai/v1/chat/completions").respond(
            429, headers={"Retry-After": "0"})
        resp = provider.complete([ChatMessage(role="user", content="hello")])
        assert not resp.ok
        assert "429" in resp.error or "rate" in resp.error.lower()


class TestCitationValidation:
    def test_valid_citation_kept(self):
        kept, dropped, _ = validate_citations("See `app/main.py:12` for details.",
                                              {"app/main.py"})
        assert kept == [{"file_path": "app/main.py", "line": 12}]
        assert dropped == []

    def test_hallucinated_citation_dropped(self):
        kept, dropped, note = validate_citations("See `fake/module.py:1`.",
                                                 {"app/main.py"})
        assert kept == []
        assert dropped == [{"file_path": "fake/module.py", "line": 1}]
        assert "not be verified" in note

    def test_suffix_match(self):
        kept, _, _ = validate_citations("See `main.py:3`.", {"app/main.py"})
        assert kept == [{"file_path": "app/main.py", "line": 3}]


@pytest.fixture
def indexed_repo(client, db_session):
    """A ready repository with one file, for assistant tests."""
    user = db_session.query(User).filter_by(email="dev@example.com").first()
    repo = Repository(owner_id=user.id, github_url="https://github.com/t/t",
                      repo_owner="t", repo_name="t", cloud_ai_allowed=False)
    db_session.add(repo)
    db_session.flush()
    version = RepositoryVersion(repository_id=repo.id, status=JobStatus.ready, branch="main")
    db_session.add(version)
    db_session.flush()
    f = RepositoryFile(version_id=version.id, path="app/auth.py", language="python",
                       content="def login(user, password):\n    return True\n")
    db_session.add(f)
    db_session.commit()
    return repo, version.id


class TestAssistantDegradation:
    def test_no_providers_returns_deterministic_fallback(self, client, auth_headers,
                                                          indexed_repo, db_session,
                                                          monkeypatch):
        from app.ai.router.model_router import model_router

        # Force "no providers configured" even if a local Ollama is running.
        monkeypatch.setattr(model_router, "_key_configured", lambda name: False)
        from tests.test_repositories import _wait_ready  # noqa: F401

        repo, version_id = indexed_repo
        r = client.post(f"/api/v1/repos/{repo.id}/assistant/query", headers=auth_headers,
                        json={"question": "How does login work?"})
        assert r.status_code == 200
        body = r.json()
        # All AI providers are disabled in the test env -> graceful degradation,
        # no fabricated answer, explicit uncertainty note.
        assert body["answer"] == ""
        assert "unavailable" in body["uncertainty_note"].lower()


class TestProviderStatusEndpoint:
    def test_global_status_route(self, client, auth_headers):
        r = client.get("/api/v1/assistant/providers/status", headers=auth_headers)
        assert r.status_code == 200
        body = r.json()
        assert "_cloud_enabled" in body
        assert "groq" in body

    def test_status_requires_auth(self, client):
        assert client.get("/api/v1/assistant/providers/status").status_code in (401, 403)
