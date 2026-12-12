"""Tests for file filtering, language detection and layer classification."""
from app.scanner.filters import (
    detect_language,
    detect_layer,
    is_test_file,
    should_exclude_path,
)


class TestExclusions:
    def test_node_modules_excluded(self):
        assert not should_exclude_path("packages/app/node_modules/react/index.js").include

    def test_git_excluded(self):
        assert not should_exclude_path(".git/config").include

    def test_env_file_excluded(self):
        assert not should_exclude_path(".env").include
        assert not should_exclude_path(".env.local").include
        assert not should_exclude_path("config/.env.production").include

    def test_secret_files_excluded(self):
        for p in ("id_rsa", "server.pem", "private.key", "credentials.json",
                  "secrets.yaml", "config/secrets.yml"):
            assert not should_exclude_path(p).include, p

    def test_binaries_excluded(self):
        for p in ("logo.png", "bundle.js.map", "app.min.js", "data.sqlite3", "lib.so"):
            assert not should_exclude_path(p).include, p

    def test_normal_source_included(self):
        assert should_exclude_path("src/app/main.py").include
        assert should_exclude_path("src/components/Login.tsx").include
        assert should_exclude_path("package.json").include

    def test_dot_github_not_blocking_src(self):
        # only directory components before the filename are checked
        assert not should_exclude_path(".github/workflows/ci.yml").include


class TestDetection:
    def test_languages(self):
        assert detect_language("a/b.py") == "python"
        assert detect_language("a/b.tsx") == "typescript"
        assert detect_language("a/b.js") == "javascript"
        assert detect_language("a/b.go") == "go"
        assert detect_language("README.md") == "markdown"

    def test_test_files(self):
        assert is_test_file("tests/test_auth.py")
        assert is_test_file("src/auth.test.ts")
        assert is_test_file("components/__tests__/Login.tsx")
        assert not is_test_file("src/auth.py")

    def test_layers(self):
        assert detect_layer("web/src/components/Login.tsx") == "frontend"
        assert detect_layer("server/api/routes/users.py") == "backend"
        assert detect_layer("src/utils/shared.ts") in ("frontend", "other")
