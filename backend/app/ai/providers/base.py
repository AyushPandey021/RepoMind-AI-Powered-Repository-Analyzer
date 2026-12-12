"""Common LLM provider interface. Business logic depends only on this."""
from __future__ import annotations

import abc
from collections.abc import Iterator
from dataclasses import dataclass


@dataclass
class LLMResponse:
    text: str
    provider: str
    model: str
    prompt_tokens: int = 0
    completion_tokens: int = 0
    latency_ms: int = 0
    ok: bool = True
    error: str = ""


@dataclass
class ProviderConfig:
    api_key: str = ""
    base_url: str = ""
    model: str = ""
    timeout_seconds: int = 90
    max_retries: int = 2


@dataclass
class ChatMessage:
    role: str  # system | user | assistant
    content: str


class LLMProvider(abc.ABC):
    """All providers implement this; callers never import concrete adapters."""

    name: str = "base"

    def __init__(self, config: ProviderConfig) -> None:
        self.config = config

    @abc.abstractmethod
    def complete(self, messages: list[ChatMessage], temperature: float = 0.2) -> LLMResponse: ...

    @abc.abstractmethod
    def health_check(self) -> bool: ...

    def stream(self, messages: list[ChatMessage], temperature: float = 0.2) -> Iterator[str]:
        """Default: degrade to a single chunk. Providers with SSE override this."""
        resp = self.complete(messages, temperature)
        if resp.ok:
            yield resp.text
        else:
            raise RuntimeError(resp.error)

    @property
    def is_cloud(self) -> bool:
        return self.name != "ollama"

    def estimate_cost_usd(self, prompt_tokens: int, completion_tokens: int) -> float:
        """Override with real pricing; default 0 (local or unknown)."""
        return 0.0
