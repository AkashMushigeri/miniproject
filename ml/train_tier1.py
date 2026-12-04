"""Train Tier 1 lightweight MCQ Logistic Regression ranker on question-option-evidence features."""

from __future__ import annotations

import argparse
from datetime import datetime, timezone
import json
from pathlib import Path

import joblib
import numpy as np
from sklearn.linear_model import LogisticRegression
from sklearn.preprocessing import StandardScaler

from ml.build_index import load_jsonl
from ml.features import extract_tier1_option_features

PROJECT_ROOT = Path(__file__).resolve().parents[1]
PROCESSED_DIR = PROJECT_ROOT / "data" / "processed"
ARTIFACTS_DIR = PROJECT_ROOT / "artifacts"


def softmax(logits: np.ndarray) -> np.ndarray:
    e = np.exp(logits - np.max(logits))
    return e / np.sum(e)


def build_dataset_matrix(
    rows: list[dict],
    tfidf_vectorizer,
    tfidf_matrix,
    docs: list[dict],
    max_rows: int,
) -> tuple[np.ndarray, np.ndarray, list[int]]:
    X_list: list[np.ndarray] = []
    y_list: list[int] = []
    q_correct_idx: list[int] = []

    subset = rows[:max_rows]
    for i, r in enumerate(subset):
        feats, _ = extract_tier1_option_features(
            r["question"],
            r["options"],
            r.get("subject", "General"),
            tfidf_vectorizer,
            tfidf_matrix,
            docs,
            exclude_fingerprint=r.get("fingerprint"),
        )
        c_idx = int(r["correct_idx"])
        labels = [1 if k == c_idx else 0 for k in range(4)]
        X_list.append(feats)
        y_list.extend(labels)
        q_correct_idx.append(c_idx)
        if (i + 1) % 500 == 0:
            print(f"[train_tier1] Extracted features for {i + 1}/{len(subset)} questions...")

    X = np.vstack(X_list)
    y = np.array(y_list, dtype=np.int64)
    return X, y, q_correct_idx


def main() -> None:
    parser = argparse.ArgumentParser(description="Train Tier 1 Logistic Regression option ranker.")
    parser.add_argument("--max-train", type=int, default=4000, help="Number of training MCQs for feature extraction.")
    parser.add_argument("--max-val", type=int, default=1000, help="Number of validation MCQs.")
    args = parser.parse_args()

    docs = joblib.load(ARTIFACTS_DIR / "kb_docs.joblib")
    tfidf_bundle = joblib.load(ARTIFACTS_DIR / "tfidf_index.joblib")
    vec = tfidf_bundle["vectorizer"]
    mat = tfidf_bundle["matrix"]

    train_rows = load_jsonl(PROCESSED_DIR / "medmcqa_train.jsonl")
    val_rows = load_jsonl(PROCESSED_DIR / "medmcqa_val.jsonl")

    print(f"[train_tier1] Extracting Tier 1 features for {min(args.max_train, len(train_rows))} training MCQs...")
    X_train, y_train, train_gold = build_dataset_matrix(train_rows, vec, mat, docs, args.max_train)

    scaler = StandardScaler()
    X_train_s = scaler.fit_transform(X_train)

    clf = LogisticRegression(C=0.5, max_iter=1000, class_weight="balanced", random_state=42)
    clf.fit(X_train_s, y_train)

    # Evaluate on validation slice
    X_val, _, val_gold = build_dataset_matrix(val_rows, vec, mat, docs, args.max_val)
    X_val_s = scaler.transform(X_val)
    val_logits = clf.decision_function(X_val_s).reshape(-1, 4)
    val_preds = np.argmax(val_logits, axis=1)
    val_acc = float(np.mean(val_preds == np.array(val_gold)))

    train_logits = clf.decision_function(X_train_s).reshape(-1, 4)
    train_preds = np.argmax(train_logits, axis=1)
    train_acc = float(np.mean(train_preds == np.array(train_gold)))

    artifact = {
        "model_name": "Tier1-TFIDF-LogisticRegression",
        "model_version": "1.0.0",
        "trained_at": datetime.now(timezone.utc).isoformat(),
        "scaler": scaler,
        "classifier": clf,
        "train_questions": len(train_gold),
        "val_questions": len(val_gold),
        "train_mcq_accuracy": round(train_acc, 4),
        "val_mcq_accuracy": round(val_acc, 4),
    }
    out_path = ARTIFACTS_DIR / "tier1_mcq_model.joblib"
    joblib.dump(artifact, out_path, compress=3)
    print(f"[train_tier1] Saved {out_path}")
    print(f"[train_tier1] Metrics: {json.dumps({'train_acc': round(train_acc, 4), 'val_acc': round(val_acc, 4)})}")


if __name__ == "__main__":
    main()
