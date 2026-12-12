"""Tests for GitHub URL validation (SSRF cases included)."""
import pytest

from app.scanner.url_validator import InvalidRepositoryUrl, validate_github_url


class TestValidUrls:
    def test_plain_repo(self):
        p = validate_github_url("https://github.com/facebook/react")
        assert (p.owner, p.name) == ("facebook", "react")
        assert p.branch is None

    def test_with_tree_branch(self):
        p = validate_github_url("https://github.com/facebook/react/tree/v18.3.1")
        assert p.branch == "v18.3.1"

    def test_git_suffix_stripped(self):
        p = validate_github_url("https://github.com/user/repo.git")
        assert p.name == "repo"

    def test_scheme_optional(self):
        p = validate_github_url("github.com/user/repo")
        assert (p.owner, p.name) == ("user", "repo")

    def test_trailing_slash(self):
        p = validate_github_url("https://github.com/user/repo/")
        assert p.name == "repo"


class TestRejectedUrls:
    @pytest.mark.parametrize("url", [
        "https://evil.com/user/repo",
        "http://github.com/user/repo",
        "https://169.254.169.254/user/repo",
        "https://user:pass@github.com/user/repo",
        "https://github.com/user/",
        "https://github.com/",
        "https://github.com/user/repo/../../secret",
        "",
        "https://github.com/user/repo/wiki",
    ])
    def test_rejected(self, url):
        with pytest.raises(InvalidRepositoryUrl):
            validate_github_url(url)

    def test_localhost_subdomain(self):
        with pytest.raises(InvalidRepositoryUrl):
            validate_github_url("https://github.com.evil.io/user/repo")

    def test_bad_chars(self):
        with pytest.raises(InvalidRepositoryUrl):
            validate_github_url("https://github.com/user/repo;rm -rf")
