"""GitHub metadata + tarball download. Only github.com/api.github.com are contacted."""
import tarfile
from typing import Any

import httpx

from app.core.config import settings

USER_AGENT = "RepoMind/0.1 (+https://github.com/repomind)"


def _headers() -> dict[str, str]:
    headers = {"Accept": "application/vnd.github+json", "User-Agent": USER_AGENT}
    if settings.github_token:
        headers["Authorization"] = f"Bearer {settings.github_token}"
    return headers


class GitHubError(RuntimeError):
    pass


class RateLimitError(GitHubError):
    pass


def fetch_repo_metadata(owner: str, name: str) -> dict[str, Any]:
    """Fetch public repository metadata from the GitHub API."""
    url = f"{settings.github_api_base}/repos/{owner}/{name}"
    try:
        resp = httpx.get(url, headers=_headers(), timeout=30, follow_redirects=False)
    except httpx.HTTPError as exc:
        raise GitHubError(f"Could not reach GitHub: {exc}") from exc
    if resp.status_code == 404:
        raise GitHubError(f"Repository '{owner}/{name}' not found or is private")
    if resp.status_code in (401, 403):
        raise RateLimitError("GitHub API rate limit exceeded; try again later or set GITHUB_TOKEN")
    if resp.status_code != 200:
        raise GitHubError(f"GitHub API returned status {resp.status_code}")
    return resp.json()  # type: ignore[no-any-return]


def download_tarball(owner: str, name: str, ref: str, dest_path: str, max_bytes: int) -> None:
    """Stream the repo tarball for `ref` to dest_path, enforcing a hard size limit."""
    url = f"{settings.github_codeload_base}/{owner}/{name}/tar.gz/{ref}"
    total = 0
    try:
        with httpx.stream("GET", url, headers=_headers(), timeout=60, follow_redirects=False) as resp:
            if resp.status_code == 404:
                raise GitHubError(f"Ref '{ref}' not found in {owner}/{name}")
            if resp.status_code in (401, 403):
                raise RateLimitError("GitHub rate limit exceeded while downloading source")
            if resp.status_code != 200:
                raise GitHubError(f"Tarball download returned status {resp.status_code}")
            with open(dest_path, "wb") as fh:
                for chunk in resp.iter_bytes(chunk_size=256 * 1024):
                    total += len(chunk)
                    if total > max_bytes:
                        raise GitHubError(
                            f"Repository exceeds the configured size limit of {max_bytes // (1024 * 1024)} MB"
                        )
                    fh.write(chunk)
    except httpx.HTTPError as exc:
        raise GitHubError(f"Could not download repository source: {exc}") from exc


def extract_tarball(tarball_path: str, dest_dir: str, max_files: int) -> list[str]:
    """Extract a repo tarball into dest_dir, safely (no path traversal, no links).

    Returns the list of extracted file paths relative to dest_dir. The tarball
    contains a single top-level directory "{repo}-{ref}"; its contents are
    extracted directly into dest_dir so paths are repo-relative.
    """
    import os

    extracted: list[str] = []
    dest_root = os.path.realpath(dest_dir)
    os.makedirs(dest_root, exist_ok=True)
    with tarfile.open(tarball_path, "r:gz") as tar:
        for member in tar.getmembers():
            if not member.isfile() or member.issym() or member.islnk():
                continue
            parts = member.name.split("/", 1)
            if len(parts) != 2 or not parts[1]:
                continue  # skip the top-level "{repo}-{ref}" directory entry itself
            rel_path = parts[1]
            target = os.path.realpath(os.path.join(dest_root, rel_path))
            if not target.startswith(dest_root + os.sep):
                raise GitHubError(f"Blocked path traversal in tarball: {member.name}")
            if len(extracted) >= max_files:
                raise GitHubError(f"Repository exceeds the configured file-count limit of {max_files}")
            os.makedirs(os.path.dirname(target), exist_ok=True)
            with tar.extractfile(member) as src, open(target, "wb") as out:
                out.write(src.read())
            extracted.append(rel_path)
    return extracted
