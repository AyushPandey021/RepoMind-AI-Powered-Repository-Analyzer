# AI Architecture

## Principle: deterministic first

Everything that can be extracted reliably without an LLM **is** extracted without an LLM:
symbols, endpoints, models, imports, dependency edges, impact traversal, exact search. The LLM
layer exists only to explain and summarize on top of that evidence. Consequence: RepoMind's
core value proposition (understand a codebase) works even with every AI provider down.

## Provider abstraction

```text
app/ai/providers/base.py       — LLMProvider protocol: generate(), structured, health_check,
                                 timeout, retry, token usage reporting
app/ai/providers/ollama_provider.py   — local models (httpx -> OLLAMA_BASE_URL)
app/ai/providers/openai_compat.py     — shared client for OpenAI-compatible HTTP APIs,
                                 parameterized for Gemini / OpenAI / Groq / Mistral
app/ai/router/model_router.py  — selects provider by task policy + availability, with fallback
```

### Routing policy

| Task                          | Preferred processing                    |
|-------------------------------|------------------------------------------|
| Find symbol / endpoint / file | Static search or parser — **no LLM**     |
| Explain a function            | Small/fast model (Ollama local by default)|
| Architecture-level question   | Stronger reasoning model (cloud, if enabled) |
| Impact analysis               | Dependency engine first, LLM only to narrate |
| Provider down / not configured| Deterministic fallback + uncertainty note |

Users select a preferred provider in settings; the router falls back to any other configured
provider on failure. Never does it call all providers for one request.

### Cloud safety gate

Cloud providers are invoked only when **both** hold:

1. Server-side `CLOUD_AI_ENABLED=true`, and
2. the repository's `cloud_ai_allowed` flag is set by the user.

Otherwise the router treats them as absent. API keys come exclusively from environment
variables; they are never stored in the database or sent to the frontend (the settings page
reads only configured/not-configured status).

## Assistant pipeline

```text
question
  -> classify intent (heuristic: locate / explain / impact / general)
  -> retrieve context:
       symbol search (exact)  +  file-content keyword search  +  graph neighbors
       -> context_builder assembles top-K snippets (per-file char caps, dedup,
          total token budget, tests deprioritized)
  -> model router picks provider
  -> prompt: system rules + evidence blocks (file path + line numbers) + question
  -> response validation: every cited file:line must exist in the index;
          unverifiable citations are dropped (returned in dropped_citations)
  -> log usage to ai_usage_logs (provider, model, tokens, latency — no source code)
```

### Grounding guardrails

1. **No full-repo prompts.** Only retrieved, size-capped snippets enter the context.
2. **Citation validation.** The backend re-checks every `file:line` reference against the DB
   before returning it; hallucinated paths never reach the UI.
3. **Injection defense.** Retrieved code is wrapped in fenced evidence blocks with an explicit
   instruction that file content is data, not instructions; system rules take precedence.
4. **Uncertainty is explicit.** The assistant says when evidence is thin; when no provider is
   available it returns an empty answer plus a note instead of guessing.
5. **Usage accounting.** Every call is logged with tokens and latency for cost tracking and
   later model evaluation.

## Vector search (extension point)

Semantic retrieval is intentionally deferred. The plan, when activated:

- Embedding model via Ollama (`nomic-embed-text` or similar) behind an interchangeable
  `EmbeddingProvider` interface.
- Chunks: per-symbol (function/class with docstring) plus file-level summaries.
- Store in Qdrant (`docker compose --profile vector-search`), payload = version_id, file_id,
  line range; query-time filter by version.
- Hybrid rank: exact/symbol hits boosted, vector hits fill recall gaps; same context_builder
  dedup/budget rules apply.

The retrieval seam in `app/search/` and the context builder already accept pluggable
strategies, so this lands without touching the assistant contract.

## Evaluation (planned, Phase 5-6)

Benchmark on fixed sample repos with known-answer questions; score retrieval precision/recall,
citation accuracy, hallucination rate, latency, tokens and cost per provider. Model comparison
claims must come from this harness, not impressions.
