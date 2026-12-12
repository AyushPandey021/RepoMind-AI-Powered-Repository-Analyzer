# Development Roadmap

Status: **Phase 1-4 shipped** (deterministic core + multi-provider assistant), Phase 5
partially shipped (impact analysis, docs engine), Phase 6 partially shipped (Docker, CI).
Vector search and git-diff features are the main outstanding work.

## Phase 1 — Foundation ✅

- [x] FastAPI backend, React+Vite frontend, project structure
- [x] JWT auth (register/login/refresh/me), bcrypt hashing
- [x] GitHub URL validation (SSRF-safe), metadata fetch, tarball ingestion
- [x] File scanner with exclusion rules and resource limits
- [x] Repository CRUD, background indexing with live progress
- [x] Dashboard, add-repo, progress UI

## Phase 2 — Code Intelligence ✅

- [x] Tree-sitter parsing (js/ts/tsx/jsx, go, rust, java, ...) + Python AST
- [x] Symbols (functions/classes/methods), imports, endpoints (FastAPI/Flask/Express),
      ORM models (SQLAlchemy/Django)
- [x] File dependency graph + frontend→backend flow inference
- [x] Architecture explorer (React Flow) with evidence-based edge styling
- [x] File explorer, code intelligence explorer, stats

## Phase 3 — Search ✅ / ⏳

- [x] Exact keyword search over file contents
- [x] Symbol search with kind/type filters
- [x] Combined hybrid search endpoint
- [ ] Embedding generation (Ollama embeddings, provider interface ready)
- [ ] Qdrant integration + semantic search (deferred; docker profile stub exists)
- [ ] Incremental indexing on re-analysis (version model ready; per-file diff pending)

## Phase 4 — AI Integration ✅

- [x] Common provider interface with timeout/retry/health checks
- [x] Ollama (local), Gemini, OpenAI, Groq, Mistral adapters (cloud ones mock-tested)
- [x] Model router with task policy + fallback
- [x] Retrieval-grounded assistant with context builder (budget, dedup)
- [x] Citation validation against the index (dropped_citations)
- [x] Graceful degradation when no provider is available

## Phase 5 — Advanced Intelligence (partial)

- [x] Change impact analysis (direct/indirect dependents, dependencies, tests, endpoints)
      with optional AI narration (`?explain=true`, IMPACT_SYSTEM_PROMPT)
- [x] Test-file discovery and test-to-source mapping
- [x] Coverage-gap detection ranked by dependent count
- [x] Test-scenario recommendations (static evidence + LLM, graceful degradation)
- [x] Documentation generator (overview/architecture/API/database/testing/onboarding,
      deterministic from the index)
- [ ] Git diff processing (shallow-clone integration)
- [ ] Regression test recommendation ranking
- [ ] Evaluation framework with known-answer benchmark

## Phase 6 — Production Readiness (partial)

- [x] Docker + Compose (postgres, backend, frontend; ollama/qdrant profiles)
- [x] GitHub Actions CI (ruff, pytest, frontend build + tests)
- [x] Structured docs set
- [ ] Alembic migrations (mandatory before Postgres deploy)
- [ ] Rate limiting (slowapi wiring)
- [ ] Content-based secret scanning (regex pass over stored files)
- [ ] Usage/cost analytics dashboard
- [ ] GitHub webhooks + commit/PR analysis
- [ ] Streaming AI responses (SSE)
