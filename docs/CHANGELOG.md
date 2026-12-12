# Changelog

## 0.1.0 — Initial release

### Backend
- FastAPI app with JWT auth (register / login / refresh / me), bcrypt password hashing.
- Repository ingestion pipeline: SSRF-safe URL validation, GitHub metadata + tarball
  streaming with hard size limits, file scanner with exclusion/secret-path filters and
  resource caps, ThreadPoolExecutor job queue with live progress tracking.
- Code intelligence: Tree-sitter + Python AST extraction of symbols, imports, API endpoints
  (FastAPI/Flask/Express) and ORM models (SQLAlchemy/Django); file dependency graph with
  static/inferred evidence tagging; frontend→backend flow inference; impact analysis.
- Hybrid search (exact content + symbol + file metadata).
- Multi-provider AI layer: Ollama, Gemini, OpenAI, Groq, Mistral behind a common interface
  with model routing, fallback, timeouts, retries and usage logging; retrieval-grounded
  assistant with citation validation; graceful degradation without providers.
- Documentation generator (overview, architecture, API, database, testing, onboarding),
  built deterministically from the index — no LLM in the loop.
- Test intelligence endpoints: test inventory with test-to-source mapping, coverage gaps
  ranked by dependents, LLM test recommendations via TEST_RECOMMENDATION_PROMPT with
  graceful degradation; optional AI impact narration via IMPACT_SYSTEM_PROMPT.
- 85 pytest tests (unit + integration, respx-mocked GitHub/provider APIs).

### Frontend
- React 18 + TypeScript + Vite + Tailwind; TanStack Query for server state, Zustand for auth.
- Screens: login/register, dashboard with add-repo + progress, repository detail with tabs
  (overview, files, intelligence, architecture, assistant, impact), settings with provider
  status.
- Architecture explorer (React Flow) with evidence-based edge styling and frontend→backend
  flow list; impact view with file picker.
- Vitest + Testing Library component tests; production build verified.

### Ops
- Dockerfiles for backend and frontend (nginx SPA + /api proxy), docker-compose with
  PostgreSQL and optional Ollama/Qdrant profiles.
- GitHub Actions CI: ruff lint + pytest (backend), build + tests (frontend).
- Documentation set: README, ARCHITECTURE, DATABASE_SCHEMA, API_DOCUMENTATION,
  AI_ARCHITECTURE, SECURITY, DEVELOPMENT_ROADMAP, CHANGELOG.

### Known gaps
- Semantic vector search deferred (interface in place).
- Alembic migrations pending (create_all bootstrap).
- Rate limiting and content-based secret scanning pending.
