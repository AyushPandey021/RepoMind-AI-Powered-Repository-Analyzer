"""Tests for import resolution and the parsing pipeline."""
from types import SimpleNamespace

from app.parser.pipeline import _resolve_js_import, _resolve_python_import, parse_repository_files


def _file(path: str, content: str, language: str):
    return SimpleNamespace(path=path, content=content, language=language, id=path)


PATHS = {
    "app/api/users.py", "app/api/__init__.py", "app/services/user_service.py",
    "app/models/user.py", "main.py",
}

TS_PATHS = {"src/api/users.ts", "src/components/Login.tsx", "src/utils/index.ts"}


class TestPythonResolution:
    def test_absolute_import(self):
        assert _resolve_python_import("app.services.user_service", "main.py", PATHS) \
            == "app/services/user_service.py"

    def test_package_import(self):
        assert _resolve_python_import("app.api", "main.py", PATHS) == "app/api/__init__.py"

    def test_relative_import(self):
        assert _resolve_python_import("..models.user", "app/api/users.py", PATHS) \
            == "app/models/user.py"

    def test_external_is_empty(self):
        assert _resolve_python_import("flask", "main.py", PATHS) == ""


class TestJsResolution:
    def test_relative_ts(self):
        assert _resolve_js_import("../api/users", "src/components/Login.tsx", TS_PATHS) \
            == "src/api/users.ts"

    def test_index_resolution(self):
        assert _resolve_js_import("../utils", "src/components/Login.tsx", TS_PATHS) \
            == "src/utils/index.ts"

    def test_package_is_empty(self):
        assert _resolve_js_import("react", "src/components/Login.tsx", TS_PATHS) == ""


class TestPipeline:
    def test_end_to_end_edges(self):
        from tests.conftest import make_hashable_file

        files = [
            make_hashable_file("app/api/users.py",
                               "from app.services.user_service import UserService\nimport app.models.user\n"),
            make_hashable_file("app/services/user_service.py", "class UserService:\n    pass\n"),
            make_hashable_file("app/models/user.py", "class User:\n    pass\n"),
        ]
        result = parse_repository_files(files)
        edges = {d.target_path for d in result.dependencies_by_file[files[0].id]}
        assert "app/services/user_service.py" in edges
        assert "app/models/user.py" in edges

    def test_unsupported_language_skipped(self):
        from tests.conftest import make_hashable_file

        files = [make_hashable_file("README.md", "# hello", "markdown")]
        result = parse_repository_files(files)
        assert result.dependencies_by_file == {}
