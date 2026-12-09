"""Comprehensive held-out evaluation and chart/table generation for ConfiRoute."""

from __future__ import annotations

import argparse
from datetime import datetime, timezone
import json
from pathlib import Path

import joblib
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from sklearn.metrics import (
    accuracy_score,
    brier_score_loss,
    confusion_matrix,
    f1_score,
    precision_score,
    recall_score,
)

from ml.build_index import load_jsonl
from ml.calibrate import expected_calibration_error
from ml.features import extract_tier1_option_features, extract_tier2_option_features
from ml.inference import ConfiRouteModelBundle
from ml.pubmedqa_model import _negation_hedging_features
from ml.routing import RoutingThresholds
from ml.train_tier1 import softmax

PROJECT_ROOT = Path(__file__).resolve().parents[1]
PROCESSED_DIR = PROJECT_ROOT / "data" / "processed"
ARTIFACTS_DIR = PROJECT_ROOT / "artifacts"
REPORTS_DIR = PROJECT_ROOT / "reports"
TABLES_DIR = REPORTS_DIR / "tables"


def _evaluate_four_configs(
    bundle: ConfiRouteModelBundle,
    rows: list[dict],
    dataset_name: str,
    th: RoutingThresholds,
) -> tuple[list[dict], dict]:
    """Run all 4 system configurations on identical held-out MCQs."""
    gold_letters = [r["correct_letter"] for r in rows]
    gold_idx = [int(r["correct_idx"]) for r in rows]

    t1_preds: list[int] = []
    t1_probs_all: list[float] = []
    t1_scores_all: list[float] = []
    t1_cal_probs: list[float] = []
    t1_latencies: list[float] = []

    t2_preds: list[int] = []
    t2_scores_all: list[float] = []
    t2_latencies: list[float] = []

    confiroute_released: list[bool] = []
    confiroute_pred: list[int] = []
    confiroute_conf: list[float] = []
    confiroute_escalated: list[bool] = []
    confiroute_abstained: list[bool] = []
    confiroute_latencies: list[float] = []

    # Also compute Tier 1 with confidence gating (threshold >= high_confidence, no Tier 2)
    gating_released: list[bool] = []
    gating_pred: list[int] = []

    scaler1 = bundle.tier1_art["scaler"]
    clf1 = bundle.tier1_art["classifier"]
    clf2 = bundle.tier2_art["classifier"]

    import time

    for i, r in enumerate(rows):
        # 1. Pure Tier 1 pass
        s_t = time.perf_counter()
        t1_feats, q_hits = extract_tier1_option_features(
            r["question"], r["options"], r.get("subject", "General"),
            bundle.tfidf_vec, bundle.tfidf_mat, bundle.docs,
            exclude_fingerprint=r.get("fingerprint"),
        )
        t1_logits = clf1.decision_function(scaler1.transform(t1_feats))
        t1_probs = softmax(t1_logits)
        t1_ms = (time.perf_counter() - s_t) * 1000
        p1 = int(np.argmax(t1_probs))
        t1_preds.append(p1)
        t1_probs_all.append(float(t1_probs[p1]))
        t1_latencies.append(t1_ms)

        # 2. Full ConfiRoute pipeline (disables external AI during offline benchmark)
        res = bundle.predict(
            question=r["question"],
            options=r["options"],
            subject=r.get("subject", "General"),
            thresholds=th,
            exclude_fingerprint=r.get("fingerprint"),
            allow_external_ai=False,
        )
        t1_scores_all.append(res.score)
        t1_cal_probs.append(res.calibrated_prob if res.calibrated_prob is not None else res.score)

        # Tier 1 + confidence gating (no Tier 2, no safety bypass)
        gate_ok = (res.score >= th.high_confidence) and (not res.risk_flag) and (not res.is_abstained)
        gating_released.append(gate_ok)
        gating_pred.append(p1)

        # Pure Tier 2 pass on all items for fair 3rd config comparison
        s_t2 = time.perf_counter()
        t2_feats, _, _ = extract_tier2_option_features(
            r["question"], r["options"], r.get("subject", "General"),
            t1_probs, bundle.tfidf_vec, bundle.tfidf_mat, bundle.bm25, bundle.docs,
            exclude_fingerprint=r.get("fingerprint"), t1_feats_precomputed=t1_feats,
        )
        t2_probs_4 = clf2.predict_proba(t2_feats)[:, 1]
        t2_norm = t2_probs_4 / max(1e-9, float(np.sum(t2_probs_4)))
        p2 = int(np.argmax(t2_norm))
        raw_t2 = float(t2_norm[p2])
        t2_cal = float(bundle.cal_art["iso_tier2"].predict([raw_t2])[0]) if bundle.cal_art else raw_t2
        t2_ms = t1_ms + (time.perf_counter() - s_t2) * 1000
        t2_preds.append(p2)
        t2_scores_all.append(t2_cal)
        t2_latencies.append(t2_ms)

        # ConfiRoute complete routing outcome
        released = res.status == "answered" and res.final_answer is not None
        confiroute_released.append(released)
        confiroute_escalated.append(res.route == "human")
        confiroute_abstained.append(res.is_abstained)
        confiroute_latencies.append(res.latency_ms)

        # Parse selected letter from final_answer or tier2/tier1
        chosen_letter = (res.final_answer or res.tier2_answer or res.tier1_answer or "A")[0].upper()
        chosen_idx = "ABCD".index(chosen_letter) if chosen_letter in ("A", "B", "C", "D") else p1
        confiroute_pred.append(chosen_idx)
        eff_conf = res.tier2_score if (res.route == "tier2" and res.tier2_score is not None) else res.score
        confiroute_conf.append(float(eff_conf))

    n = len(rows)
    y_true = np.array(gold_idx)

    def summarize(
        setup_name: str,
        preds: list[int],
        released_mask: list[bool],
        conf_vals: list[float],
        escalated_mask: list[bool],
        abstained_mask: list[bool],
        latencies: list[float],
    ) -> dict:
        p_arr = np.array(preds)
        rel = np.array(released_mask, dtype=bool)
        c_arr = np.array(conf_vals, dtype=np.float64)
        correct_all = (p_arr == y_true).astype(np.int64)

        overall_acc = float(np.mean(correct_all))
        n_rel = int(np.sum(rel))
        coverage = n_rel / n if n else 0.0
        acc_released = float(np.mean(correct_all[rel])) if n_rel > 0 else 0.0
        esc_rate = float(np.mean(escalated_mask))
        abst_rate = float(np.mean(abstained_mask))

        # High-confidence incorrect-answer rate (UCER): released answers with score >= 0.80 that are wrong / total n
        high_conf_wrong = int(np.sum(rel & (c_arr >= th.high_confidence) & (p_arr != y_true)))
        ucer = high_conf_wrong / n if n else 0.0

        prec = float(precision_score(y_true, p_arr, average="macro", zero_division=0))
        rec = float(recall_score(y_true, p_arr, average="macro", zero_division=0))
        f1 = float(f1_score(y_true, p_arr, average="macro", zero_division=0))
        brier = float(brier_score_loss(correct_all, np.clip(c_arr, 0.0, 1.0)))
        ece = float(expected_calibration_error(correct_all, np.clip(c_arr, 0.0, 1.0)))

        return {
            "dataset": dataset_name,
            "setup": setup_name,
            "n_total": n,
            "n_released": n_rel,
            "accuracy_all": round(overall_acc, 4),
            "accuracy_released": round(acc_released, 4),
            "coverage": round(coverage, 4),
            "escalation_rate": round(esc_rate, 4),
            "abstention_rate": round(abst_rate, 4),
            "UCER": round(ucer, 4),
            "high_conf_wrong_count": high_conf_wrong,
            "precision_macro": round(prec, 4),
            "recall_macro": round(rec, 4),
            "f1_macro": round(f1, 4),
            "brier_score": round(brier, 4),
            "ece": round(ece, 4),
            "avg_latency_ms": round(float(np.mean(latencies)), 2),
        }

    results = [
        summarize("Tier 1 baseline", t1_preds, [True] * n, t1_scores_all, [False] * n, [False] * n, t1_latencies),
        summarize("Tier 1 + confidence gating", gating_pred, gating_released, t1_scores_all, [not g for g in gating_released], [False] * n, t1_latencies),
        summarize("Tier 1 + Tier 2 verification", t2_preds, [True] * n, t2_scores_all, [False] * n, [False] * n, t2_latencies),
        summarize("ConfiRoute routing", confiroute_pred, confiroute_released, confiroute_conf, confiroute_escalated, confiroute_abstained, confiroute_latencies),
    ]

    # Risk-coverage sweep on Tier 1 scores
    sweep = []
    score_arr = np.array(t1_scores_all)
    t1_correct_arr = (np.array(t1_preds) == y_true).astype(np.int64)
    for thresh in np.linspace(0.30, 0.90, 13):
        mask = score_arr >= thresh
        cov = float(np.mean(mask))
        acc_cov = float(np.mean(t1_correct_arr[mask])) if np.any(mask) else 1.0
        sweep.append({"threshold": round(float(thresh), 2), "coverage": round(cov, 4), "accuracy_released": round(acc_cov, 4)})

    cm = confusion_matrix(y_true, np.array(t1_preds), labels=[0, 1, 2, 3]).tolist()
    extras = {
        "confusion_matrix_t1": cm,
        "y_true_t1_correct": t1_correct_arr.tolist(),
        "raw_scores_t1": t1_scores_all,
        "cal_probs_t1": t1_cal_probs,
        "risk_coverage_sweep": sweep,
    }
    return results, extras


