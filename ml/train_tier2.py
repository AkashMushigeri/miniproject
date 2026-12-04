"""Train Tier 2 independent verifier using BM25 retrieval + HistGradientBoostingClassifier."""

from __future__ import annotations

import argparse
from datetime import datetime, timezone
import json
from pathlib import Path

import joblib
import numpy as np
from sklearn.ensemble import HistGradientBoostingClassifier

from ml.build_index import load_jsonl
from ml.features import extract_tier1_option_features, extract_tier2_option_features
from ml.train_tier1 import softmax

PROJECT_ROOT = Path(__file__).resolve().parents[1]
PROCESSED_DIR = PROJECT_ROOT / "data" / "processed"
ARTIFACTS_DIR = PROJECT_ROOT / "artifacts"


def extract_tier2_matrix(
    rows: list[dict],
    tier1_art: dict,
    vec,
    mat,
    bm25,
    docs: list[dict],
    max_rows: int,
) -> tuple[np.ndarray, np.ndarray, list[int]]:
    X_list: list[np.ndarray] = []
    y_list: list[int] = []
    gold: list[int] = []
    scaler = tier1_art["scaler"]
    clf1 = tier1_art["classifier"]

    subset = rows[:max_rows]
    for i, r in enumerate(subset):
        t1_feats, _ = extract_tier1_option_features(
            r["question"],
            r["options"],
            r.get("subject", "General"),
            vec,
            mat,
            docs,
            exclude_fingerprint=r.get("fingerprint"),
        )
        t1_logits = clf1.decision_function(scaler.transform(t1_feats))
        t1_probs = softmax(t1_logits)

        t2_feats, _, _ = extract_tier2_option_features(
            r["question"],
            r["options"],
            r.get("subject", "General"),
            t1_probs,
            vec,
            mat,
            bm25,
            docs,
            exclude_fingerprint=r.get("fingerprint"),
            t1_feats_precomputed=t1_feats,
        )
        c_idx = int(r["correct_idx"])
        X_list.append(t2_feats)
        y_list.extend([1 if k == c_idx else 0 for k in range(4)])
        gold.append(c_idx)
        if (i + 1) % 250 == 0:
            print(f"[train_tier2] Extracted Tier 2 BM25 features for {i + 1}/{len(subset)} questions...")

    return np.vstack(X_list), np.array(y_list, dtype=np.int64), gold


def main() -> None:
    parser = argparse.ArgumentParser(description="Train Tier 2 BM25 + Gradient Boosting verifier.")
    parser.add_argument("--max-train", type=int, default=1500, help="Number of training MCQs from val/train tail.")
    parser.add_argument("--max-val", type=int, default=600, help="Number of validation MCQs.")
    args = parser.parse_args()

    docs = joblib.load(ARTIFACTS_DIR / "kb_docs.joblib")
    tfidf_bundle = joblib.load(ARTIFACTS_DIR / "tfidf_index.joblib")
    bm25_bundle = joblib.load(ARTIFACTS_DIR / "bm25_index.joblib")
    tier1_art = joblib.load(ARTIFACTS_DIR / "tier1_mcq_model.joblib")

    vec = tfidf_bundle["vectorizer"]
    mat = tfidf_bundle["matrix"]
    bm25 = bm25_bundle["bm25"]

    # Use disjoint slice of medmcqa_train (after Tier 1's first 4000) + medmcqa_val for Tier 2 validation
    train_rows = load_jsonl(PROCESSED_DIR / "medmcqa_train.jsonl")[4000 : 4000 + args.max_train]
    if len(train_rows) < 500:
        train_rows = load_jsonl(PROCESSED_DIR / "medmcqa_train.jsonl")[-args.max_train:]
    val_rows = load_jsonl(PROCESSED_DIR / "medmcqa_val.jsonl")[: args.max_val]

    print(f"[train_tier2] Extracting BM25 + richer features for {len(train_rows)} Tier 2 training MCQs...")
    X_train, y_train, train_gold = extract_tier2_matrix(train_rows, tier1_art, vec, mat, bm25, docs, len(train_rows))

    gbdt = HistGradientBoostingClassifier(
        max_iter=150,
        learning_rate=0.06,
        max_depth=5,
        min_samples_leaf=25,
        l2_regularization=1.0,
        random_state=42,
    )
    gbdt.fit(X_train, y_train)

    X_val, _, val_gold = extract_tier2_matrix(val_rows, tier1_art, vec, mat, bm25, docs, len(val_rows))
    val_probs = gbdt.predict_proba(X_val)[:, 1].reshape(-1, 4)
    val_preds = np.argmax(val_probs, axis=1)
    val_acc = float(np.mean(val_preds == np.array(val_gold)))

    artifact = {
        "model_name": "Tier2-BM25-HistGradientBoosting",
        "model_version": "1.0.0",
        "trained_at": datetime.now(timezone.utc).isoformat(),
        "classifier": gbdt,
        "train_questions": len(train_gold),
        "val_questions": len(val_gold),
        "val_mcq_accuracy": round(val_acc, 4),
    }
    out_path = ARTIFACTS_DIR / "tier2_mcq_model.joblib"
    joblib.dump(artifact, out_path, compress=3)
    print(f"[train_tier2] Saved {out_path}")
    print(f"[train_tier2] Validation accuracy: {json.dumps({'val_acc': round(val_acc, 4)})}")


if __name__ == "__main__":
    main()
