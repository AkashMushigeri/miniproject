"""Fit Isotonic calibration models on the separate medmcqa_cal partition."""

from __future__ import annotations

from datetime import datetime, timezone
import json
from pathlib import Path

import joblib
import numpy as np
from sklearn.isotonic import IsotonicRegression
from sklearn.metrics import brier_score_loss

from ml.build_index import load_jsonl
from ml.features import extract_tier1_option_features, extract_tier2_option_features
from ml.train_tier1 import softmax

PROJECT_ROOT = Path(__file__).resolve().parents[1]
PROCESSED_DIR = PROJECT_ROOT / "data" / "processed"
ARTIFACTS_DIR = PROJECT_ROOT / "artifacts"


def expected_calibration_error(y_true: np.ndarray, y_prob: np.ndarray, n_bins: int = 10) -> float:
    bins = np.linspace(0.0, 1.0, n_bins + 1)
    ece = 0.0
    n = len(y_true)
    if n == 0:
        return 0.0
    for i in range(n_bins):
        lo, hi = bins[i], bins[i + 1]
        if i == n_bins - 1:
            mask = (y_prob >= lo) & (y_prob <= hi)
        else:
            mask = (y_prob >= lo) & (y_prob < hi)
        if np.any(mask):
            acc = float(np.mean(y_true[mask]))
            conf = float(np.mean(y_prob[mask]))
            ece += (np.sum(mask) / n) * abs(acc - conf)
    return float(ece)


def compute_mcq_signals_from_features(
    t1_feats: np.ndarray,
    t1_probs: np.ndarray,
    bm25_opt_scores: np.ndarray,
) -> tuple[int, float, float, float, float]:
    """Compute (pred_idx, s1, s2, s3, composite_c) consistently from extracted features."""
    pred_idx = int(np.argmax(t1_probs))
    sorted_p = np.sort(t1_probs)
    margin = float(sorted_p[-1] - sorted_p[-2]) if len(sorted_p) >= 2 else 0.0

    # S1: model probability of winning option
    s1 = float(np.clip(t1_probs[pred_idx], 0.05, 0.99))

    # S2: consistency across Tier1 LogReg, BM25-only evidence ranking, and TF-IDF-only similarity
    bm25_pred = int(np.argmax(bm25_opt_scores))
    tfidf_pred = int(np.argmax(t1_feats[:, 0] + 0.5 * t1_feats[:, 4]))
    agree = int(bm25_pred == pred_idx) + int(tfidf_pred == pred_idx) + 1  # 1..3
    if agree == 3:
        s2 = min(1.0, 0.85 + 0.15 * min(1.0, margin * 3.0))
    elif agree == 2:
        s2 = min(0.78, 0.60 + 0.15 * min(1.0, margin * 2.5))
    else:
        s2 = max(0.20, 0.30 + 0.12 * min(1.0, margin * 2.0))

    # S3: measured retrieval relevance and token overlap for the chosen option
    top_qo_sim = float(t1_feats[pred_idx, 2])
    ov_q_ev = float(t1_feats[pred_idx, 4])
    exact_hit = float(t1_feats[pred_idx, 6])
    s3 = float(np.clip(0.45 * min(1.0, top_qo_sim / 0.35) + 0.40 * ov_q_ev + 0.15 * exact_hit, 0.05, 0.99))

    composite = round(0.4 * s1 + 0.3 * s2 + 0.3 * s3, 4)
    return pred_idx, round(s1, 4), round(s2, 4), round(s3, 4), composite