def _save_plots(main_df: pd.DataFrame, extras: dict) -> None:
    plt.rcParams.update({"font.family": "DejaVu Sans", "axes.edgecolor": "#D5E0E7"})

    # 1. Confusion matrix
    cm = np.array(extras["confusion_matrix_t1"])
    fig, ax = plt.subplots(figsize=(5.5, 4.6))
    im = ax.imshow(cm, cmap="Blues")
    labels = ["A", "B", "C", "D"]
    ax.set_xticks(range(4), labels)
    ax.set_yticks(range(4), labels)
    ax.set_xlabel("Predicted option")
    ax.set_ylabel("True option")
    ax.set_title("Tier 1 MCQ Confusion Matrix (Held-Out MedMCQA)")
    for i in range(4):
        for j in range(4):
            ax.text(j, i, str(cm[i, j]), ha="center", va="center", color="white" if cm[i, j] > cm.max() * 0.5 else "#0F2A3D")
    fig.colorbar(im, ax=ax, fraction=0.046)
    fig.tight_layout()
    fig.savefig(REPORTS_DIR / "confusion_matrix.png", dpi=160)
    plt.close(fig)

    # 2. Calibration curve
    y_corr = np.array(extras["y_true_t1_correct"])
    raw_p = np.array(extras["raw_scores_t1"])
    cal_p = np.array(extras["cal_probs_t1"])
    bins = np.linspace(0.0, 1.0, 11)
    def bin_curve(probs):
        xs, ys = [], []
        for i in range(10):
            m = (probs >= bins[i]) & (probs <= bins[i + 1] if i == 9 else probs < bins[i + 1])
            if np.sum(m) >= 3:
                xs.append(float(np.mean(probs[m])))
                ys.append(float(np.mean(y_corr[m])))
        return xs, ys

    rx, ry = bin_curve(raw_p)
    cx, cy = bin_curve(cal_p)
    fig, ax = plt.subplots(figsize=(5.8, 4.6))
    ax.plot([0, 1], [0, 1], "--", color="#9FB8C8", label="Perfect calibration")
    if rx:
        ax.plot(rx, ry, "o-", color="#E0A100", label="Composite score (raw)")
    if cx:
        ax.plot(cx, cy, "s-", color="#0E7C86", label="Isotonic calibrated")
    ax.set_xlabel("Predicted confidence / probability")
    ax.set_ylabel("Observed empirical accuracy")
    ax.set_title("Reliability Diagram (Calibration Curve)")
    ax.legend()
    ax.grid(alpha=0.25)
    fig.tight_layout()
    fig.savefig(REPORTS_DIR / "calibration_curve.png", dpi=160)
    plt.close(fig)

    # 3. Risk-coverage curve
    sweep = extras["risk_coverage_sweep"]
    covs = [s["coverage"] * 100 for s in sweep]
    accs = [s["accuracy_released"] * 100 for s in sweep]
    fig, ax = plt.subplots(figsize=(5.8, 4.6))
    ax.plot(covs, accs, "o-", color="#0E7C86", linewidth=2.2)
    ax.set_xlabel("Answer coverage (%)")
    ax.set_ylabel("Accuracy among released answers (%)")
    ax.set_title("Accuracy vs. Coverage Trade-off")
    ax.grid(alpha=0.25)
    fig.tight_layout()
    fig.savefig(REPORTS_DIR / "risk_coverage_curve.png", dpi=160)
    plt.close(fig)

    # 4. Model comparison (Accuracy released vs UCER on primary dataset)
    sub = main_df[main_df["dataset"] == "MedMCQA-HeldOut"]
    fig, ax = plt.subplots(figsize=(7.5, 4.6))
    x = np.arange(len(sub))
    w = 0.35
    ax.bar(x - w / 2, sub["accuracy_released"] * 100, w, label="Accuracy (released %)", color="#0E7C86")
    ax.bar(x + w / 2, sub["UCER"] * 100, w, label="High-conf error rate (UCER %)", color="#D6453D")
    ax.set_xticks(x, sub["setup"], rotation=15, ha="right")
    ax.set_ylabel("Percentage (%)")
    ax.set_title("ConfiRoute Setup Comparison (Held-Out MedMCQA)")
    ax.legend()
    ax.grid(axis="y", alpha=0.25)
    fig.tight_layout()
    fig.savefig(REPORTS_DIR / "model_comparison.png", dpi=160)
    plt.close(fig)


