# System Architecture

## High-level layout

```text
+--------------------------+        +-----------------------------------+
| Frontend (React + Vite)  |  /api  | Backend (FastAPI)                 |
| Dashboard, explorer,     | ------>|  api/v1 routers                   |
| graph, assistant, impact |  proxy |  services (indexing)              |
+--------------------------+        |  scanner -> parser -> graph       |
                                    |  ai/ (providers, router, context) |
                                    |  workers/ (ThreadPool queue)      |
                                    +------+-------------+--------------+
                                           |             |
                                    SQLite/PostgreSQL   GitHub API (tarball)
```

## Repository ingestion pipeline

```text
POST /repositories (URL)
  -> URL validation (SSRF-safe, github.com/gist hosts only)
  -> Repository row created (status=queued), IndexingJob enqueued
  -> Worker thread:
       1. fetch   : metadata from GitHub API; source tarball from codeload
                    (streamed, hard byte limit, no redirects followed)
       2. scan    : filter files (junk dirs, binaries, secrets, size/count caps),
                    classify language, layer, test/config flags
       3. parse   : Python AST for .py; Tree-sitter for js/ts/tsx/go/rust/java...
                    extract symbols, imports, endpoints, ORM models
       4. graph   : file-level dependency edges from resolved imports;
                    frontend->backend flow inference from HTTP calls
       5. complete: version marked ready, progress 100
```

Every stage writes progress to the `IndexingJob` row; the frontend polls
`GET /repositories/{id}/status`. Jobs are idempotent per repository version and failures
record `error_message` instead of corrupting state.

## Key modules (backend/app)

| Module        | Responsibility                                                            |
|---------------|---------------------------------------------------------------------------|
| `api/v1/`     | HTTP routers: auth, repositories, intelligence, assistant. Thin — validation + orchestration only |
| `services/`   | `indexing_service.py`: pipeline orchestration                              |
| `scanner/`    | URL validation, GitHub metadata/tarball client, file filtering rules       |
| `parser/`     | `pipeline.py` dispatches by language; `tree_sitter_parser.py`, `python_parser.py` |
| `graph/`      | Dependency edges, impact traversal, frontend->backend flow inference       |
| `ai/`         | Provider abstraction, model router, context builder, prompts, assistant    |
| `workers/`    | ThreadPoolExecutor-based job queue (Docker/Celery upgrade path)            |
| `db/`, `models/` | Session management, SQLAlchemy models                                   |

## Design decisions and trade-offs

**Tarball over git clone (for now).** Downloading `codeload.github.com/{o}/{r}/tar.gz/{ref}` needs
no git binary, no object store, and streams with a hard size cap. Shallow clone via subprocess is
planned for Phase 5 diff analysis where commit history is needed.

**ThreadPoolExecutor queue instead of Celery/Redis.** For a single-node, single-user tool this
removes two moving parts with no functional loss. The `submit(callable)` seam in
`app/workers/queue.py` is the only thing to swap when scaling out.

**Deterministic-first.** All facts (symbols, endpoints, models, dependencies) come from parsers.
The LLM is only invoked for explanation, on top of retrieved evidence. This is why the product
works with zero providers configured.

**Derived data scoped to a `RepositoryVersion`.** Files, symbols, dependencies, endpoints and
models all hang off a version row, so re-analysis creates a new version and old data stays
queryable until cleanup. Cascade deletes guarantee no orphans.

**Evidence tagging.** Graph edges carry `evidence: static | inferred`. The UI renders them
differently so users can tell import-verified relationships from heuristic ones (HTTP-call
matching). Nothing inferred is ever presented as fact.

## Frontend architecture

- `src/api/` — typed fetch wrapper (401 triggers logout) + endpoint modules; the only place
  that knows about HTTP.
- `src/stores/` — Zustand with `persist` for auth tokens only; server state lives in
  TanStack Query.
- `src/features/` — one module per screen; nested routes under `/repos/:repoId` map 1:1 to tabs.
- Vite dev server proxies `/api` to the backend; in production nginx serves the SPA and
  proxies `/api/` to the backend container (`frontend/nginx.conf`).

## Scaling path (documented, not built)

- Swap worker queue for Celery + Redis (seam exists).
- Enable Qdrant for semantic retrieval (provider interface exists, see AI_ARCHITECTURE.md).
- Postgres in Compose already; add Alembic migrations before first multi-user deploy.
- Add per-user rate limiting (slowapi) at the router level.
