"""Google Gemini adapter (generativelanguage REST API)."""
from __future__ import annotations

import time

import httpx

from app.ai.providers.base import ChatMessage, LLMProvider, LLMResponse


class GeminiProvider(LLMProvider):
    name = "gemini"
    pricing_per_mtok = (0.10, 0.40)  # Flash-class pricing

    def complete(self, messages: list[ChatMessage], temperature: float = 0.2) -> LLMResponse:
        start = time.monotonic()
        if not self.config.api_key:
            return LLMResponse(text="", provider=self.name, model=self.config.model,
                               ok=False, error="API key not configured")
        system_parts = [m.content for m in messages if m.role == "system"]
        contents = [
            {"role": "user" if m.role != "assistant" else "model", "parts": [{"text": m.content}]}
            for m in messages if m.role != "system"
        ]
        payload: dict = {"contents": contents, "generationConfig": {"temperature": temperature}}
        if system_parts:
            payload["systemInstruction"] = {"parts": [{"text": "\n\n".join(system_parts)}]}
        url = (f"{self.config.base_url or 'https://generativelanguage.googleapis.com/v1beta'}"
               f"/models/{self.config.model}:generateContent")
        try:
            resp = httpx.post(url, json=payload,
                              headers={"x-goog-api-key": self.config.api_key},
                              timeout=self.config.timeout_seconds)
        except httpx.HTTPError as exc:
            return LLMResponse(text="", provider=self.name, model=self.config.model,
                               ok=False, error=f"Request failed: {exc}",
                               latency_ms=int((time.monotonic() - start) * 1000))
        if resp.status_code == 429:
            return LLMResponse(text="", provider=self.name, model=self.config.model,
                               ok=False, error="rate limited (429)",
                               latency_ms=int((time.monotonic() - start) * 1000))
        if resp.status_code >= 400:
            return LLMResponse(text="", provider=self.name, model=self.config.model,
                               ok=False, error=f"Gemini returned {resp.status_code}: {resp.text[:300]}",
                               latency_ms=int((time.monotonic() - start) * 1000))
        data = resp.json()
        text = ""
        for cand in data.get("candidates", []):
            for part in cand.get("content", {}).get("parts", []):
                text += part.get("text", "")
        usage = data.get("usageMetadata", {})
        return LLMResponse(
            text=text, provider=self.name, model=self.config.model,
            prompt_tokens=usage.get("promptTokenCount", 0),
            completion_tokens=usage.get("candidatesTokenCount", 0),
            latency_ms=int((time.monotonic() - start) * 1000),
        )

    def health_check(self) -> bool:
        return bool(self.config.api_key)

    def estimate_cost_usd(self, prompt_tokens: int, completion_tokens: int) -> float:
        p, c = self.pricing_per_mtok
        return round((prompt_tokens * p + completion_tokens * c) / 1_000_000, 6)
