"""File filtering rules for repository ingestion.

Excludes build artifacts, vendored code, binaries, secrets and environment
files before anything is stored or parsed.
"""
import re
from pathlib import PurePosixPath

EXCLUDED_DIRECTORIES = {
    ".git",
    ".github",
    ".hg",
    ".svn",
    "node_modules",
    "dist",
    "build",
    "out",
    "coverage",
    "__pycache__",
    ".pytest_cache",
    ".mypy_cache",
    ".ruff_cache",
    ".venv",
    "venv",
    "env",
    ".idea",
    ".vscode",
    "vendor",
    "target",
    ".next",
    ".nuxt",
    ".cache",
    ".parcel-cache",
    "bower_components",
    "eggs",
    ".tox",
    ".terraform",
}

EXCLUDED_FILE_SUFFIXES = {
    # binaries / archives / media
    ".png", ".jpg", ".jpeg", ".gif", ".ico", ".webp", ".bmp", ".tiff", ".svgz",
    ".pdf", ".zip", ".tar", ".gz", ".bz2", ".7z", ".rar", ".jar", ".war",
    ".class", ".pyc", ".pyo", ".pyd", ".so", ".dll", ".exe", ".dylib", ".o",
    ".a", ".lib", ".bin", ".dat", ".db", ".sqlite", ".sqlite3", ".wasm",
    ".mp3", ".mp4", ".avi", ".mov", ".wav", ".flac", ".woff", ".woff2", ".ttf",
    ".eot", ".otf", ".map", ".min.js", ".min.css", ".lock", ".DS_Store",
}

# Secret / credential files must never leave the workspace into the DB.
SECRET_FILE_PATTERNS = re.compile(
    r"(^|/|\.)(env($|\.)|credentials|secrets?|\.npmrc|\.pypirc|id_rsa|id_dsa|id_ed25519"
    r"|\.pem$|\.key$|\.p12$|\.pfx$|\.jks$|\.htpasswd)",
    re.IGNORECASE,
)

LANGUAGE_BY_SUFFIX = {
    ".py": "python", ".js": "javascript", ".jsx": "javascript", ".mjs": "javascript",
    ".cjs": "javascript", ".ts": "typescript", ".tsx": "typescript", ".mts": "typescript",
    ".cts": "typescript", ".java": "java", ".go": "go", ".rs": "rust", ".rb": "ruby",
    ".php": "php", ".cs": "csharp", ".c": "c", ".h": "c", ".cpp": "cpp", ".cc": "cpp",
    ".hpp": "cpp", ".kt": "kotlin", ".swift": "swift", ".scala": "scala", ".sh": "bash",
    ".sql": "sql", ".html": "html", ".css": "css", ".scss": "scss", ".vue": "vue",
    ".json": "json", ".yaml": "yaml", ".yml": "yaml", ".toml": "toml", ".md": "markdown",
}

CONFIG_FILENAMES = {
    "package.json", "tsconfig.json", "pyproject.toml", "requirements.txt", "setup.py",
    "setup.cfg", "Pipfile", "poetry.lock", "Cargo.toml", "go.mod", "pom.xml",
    "build.gradle", "Makefile", "Dockerfile", "docker-compose.yml", "docker-compose.yaml",
    ".eslintrc", ".eslintrc.js", ".eslintrc.json", "vite.config.ts", "vite.config.js",
    "webpack.config.js", "next.config.js", "next.config.mjs", "alembic.ini", ".flake8",
}

TEST_DIR_MARKERS = {"tests", "test", "__tests__", "spec", "e2e"}
TEST_FILE_PATTERNS = re.compile(
    r"(^|/)(test_|.*_test\.py$|.*\.test\.[jt]sx?$|.*\.spec\.[jt]sx?$|.*_test\.go$)"
)


class FilterResult:
    __slots__ = ("include", "reason")

    def __init__(self, include: bool, reason: str = "") -> None:
        self.include = include
        self.reason = reason


def should_exclude_path(path: str) -> FilterResult:
    """Decide whether a repo-relative POSIX path should be excluded from indexing."""
    p = PurePosixPath(path)
    parts = p.parts
    for part in parts[:-1]:
        if part in EXCLUDED_DIRECTORIES:
            return FilterResult(False, f"excluded directory: {part}")
    name = p.name
    if name in EXCLUDED_FILE_SUFFIXES:
        return FilterResult(False, "excluded file")
    if name.startswith(".env"):
        return FilterResult(False, "environment file")
    lowered = path.lower()
    for suffix in EXCLUDED_FILE_SUFFIXES:
        if lowered.endswith(suffix):
            return FilterResult(False, f"excluded suffix: {suffix}")
    if name.lower().endswith((".pem", ".key", ".p12", ".pfx", ".jks")):
        return FilterResult(False, "key material file")
    if SECRET_FILE_PATTERNS.search(name):
        return FilterResult(False, "potential secret/credential file")
    return FilterResult(True)


def detect_language(path: str) -> str:
    lowered = path.lower()
    for suffix, lang in LANGUAGE_BY_SUFFIX.items():
        if lowered.endswith(suffix):
            return lang
    return ""


def is_config_file(path: str) -> bool:
    return PurePosixPath(path).name in CONFIG_FILENAMES


def is_test_file(path: str) -> bool:
    parts = PurePosixPath(path).parts
    if any(part.lower() in TEST_DIR_MARKERS for part in parts[:-1]):
        return True
    return bool(TEST_FILE_PATTERNS.search(path))


def detect_layer(path: str, has_backend_markers: bool = False) -> str:
    """Coarse frontend/backend/other classification used by the architecture view."""
    parts = [part.lower() for part in PurePosixPath(path).parts]
    if any(m in parts for m in ("src/client", "client", "frontend", "web", "ui", "components", "pages", "views")):
        return "frontend"
    if any(m in parts for m in ("src/server", "server", "backend", "api", "routes", "controllers", "models")):
        return "backend"
    if detect_language(path) in ("javascript", "typescript") and not has_backend_markers:
        return "frontend"
    if detect_language(path) == "python":
        return "backend"
    return "other"


# Framework fingerprints: config filename -> framework name.
FRAMEWORK_FINGERPRINTS = {
    "next.config.js": "Next.js", "next.config.mjs": "Next.js", "next.config.ts": "Next.js",
    "nuxt.config.ts": "Nuxt", "vue.config.js": "Vue", "angular.json": "Angular",
    "svelte.config.js": "Svelte", "manage.py": "Django", "settings.py": "Django",
    "fastapi": "FastAPI",  # handled via content scan, key here for documentation
}

CONTENT_FRAMEWORK_RULES = [
    (".py", "from fastapi", "FastAPI"),
    (".py", "from flask", "Flask"),
    (".py", "import flask", "Flask"),
    (".py", "from django", "Django"),
    (".py", "import sqlalchemy", "SQLAlchemy"),
    (".py", "from sqlalchemy", "SQLAlchemy"),
    (".py", "from celery", "Celery"),
    (".js", "from 'express'", "Express"),
    (".js", 'from "express"', "Express"),
    (".ts", "from 'express'", "Express"),
    (".ts", 'from "express"', "Express"),
    (".js", "from 'react'", "React"),
    (".js", 'from "react"', "React"),
    (".ts", "from 'react'", "React"),
    (".ts", 'from "react"', "React"),
    (".tsx", "from 'react'", "React"),
    (".tsx", 'from "react"', "React"),
    (".go", "gin-gonic/gin", "Gin"),
    (".rs", "actix_web", "Actix"),
]
