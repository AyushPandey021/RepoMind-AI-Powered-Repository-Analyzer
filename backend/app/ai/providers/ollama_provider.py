"""Ollama adapter (local models, private by default)."""
from __future__ import annotations

import time

import httpx

from app.ai.providers.base import ChatMessage, LLMProvider, LLMResponse


class OllamaProvider(LLMProvider):
    name = "ollama"

    def complete(self, messages: list[ChatMessage], temperature: float = 0.2) -> LLMResponse:
        start = time.monotonic()
        payload = {
            "model": self.config.model,
            "messages": [{"role": m.role, "content": m.content} for m in messages],
            "stream": False,
            "options": {"temperature": temperature},
        }
        try:
            resp = httpx.post(f"{self.config.base_url}/api/chat", json=payload,
                              timeout=self.config.timeout_seconds)
            resp.raise_for_status()
            data = resp.json()
        except httpx.HTTPError as exc:
            return LLMResponse(text="", provider=self.name, model=self.config.model,
                               ok=False, error=f"Ollama unreachable: {exc}",
                               latency_ms=int((time.monotonic() - start) * 1000))
        return LLMResponse(
            text=data.get("message", {}).get("content", ""),
            provider=self.name, model=self.config.model,
            prompt_tokens=data.get("prompt_eval_count", 0),
            completion_tokens=data.get("eval_count", 0),
            latency_ms=int((time.monotonic() - start) * 1000),
        )

    def health_check(self) -> bool:
        try:
            resp = httpx.get(f"{self.config.base_url}/api/tags", timeout=5)
            return resp.status_code == 200
        except httpx.HTTPError:
            return False

    def stream(self, messages: list[ChatMessage], temperature: float = 0.2):
        payload = {
            "model": self.config.model,
            "messages": [{"role": m.role, "content": m.content} for m in messages],
            "stream": True,
            "options": {"temperature": temperature},
        }
        with httpx.stream("POST", f"{self.config.base_url}/api/chat", json=payload,
                          timeout=self.config.timeout_seconds) as resp:
            resp.raise_for_status()
            for line in resp.iter_lines():
                if line.strip():
                    import json

                    data = json.loads(line)
                    if not data.get("done"):
                        content = data.get("message", {}).get("content", "")
                        if content:
                            yield content
