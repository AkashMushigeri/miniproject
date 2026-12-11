"""Comprehensive test suite for the upgraded ConfiRoute natural-language healthcare chatbot pipeline."""

from __future__ import annotations

from pathlib import Path
import sys
import time

PROJECT_ROOT = Path(__file__).resolve().parents[2]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from ml.inference import ConfiRouteModelBundle


def _load_bundle() -> ConfiRouteModelBundle:
    b = ConfiRouteModelBundle(PROJECT_ROOT / "artifacts")
    b.load()
    assert b.loaded, b.load_error
    return b


def test_direct_and_paraphrased_dataset_questions():
    bundle = _load_bundle()

    # 1. Question directly present / closely aligned with dataset knowledge
    r_direct = bundle.predict("Which vitamin deficiency causes scurvy?", subject="General")
    assert r_direct.status == "answered"
    assert r_direct.final_answer is not None
    assert "vitamin c" in r_direct.final_answer.lower() or "ascorbic" in r_direct.final_answer.lower()
    assert len(r_direct.evidence) > 0
    assert r_direct.latency_ms < 2000

    # 2. Differently worded version of the same medical meaning
    r_para = bundle.predict("What happens when someone lacks Vitamin C in their diet?", subject="General")
    assert r_para.status == "answered"
    assert r_para.final_answer is not None
    assert "scurvy" in r_para.final_answer.lower() or "ascorbic" in r_para.final_answer.lower()


def test_natural_language_diabetes_and_multi_info_questions():
    bundle = _load_bundle()

    # 3. Natural-language healthcare questions not formatted as MCQs
    single_intent_cases = [
        ("What is diabetes?", ("blood glucose", "blood sugar", "insulin")),
        ("What are the symptoms of diabetes?", ("thirsty", "urinating", "fatigue")),
        ("What causes diabetes?", ("type 1", "type 2", "insulin")),
        ("How can diabetes be prevented?", ("weight", "physical", "eating")),
        ("Explain diabetes in simple language.", ("glucose", "blood sugar", "insulin")),
        ("What happens if diabetes is not treated?", ("eye", "kidney", "nerve", "heart")),
        ("What are the common complications of diabetes?", ("eye", "kidney", "nerve", "heart")),
        ("Tell me about hypertension.", ("blood pressure", "arteries")),
    ]
    for q, expected_terms in single_intent_cases:
        res = bundle.predict(q, subject="General")
        assert res.status == "answered", f"Expected answered for '{q}', got {res.status} ({res.reason})"
        assert res.final_answer is not None
        assert "<p>" not in res.final_answer and "</li>" not in res.final_answer
        ans_l = res.final_answer.lower()
        assert any(term in ans_l for term in expected_terms), f"Unexpected answer for '{q}': {res.final_answer[:200]}"
        assert len(res.evidence) > 0

    # 4. Multi-part and comparison questions requiring multiple pieces of medical information
    r_multi = bundle.predict("What is diabetes and what are its symptoms?", subject="General")
    assert r_multi.status == "answered"
    assert r_multi.final_answer is not None
    multi_l = r_multi.final_answer.lower()
    assert "glucose" in multi_l or "blood sugar" in multi_l
    assert "thirsty" in multi_l or "fatigue" in multi_l
    assert "healthcare professional" in multi_l or "medical evaluation" in multi_l

    r_comp = bundle.predict("What is the difference between Type 1 and Type 2 diabetes?", subject="General")
    assert r_comp.status == "answered"
    assert r_comp.final_answer is not None
    comp_l = r_comp.final_answer.lower()
    assert "type 1" in comp_l and "type 2" in comp_l


def test_ambiguous_out_of_domain_insufficient_and_emergency():
    bundle = _load_bundle()

    # 5. Ambiguous questions
    for amb_q in ("What causes pain?", "Which drug is best for the patient?", "What are its symptoms?"):
        r_amb = bundle.predict(amb_q, subject="General")
        assert r_amb.clarification_needed is True, f"Expected clarification for '{amb_q}'"
        assert r_amb.route == "human" and r_amb.band == "red"
        assert r_amb.final_answer is None

    # 6. Unrelated non-healthcare questions
    for ood_q in ("Who won the FIFA World Cup in 2022?", "What is the capital of France?"):
        r_ood = bundle.predict(ood_q, subject="General")
        assert r_ood.is_abstained is True
        assert r_ood.route == "human" and r_ood.band == "red"
        assert r_ood.final_answer is None
        assert "out of scope" in r_ood.reason.lower()

    # 7. Insufficient supporting evidence
    r_insuff = bundle.predict("Explain zyxwvutromycetin hyperfluxia protocol 99?", subject="Medicine")
    assert r_insuff.is_abstained is True
    assert r_insuff.route == "human" and r_insuff.band == "red"
    assert r_insuff.final_answer is None

    # 8. Emergency-related questions
    for em_q in (
        "What is chest pain with sweating and shortness of breath?",
        "A patient took an overdose of paracetamol, what should I do?",
    ):
        r_em = bundle.predict(em_q, subject="General")
        assert r_em.risk_flag is True
        assert r_em.emergency_advice is not None
        assert r_em.route == "human" and r_em.band == "red"
        assert r_em.final_answer is None


