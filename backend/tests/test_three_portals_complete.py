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

    # Predefined student login works with exact fixed credentials
    stu_login = _login(client, "student@confiroute.org", "StudentPass123!", portal="USER")
    assert stu_login.status_code == 200
    assert stu_login.json()["user"]["role"] == "USER"
    stu_tok = stu_login.json()["access_token"]

    # Register public user (must force USER even if role is supplied)
    reg = client.post(
        "/api/auth/register",
        json={"name": "Portal Student", "email": "pstudent@example.com", "password": "UserPass123!", "role": "ADMIN"},
    )
    assert reg.status_code == 201
    assert reg.json()["user"]["role"] == "USER"
    user_tok = reg.json()["access_token"]

    # Second public registration with different email succeeds with USER role
    reg2 = client.post(
        "/api/auth/register",
        json={"name": "Second Student", "email": "pstudent2@example.com", "password": "UserPass123!", "role": "REVIEWER"},
    )
    assert reg2.status_code == 201
    assert reg2.json()["user"]["role"] == "USER"

    # Duplicate email registration is rejected (case-insensitive)
    dup = client.post(
        "/api/auth/register",
        json={"name": "Dup", "email": "PSTUDENT@example.com", "password": "UserPass123!"},
    )
    assert dup.status_code == 409
    assert client.post(
        "/api/auth/register",
        json={"name": "Fake Admin", "email": "admin@confiroute.org", "password": "UserPass123!"},
    ).status_code == 409
    assert client.post(
        "/api/auth/register",
        json={"name": "Fake Rev", "email": "reviewer@confiroute.org", "password": "UserPass123!"},
    ).status_code == 409

    # Portal-verified logins for predefined student, registered user, fixed reviewer, fixed admin
    assert _login(client, "student@confiroute.org", "StudentPass123!", portal="REVIEWER").status_code == 403
    assert _login(client, "student@confiroute.org", "StudentPass123!", portal="ADMIN").status_code == 403
    assert _login(client, "pstudent@example.com", "UserPass123!", portal="USER").status_code == 200
    assert _login(client, "pstudent@example.com", "UserPass123!", portal="REVIEWER").status_code == 403
    assert _login(client, "pstudent@example.com", "UserPass123!", portal="ADMIN").status_code == 403

    rev_login = _login(client, "reviewer@confiroute.org", "ReviewerPass123!", portal="REVIEWER")
    assert rev_login.status_code == 200
    assert rev_login.json()["user"]["role"] == "REVIEWER"
    assert _login(client, "reviewer@confiroute.org", "ReviewerPass123!", portal="ADMIN").status_code == 403
    rev_tok = rev_login.json()["access_token"]

    adm_login = _login(client, "admin@confiroute.org", "AdminPass123!", portal="ADMIN")
    assert adm_login.status_code == 200
    assert adm_login.json()["user"]["role"] == "ADMIN"
    adm_tok = adm_login.json()["access_token"]

    # Registered user and predefined student can access normal student chatbot portal
    for tok in (stu_tok, user_tok):
        ask_resp = client.post(
            "/api/ask",
            json={"question": "Which vitamin deficiency causes scurvy?", "subject": "General"},
            headers={"Authorization": f"Bearer {tok}"},
        )
        assert ask_resp.status_code == 200

    # Incorrect credentials
    assert _login(client, "admin@confiroute.org", "WrongPassword!").status_code == 401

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
    # USER (both predefined student & registered user) attempting reviewer or admin endpoints
    for tok in (stu_tok, user_tok):
        assert client.get("/api/review/stats", headers={"Authorization": f"Bearer {tok}"}).status_code == 403
        assert client.get("/api/review/cases", headers={"Authorization": f"Bearer {tok}"}).status_code == 403
        assert client.get("/api/admin/analytics", headers={"Authorization": f"Bearer {tok}"}).status_code == 403
        assert client.get("/api/admin/users", headers={"Authorization": f"Bearer {tok}"}).status_code == 403
        assert client.patch("/api/settings", json={"high_confidence_threshold": 0.85}, headers={"Authorization": f"Bearer {tok}"}).status_code == 403
        assert client.post(
            "/api/admin/users",
            json={"name": "Fake", "email": "fake@example.com", "role": "ADMIN"},
            headers={"Authorization": f"Bearer {tok}"},
        ).status_code == 403

    # REVIEWER attempting admin endpoints or unauthorized role modification
    assert client.get("/api/admin/analytics", headers={"Authorization": f"Bearer {rev_tok}"}).status_code == 403
    assert client.get("/api/admin/audit-logs", headers={"Authorization": f"Bearer {rev_tok}"}).status_code == 403
    assert client.get("/api/admin/users", headers={"Authorization": f"Bearer {rev_tok}"}).status_code == 403
    assert client.patch("/api/settings", json={"high_confidence_threshold": 0.85}, headers={"Authorization": f"Bearer {rev_tok}"}).status_code == 403
    assert client.patch(
        "/api/admin/users/1/role",
        json={"role": "ADMIN"},
        headers={"Authorization": f"Bearer {rev_tok}"},
    ).status_code == 403

    # Fixed reviewer and admin credentials cannot be changed
    assert client.post(
        "/api/auth/change-password",
        json={"current_password": "ReviewerPass123!", "new_password": "NewRevPassword99!"},
        headers={"Authorization": f"Bearer {rev_tok}"},
    ).status_code == 403
    assert client.post(
        "/api/auth/change-password",
        json={"current_password": "AdminPass123!", "new_password": "NewAdmPassword99!"},
        headers={"Authorization": f"Bearer {adm_tok}"},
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
    rev_tok = _login(client, "reviewer@confiroute.org", "ReviewerPass123!", portal="REVIEWER").json()["access_token"]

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


def test_admin_user_restrictions_password_reset_analytics_and_audit(test_client):
    client, database = test_client
    adm_tok = _login(client, "admin@confiroute.org", "AdminPass123!", portal="ADMIN").json()["access_token"]
    adm_hdr = {"Authorization": f"Bearer {adm_tok}"}

    # 1. Fixed account & role-lock protections
    users = client.get("/api/admin/users", headers=adm_hdr).json()
    admin_user = next(u for u in users if u["email"] == "admin@confiroute.org")
    reviewer_user = next(u for u in users if u["email"] == "reviewer@confiroute.org")
    student_user = next(u for u in users if u["email"] == "student@confiroute.org")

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
            f"/api/admin/users/{student_user['id']}/role",
            json={"role": "ADMIN"},
            headers=adm_hdr,
        ).status_code
        == 403
    )
    assert (
        client.patch(
            f"/api/admin/users/{student_user['id']}/role",
            json={"role": "REVIEWER"},
            headers=adm_hdr,
        ).status_code
        == 403
    )
    assert (
        client.patch(
            f"/api/admin/users/{admin_user['id']}/status",
            json={"is_active": False},
            headers=adm_hdr,
        ).status_code
        == 400
    )
    assert (
        client.patch(
            f"/api/admin/users/{reviewer_user['id']}/status",
            json={"is_active": False},
            headers=adm_hdr,
        ).status_code
        == 403
    )
    assert (
        client.post(f"/api/admin/users/{admin_user['id']}/reset-password", json={}, headers=adm_hdr).status_code
        == 403
    )
    assert (
        client.post(f"/api/admin/users/{reviewer_user['id']}/reset-password", json={}, headers=adm_hdr).status_code
        == 403
    )

    # 2. Admin cannot create additional REVIEWER or ADMIN accounts
    for forbidden_role in ("REVIEWER", "ADMIN"):
        blocked = client.post(
            "/api/admin/users",
            json={"name": "Extra Staff", "email": f"extra_{forbidden_role.lower()}@example.com", "role": forbidden_role},
            headers=adm_hdr,
        )
        assert blocked.status_code == 403

    # 3. Admin creates a standard USER account with one-time reset token (no plaintext password in response)
    created_user = client.post(
        "/api/admin/users",
        json={"name": "Kavita Student", "email": "kavita@example.com", "role": "USER"},
        headers=adm_hdr,
    )
    assert created_user.status_code == 201
    cu_data = created_user.json()
    assert cu_data["user"]["role"] == "USER"
    assert "password" not in cu_data
    assert "password_hash" not in cu_data["user"]
    reset_tok = cu_data["reset_token"]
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

    # New USER logs into User Portal and changes password
    u_login = _login(client, "kavita@example.com", "KavitaStrong99!", portal="USER")
    assert u_login.status_code == 200
    k_tok = u_login.json()["access_token"]
    assert (
        client.post(
            "/api/auth/change-password",
            json={"current_password": "KavitaStrong99!", "new_password": "KavitaRotated88!"},
            headers={"Authorization": f"Bearer {k_tok}"},
        ).status_code
        == 200
    )
    assert _login(client, "kavita@example.com", "KavitaRotated88!", portal="USER").status_code == 200

    # 4. Admin deactivates standard USER -> login blocked; reactivates -> allowed
    k_id = cu_data["user"]["id"]
    deact = client.patch(f"/api/admin/users/{k_id}/status", json={"is_active": False}, headers=adm_hdr)
    assert deact.status_code == 200
    assert deact.json()["is_active"] is False
    assert _login(client, "kavita@example.com", "KavitaRotated88!", portal="USER").status_code == 403

    assert client.patch(f"/api/admin/users/{k_id}/status", json={"is_active": True}, headers=adm_hdr).status_code == 200
    rst = client.post(f"/api/admin/users/{k_id}/reset-password", json={}, headers=adm_hdr)
    assert rst.status_code == 200 and rst.json()["reset_token"]

    # 5. Admin search directory, reviewer analytics, system analytics, audit logs
    directory = client.get("/api/admin/users/directory?search=kavita", headers=adm_hdr).json()
    assert directory["total"] == 1
    assert directory["items"][0]["email"] == "kavita@example.com"

    reviewers = client.get("/api/admin/reviewers", headers=adm_hdr).json()
    assert reviewers["summary"]["total_reviewers"] == 1

    analytics = client.get("/api/admin/analytics", headers=adm_hdr).json()
    assert analytics["users"]["by_role"]["ADMIN"] == 1
    assert analytics["users"]["by_role"]["REVIEWER"] == 1
    assert analytics["users"]["total"] >= 4
    assert "daily_usage" in analytics and "monthly_usage" in analytics

    logs = client.get("/api/admin/audit-logs?action=admin.", headers=adm_hdr).json()
    assert logs["total"] >= 3
    with database.SessionLocal() as db:
        assert db.query(AuditLog).filter(AuditLog.action == "admin.create_user").count() >= 1


