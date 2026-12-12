"""Authentication endpoint tests."""


class TestRegister:
    def test_register_success(self, client):
        r = client.post("/api/v1/auth/register",
                        json={"email": "new@example.com", "password": "password123"})
        assert r.status_code == 201
        body = r.json()
        assert body["user"]["email"] == "new@example.com"
        assert body["access_token"]

    def test_duplicate_email_conflict(self, client):
        payload = {"email": "dup@example.com", "password": "password123"}
        assert client.post("/api/v1/auth/register", json=payload).status_code == 201
        assert client.post("/api/v1/auth/register", json=payload).status_code == 409

    def test_short_password_rejected(self, client):
        r = client.post("/api/v1/auth/register", json={"email": "x@example.com", "password": "short"})
        assert r.status_code == 422

    def test_bad_email_rejected(self, client):
        r = client.post("/api/v1/auth/register", json={"email": "not-an-email", "password": "password123"})
        assert r.status_code == 422


class TestLogin:
    def test_login_success(self, client):
        client.post("/api/v1/auth/register", json={"email": "login@example.com", "password": "password123"})
        r = client.post("/api/v1/auth/login", json={"email": "login@example.com", "password": "password123"})
        assert r.status_code == 200
        assert r.json()["access_token"]

    def test_login_wrong_password(self, client):
        client.post("/api/v1/auth/register", json={"email": "wrongpw@example.com", "password": "password123"})
        r = client.post("/api/v1/auth/login", json={"email": "wrongpw@example.com", "password": "different99"})
        assert r.status_code == 401

    def test_login_unknown_user_same_error(self, client):
        r = client.post("/api/v1/auth/login", json={"email": "ghost@example.com", "password": "whatever123"})
        assert r.status_code == 401
        assert r.json()["detail"] == "Incorrect email or password"


class TestTokens:
    def test_me_requires_auth(self, client):
        assert client.get("/api/v1/auth/me").status_code == 401

    def test_me_with_token(self, client, auth_headers):
        r = client.get("/api/v1/auth/me", headers=auth_headers)
        assert r.status_code == 200
        assert r.json()["email"] == "dev@example.com"

    def test_refresh_flow(self, client):
        reg = client.post("/api/v1/auth/register",
                          json={"email": "refresh@example.com", "password": "password123"}).json()
        r = client.post("/api/v1/auth/refresh", json={"refresh_token": reg["refresh_token"]})
        assert r.status_code == 200
        assert r.json()["access_token"]

    def test_access_token_rejected_as_refresh(self, client):
        reg = client.post("/api/v1/auth/register",
                          json={"email": "mixed@example.com", "password": "password123"}).json()
        r = client.post("/api/v1/auth/refresh", json={"refresh_token": reg["access_token"]})
        assert r.status_code == 401

    def test_garbage_token_401(self, client):
        r = client.get("/api/v1/auth/me", headers={"Authorization": "Bearer not.a.jwt"})
        assert r.status_code == 401


class TestHealth:
    def test_health(self, client):
        assert client.get("/health").json()["status"] == "ok"


class TestGuest:
    def test_guest_creates_usable_account(self, client):
        r = client.post("/api/v1/auth/guest")
        assert r.status_code == 201
        body = r.json()
        assert body["user"]["role"] == "guest"
        assert body["user"]["email"].endswith("@guest.local")
        assert body["access_token"]

        me = client.get("/api/v1/auth/me", headers={
            "Authorization": f"Bearer {body['access_token']}"})
        assert me.status_code == 200

    def test_guest_accounts_are_unique(self, client):
        a = client.post("/api/v1/auth/guest").json()["user"]["email"]
        b = client.post("/api/v1/auth/guest").json()["user"]["email"]
        assert a != b
