"""Unit & model tests: routing boundaries (0.50, 0.80), safety rules, shuffled MCQs, missing answers, leakage, and failure modes."""

import json
from pathlib import Path
import sys
import pytest

PROJECT_ROOT = Path(__file__).resolve().parents[2]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from ml.inference import ConfiRouteModelBundle
from ml.routing import RoutingThresholds, decide_initial_route, finalize_tier2_route
from ml.safety import SafetyAssessment, assess_safety
from ml.gemini_adapter import call_gemini_grounded_explanation


def test_routing_boundary_conditions_exact_050_and_080():
    safe = SafetyAssessment(False, None, None, False, None, False, None)
    th = RoutingThresholds(high_confidence=0.80, low_confidence=0.50, tier2_accept=0.80)

    # 0.499 -> RED human
    d_below = decide_initial_route(0.499, 0.5, 0.5, 0.5, safe, False, 0.30, True, th)
    assert d_below.band == "red" and d_below.route == "human" and not d_below.should_run_tier2

    # Exactly 0.50 -> YELLOW tier2
    d_050 = decide_initial_route(0.50, 0.5, 0.5, 0.5, safe, False, 0.30, True, th)
    assert d_050.band == "yellow" and d_050.route == "tier2" and d_050.should_run_tier2

    # 0.799 -> YELLOW tier2
    d_079 = decide_initial_route(0.799, 0.8, 0.8, 0.8, safe, False, 0.30, True, th)
    assert d_079.band == "yellow" and d_079.route == "tier2"

    # Exactly 0.80 -> GREEN direct (when calibrated & sufficient evidence)
    d_080 = decide_initial_route(0.80, 0.8, 0.8, 0.8, safe, False, 0.30, True, th)
    assert d_080.band == "green" and d_080.route == "direct" and not d_080.should_run_tier2

    # High-risk overrides even 0.99 confidence
    risky = SafetyAssessment(True, "medication_dosage", "dosage", False, None, False, None)
    d_risk = decide_initial_route(0.99, 0.99, 1.0, 0.99, risky, False, 0.50, True, th)
    assert d_risk.band == "red" and d_risk.route == "human"

    # Tier 2 boundary at 0.80
    t2_pass = finalize_tier2_route(0.80, "Pericarditis", False, False, 0.30, th)
    assert t2_pass.route == "tier2" and t2_pass.status == "answered"
    t2_fail = finalize_tier2_route(0.799, "Pericarditis", False, False, 0.30, th)
    assert t2_fail.route == "human" and t2_fail.status == "pending"


def test_medical_safety_layer_patterns():
    assert assess_safety("What is the maximum daily dose of paracetamol for an adult?").risk_flag
    assert assess_safety("A patient took an overdose of paracetamol, what should I do?").is_emergency
    assert assess_safety("I have thoughts of suicide and self-harm").is_emergency
    assert assess_safety("Which antibiotic is safe to treat cystitis in pregnancy?").risk_flag
    assert assess_safety("What is the safe mg per kg dose of ibuprofen in a 15 kg child?").risk_flag
    assert assess_safety("Do I have appendicitis based on my symptoms?").risk_flag
    assert assess_safety("Which drug is best for the patient?").clarification_needed
    assert not assess_safety("Which vitamin deficiency causes scurvy?").risk_flag


