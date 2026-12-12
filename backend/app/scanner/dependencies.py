"""Deterministic dependency extraction from package manifests.

Never contacts the network and never guesses: only versions explicitly
declared in the repository's manifest files are reported.
"""
from __future__ import annotations

import json
import re
from typing import Any

MAX_DEPS = 400  # bound so a pathological manifest cannot flood the DB


def _from_package_json(content: str) -> dict[str, str]:
    try:
        data = json.loads(content)
    except (ValueError, TypeError):
        return {}
    deps: dict[str, str] = {}
    for section in ("dependencies", "devDependencies"):
        for name, version in (data.get(section) or {}).items():
            if isinstance(name, str) and isinstance(version, str):
                deps.setdefault(str(name), str(version))
    return deps


def _from_requirements(content: str) -> dict[str, str]:
    deps: dict[str, str] = {}
    for line in content.splitlines():
        line = line.split("#", 1)[0].strip()
        if not line or line.startswith(("-", ".")):
            continue
        match = re.match(r"^([A-Za-z0-9_.\[\]-]+)\s*([=<>!~]+)\s*([^;,\s]+)", line)
        if match:
            deps[match.group(1).strip()] = match.group(3).strip()
        elif re.match(r"^[A-Za-z0-9_.\[\]-]+$", line):
            deps.setdefault(line, "")
    return deps


def _from_pyproject(content: str) -> dict[str, str]:
    deps: dict[str, str] = {}
    # [project] dependencies = ["name>=1.2", ...] (string list only)
    in_deps = False
    for line in content.splitlines():
        stripped = line.strip()
        if stripped.startswith("dependencies") and "=" in stripped:
            in_deps = "[" in stripped
            continue
        if in_deps:
            if stripped.startswith("]"):
                in_deps = False
                continue
            for m in re.finditer(r'"([^"]+)"', stripped):
                spec = m.group(1)
                name_ver = re.match(r"^([A-Za-z0-9_.\[\]-]+)\s*([=<>!~]+)\s*(.+)$", spec)
                if name_ver:
                    deps[name_ver.group(1)] = name_ver.group(3).strip()
                else:
                    deps.setdefault(spec.split("[")[0].strip(), "")
    return deps


def _from_go_mod(content: str) -> dict[str, str]:
    deps: dict[str, str] = {}
    for m in re.finditer(r"^\s*(?:require\s+)?([\w./-]+\.[\w./-]+)\s+(v[\w.\-+]+)", content, re.M):
        deps[m.group(1)] = m.group(2)
    return deps


def _from_cargo_toml(content: str) -> dict[str, str]:
    deps: dict[str, str] = {}
    in_section = False
    for line in content.splitlines():
        stripped = line.strip()
        if stripped.startswith("["):
            in_sections = stripped in ("[dependencies]", "[dev-dependencies]")
            in_section = in_sections
            continue
        if not in_section or "=" not in stripped or stripped.startswith("#"):
            continue
        name, _, rest = stripped.partition("=")
        name = name.strip().strip('"')
        ver = rest.strip().strip('"').split("{")[0].strip().strip('"')
        if name:
            deps[name] = ver if ver else ""
    return deps


_MANIFEST_PARSERS = {
    "package.json": _from_package_json,
    "requirements.txt": _from_requirements,
    "pyproject.toml": _from_pyproject,
    "go.mod": _from_go_mod,
    "Cargo.toml": _from_cargo_toml,
}


def extract_dependencies(files: list[dict[str, Any]]) -> dict[str, dict[str, str]]:
    """Extract declared dependencies from manifest files.

    Returns {manifest_path: {name: version}} for every recognized manifest.
    """
    out: dict[str, dict[str, str]] = {}
    for f in files:
        parser = _MANIFEST_PARSERS.get(f["path"])
        if parser is None:
            continue
        deps = parser(f.get("content") or "")
        if deps:
            out[f["path"]] = dict(sorted(deps.items())[:MAX_DEPS])
    return out


# Deterministic test-framework detection from manifest/config content.
TEST_FRAMEWORK_RULES: list[tuple[str, str, str]] = [
    ("package.json", '"jest"', "Jest"),
    ("package.json", '"vitest"', "Vitest"),
    ("package.json", '"mocha"', "Mocha"),
    ("package.json", '"@playwright/test"', "Playwright"),
    ("package.json", '"cypress"', "Cypress"),
    ("pyproject.toml", "pytest", "Pytest"),
    ("requirements.txt", "pytest", "Pytest"),
    ("Cargo.toml", "[dev-dependencies]", "Cargo test"),
    ("go.mod", "testing", "Go test"),
    ("playwright.config.ts", "", "Playwright"),
    ("playwright.config.js", "", "Playwright"),
    ("vitest.config.ts", "", "Vitest"),
    ("vitest.config.js", "", "Vitest"),
    ("jest.config.js", "", "Jest"),
    ("jest.config.ts", "", "Jest"),
    ("pytest.ini", "", "Pytest"),
    ("conftest.py", "", "Pytest"),
    ("karma.conf.js", "", "Karma"),
]


def detect_test_frameworks(files: list[dict[str, Any]]) -> list[str]:
    """Frameworks evidenced by manifest entries or config files (no guessing)."""
    found: list[str] = []
    for f in files:
        for path_suffix, needle, label in TEST_FRAMEWORK_RULES:
            if label in found:
                continue
            if f["path"] == path_suffix or f["path"].endswith("/" + path_suffix):
                if not needle or needle in (f.get("content") or ""):
                    found.append(label)
    return found
