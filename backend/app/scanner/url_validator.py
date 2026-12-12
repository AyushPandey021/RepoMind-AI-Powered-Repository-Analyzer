"""GitHub repository URL validation.

SSRF hardening: strict allowlist of github.com paths, no userinfo, no IP
literals, no non-http(s) schemes. Anything that is not exactly
github.com/{owner}/{repo} (optionally with /tree/{branch}) is rejected.
"""
import re
from dataclasses import dataclass
from urllib.parse import urlparse

ALLOWED_HOSTS = {"github.com", "www.github.com"}
_REPO_PATH_RE = re.compile(r"^[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+$")


class InvalidRepositoryUrl(ValueError):
    pass


@dataclass(frozen=True)
class ParsedRepoUrl:
    owner: str
    name: str
    branch: str | None
    url: str


def validate_github_url(raw_url: str) -> ParsedRepoUrl:
    if not raw_url or len(raw_url) > 500:
        raise InvalidRepositoryUrl("URL is empty or too long")
    candidate = raw_url.strip()
    if not candidate.startswith(("http://", "https://")):
        candidate = "https://" + candidate
    if any(ch in candidate for ch in (";", "..", " ", "\t", "\n", "@@")):
        raise InvalidRepositoryUrl("URL contains disallowed characters")

    parsed = urlparse(candidate)
    if parsed.scheme != "https":
        raise InvalidRepositoryUrl("Only https:// URLs are accepted")
    if parsed.hostname not in ALLOWED_HOSTS:
        raise InvalidRepositoryUrl(f"Host '{parsed.hostname}' is not an allowed repository host")
    if parsed.username or parsed.password:
        raise InvalidRepositoryUrl("URLs with embedded credentials are not allowed")
    # Reject IP-literal hostnames that could smuggle an internal address.
    if re.fullmatch(r"\d{1,3}(\.\d{1,3}){3}", parsed.hostname or ""):
        raise InvalidRepositoryUrl("IP addresses are not allowed")

    parts = [p for p in parsed.path.split("/") if p]
    if len(parts) < 2:
        raise InvalidRepositoryUrl("URL must point to a repository: github.com/{owner}/{repo}")
    owner, name = parts[0], parts[1]
    if not _REPO_PATH_RE.match(f"{owner}/{name}"):
        raise InvalidRepositoryUrl("Repository owner/name contain invalid characters")
    if name.endswith(".git"):
        name = name[:-4]

    branch: str | None = None
    if len(parts) >= 4 and parts[2] == "tree":
        branch = "/".join(parts[3:])
    elif len(parts) > 2 and parts[2] != "tree":
        raise InvalidRepositoryUrl(f"Unexpected URL path segment '{parts[2]}'")

    return ParsedRepoUrl(owner=owner, name=name, branch=branch, url=f"https://github.com/{owner}/{name}")
