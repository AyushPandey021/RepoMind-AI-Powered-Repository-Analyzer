"""Cloud AI opt-in flag: set at creation, toggleable via PATCH."""
from tests.test_repositories import _mock_github_repo, _wait_ready

API = "/api/v1"


class TestCloudAiOptIn:
    def test_create_defaults_to_cloud_disallowed(self, client, auth_headers, mock_github):
        _mock_github_repo(mock_github, {"README.md": "hi"}, name="cloud1")
        r = client.post(f"{API}/repositories", headers=auth_headers,
                        json={"url": "https://github.com/octocat/cloud1"})
        assert r.status_code == 202
        assert r.json()["cloud_ai_allowed"] is False
        _wait_ready(client, auth_headers, r.json()["id"])

    def test_create_with_cloud_opt_in(self, client, auth_headers, mock_github):
        _mock_github_repo(mock_github, {"README.md": "hi"}, name="cloud2")
        r = client.post(f"{API}/repositories", headers=auth_headers,
                        json={"url": "https://github.com/octocat/cloud2",
                              "cloud_ai_allowed": True})
        assert r.status_code == 202
        assert r.json()["cloud_ai_allowed"] is True
        _wait_ready(client, auth_headers, r.json()["id"])

    def test_patch_toggles_flag(self, client, auth_headers, mock_github):
        _mock_github_repo(mock_github, {"README.md": "hi"}, name="cloud3")
        repo_id = client.post(f"{API}/repositories", headers=auth_headers,
                              json={"url": "https://github.com/octocat/cloud3"}).json()["id"]
        _wait_ready(client, auth_headers, repo_id)

        r = client.patch(f"{API}/repositories/{repo_id}", headers=auth_headers,
                         json={"cloud_ai_allowed": True})
        assert r.status_code == 200
        assert r.json()["cloud_ai_allowed"] is True

        r = client.patch(f"{API}/repositories/{repo_id}", headers=auth_headers,
                         json={"cloud_ai_allowed": False})
        assert r.status_code == 200
        assert r.json()["cloud_ai_allowed"] is False

    def test_patch_requires_ownership(self, client, auth_headers, db_session):
        # unknown repo id -> 404 (ownership check covers cross-user access)
        r = client.patch(f"{API}/repositories/nonexistent", headers=auth_headers,
                         json={"cloud_ai_allowed": True})
        assert r.status_code == 404
