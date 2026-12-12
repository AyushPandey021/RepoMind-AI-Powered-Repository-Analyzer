# Database Schema

Defined in `backend/app/models/models.py`. SQLite for local dev; PostgreSQL in Docker.
IDs are 32-char UUID hex strings. All child rows cascade-delete with their parent.

## Entity relationship diagram

```text
users 1───* repositories 1───* repository_versions 1───* repository_files
                                │                          │ 1
                                │                          │ *
                                │                     code_dependencies
                                │                      (file_id -> dependent_file_id)
                                │
                                ├──* code_symbols ──────> repository_files (file_id)
                                ├──* api_endpoints ─────> repository_files (file_id)
                                ├──* database_models ───> repository_files (file_id)
                                ├──* indexing_jobs
                                ├──* analysis_sessions 1───* analysis_results
                                └──* ai_usage_logs

users 1───* audit_logs
```

## Tables

### users
| Column        | Type         | Notes                          |
|---------------|--------------|--------------------------------|
| id            | String(32) PK| uuid4 hex                      |
| email         | String(255)  | unique, indexed                |
| password_hash | String(255)  | bcrypt via passlib             |
| role          | String(20)   | default `owner` (RBAC-ready)   |
| created_at    | DateTime(tz) |                                |

### repositories
| Column           | Type        | Notes                                     |
|------------------|-------------|-------------------------------------------|
| id               | String(32) PK |                                         |
| owner_id         | FK users.id, CASCADE, indexed |                         |
| github_url       | String(500) | validated at API boundary                 |
| repo_owner / repo_name | String(200) |                                      |
| default_branch   | String(200) | default `main`                            |
| display_name, description, primary_language | text                       |
| languages        | JSON        | `{ "Python": 12345, ... }` byte counts    |
| frameworks       | JSON        | detected from dependency/config files     |
| cloud_ai_allowed | Boolean     | user opt-in for cloud LLM processing      |
| **uq_user_repo** |             | UNIQUE(owner_id, repo_owner, repo_name)   |

### repository_versions
One snapshot per analysis. Re-analysis inserts a new row; old versions remain until deleted.

| Column        | Type         | Notes                              |
|---------------|--------------|------------------------------------|
| id            | String(32) PK|                                    |
| repository_id | FK, CASCADE, indexed |                            |
| commit_sha    | String(64)   | from GitHub API when available     |
| branch        | String(200)  |                                    |
| status        | Enum JobStatus | queued / fetching / scanning / parsing / graphing / ready / failed |
| file_count    | Integer      |                                    |
| error_message | Text         | populated on failure               |
| **ix_repo_version_status** | Index(repository_id, status) | active-version lookup |

### repository_files
| Column      | Type           | Notes                                  |
|-------------|----------------|----------------------------------------|
| id          | String(32) PK  |                                        |
| version_id  | FK, CASCADE, indexed |                                  |
| path        | String(1000)   | repo-relative, unique per version      |
| language    | String(50)     |                                        |
| layer       | String(20)     | frontend / backend / other             |
| is_test / is_config | Boolean | heuristics from path and content     |
| size_bytes  | Integer        |                                        |
| content     | Text           | source text (post secret-filter)       |

### code_symbols
| Column      | Type          | Notes                                    |
|-------------|---------------|------------------------------------------|
| id          | String(32) PK |                                          |
| version_id  | FK, CASCADE, indexed |                                   |
| file_id     | FK repository_files.id, CASCADE, indexed |                |
| name        | String(300), indexed |                                   |
| kind        | String(20)    | function / class / method / variable     |
| signature   | Text          | parsed signature line                    |
| parent_name | String(300)   | enclosing class/module                   |
| line_start / line_end | Integer | for editor navigation                |
| language    | String(50)    |                                          |

### code_dependencies
File-level import graph. `evidence` distinguishes parser-verified imports from inferred ones.

| Column             | Type          | Notes                          |
|--------------------|---------------|--------------------------------|
| id                 | String(32) PK |                                |
| version_id         | FK, CASCADE, indexed |                         |
| file_id            | FK repository_files.id, CASCADE, indexed (dependent) |
| depends_on_file_id | FK repository_files.id, CASCADE (dependency) | Nullable for unresolved imports |
| module_path        | String(1000)  | raw import specifier           |
| evidence           | Enum static / inferred |                       |

### api_endpoints
| Column      | Type          | Notes                              |
|-------------|---------------|------------------------------------|
| id          | String(32) PK |                                    |
| version_id  | FK, CASCADE, indexed |                             |
| file_id     | FK repository_files.id, CASCADE |                  |
| method      | String(10)    | GET/POST/...                       |
| path        | String(500)   | route pattern                      |
| framework   | String(50)    | fastapi / flask / express          |
| line_start  | Integer       |                                    |

### database_models
| Column      | Type          | Notes                          |
|-------------|---------------|--------------------------------|
| id          | String(32) PK |                                |
| version_id  | FK, CASCADE, indexed |                         |
| file_id     | FK repository_files.id, CASCADE |              |
| name        | String(300)   | class name                     |
| table_name  | String(300)   | `__tablename__` / `db.Table`   |
| orm         | String(50)    | sqlalchemy / django            |
| columns     | JSON          | `[{name, type}]`               |
| line_start  | Integer       |                                |

### indexing_jobs
| Column        | Type          | Notes                       |
|---------------|---------------|-----------------------------|
| id            | String(32) PK |                             |
| repository_id | FK, CASCADE, indexed |                      |
| status / stage| Enum          | mirrors JobStatus/JobStage  |
| progress      | Integer 0-100 | polled by the frontend      |
| error_message | Text          |                             |
| started_at / finished_at | DateTime(tz) |                  |

### analysis_sessions / analysis_results
One session per assistant conversation; results store each Q&A turn with the model used,
latency, and context files, enabling later evaluation of answer quality.

### ai_usage_logs
Per-call token usage and latency per provider/model. Powers usage analytics and cost
tracking; never contains source code.

### audit_logs
Security-relevant events (auth failures, permission denials). Append-only.

## Indexing and integrity notes

- Hot paths have indexes: `(version_id)` on all derived tables, `(repository_id, status)` on
  versions, `name` on symbols.
- The `uq_user_repo` unique constraint prevents duplicate ingestion of the same repo per user.
- Deleting a repository cascades through versions, files, symbols, dependencies, jobs, and
  sessions — no orphaned derived data.
- Data retention: derived data belongs to a version; cleanup of superseded versions is a
  documented Phase-6 task (currently superseded versions are kept for traceability).

## Migrations

SQLite bootstraps via `Base.metadata.create_all` at startup. Alembic is a declared dependency
gap tracked in DEVELOPMENT_ROADMAP.md; it becomes mandatory before the first PostgreSQL
deployment to real users.