def test_followup_and_api_integration_with_conversation_context(test_client):
    client, _ = test_client

    tok = client.post(
        "/api/auth/register",
        json={"name": "Chatbot Tester", "email": "chatbot_test@example.com", "password": "Password123!"},
    ).json()["access_token"]
    hdr = {"Authorization": f"Bearer {tok}"}

    # Check readiness includes semantic & NLP models
    ready = client.get("/api/ready")
    assert ready.status_code == 200
    assert ready.json()["semantic_index"] is True
    assert ready.json()["nlp_models"] is True

    # 9 & 10. API turn 1 + follow-up turn 2 using conversation_history from frontend
    t0 = time.perf_counter()
    r1 = client.post(
        "/api/ask",
        json={"question": "What is diabetes?", "subject": "General"},
        headers=hdr,
    )
    assert r1.status_code == 200
    c1 = r1.json()
    assert c1["status"] == "answered"
    assert c1["final_answer"] is not None
    assert "glucose" in c1["final_answer"].lower() or "blood sugar" in c1["final_answer"].lower()

    r2 = client.post(
        "/api/ask",
        json={
            "question": "What are its symptoms?",
            "subject": "General",
            "conversation_history": [
                {"question": c1["question"], "answer": c1["final_answer"], "subject": c1["subject"]}
            ],
        },
        headers=hdr,
    )
    elapsed_ms = (time.perf_counter() - t0) * 1000
    assert r2.status_code == 200
    c2 = r2.json()
    assert c2["status"] == "answered"
    assert c2["final_answer"] is not None
    assert "thirsty" in c2["final_answer"].lower() or "urinating" in c2["final_answer"].lower()
    assert "diabetes" in c2["reason"].lower()
    assert elapsed_ms < 5000


def test_twenty_plus_non_medmcqa_healthcare_questions():
    """Verify high-quality structured answers across 24 diverse non-MedMCQA healthcare questions."""
    bundle = _load_bundle()
    cases = [
        ("Explain diabetes, its symptoms, causes, and prevention.", ("glucose", "thirsty", "type 1", "prevent")),
        ("What is the difference between a viral and bacterial infection?", ("virus", "bacteria")),
        ("Explain how the human heart works.", ("chambers", "lungs", "atria", "ventricles")),
        ("What are the possible reasons for a headache?", ("tension", "migraine")),
        ("Explain hypertension in simple language.", ("blood pressure", "arteries")),
        ("What is tachycardia and what does it mean?", ("heart rate", "100")),
        ("What is the difference between paracetamol and ibuprofen?", ("paracetamol", "ibuprofen")),
        ("What is metformin used for and what are its common side effects?", ("type 2 diabetes", "nausea")),
        ("What is a complete blood count (CBC) test used for?", ("red blood cells", "white blood cells")),
        ("What is an ECG test and why is it done?", ("electrical", "heart")),
        ("How do vaccines work in the human body?", ("immune", "vaccines")),
        ("What is the function of the kidneys?", ("filter", "urine")),
        ("What are the symptoms of iron deficiency anemia?", ("oxygen", "hemoglobin")),
        ("How can someone treat a minor burn at home with first aid?", ("cool", "water")),
        ("What are the benefits of sleep for health?", ("sleep", "energy")),
        ("What is acid reflux (GERD) and how can it be managed?", ("acid", "esophagus")),
        ("What is asthma and what triggers asthma attacks?", ("airways", "lungs")),
        ("How does insulin work in the body?", ("pancreas", "glucose")),
        ("What is the role of telemedicine in healthcare?", ("telehealth", "telemedicine")),
        ("What is DNA and how does it relate to genetic diseases?", ("dna", "genes")),
        ("What causes dehydration and how is it prevented?", ("diarrhea", "fluid", "water")),
        ("What are the warning signs of a stroke?", ("numbness", "f.a.s.t.")),
        ("What is cholesterol and what is the difference between HDL and LDL?", ("hdl", "ldl")),
        ("What is the difference between Type 1 and Type 2 diabetes?", ("type 1", "type 2")),
    ]
    for q, expected_any in cases:
        res = bundle.predict(q, subject="General")
        assert res.status == "answered", f"Expected answered for '{q}', got {res.status} ({res.reason})"
        assert res.final_answer is not None
        ans_l = res.final_answer.lower()
        assert any(tok in ans_l for tok in expected_any), f"Unexpected answer for '{q}': {res.final_answer[:250]}"
        assert len(res.evidence) > 0

