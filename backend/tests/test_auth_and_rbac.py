"""Tests for registration, login, logout, JWT validation, RBAC, and cross-user isolation."""


def _register_and_token(client, name: str, email: str, password: str = "Pass12345!"):
    resp = client.post("/api/auth/register", json={"name": name, "email": email, "password": password})
    return resp


def test_registration_login_logout_and_duplicate(test_client):
    client, _ = test_client

    # Register succeeds and forces USER role
    r1 = client.post(
        "/api/auth/register",
        json={"name": "Alice", "email": "alice@example.com", "password": "Password123!", "role": "ADMIN"},
    )
    assert r1.status_code == 201
    data = r1.json()
    assert data["user"]["role"] == "USER"
    token = data["access_token"]

    # Duplicate email fails with 409
    r_dup = client.post(
        "/api/auth/register",
        json={"name": "Alice2", "email": "ALICE@example.com", "password": "Password123!"},
    )
    assert r_dup.status_code == 409

    # Profile check
    me = client.get("/api/auth/me", headers={"Authorization": f"Bearer {token}"})
    assert me.status_code == 200
    assert me.json()["email"] == "alice@example.com"

    # Invalid login
    bad = client.post("/api/auth/login", json={"email": "alice@example.com", "password": "WrongPassword"})
    assert bad.status_code == 401

    # Valid login
    ok = client.post("/api/auth/login", json={"email": "alice@example.com", "password": "Password123!"})
    assert ok.status_code == 200
    tok2 = ok.json()["access_token"]

    # Logout revokes token
    out = client.post("/api/auth/logout", headers={"Authorization": f"Bearer {tok2}"})
    assert out.status_code == 200
    me_after = client.get("/api/auth/me", headers={"Authorization": f"Bearer {tok2}"})
    assert me_after.status_code == 401


def test_unauthorized_and_rbac_and_cross_user_privacy(test_client):
    client, _ = test_client

    # Unauthenticated access rejected
    assert client.get("/api/cases").status_code == 401
    assert client.post("/api/ask", json={"question": "What causes scurvy?"}).status_code == 401

    u1 = _register_and_token(client, "User One", "u1@example.com").json()["access_token"]
    u2 = _register_and_token(client, "User Two", "u2@example.com").json()["access_token"]
    rev = client.post(
        "/api/auth/login",
        json={"email": "reviewer@confiroute.org", "password": "ReviewerPass123!"},
    ).json()["access_token"]

    # Standard USER cannot access review queue or admin settings
    assert client.get("/api/review/queue", headers={"Authorization": f"Bearer {u1}"}).status_code == 403
    assert client.patch("/api/settings", json={"high_confidence_threshold": 0.85}, headers={"Authorization": f"Bearer {u1}"}).status_code == 403
    assert client.get("/api/admin/users", headers={"Authorization": f"Bearer {rev}"}).status_code == 403

    # User 1 creates a case
    c_resp = client.post(
        "/api/ask",
        json={"question": "Which vitamin deficiency causes scurvy?", "subject": "General"},
        headers={"Authorization": f"Bearer {u1}"},
    )
    assert c_resp.status_code == 200
    case_id = c_resp.json()["id"]

    # User 2 cannot fetch User 1's case or see it in User 2's history
    assert client.get(f"/api/cases/{case_id}", headers={"Authorization": f"Bearer {u2}"}).status_code == 403
    hist_u2 = client.get("/api/history", headers={"Authorization": f"Bearer {u2}"}).json()
    assert all(c["id"] != case_id for c in hist_u2)