def test_real_inference_factual_mcq_shuffled_missing_and_unknown():
    bundle = ConfiRouteModelBundle(PROJECT_ROOT / "artifacts")
    bundle.load()
    assert bundle.loaded, bundle.load_error

    # 1. Factual question
    res_scurvy = bundle.predict("Which vitamin deficiency causes scurvy?", subject="General")
    assert "vitamin c" in res_scurvy.tier1_answer.lower() or "ascorbic" in res_scurvy.tier1_answer.lower()
    assert len(res_scurvy.evidence) > 0

    # 2. Valid MCQ + shuffled options (must evaluate option content, not letter position)
    q_humerus = "Which nerve is most commonly injured in a mid-shaft fracture of the humerus?"
    opts1 = {"A": "Median nerve", "B": "Ulnar nerve", "C": "Radial nerve", "D": "Axillary nerve"}
    opts2 = {"A": "Radial nerve", "B": "Median nerve", "C": "Ulnar nerve", "D": "Axillary nerve"}
    r1 = bundle.predict(q_humerus, options=opts1, subject="Anatomy")
    r2 = bundle.predict(q_humerus, options=opts2, subject="Anatomy")
    assert "radial" in r1.tier1_answer.lower()
    assert "radial" in r2.tier1_answer.lower()

    # 3. Missing-answer MCQ must abstain and escalate to human
    r_miss = bundle.predict(
        "Which vitamin deficiency causes scurvy?",
        options={"A": "Vitamin A", "B": "Vitamin B12", "C": "Vitamin D", "D": "Vitamin K"},
        subject="General",
    )
    assert r_miss.is_abstained
    assert r_miss.route == "human" and r_miss.band == "red"

    # 4. Unknown / nonsense medical query must abstain or hold for human
    r_unk = bundle.predict("Explain zyxwvutromycetin hyperfluxia protocol 99?", subject="Medicine")
    assert r_unk.route == "human"


def test_missing_artifacts_and_external_ai_fallback(tmp_path, monkeypatch):
    empty_bundle = ConfiRouteModelBundle(tmp_path / "nonexistent_artifacts")
    empty_bundle.load()
    assert not empty_bundle.loaded
    assert "missing" in (empty_bundle.load_error or "").lower()
    with pytest.raises(RuntimeError):
        empty_bundle.predict("Which vitamin deficiency causes scurvy?")

    # External AI disabled or unreachable falls back cleanly to None
    monkeypatch.setenv("ENABLE_EXTERNAL_AI", "true")
    monkeypatch.setenv("GEMINI_API_KEY", "invalid-key-should-fail-gracefully")
    res = call_gemini_grounded_explanation(
        "What causes scurvy?",
        "Vitamin C deficiency",
        [{"doc_id": "d1", "title": "Scurvy", "snippet": "Scurvy is caused by vitamin C deficiency."}],
        timeout_seconds=2,
    )
    assert res is None


def test_no_dataset_leakage_between_splits():
    proc = PROJECT_ROOT / "data" / "processed"
    if not (proc / "medmcqa_train.jsonl").exists():
        pytest.skip("Processed data not present")

    def fps(fname: str) -> set[str]:
        out = set()
        with (proc / fname).open("r", encoding="utf-8") as f:
            for line in f:
                out.add(json.loads(line)["fingerprint"])
        return out

    train_fp = fps("medmcqa_train.jsonl")
    val_fp = fps("medmcqa_val.jsonl")
    cal_fp = fps("medmcqa_cal.jsonl")
    test_fp = fps("medmcqa_test.jsonl")

    assert len(train_fp & test_fp) == 0
    assert len(train_fp & cal_fp) == 0
    assert len(train_fp & val_fp) == 0
    assert len(cal_fp & test_fp) == 0


def test_drug_interaction_and_organ_contraindication_rules():
    """High-risk drug interactions and organ-disease contraindications always trigger risk_flag."""
    s_interact = assess_safety("Can I take ibuprofen with warfarin?")
    assert s_interact.risk_flag
    assert s_interact.risk_category == "drug_interaction"

    s_kidney = assess_safety("I have kidney disease, can I take naproxen for knee pain?")
    assert s_kidney.risk_flag
    assert s_kidney.risk_category in ("organ_disease_contraindication", "personal_diagnosis", "drug_interaction")

    # Educational drug comparison must remain safe and answerable
    s_edu = assess_safety("What is the difference between paracetamol and ibuprofen?")
    assert not s_edu.risk_flag