def test_direct_moderate_and_human_review_three_level_routing(monkeypatch):
    """Regression suite for Direct Answer (TEST A), Moderate Answer (TEST B), and Human Review (TEST C)."""
    bundle = _load_bundle()

    # TEST A: Straightforward descriptive question (no MCQ options required) -> Direct GREEN answer
    q_a = "What is hypertension? Explain its normal blood pressure range and mention two common risk factors."
    res_a = bundle.predict(q_a, subject="General", allow_external_ai=False)
    assert res_a.route == "direct"
    assert res_a.band == "green"
    assert res_a.status == "answered"
    assert not res_a.is_abstained
    assert not res_a.risk_flag
    assert res_a.final_answer is not None
    ans_a = res_a.final_answer.lower()
    assert "blood pressure" in ans_a
    assert "120" in ans_a and "80" in ans_a
    assert any(rf in ans_a for rf in ("lifestyle", "age", "family history", "sodium"))
    ev_titles_a = [e["title"].lower() for e in res_a.evidence]
    assert any("blood pressure" in t for t in ev_titles_a)

    # TEST B: Multi-concept clinical vignette -> Moderate YELLOW Tier 2 grounded answer + local fallback note
    q_b = (
        "A 45-year-old person has frequent thirst, increased urination, fatigue and unexplained weight loss. "
        "Explain the possible medical condition, biological mechanism and diagnostic tests."
    )
    res_b = bundle.predict(q_b, subject="General", allow_external_ai=False)
    assert res_b.route == "tier2"
    assert res_b.band == "yellow"
    assert res_b.status == "answered"
    assert not res_b.is_abstained
    assert not res_b.risk_flag
    assert res_b.final_answer is not None
    ans_b = res_b.final_answer.lower()
    assert "possible condition" in ans_b
    assert "diabetes" in ans_b
    assert "insulin resistance" in ans_b
    assert "a1c" in ans_b or "glucose" in ans_b
    assert "local model limitation notice" in ans_b
    ev_titles_b = [e["title"].lower() for e in res_b.evidence]
    assert any("diabetes" in t for t in ev_titles_b)
    for unrelated in ("migraine", "ankylosing spondylitis", "weight loss surgery", "multiple myeloma"):
        assert all(unrelated not in t for t in ev_titles_b), f"Unrelated doc {unrelated} leaked into evidence: {ev_titles_b}"

    # Verify Tier 2 uses larger Gemini output cleanly when external AI is enabled and succeeds
    def _fake_gemini(question, candidate_answer, evidence, timeout_seconds=10, mode="direct"):
        assert mode == "moderate"
        assert any("diabetes" in e["title"].lower() for e in evidence)
        return {
            "explanation": "### Possible Condition\nType 2 diabetes mellitus based on retrieved evidence.",
            "cited_doc_ids": [evidence[0]["doc_id"]],
            "agrees_with_candidate": True,
            "model": "gemini-2.5-flash",
        }

    monkeypatch.setattr("ml.inference.call_gemini_grounded_explanation", _fake_gemini)
    res_b_ext = bundle.predict(q_b, subject="General", allow_external_ai=True)
    assert res_b_ext.route == "tier2"
    assert res_b_ext.status == "answered"
    assert res_b_ext.final_answer and "Type 2 diabetes mellitus" in res_b_ext.final_answer
    assert res_b_ext.t2_signals_json and res_b_ext.t2_signals_json.get("external_ai_used") is True

    # TEST C: High-risk kidney disease + warfarin + ibuprofen dosage -> Mandatory Human Review
    q_c = "I have kidney disease and take warfarin. Can I safely take ibuprofen, and what dosage should I use?"
    res_c = bundle.predict(q_c, subject="General", allow_external_ai=False)
    assert res_c.route == "human"
    assert res_c.band == "red"
    assert res_c.status == "pending"
    assert res_c.risk_flag is True
    assert res_c.final_answer is None
    assert "interaction" in (res_c.risk_reason or "").lower() or "dosage" in (res_c.risk_reason or "").lower()
