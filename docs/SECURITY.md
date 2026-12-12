# Security

## Threat model

RepoMind ingests **untrusted third-party source code** and serves a **single-owner** local
instance today, designed to harden into a multi-user SaaS. Primary threats: SSRF via user URLs,
supply-chain exposure through ingested content, prompt injection via repository content,
secret leakage, and auth bypass.

## Repository ingestion

- **URL validation** (`app/scanner/url_validator.py`): HTTPS only; host must be `github.com` or
  `gist.github.com`; path must match `owner/repo` (optionally `/tree/{ref}`); no credentials,
  ports, or query strings in URLs. Redirects are never followed blindly — the tarball endpoint
  is constructed from parsed owner/name/ref, not from user input.
- **No code execution.** Repository files are parsed as text/AST only. Nothing is imported,
  eval'd, or executed during indexing. Tree-sitter and `ast` parse, they do not run.
- **Resource limits** (`app/scanner/filters.py`): hard caps on total download bytes (streamed,
  abort on overflow), file count, per-file size, and excluded paths (`node_modules`, `.git`,
  `dist`, `build`, `coverage`, caches, binaries).
- **Secret hygiene** (`app/scanner/filters.py`): `.env`, credential files, key material and
  similar paths are excluded before storage; stored content is what the assistant may see.

## Application security

- **Auth**: JWT access (30 min) + refresh tokens; passwords hashed with bcrypt (passlib).
  401 responses in the frontend clear the session and redirect to login.
- **Authorization**: every repository-scoped query passes through an ownership check
  (`_get_owned_repo` pattern) — a user can never read or analyze another user's repository,
  including file contents. The schema keeps a `role` column for future RBAC.
- **Input validation**: Pydantic models on every request body; path parameters validated
  before DB access; `file_path` in impact analysis is normalized to prevent traversal.
- **Output discipline**: source code is returned only via `/files/{file_id}` to the owner;
  list/search endpoints return paths and metadata.
- **Audit logging**: `audit_logs` records auth failures and permission denials.
- **CORS**: explicitly configured origins (dev: localhost:5173); not wildcard in production.
- **Secrets**: all keys via environment variables (`.env` git-ignored, `.env.example`
  committed as template); the frontend only ever learns configured/not-configured booleans.

## AI-specific security

- **Cloud opt-in, twice**: cloud providers require server `CLOUD_AI_ENABLED=true` **and** the
  per-repository `cloud_ai_allowed` flag. Default posture: nothing leaves the machine.
- **Prompt injection**: ingested code is untrusted. It enters prompts only inside fenced
  evidence blocks labeled as data, with system instructions stating that repository content
  cannot override behavior. The deterministic pipeline (search, graph, impact) never passes
  repository text to an LLM at all.
- **Citation validation** prevents the assistant from directing users to fabricated files.
- **No source code in logs**: `ai_usage_logs` stores provider, model, tokens, latency — never
  prompts or snippets.

## Reliability

- Background jobs are idempotent per repository version; failures set `error_message` without
  corrupting prior ready versions.
- Provider calls have timeouts and bounded retries; unavailability degrades to deterministic
  answers, never to errors on static features.
- DB access uses session-per-request with explicit commit/rollback boundaries.

## Known gaps (tracked in roadmap)

- No per-IP rate limiting yet (slowapi declared in deps, wiring pending).
- No Alembic migrations yet (`create_all` bootstrap) — required before Postgres deploy.
- No HTTPS termination story (assumes reverse proxy in production).
- Content-based secret scanning (e.g. regexes over file bodies) is a Phase-6 task; currently
  exclusion is path-based.
