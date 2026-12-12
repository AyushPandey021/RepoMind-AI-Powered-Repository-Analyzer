# RepoMind

AI-powered codebase intelligence platform: index a public GitHub repository, statically analyze
its code, explore its architecture and dependency graph, and ask grounded questions about it.

## What it does

- **Repository ingestion** — paste a public GitHub URL; RepoMind validates it, downloads the
  source tarball, and indexes it through a background job pipeline with live progress.
- **Code intelligence** — Tree-sitter / Python-AST extraction of functions, classes, imports,
  API endpoints (FastAPI, Flask, Express) and ORM models (SQLAlchemy, Django). No LLM involved
  in fact extraction.
- **Architecture explorer** — interactive dependency graph (React Flow). Solid edges are static
  import evidence; dashed edges are inferred (e.g. frontend HTTP calls to backend endpoints).
- **Hybrid search** — exact keyword search over file contents plus symbol search. Vector search
  is an extension point (see `docs/AI_ARCHITECTURE.md`).
- **AI assistant** — retrieval-grounded Q&A over the indexed repository. Citations are validated
  against the index; unverified references are dropped, never shown.
- **Change impact analysis** — direct/indirect dependents, dependencies, related tests from the
  static import graph, with optional AI narration on top of the static evidence.
- **Test intelligence** — test discovery, test-to-source mapping, coverage gaps ranked by
  dependent count, and AI test-scenario recommendations grounded in existing conventions.
- **Documentation generator** — deterministic overview, architecture, API, database, testing
  and onboarding sections built from the index; every statement traces to indexed facts.
- **Graceful degradation** — every deterministic feature (scanner, parser, graph, search) works
  with zero AI providers configured.

## Stack

| Layer     | Technology                                                             |
|-----------|------------------------------------------------------------------------|
| Backend   | Python 3.12, FastAPI, SQLAlchemy 2, Pydantic v2, SQLite/PostgreSQL     |
| Parsing   | Tree-sitter (`tree_sitter_language_pack`), Python `ast`                |
| Frontend  | React 18, TypeScript, Vite, Tailwind CSS, TanStack Query, React Flow   |
| AI        | Provider abstraction: Ollama (local), Gemini, OpenAI, Groq, Mistral    |
| Tests     | pytest + respx (backend, 77 tests), Vitest + Testing Library (frontend)|
| Ops       | Docker Compose, GitHub Actions CI                                      |

## Quick start (local, no Docker)

Prerequisites: Python 3.11+, Node 20+.

```bash
# Backend
cd backend
pip install -e ".[dev]"
python -m uvicorn app.main:app --port 8000

# Frontend (second terminal)
cd frontend
npm install
npm run dev          # http://localhost:5173, /api proxied to :8000
```

Open http://localhost:5173, register an account, paste a public GitHub URL
(e.g. `https://github.com/octocat/Hello-World`) and click Analyze.

### With Docker

```bash
cp .env.example .env   # fill in keys as needed
docker compose up -d   # frontend :5173, backend :8000, postgres
```

Optional profiles:

```bash
docker compose --profile local-ai up -d        # + Ollama
docker compose --profile vector-search up -d   # + Qdrant
```

### AI providers

Out of the box nothing is configured and the assistant reports that cleanly while all static
features keep working. To enable:

- **Ollama (local)**: install [Ollama](https://ollama.com), pull a model
  (`ollama pull qwen2.5-coder:7b`), set `OLLAMA_BASE_URL`. Code never leaves the machine.
- **Cloud providers**: set the relevant `*_API_KEY` env var **and** `CLOUD_AI_ENABLED=true`.
  Cloud providers are never used unless explicitly enabled.

Configuration reference: [.env.example](.env.example).

## Development

```bash
# Backend tests + lint
cd backend
python -m pytest tests/ -q     # 77 tests
python -m ruff check app tests

# Frontend build, tests, lint
cd frontend
npm run build
npm test
npm run lint
```

CI (`.github/workflows/ci.yml`) runs backend lint + tests and frontend build + tests on every
push and pull request.

## Documentation

- [ARCHITECTURE.md](docs/ARCHITECTURE.md) — system design and data flow
- [DATABASE_SCHEMA.md](docs/DATABASE_SCHEMA.md) — entities and relationships
- [API_DOCUMENTATION.md](docs/API_DOCUMENTATION.md) — endpoint reference
- [AI_ARCHITECTURE.md](docs/AI_ARCHITECTURE.md) — providers, routing, retrieval, guardrails
- [SECURITY.md](docs/SECURITY.md) — threat model and mitigations
- [DEVELOPMENT_ROADMAP.md](docs/DEVELOPMENT_ROADMAP.md) — phases and status
- [CHANGELOG.md](docs/CHANGELOG.md)

## Known limitations

- Vector/semantic search is not yet active (Qdrant integration deferred; exact + symbol search
  shipped, search-strategy interface in place).
- Alembic migrations not yet generated; SQLite bootstraps via `create_all`, PostgreSQL via
  Compose expects the same.
- Impact analysis is limited to statically identifiable imports; runtime/dynamic usage cannot
  be detected.
- Private repositories require a GitHub token with read access (`GITHUB_TOKEN`).