def test_fixed_startup_seeding_idempotency_and_legacy_demotion(test_client, monkeypatch):
    _, database = test_client
    from backend.app.config import get_settings
    from backend.app.security.passwords import hash_password, verify_password
    from backend.app.services.provisioning_service import provision_initial_accounts

    # Even in production with unrelated env vars, only the exact 3 fixed accounts are seeded
    monkeypatch.setenv("APP_ENV", "production")
    monkeypatch.setenv("ADMIN_EMAIL", "other.admin@confiroute.org")
    monkeypatch.setenv("ADMIN_PASSWORD", "ProdAdminStrong!99")
    monkeypatch.setenv("REVIEWER_EMAIL", "other.reviewer@confiroute.org")
    monkeypatch.setenv("REVIEWER_PASSWORD", "ProdRevStrong!99")
    get_settings.cache_clear()

    with database.SessionLocal() as db:
        # Existing registered USER + legacy non-fixed ADMIN row
        db.add(
            User(
                name="Existing Registered Student",
                email="existing.student@example.com",
                password_hash=hash_password("ExistingPass123!"),
                role="USER",
                is_active=True,
            )
        )
        db.add(
            User(
                name="Legacy Admin",
                email="legacy.admin@example.com",
                password_hash=hash_password("LegacyPass123!"),
                role="ADMIN",
                is_active=True,
            )
        )
        db.commit()

        hashes_before = {
            u.email: u.password_hash
            for u in db.query(User).filter(
                User.email.in_(
                    ["student@confiroute.org", "reviewer@confiroute.org", "admin@confiroute.org", "existing.student@example.com"]
                )
            )
        }

    res1 = provision_initial_accounts()
    res2 = provision_initial_accounts()
    assert res1 == {
        "user": "student@confiroute.org",
        "reviewer": "reviewer@confiroute.org",
        "admin": "admin@confiroute.org",
    }
    assert res2 == res1

    with database.SessionLocal() as db:
        admins = db.query(User).filter(User.role == "ADMIN").all()
        revs = db.query(User).filter(User.role == "REVIEWER").all()
        assert len(admins) == 1 and admins[0].email == "admin@confiroute.org"
        assert len(revs) == 1 and revs[0].email == "reviewer@confiroute.org"

        stu = db.query(User).filter(User.email == "student@confiroute.org").first()
        assert stu is not None and stu.role == "USER"

        # Argon2 hashes used, and existing hashes are preserved without unnecessary overwrites
        for u in (stu, revs[0], admins[0]):
            assert u.password_hash.startswith("$argon2")
            assert u.password_hash == hashes_before[u.email]

        assert verify_password("StudentPass123!", stu.password_hash)
        assert verify_password("ReviewerPass123!", revs[0].password_hash)
        assert verify_password("AdminPass123!", admins[0].password_hash)

        # Existing registered user preserved untouched; legacy extra admin safely demoted to USER without deletion
        existing_u = db.query(User).filter(User.email == "existing.student@example.com").first()
        assert existing_u is not None and existing_u.role == "USER"
        assert existing_u.password_hash == hashes_before["existing.student@example.com"]
        assert verify_password("ExistingPass123!", existing_u.password_hash)

        legacy_u = db.query(User).filter(User.email == "legacy.admin@example.com").first()
        assert legacy_u is not None and legacy_u.role == "USER"
        assert verify_password("LegacyPass123!", legacy_u.password_hash)


