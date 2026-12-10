"""Comprehensive tests for User, Reviewer, and Admin portals, RBAC, security, provisioning, and audit logging."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
import jwt
import pytest

from backend.app.config import get_settings
from backend.app.models.audit import AuditLog
from backend.app.models.user import User


def _login(client, email: str, password: str, portal: str | None = None):
    payload = {"email": email, "password": password}
    if portal is not None:
        payload["portal"] = portal
    return client.post("/api/auth/login", json=payload)


def test_portal_login_rbac_jwt_expiry_and_revocation(test_client):
    client, database = test_client

    # Register public user (must force USER even if role is supplied)
    reg = client.post(
        "/api/auth/register",
        json={"name": "Portal Student", "email": "pstudent@example.com", "password": "UserPass123!", "role": "ADMIN"},
    )
    assert reg.status_code == 201
    assert reg.json()["user"]["role"] == "USER"
    user_tok = reg.json()["access_token"]

    # Portal-verified logins
    assert _login(client, "pstudent@example.com", "UserPass123!", portal="USER").status_code == 200
    assert _login(client, "pstudent@example.com", "UserPass123!", portal="REVIEWER").status_code == 403
    assert _login(client, "pstudent@example.com", "UserPass123!", portal="ADMIN").status_code == 403

    assert _login(client, "rev@example.com", "RevPass123!", portal="REVIEWER").status_code == 200
    assert _login(client, "rev@example.com", "RevPass123!", portal="ADMIN").status_code == 403
    rev_tok = _login(client, "rev@example.com", "RevPass123!", portal="REVIEWER").json()["access_token"]

    assert _login(client, "admin@example.com", "AdmPass123!", portal="ADMIN").status_code == 200
    adm_tok = _login(client, "admin@example.com", "AdmPass123!", portal="ADMIN").json()["access_token"]

    # Incorrect credentials
    assert _login(client, "admin@example.com", "WrongPassword!").status_code == 401

    # Invalid JWT
    assert client.get("/api/auth/me", headers={"Authorization": "Bearer not-a-valid-jwt"}).status_code == 401

    # Expired JWT session
    settings = get_settings()
    with database.SessionLocal() as db:
        u = db.query(User).filter(User.email == "pstudent@example.com").first()
        expired_payload = {
            "sub": str(u.id),
            "email": u.email,
            "role": u.role,
            "jti": "expired-test-jti",
            "iat": int((datetime.now(timezone.utc) - timedelta(hours=2)).timestamp()),
            "exp": int((datetime.now(timezone.utc) - timedelta(minutes=5)).timestamp()),
        }
        expired_tok = jwt.encode(expired_payload, settings.JWT_SECRET_KEY, algorithm=settings.JWT_ALGORITHM)
    assert client.get("/api/auth/me", headers={"Authorization": f"Bearer {expired_tok}"}).status_code == 401

    # Unauthorized endpoint access matrix
    # USER attempting reviewer or admin endpoints
    assert client.get("/api/review/stats", headers={"Authorization": f"Bearer {user_tok}"}).status_code == 403
    assert client.get("/api/review/cases", headers={"Authorization": f"Bearer {user_tok}"}).status_code == 403
    assert client.get("/api/admin/analytics", headers={"Authorization": f"Bearer {user_tok}"}).status_code == 403
    assert client.post(
        "/api/admin/users",
        json={"name": "Fake", "email": "fake@example.com", "role": "ADMIN"},
        headers={"Authorization": f"Bearer {user_tok}"},
    ).status_code == 403

    # REVIEWER attempting admin endpoints or unauthorized role modification
    assert client.get("/api/admin/analytics", headers={"Authorization": f"Bearer {rev_tok}"}).status_code == 403
    assert client.get("/api/admin/audit-logs", headers={"Authorization": f"Bearer {rev_tok}"}).status_code == 403
    assert client.patch(
        "/api/admin/users/1/role",
        json={"role": "ADMIN"},
        headers={"Authorization": f"Bearer {rev_tok}"},
    ).status_code == 403

    # Logout revokes token
    assert client.post("/api/auth/logout", headers={"Authorization": f"Bearer {user_tok}"}).status_code == 200
    assert client.get("/api/auth/me", headers={"Authorization": f"Bearer {user_tok}"}).status_code == 401

    # Admin token still works
    assert client.get("/api/admin/system-status", headers={"Authorization": f"Bearer {adm_tok}"}).status_code == 200


def test_user_review_tracking_privacy_and_reviewer_workflow(test_client):
    client, _ = test_client

    u1_tok = client.post(
        "/api/auth/register",
        json={"name": "User Alpha", "email": "alpha@example.com", "password": "AlphaPass123!"},
    ).json()["access_token"]
    u2_tok = client.post(
        "/api/auth/register",
        json={"name": "User Beta", "email": "beta@example.com", "password": "BetaPass123!"},
    ).json()["access_token"]
    rev_tok = _login(client, "rev@example.com", "RevPass123!", portal="REVIEWER").json()["access_token"]

    u1_hdr = {"Authorization": f"Bearer {u1_tok}"}
    u2_hdr = {"Authorization": f"Bearer {u2_tok}"}
    rev_hdr = {"Authorization": f"Bearer {rev_tok}"}

    # User Alpha submits 3 Tier-3 escalated questions
    c1 = client.post(
        "/api/ask",
        json={"question": "What is the maximum daily dose of paracetamol for an adult?", "subject": "Pharmacology"},
        headers=u1_hdr,
    ).json()
    c2 = client.post(
        "/api/ask",
        json={"question": "Which antibiotic is safe to treat cystitis in pregnancy?", "subject": "Medicine"},
        headers=u1_hdr,
    ).json()
    c3 = client.post(
        "/api/ask",
        json={"question": "Which drug is best for the patient?", "subject": "Medicine"},
        headers=u1_hdr,
    ).json()
    assert c1["status"] == "pending"
    assert c2["status"] == "pending"
    assert c3["status"] == "pending"

    # User Beta cannot see User Alpha's escalated cases in /api/my-reviews or /api/cases/{id}
    assert client.get("/api/my-reviews", headers=u2_hdr).json() == []
    assert client.get(f"/api/cases/{c1['id']}", headers=u2_hdr).status_code == 403

    # Reviewer claims c1 -> status becomes under_review
    claimed = client.post(f"/api/review/{c1['id']}/claim", headers=rev_hdr)
    assert claimed.status_code == 200
    assert claimed.json()["status"] == "under_review"

    # User Alpha sees status='under_review' in /api/my-reviews without exposing claimed_by reviewer name
    alpha_reviews = client.get("/api/my-reviews", headers=u1_hdr).json()
    c1_user_view = next(c for c in alpha_reviews if c["id"] == c1["id"])
    assert c1_user_view["status"] == "under_review"
    assert c1_user_view["claimed_by"] is None
    assert c1_user_view["tier1_answer"] is None

    # Reviewer corrects c1 with internal note
    c1_edited = client.post(
        f"/api/review/{c1['id']}",
        json={
            "decision": "edit",
            "edited_answer": "Educational reference: standard adult maximum is 4 g per 24 hours; consult a clinician.",
            "note": "Internal clinical audit note: verify hepatic risk",
        },
        headers=rev_hdr,
    )
    assert c1_edited.status_code == 200
    assert c1_edited.json()["status"] == "resolved"

    # Reviewer approves c2 (with internal note)
    c2_approved = client.post(
        f"/api/review/{c2['id']}",
        json={"decision": "approve", "note": "Internal note: matches pregnancy safety guideline"},
        headers=rev_hdr,
    )
    assert c2_approved.status_code == 200

    # Reviewer rejects c3 without reason -> 422; with mandatory rejection_reason -> 200
    c3_bad = client.post(f"/api/review/{c3['id']}", json={"decision": "reject", "note": ""}, headers=rev_hdr)
    assert c3_bad.status_code == 422
    c3_rej = client.post(
        f"/api/review/{c3['id']}",
        json={
            "decision": "reject",
            "rejection_reason": "Question lacks patient diagnosis and medication context.",
            "note": "Internal note: vague prompt",
        },
        headers=rev_hdr,
    )
    assert c3_rej.status_code == 200

    # Verify User Alpha's My Review Status reflects final answers & hides internal notes/reviewer identity
    sum_resp = client.get("/api/my-reviews/summary", headers=u1_hdr).json()
    assert sum_resp["approved"] >= 1
    assert sum_resp["corrected"] >= 1
    assert sum_resp["rejected"] >= 1

    final_alpha = client.get("/api/my-reviews", headers=u1_hdr).json()
    by_id = {c["id"]: c for c in final_alpha}
    assert by_id[c1["id"]]["final_answer"].startswith("Educational reference")
    assert by_id[c1["id"]]["review"]["note"] == ""  # Internal note stripped!
    assert by_id[c1["id"]]["review"]["reviewer"] == "ConfiRoute Clinical Review"
    assert by_id[c3["id"]]["final_answer"] is None
    assert by_id[c3["id"]]["review"]["rejection_reason"] == "Question lacks patient diagnosis and medication context."
    assert by_id[c3["id"]]["review"]["note"] == ""

    # Reviewer stats & history reflect all three decisions
    stats = client.get("/api/review/stats", headers=rev_hdr).json()
    assert stats["approved_cases"] >= 1
    assert stats["corrected_cases"] >= 1
    assert stats["rejected_cases"] >= 1
    hist = client.get("/api/review/history", headers=rev_hdr).json()
    assert hist["total"] >= 3


def test_admin_user_provisioning_role_safety_password_reset_analytics_and_audit(test_client):
    client, database = test_client
    adm_tok = _login(client, "admin@example.com", "AdmPass123!", portal="ADMIN").json()["access_token"]
    adm_hdr = {"Authorization": f"Bearer {adm_tok}"}

    # 1. Last-active-admin protection: cannot demote or deactivate the sole active ADMIN
    users = client.get("/api/admin/users", headers=adm_hdr).json()
    admin_user = next(u for u in users if u["email"] == "admin@example.com")
    assert (
        client.patch(
            f"/api/admin/users/{admin_user['id']}/role",
            json={"role": "USER"},
            headers=adm_hdr,
        ).status_code
        == 400
    )
    assert (
        client.patch(
            f"/api/admin/users/{admin_user['id']}/status",
            json={"is_active": False},
            headers=adm_hdr,
        ).status_code
        == 400
    )

    # 2. Admin creates a REVIEWER account with one-time reset token (no plaintext password in response)
    created_rev = client.post(
        "/api/admin/users",
        json={"name": "Dr. Kavita Rao", "email": "kavita@hospital.org", "role": "REVIEWER"},
        headers=adm_hdr,
    )
    assert created_rev.status_code == 201
    cr_data = created_rev.json()
    assert cr_data["user"]["role"] == "REVIEWER"
    assert "password" not in cr_data
    assert "password_hash" not in cr_data["user"]
    reset_tok = cr_data["reset_token"]
    assert reset_tok and len(reset_tok) >= 20

    # Complete password setup via /api/auth/reset-password/confirm
    confirm = client.post(
        "/api/auth/reset-password/confirm",
        json={"token": reset_tok, "new_password": "KavitaStrong99!"},
    )
    assert confirm.status_code == 200
    # Reusing the same token must fail
    assert (
        client.post(
            "/api/auth/reset-password/confirm",
            json={"token": reset_tok, "new_password": "KavitaStrong99!"},
        ).status_code
        == 400
    )

    # New reviewer logs into Reviewer Portal and changes password
    rev_login = _login(client, "kavita@hospital.org", "KavitaStrong99!", portal="REVIEWER")
    assert rev_login.status_code == 200
    k_tok = rev_login.json()["access_token"]
    assert (
        client.post(
            "/api/auth/change-password",
            json={"current_password": "KavitaStrong99!", "new_password": "KavitaRotated88!"},
            headers={"Authorization": f"Bearer {k_tok}"},
        ).status_code
        == 200
    )
    assert _login(client, "kavita@hospital.org", "KavitaRotated88!", portal="REVIEWER").status_code == 200

    # 3. Admin deactivates reviewer -> login blocked
    k_id = cr_data["user"]["id"]
    deact = client.patch(f"/api/admin/users/{k_id}/status", json={"is_active": False}, headers=adm_hdr)
    assert deact.status_code == 200
    assert deact.json()["is_active"] is False
    assert _login(client, "kavita@hospital.org", "KavitaRotated88!", portal="REVIEWER").status_code == 403

    # Reactivate & reset password via admin
    assert client.patch(f"/api/admin/users/{k_id}/status", json={"is_active": True}, headers=adm_hdr).status_code == 200
    rst = client.post(f"/api/admin/users/{k_id}/reset-password", json={}, headers=adm_hdr)
    assert rst.status_code == 200 and rst.json()["reset_token"]

    # 4. Admin search directory, reviewer analytics, system analytics, audit logs
    directory = client.get("/api/admin/users/directory?search=kavita", headers=adm_hdr).json()
    assert directory["total"] == 1
    assert directory["items"][0]["email"] == "kavita@hospital.org"

    reviewers = client.get("/api/admin/reviewers", headers=adm_hdr).json()
    assert reviewers["summary"]["total_reviewers"] >= 2

    analytics = client.get("/api/admin/analytics", headers=adm_hdr).json()
    assert analytics["users"]["total"] >= 3
    assert "daily_usage" in analytics and "monthly_usage" in analytics

    logs = client.get("/api/admin/audit-logs?action=admin.", headers=adm_hdr).json()
    assert logs["total"] >= 3
    with database.SessionLocal() as db:
        assert db.query(AuditLog).filter(AuditLog.action == "admin.create_user").count() >= 1


def test_production_provisioning_script_rejects_dev_passwords(tmp_path, monkeypatch):
    from scripts import provision_accounts

    with pytest.raises(ValueError):
        provision_accounts._validate_prod_password("AdminPass123!", "ADMIN")
    with pytest.raises(ValueError):
        provision_accounts._validate_prod_password("short1!", "ADMIN")
    # Generated password passes all production complexity rules
    gen_pw = provision_accounts.generate_strong_password()
    provision_accounts._validate_prod_password(gen_pw, "ADMIN")
