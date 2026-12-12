"""OpenAI-compatible chat-completions adapter used by OpenAI, Groq and Mistral.

The three services share the same wire protocol; only base URLs, model names
and pricing differ. One adapter, three configured instances - less duplicated
code than three near-identical modules.
"""
from __future__ import annotations

import time

import httpx

from app.ai.providers.base import ChatMessage, LLMProvider, LLMResponse


class OpenAICompatibleProvider(LLMProvider):
    name = "openai-compatible"
    pricing_per_mtok: tuple[float, float] = (0.0, 0.0)  # (prompt, completion) USD / 1M tokens

    def complete(self, messages: list[ChatMessage], temperature: float = 0.2) -> LLMResponse:
        start = time.monotonic()
        if not self.config.api_key:
            return LLMResponse(text="", provider=self.name, model=self.config.model,
                               ok=False, error="API key not configured")
        payload = {
            "model": self.config.model,
            "messages": [{"role": m.role, "content": m.content} for m in messages],
            "temperature": temperature,
        }
        headers = {"Authorization": f"Bearer {self.config.api_key}"}
        last_error = ""
        for attempt in range(self.config.max_retries + 1):
            try:
                resp = httpx.post(f"{self.config.base_url}/chat/completions", json=payload,
                                  headers=headers, timeout=self.config.timeout_seconds)
            except httpx.HTTPError as exc:
                last_error = f"Request failed: {exc}"
                continue
            if resp.status_code == 429:
                retry_after = float(resp.headers.get("Retry-After", 2 ** attempt))
                time.sleep(min(retry_after, 15))
                last_error = "rate limited (429)"
                continue
            if resp.status_code >= 400:
                return LLMResponse(text="", provider=self.name, model=self.config.model,
                                   ok=False, error=f"Provider returned {resp.status_code}: {resp.text[:300]}",
                                   latency_ms=int((time.monotonic() - start) * 1000))
            data = resp.json()
            usage = data.get("usage", {}) or {}
            return LLMResponse(
                text=(data.get("choices") or [{}])[0].get("message", {}).get("content", ""),
                provider=self.name, model=self.config.model,
                prompt_tokens=usage.get("prompt_tokens", 0),
                completion_tokens=usage.get("completion_tokens", 0),
                latency_ms=int((time.monotonic() - start) * 1000),
            )
        return LLMResponse(text="", provider=self.name, model=self.config.model,
                           ok=False, error=last_error,
                           latency_ms=int((time.monotonic() - start) * 1000))

    def health_check(self) -> bool:
        return bool(self.config.api_key)

    def estimate_cost_usd(self, prompt_tokens: int, completion_tokens: int) -> float:
        p, c = self.pricing_per_mtok
        return round((prompt_tokens * p + completion_tokens * c) / 1_000_000, 6)


class OpenAIProvider(OpenAICompatibleProvider):
    name = "openai"
    pricing_per_mtok = (0.15, 0.60)  # gpt-4o-mini class pricing


class GroqProvider(OpenAICompatibleProvider):
    name = "groq"


class MistralProvider(OpenAICompatibleProvider):
    name = "mistral"