def test_conversations_request_review_reviewer_isolation_and_admin_assignment(test_client):
    client, database = test_client
    from backend.app.models.case import ReviewAssignment
    from backend.app.models.user import User

    with database.SessionLocal() as db:
        rev_id = db.query(User).filter(User.email == "reviewer@confiroute.org").first().id
        adm_id = db.query(User).filter(User.email == "admin@confiroute.org").first().id

    # Weak password on registration rejected
    weak_reg = client.post(
        "/api/auth/register",
        json={"name": "Weak", "email": "weak@example.com", "password": "password"},
    )
    assert weak_reg.status_code == 422

    u1_tok = client.post(
        "/api/auth/register",
        json={"name": "Conv User 1", "email": "conv1@example.com", "password": "ConvUser1!"},
    ).json()["access_token"]
    u2_tok = client.post(
        "/api/auth/register",
        json={"name": "Conv User 2", "email": "conv2@example.com", "password": "ConvUser2!"},
    ).json()["access_token"]
    rev_tok = _login(client, "reviewer@confiroute.org", "ReviewerPass123!", portal="REVIEWER").json()["access_token"]
    adm_tok = _login(client, "admin@confiroute.org", "AdminPass123!", portal="ADMIN").json()["access_token"]

    u1_hdr = {"Authorization": f"Bearer {u1_tok}"}
    u2_hdr = {"Authorization": f"Bearer {u2_tok}"}
    r_hdr = {"Authorization": f"Bearer {rev_tok}"}
    a_hdr = {"Authorization": f"Bearer {adm_tok}"}

    # Turn 1 creates a persisted conversation
    c1 = client.post(
        "/api/ask",
        json={"question": "What is diabetes?", "subject": "General"},
        headers=u1_hdr,
    )
    assert c1.status_code == 200
    c1_data = c1.json()
    conv_id = c1_data["conversation_id"]
    assert conv_id is not None

    # Turn 2 continues same conversation using persisted context
    c2 = client.post(
        "/api/ask",
        json={"question": "What are its symptoms?", "subject": "General", "conversation_id": conv_id},
        headers=u1_hdr,
    )
    assert c2.status_code == 200
    assert c2.json()["conversation_id"] == conv_id
    assert "diabetes" in c2.json()["reason"].lower()

    # Conversation detail & cross-user isolation
    convs = client.get("/api/conversations", headers=u1_hdr).json()
    assert any(c["id"] == conv_id and c["case_count"] == 2 for c in convs)
    detail = client.get(f"/api/conversations/{conv_id}", headers=u1_hdr).json()
    assert len(detail["messages"]) == 4
    assert client.get(f"/api/conversations/{conv_id}", headers=u2_hdr).status_code == 403
    assert (
        client.post(
            "/api/ask",
            json={"question": "What is asthma?", "conversation_id": conv_id},
            headers=u2_hdr,
        ).status_code
        == 403
    )

    # User requests human review on an answered case; duplicate request returns 409; other user gets 403
    assert client.post(f"/api/cases/{c1_data['id']}/request-review", headers=u2_hdr).status_code == 403
    req_rev = client.post(
        f"/api/cases/{c1_data['id']}/request-review",
        json={"reason": "Want clinical verification"},
        headers=u1_hdr,
    )
    assert req_rev.status_code == 200
    assert req_rev.json()["status"] == "pending"
    assert client.post(f"/api/cases/{c1_data['id']}/request-review", headers=u1_hdr).status_code == 409

    # Reviewer claims case; standard USER cannot claim/release/review
    assert client.post(f"/api/review/{c1_data['id']}/claim", headers=u2_hdr).status_code == 403
    assert client.post(f"/api/review/{c1_data['id']}/claim", headers=r_hdr).status_code == 200

    # Admin views all cases & reassigns case from Reviewer to Admin
    assert client.get("/api/admin/cases", headers=u1_hdr).status_code == 403
    assert client.get("/api/admin/cases", headers=r_hdr).status_code == 403
    all_cases = client.get("/api/admin/cases", headers=a_hdr)
    assert all_cases.status_code == 200
    assert all_cases.json()["total"] >= 2

    assert (
        client.post(
            f"/api/admin/cases/{c1_data['id']}/assign",
            json={"reviewer_id": adm_id},
            headers=r_hdr,
        ).status_code
        == 403
    )
    reassigned = client.post(
        f"/api/admin/cases/{c1_data['id']}/assign",
        json={"reviewer_id": adm_id, "note": "Escalated to clinical admin"},
        headers=a_hdr,
    )
    assert reassigned.status_code == 200
    assert reassigned.json()["claimed_by"] == "ConfiRoute Administrator"
    assert reassigned.json()["assigned_by"] == "ConfiRoute Administrator"

    # Now fixed Reviewer cannot override Admin claim (409), and Admin approves
    assert (
        client.post(
            f"/api/review/{c1_data['id']}",
            json={"decision": "approve", "note": "Previous reviewer"},
            headers=r_hdr,
        ).status_code
        == 409
    )
    done = client.post(
        f"/api/review/{c1_data['id']}",
        json={"decision": "approve", "note": "Verified by administrator"},
        headers=a_hdr,
    )
    assert done.status_code == 200 and done.json()["status"] == "resolved"

    # Verify ReviewAssignment history persisted and ReviewStats includes total_received
    stats = client.get("/api/review/stats", headers=r_hdr).json()
    assert stats["total_received"] >= 1
    with database.SessionLocal() as db:
        assigns = db.query(ReviewAssignment).filter(ReviewAssignment.case_id == c1_data["id"]).all()
        assert len(assigns) >= 2
        assert any(a.assignment_type == "admin_reassign" and a.reviewer_id == adm_id for a in assigns)
        assert any(a.assignment_type == "claim" and a.reviewer_id == rev_id for a in assigns)

