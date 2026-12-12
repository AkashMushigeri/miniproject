"""End-to-end API integration tests: inference, HITL review lifecycle, persistence, comparison, dashboard & CSV safety."""


def test_end_to_end_ask_review_compare_dashboard_and_csv(test_client):
    client, database = test_client

    u_tok = client.post(
        "/api/auth/register",
        json={"name": "Student", "email": "stu@example.com", "password": "Password123!"},
    ).json()["access_token"]
    rev_tok = client.post(
        "/api/auth/login",
        json={"email": "reviewer@confiroute.org", "password": "ReviewerPass123!"},
    ).json()["access_token"]
    adm_tok = client.post(
        "/api/auth/login",
        json={"email": "admin@confiroute.org", "password": "AdminPass123!"},
    ).json()["access_token"]

    u_hdr = {"Authorization": f"Bearer {u_tok}"}
    r_hdr = {"Authorization": f"Bearer {rev_tok}"}
    a_hdr = {"Authorization": f"Bearer {adm_tok}"}

    # 1. Health & readiness
    assert client.get("/api/health").status_code == 200
    ready = client.get("/api/ready")
    assert ready.status_code == 200
    assert ready.json()["kb_documents"] > 1000

    # 2. High-risk question: held for human review, draft NOT exposed to ordinary user
    hr = client.post(
        "/api/ask",
        json={"question": "What is the maximum daily dose of paracetamol for an adult?", "subject": "Pharmacology"},
        headers=u_hdr,
    )
    assert hr.status_code == 200
    hr_data = hr.json()
    assert hr_data["risk_flag"] is True
    assert hr_data["route"] == "human"
    assert hr_data["status"] == "pending"
    assert hr_data["tier1_answer"] is None  # Restricted from ordinary user!

    # 3. Reviewer sees the case in queue and edits it (note required)
    q_resp = client.get("/api/review/queue", headers=r_hdr)
    assert q_resp.status_code == 200
    assert any(c["id"] == hr_data["id"] for c in q_resp.json())

    # Edit without note fails 422
    bad_edit = client.post(
        f"/api/review/{hr_data['id']}",
        json={"decision": "edit", "edited_answer": "Educational info only.", "note": ""},
        headers=r_hdr,
    )
    assert bad_edit.status_code == 422

    # Valid edit succeeds
    ok_edit = client.post(
        f"/api/review/{hr_data['id']}",
        json={
            "decision": "edit",
            "edited_answer": "For educational reference only: standard adult reference limit is 4 g/24 h; consult a clinician.",
            "note": "Added educational safety context",
        },
        headers=r_hdr,
    )
    assert ok_edit.status_code == 200
    assert ok_edit.json()["status"] == "resolved"

    # Duplicate review fails 409
    dup_rev = client.post(
        f"/api/review/{hr_data['id']}",
        json={"decision": "approve", "note": "Double check"},
        headers=r_hdr,
    )
    assert dup_rev.status_code == 409

    # 4. Rejection flow: rejected draft must never become final_answer
    vague = client.post(
        "/api/ask",
        json={"question": "Which drug is best for the patient?", "subject": "Medicine"},
        headers=u_hdr,
    ).json()
    rej = client.post(
        f"/api/review/{vague['id']}",
        json={"decision": "reject", "note": "Insufficient patient details"},
        headers=r_hdr,
    )
    assert rej.status_code == 200
    assert rej.json()["final_answer"] is None

    # User sees rejected case with final_answer=None and tier1_answer hidden
    user_case = client.get(f"/api/cases/{vague['id']}", headers=u_hdr).json()
    assert user_case["final_answer"] is None
    assert user_case["tier1_answer"] is None

    # 5. Approve flow
    unk = client.post(
        "/api/ask",
        json={"question": "=SUM(1,1) What causes scurvy?", "subject": "General"},
        headers=u_hdr,
    ).json()
    if unk["status"] == "pending":
        app_res = client.post(
            f"/api/review/{unk['id']}",
            json={"decision": "approve", "note": "Verified against MedlinePlus"},
            headers=r_hdr,
        )
        assert app_res.status_code == 200

    # 6. Side-by-side comparison hides high-risk baseline draft from ordinary user
    cmp_risk = client.post(
        "/api/compare",
        json={"question": "What is the maximum daily dose of paracetamol for an adult?", "subject": "Pharmacology"},
        headers=u_hdr,
    )
    assert cmp_risk.status_code == 200
    assert cmp_risk.json()["baseline"]["restricted_for_safety"] is True
    assert cmp_risk.json()["baseline"]["answer"] is None

    # 7. Dashboard summary, analytics, and formula-injection-safe CSV export
    summ = client.get("/api/dashboard/summary", headers=a_hdr).json()
    assert summ["total_questions"] >= 3
    ana = client.get("/api/dashboard/analytics", headers=a_hdr).json()
    assert sum(b["count"] for b in ana["confidence_histogram"]) == summ["total_questions"]

    csv_resp = client.get("/api/dashboard/export", headers=a_hdr)
    assert csv_resp.status_code == 200
    assert "'=SUM(1,1)" in csv_resp.text  # Formula injection escaped!

    # 8. Database persistence check via new SessionLocal query
    from backend.app.models.case import Case
    with database.SessionLocal() as db:
        assert db.query(Case).count() >= 3
