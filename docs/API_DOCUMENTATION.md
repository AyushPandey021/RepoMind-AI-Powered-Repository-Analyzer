# API Documentation

Base URL: `http://localhost:8000/api/v1`. All routes except `/auth/register` and `/auth/login`
require `Authorization: Bearer <access_token>`. Interactive docs: `/docs` (Swagger UI).

Errors are JSON: `{"detail": "..."}` with appropriate 4xx/5xx status.

## Auth (`/auth`)

| Method | Path       | Body / Notes                                   | Response |
|--------|------------|------------------------------------------------|----------|
| POST   | `/register`| `{email, password}` (password min 8 chars)     | 201 `{access_token, refresh_token, user}` |
| POST   | `/login`   | `{email, password}`                            | 200 same shape |
| POST   | `/refresh` | `{refresh_token}`                              | 200 new token pair |
| GET    | `/me`      | —                                              | 200 `{id, email, role}` |

## Repositories (`/repositories`)

| Method | Path                     | Notes                                                            | Response |
|--------|--------------------------|------------------------------------------------------------------|----------|
| POST   | ``                       | `{url}` — public GitHub URL. Starts async indexing               | 202 `RepositoryOut` (status `queued`) |
| GET    | ``                       | List repositories owned by the current user                      | 200 `[RepositoryOut]` |
| GET    | `/{repo_id}`             | Repository metadata                                              | 200 / 404 |
| DELETE | `/{repo_id}`             | Removes repo + all derived data (cascade)                        | 204 |
| POST   | `/{repo_id}/reanalyze`   | Enqueues a fresh analysis (new repository_version)               | 202 `RepositoryOut` |
| GET    | `/{repo_id}/status`      | `{id, status, stage, progress, error_message}` — poll while indexing | 200 |
| GET    | `/{repo_id}/tree`        | Flat file tree with language/layer/test/config flags             | 200 `[FileNode]` |
| GET    | `/{repo_id}/files/{file_id}` | Full file content + metadata                                 | 200 / 404 |

URL validation: only `github.com` / `gist.github.com` HTTPS URLs of the form
`github.com/{owner}/{repo}` (optionally with `/tree/{ref}`) are accepted; resolves redirects
server-side; rejects anything else (SSRF-safe). See SECURITY.md.

## Code intelligence (`/repos/{repo_id}`)

All routes verify the caller owns the repository and return 409 if indexing has not completed.

| Method | Path                        | Notes                                                        |
|--------|-----------------------------|--------------------------------------------------------------|
| GET    | `/symbols`                  | `?kind=function,class,...&q=` filtered symbol list with file paths and line ranges |
| GET    | `/endpoints`                | Detected HTTP endpoints (method, path, framework, file, line) |
| GET    | `/models`                   | Detected ORM models incl. column list                        |
| GET    | `/search?q=`                | Hybrid: symbol-name matches + file-path matches + file-content keyword hits |
| GET    | `/graph`                    | `{nodes, edges, truncated, flow_frontend_backend}`; edges carry `evidence: static\|inferred` |
| GET    | `/impact/{file_path}`       | `{direct_dependents, indirect_dependents, direct_dependencies, related_tests, endpoints_in_file}`; optional `?explain=true` adds `ai_explanation` (LLM narration, graceful degradation) |
| GET    | `/stats`                    | Aggregate counts + per-layer file histogram                  |

## Test intelligence and docs (`/repos/{repo_id}`)

| Method | Path                          | Notes                                                        |
|--------|-------------------------------|--------------------------------------------------------------|
| GET    | `/tests`                      | `{test_files[{path, exercises[]}], total, coverage_gaps[{path, dependents}]}` — deterministic, from the import graph |
| GET    | `/tests/recommendations`      | `?file_path=`. AI test scenarios grounded in the file's code and existing test conventions; degrades with `uncertainty_note` when no provider is available |
| GET    | `/docs`                       | `{sections[{title, markdown}]}` — deterministic documentation generator (overview, architecture, API, database, testing, onboarding) |

## Assistant (`/repos/{repo_id}/assistant`)

| Method | Path                 | Notes                                                        |
|--------|----------------------|--------------------------------------------------------------|
| POST   | `/query`             | `{question, session_id?}`. Returns `{answer, citations[], dropped_citations[], provider, model, uncertainty_note, latency_ms, context_files}`. Citations are validated against the index; any reference the retriever cannot confirm is moved to `dropped_citations` instead of being shown. When no provider is reachable the response carries an explanatory `uncertainty_note` and an empty answer — static features are unaffected. |
| GET    | `/providers/status`  | `{provider_name: {configured, cloud, healthy}}` for all 5 providers |

## Conventions

- IDs are 32-char hex strings.
- Timestamps are ISO-8601 UTC.
- Source code is never returned in list endpoints, only via `/files/{file_id}` to an
  authenticated owner.
- Cloud AI is only used when the repository's `cloud_ai_allowed` flag and the server-side
  `CLOUD_AI_ENABLED` are both true.
