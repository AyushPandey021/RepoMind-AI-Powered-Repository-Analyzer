"""End-to-end repository indexing tests with a mocked GitHub."""
import time

from tests.conftest import make_tarball

API = "/api/v1"


def _mock_github_repo(mock_github, files: dict[str, str], owner="octocat", name="demo"):
    metadata = {
        "full_name": f"{owner}/{name}", "description": "demo repo",
        "default_branch": "main", "pushed_at": "2025-01-01T00:00:00Z",
    }
    mock_github.get(f"https://api.github.com/repos/{owner}/{name}").respond(200, json=metadata)
    mock_github.get(f"https://codeload.github.com/{owner}/{name}/tar.gz/main").respond(
        200, content=make_tarball(files))


def _wait_ready(client, headers, repo_id, timeout=15):
    for _ in range(timeout * 10):
        r = client.get(f"{API}/repositories/{repo_id}/status", headers=headers)
        body = r.json()
        if body["status"] in ("ready", "failed"):
            return body
        time.sleep(0.1)
    raise AssertionError("indexing did not finish in time")


class TestRepositoryLifecycle:
    def test_invalid_url_rejected(self, client, auth_headers):
        r = client.post(f"{API}/repositories", headers=auth_headers, json={"url": "https://evil.com/x/y"})
        assert r.status_code == 422

    def test_full_indexing_flow(self, client, auth_headers, mock_github):
        _mock_github_repo(mock_github, {
            "app/main.py": "from fastapi import FastAPI\napp = FastAPI()\n",
            "app/api/users.py": (
                "from fastapi import APIRouter\n"
                "router = APIRouter()\n"
                "@router.get('/users')\ndef list_users():\n    return []\n"
            ),
            "src/App.tsx": "import React from 'react';\nexport default function App(){return <div/>}\n",
            "README.md": "# demo",
            ".env": "SECRET=x",
            "node_modules/pkg/index.js": "junk",
        })
        r = client.post(f"{API}/repositories", headers=auth_headers,
                        json={"url": "https://github.com/octocat/demo"})
        assert r.status_code == 202, r.text
        repo = r.json()
        assert repo["repo_owner"] == "octocat"
        assert repo["status"] in ("queued", "fetching", "scanning", "parsing", "indexing", "ready")

        status = _wait_ready(client, auth_headers, repo["id"])
        assert status["status"] == "ready", status

        # repository detail now carries metadata from the (mocked) API
        detail = client.get(f"{API}/repositories/{repo['id']}", headers=auth_headers).json()
        assert detail["display_name"] == "octocat/demo"
        assert detail["primary_language"] == "python"

        # secrets and node_modules never entered the index
        tree = client.get(f"{API}/repositories/{repo['id']}/tree", headers=auth_headers).json()
        paths = {f["path"] for f in tree}
        assert ".env" not in paths
        assert not any(p.startswith("node_modules") for p in paths)
        assert "app/api/users.py" in paths

    def test_intelligence_endpoints(self, client, auth_headers, mock_github):
        _mock_github_repo(mock_github, name="demo2", files={
            "app/api/users.py": (
                "from fastapi import APIRouter\n"
                "router = APIRouter()\n"
                "@router.get('/users')\ndef list_users():\n    return []\n"
            ),
            "app/models.py": (
                "from sqlalchemy.orm import declarative_base\n"
                "from sqlalchemy import Column, Integer, String\n"
                "Base = declarative_base()\n"
                "class User(Base):\n    __tablename__ = 'users'\n"
                "    id = Column(Integer, primary_key=True)\n"
                "    email = Column(String(255))\n"
            ),
        })
        repo = client.post(f"{API}/repositories", headers=auth_headers,
                           json={"url": "https://github.com/octocat/demo2"}).json()
        assert _wait_ready(client, auth_headers, repo["id"])["status"] == "ready"

        endpoints = client.get(f"{API}/repos/{repo['id']}/endpoints", headers=auth_headers).json()
        assert ("GET", "/users") in {(e["method"], e["path"]) for e in endpoints}

        models = client.get(f"{API}/repos/{repo['id']}/models", headers=auth_headers).json()
        assert any(m["name"] == "User" and m["table_name"] == "users" for m in models)

        stats = client.get(f"{API}/repos/{repo['id']}/stats", headers=auth_headers).json()
        assert stats["endpoints"] >= 1
        assert stats["models"] >= 1

    def test_dependency_graph_and_impact(self, client, auth_headers, mock_github):
        _mock_github_repo(mock_github, name="demo3", files={
            "app/api/users.py": "from app.services.user_service import UserService\n",
            "app/services/user_service.py": "class UserService:\n    pass\n",
        })
        repo = client.post(f"{API}/repositories", headers=auth_headers,
                           json={"url": "https://github.com/octocat/demo3"}).json()
        assert _wait_ready(client, auth_headers, repo["id"])["status"] == "ready"

        graph = client.get(f"{API}/repos/{repo['id']}/graph", headers=auth_headers).json()
        edges = {(e["source"], e["target"]) for e in graph["edges"]}
        assert ("app/api/users.py", "app/services/user_service.py") in edges

        impact = client.get(f"{API}/repos/{repo['id']}/impact/app/services/user_service.py",
                            headers=auth_headers).json()
        assert "app/api/users.py" in impact["direct_dependents"]

    def test_search(self, client, auth_headers, mock_github):
        _mock_github_repo(mock_github, name="demo4", files={
            "app/services/user_service.py": "class UserService:\n    def find(self): pass\n",
        })
        repo = client.post(f"{API}/repositories", headers=auth_headers,
                           json={"url": "https://github.com/octocat/demo4"}).json()
        assert _wait_ready(client, auth_headers, repo["id"])["status"] == "ready"

        r = client.get(f"{API}/repos/{repo['id']}/search", headers=auth_headers,
                       params={"q": "UserService"}).json()
        assert any(s["name"] == "UserService" for s in r["symbols"])

    def test_duplicate_repo_conflict(self, client, auth_headers, mock_github):
        _mock_github_repo(mock_github, name="demo5", files={"a.py": "x = 1\n"})
        client.post(f"{API}/repositories", headers=auth_headers,
                    json={"url": "https://github.com/octocat/demo5"})
        _wait_ready(client, auth_headers,
                    client.get(f"{API}/repositories", headers=auth_headers).json()[0]["id"])
        r = client.post(f"{API}/repositories", headers=auth_headers,
                        json={"url": "https://github.com/octocat/demo5"})
        assert r.status_code == 409

    def test_github_404_maps_to_failed_job(self, client, auth_headers, mock_github):
        mock_github.get("https://api.github.com/repos/octocat/missing").respond(404, json={})
        r = client.post(f"{API}/repositories", headers=auth_headers,
                        json={"url": "https://github.com/octocat/missing"})
        repo = r.json()
        status = _wait_ready(client, auth_headers, repo["id"])
        assert status["status"] == "failed"
        assert "not found" in status["error_message"].lower()

    def test_other_users_repo_is_404(self, client, auth_headers, mock_github):
        _mock_github_repo(mock_github, name="demo6", files={"a.py": "x = 1\n"})
        other = client.post("/api/v1/auth/register",
                            json={"email": "other@example.com", "password": "password123"}).json()
        repo = client.post(f"{API}/repositories", headers=auth_headers,
                           json={"url": "https://github.com/octocat/demo6"}).json()
        _wait_ready(client, auth_headers, repo["id"])
        r = client.get(f"{API}/repositories/{repo['id']}",
                       headers={"Authorization": f"Bearer {other['access_token']}"})
        assert r.status_code == 404