def main() -> None:
    parser = argparse.ArgumentParser(description="Evaluate ConfiRoute on held-out MedMCQA, MedQA, and PubMedQA.")
    parser.add_argument("--max-medmcqa", type=int, default=800, help="Held-out MedMCQA test questions to evaluate.")
    parser.add_argument("--max-medqa", type=int, default=400, help="External MedQA test questions to evaluate.")
    args = parser.parse_args()

    REPORTS_DIR.mkdir(parents=True, exist_ok=True)
    TABLES_DIR.mkdir(parents=True, exist_ok=True)

    bundle = ConfiRouteModelBundle(ARTIFACTS_DIR)
    bundle.load()
    if not bundle.loaded:
        raise RuntimeError(bundle.load_error)

    th = RoutingThresholds()

    medmcqa_test = load_jsonl(PROCESSED_DIR / "medmcqa_test.jsonl")[: args.max_medmcqa]
    medqa_test = load_jsonl(PROCESSED_DIR / "medqa_test.jsonl")[: args.max_medqa]

    print(f"[evaluate] Evaluating 4 setups on MedMCQA held-out (n={len(medmcqa_test)})...")
    res_mcqa, extras_mcqa = _evaluate_four_configs(bundle, medmcqa_test, "MedMCQA-HeldOut", th)

    all_rows = list(res_mcqa)
    if medqa_test:
        print(f"[evaluate] Evaluating 4 setups on external MedQA test (n={len(medqa_test)})...")
        res_medqa, _ = _evaluate_four_configs(bundle, medqa_test, "MedQA-External", th)
        all_rows.extend(res_medqa)

    df = pd.DataFrame(all_rows)
    csv_path = TABLES_DIR / "main_results.csv"
    df.to_csv(csv_path, index=False)

    # PubMedQA held-out evaluation
    pubmedqa_metrics = {}
    pq_test = load_jsonl(PROCESSED_DIR / "pubmedqa_test.jsonl")
    if pq_test and bundle.pubmedqa_art is not None:
        from scipy.sparse import hstack
        vec = bundle.pubmedqa_art["vectorizer"]
        clf = bundle.pubmedqa_art["classifier"]
        X_txt = vec.transform([f"{r['question']} {r['context']}" for r in pq_test])
        X_ext = _negation_hedging_features(pq_test)
        preds = clf.predict(hstack([X_txt, X_ext]))
        y_true = [r["label"] for r in pq_test]
        pubmedqa_metrics = {
            "n_test": len(pq_test),
            "accuracy": round(float(accuracy_score(y_true, preds)), 4),
            "macro_f1": round(float(f1_score(y_true, preds, average="macro")), 4),
        }

    _save_plots(df, extras_mcqa)

    metrics_payload = {
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "thresholds": {
            "high_confidence": th.high_confidence,
            "low_confidence": th.low_confidence,
            "tier2_accept": th.tier2_accept,
        },
        "ucer_definition": (
            "Operational high-confidence incorrect-answer rate: count of released answers with confidence >= 0.80 "
            "that do not match the dataset ground truth, divided by total evaluated questions (n_total). "
            "Measures high-confidence statistical error rather than clinically assessed harm."
        ),
        "main_results": all_rows,
        "risk_coverage_sweep": extras_mcqa["risk_coverage_sweep"],
        "confusion_matrix_t1": extras_mcqa["confusion_matrix_t1"],
        "pubmedqa_test": pubmedqa_metrics,
        "calibration_metrics": bundle.cal_art["metrics"] if bundle.cal_art else {},
        "nlp_domain_metrics": bundle.nlp_models.get("domain_metrics", {}) if bundle.nlp_models else {},
        "nlp_relevance_metrics": bundle.nlp_models.get("relevance_metrics", {}) if bundle.nlp_models else {},
    }
    (REPORTS_DIR / "metrics.json").write_text(json.dumps(metrics_payload, indent=2), encoding="utf-8")
    print(f"[evaluate] Wrote {csv_path} and reports/metrics.json + PNG plots.")
    print(df.to_string(index=False))


if __name__ == "__main__":
    main()