def main(max_cal: int = 1200) -> None:
    docs = joblib.load(ARTIFACTS_DIR / "kb_docs.joblib")
    tfidf_bundle = joblib.load(ARTIFACTS_DIR / "tfidf_index.joblib")
    bm25_bundle = joblib.load(ARTIFACTS_DIR / "bm25_index.joblib")
    tier1_art = joblib.load(ARTIFACTS_DIR / "tier1_mcq_model.joblib")
    tier2_art = joblib.load(ARTIFACTS_DIR / "tier2_mcq_model.joblib")

    vec = tfidf_bundle["vectorizer"]
    mat = tfidf_bundle["matrix"]
    bm25 = bm25_bundle["bm25"]
    scaler = tier1_art["scaler"]
    clf1 = tier1_art["classifier"]
    clf2 = tier2_art["classifier"]

    cal_rows = load_jsonl(PROCESSED_DIR / "medmcqa_cal.jsonl")[:max_cal]
    print(f"[calibrate] Running calibration over {len(cal_rows)} held-out medmcqa_cal questions...")

    raw_s1_probs, raw_composites, t1_correct = [], [], []
    raw_t2_probs, t2_correct = [], []

    for r in cal_rows:
        t1_feats, _ = extract_tier1_option_features(
            r["question"], r["options"], r.get("subject", "General"), vec, mat, docs,
            exclude_fingerprint=r.get("fingerprint"),
        )
        t1_logits = clf1.decision_function(scaler.transform(t1_feats))
        t1_probs = softmax(t1_logits)

        t2_feats, _, bm25_opt_scores = extract_tier2_option_features(
            r["question"], r["options"], r.get("subject", "General"), t1_probs, vec, mat, bm25, docs,
            exclude_fingerprint=r.get("fingerprint"), t1_feats_precomputed=t1_feats,
        )
        pred_idx, s1, s2, s3, comp = compute_mcq_signals_from_features(t1_feats, t1_probs, bm25_opt_scores)
        gold_idx = int(r["correct_idx"])

        raw_s1_probs.append(s1)
        raw_composites.append(comp)
        t1_correct.append(1 if pred_idx == gold_idx else 0)

        t2_probs_4 = clf2.predict_proba(t2_feats)[:, 1]
        t2_norm = t2_probs_4 / max(1e-9, float(np.sum(t2_probs_4)))
        t2_pred = int(np.argmax(t2_norm))
        raw_t2_probs.append(float(t2_norm[t2_pred]))
        t2_correct.append(1 if t2_pred == gold_idx else 0)

    y_t1 = np.array(t1_correct, dtype=np.int64)
    p_s1 = np.array(raw_s1_probs, dtype=np.float64)
    p_comp = np.array(raw_composites, dtype=np.float64)
    y_t2 = np.array(t2_correct, dtype=np.int64)
    p_t2 = np.array(raw_t2_probs, dtype=np.float64)

    iso_s1 = IsotonicRegression(y_min=0.02, y_max=0.98, out_of_bounds="clip").fit(p_s1, y_t1)
    iso_comp = IsotonicRegression(y_min=0.02, y_max=0.98, out_of_bounds="clip").fit(p_comp, y_t1)
    iso_t2 = IsotonicRegression(y_min=0.02, y_max=0.98, out_of_bounds="clip").fit(p_t2, y_t2)

    cal_s1 = iso_s1.predict(p_s1)
    cal_comp = iso_comp.predict(p_comp)
    cal_t2 = iso_t2.predict(p_t2)

    metrics = {
        "cal_samples": len(cal_rows),
        "tier1_raw_brier": round(float(brier_score_loss(y_t1, p_s1)), 4),
        "tier1_cal_brier": round(float(brier_score_loss(y_t1, cal_s1)), 4),
        "tier1_raw_ece": round(expected_calibration_error(y_t1, p_s1), 4),
        "tier1_cal_ece": round(expected_calibration_error(y_t1, cal_s1), 4),
        "composite_raw_brier": round(float(brier_score_loss(y_t1, p_comp)), 4),
        "composite_cal_brier": round(float(brier_score_loss(y_t1, cal_comp)), 4),
        "tier2_raw_brier": round(float(brier_score_loss(y_t2, p_t2)), 4),
        "tier2_cal_brier": round(float(brier_score_loss(y_t2, cal_t2)), 4),
        "tier2_raw_ece": round(expected_calibration_error(y_t2, p_t2), 4),
        "tier2_cal_ece": round(expected_calibration_error(y_t2, cal_t2), 4),
    }

    artifact = {
        "calibrated_at": datetime.now(timezone.utc).isoformat(),
        "iso_s1": iso_s1,
        "iso_composite": iso_comp,
        "iso_tier2": iso_t2,
        "metrics": metrics,
    }
    out_path = ARTIFACTS_DIR / "calibrators.joblib"
    joblib.dump(artifact, out_path, compress=3)
    print(f"[calibrate] Saved {out_path}")
    print(f"[calibrate] Metrics: {json.dumps(metrics, indent=2)}")


if __name__ == "__main__":
    main()
