"""Model router: task -> provider policy, with fallback chain and guardrails.

Rules enforced here (not in callers):
- cloud providers require settings.cloud_ai_enabled AND per-repository opt-in
- a provider with no configured key is skipped
- fallback walks the user's enabled providers in preference order
"""
from __future__ import annotations

from dataclasses import dataclass

from app.ai.providers.base import ChatMessage, LLMProvider, LLMResponse, ProviderConfig
from app.ai.providers.gemini_provider import GeminiProvider
from app.ai.providers.ollama_provider import OllamaProvider
from app.ai.providers.openai_compat import GroqProvider, MistralProvider, OpenAIProvider
from app.core.config import settings

# task_type -> preferred provider order (first available wins).
# Interactive/chat tasks prefer the local provider (privacy, no per-token cost);
# heavier analysis tasks prefer fast cloud inference with local fallback.
TASK_POLICY: dict[str, list[str]] = {
    "explain_function": ["ollama", "groq", "gemini", "mistral", "openai"],
    "architecture_summary": ["gemini", "openai", "groq", "ollama", "mistral"],
    "impact_analysis": ["gemini", "openai", "groq", "ollama", "mistral"],
    "assistant": ["ollama", "groq", "gemini", "openai", "mistral"],
    "test_recommendation": ["groq", "ollama", "gemini", "openai", "mistral"],
    "summarize": ["groq", "ollama", "gemini", "mistral", "openai"],
}


class ProviderUnavailable(RuntimeError):
    pass


@dataclass
class RouterDecision:
    provider: LLMProvider
    fallbacks: list[str]
    blocked_reason: str = ""


def _build_provider(name: str):
    if name == "ollama":
        return OllamaProvider(ProviderConfig(
            base_url=settings.ollama_base_url, model=settings.ollama_model,
            timeout_seconds=settings.assistant_timeout_seconds))
    if name == "gemini":
        return GeminiProvider(ProviderConfig(
            api_key=settings.gemini_api_key, model=settings.gemini_model,
            timeout_seconds=settings.assistant_timeout_seconds))
    if name == "openai":
        return OpenAIProvider(ProviderConfig(
            api_key=settings.openai_api_key, base_url="https://api.openai.com/v1",
            model=settings.openai_model, timeout_seconds=settings.assistant_timeout_seconds))
    if name == "groq":
        return GroqProvider(ProviderConfig(
            api_key=settings.groq_api_key, base_url="https://api.groq.com/openai/v1",
            model=settings.groq_model, timeout_seconds=settings.assistant_timeout_seconds))
    if name == "mistral":
        return MistralProvider(ProviderConfig(
            api_key=settings.mistral_api_key, base_url="https://api.mistral.ai/v1",
            model=settings.mistral_model, timeout_seconds=settings.assistant_timeout_seconds))
    return None


class ModelRouter:
    def __init__(self) -> None:
        self._providers: dict[str, LLMProvider] = {}

    def get(self, name: str):
        if name not in self._providers:
            provider = _build_provider(name)
            if provider is None:
                return None
            self._providers[name] = provider
        return self._providers[name]

    def _key_configured(self, name: str) -> bool:
        provider = self.get(name)
        if provider is None:
            return False
        if name == "ollama":
            return True  # availability checked at call time
        return bool(provider.config.api_key)

    def _cloud_allowed(self, provider_name: str, repo_allows_cloud: bool) -> bool:
        provider = self.get(provider_name)
        if provider is None or not provider.is_cloud:
            return True
        return settings.cloud_ai_enabled and repo_allows_cloud

    def select(self, task_type: str, repo_allows_cloud: bool = False,
               preferred: str | None = None) -> RouterDecision:
        order = list(TASK_POLICY.get(task_type, TASK_POLICY["assistant"]))
        if preferred and preferred in order:
            order.remove(preferred)
            order.insert(0, preferred)
        for name in order:
            if not self._key_configured(name):
                continue
            if not self._cloud_allowed(name, repo_allows_cloud):
                continue
            return RouterDecision(provider=self.get(name), fallbacks=[])  # type: ignore[arg-type]
        return RouterDecision(provider=None, fallbacks=[],  # type: ignore[arg-type]
                              blocked_reason="No eligible provider configured (keys missing or cloud disabled)")

    def complete(self, task_type: str, messages: list[ChatMessage],
                 repo_allows_cloud: bool = False, preferred: str | None = None) -> tuple[LLMResponse, LLMProvider]:
        order = list(TASK_POLICY.get(task_type, TASK_POLICY["assistant"]))
        if preferred and preferred in order:
            order.remove(preferred)
            order.insert(0, preferred)
        last: LLMResponse | None = None
        for name in order:
            if not self._key_configured(name):
                continue
            if not self._cloud_allowed(name, repo_allows_cloud):
                continue
            provider = self.get(name)
            assert provider is not None
            resp = provider.complete(messages)
            if resp.ok:
                return resp, provider
            last = resp
            # keep walking the chain: a local provider being down must not block
            # an eligible cloud fallback — only stop when nothing eligible remains
        raise ProviderUnavailable(
            "All AI providers unavailable: " + (last.error if last else "none configured"))


model_router = ModelRouter()
