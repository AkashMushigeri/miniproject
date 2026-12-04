"""Train and evaluate separate context-based classifier for PubMedQA (yes / no / maybe)."""

from __future__ import annotations

from datetime import datetime, timezone
import json
from pathlib import Path
import re

import joblib
import numpy as np
from scipy.sparse import hstack
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import accuracy_score, f1_score

from ml.build_index import load_jsonl

PROJECT_ROOT = Path(__file__).resolve().parents[1]
PROCESSED_DIR = PROJECT_ROOT / "data" / "processed"
ARTIFACTS_DIR = PROJECT_ROOT / "artifacts"


def _negation_hedging_features(rows: list[dict]) -> np.ndarray:
    feats = []
    for r in rows:
        ctx = (r.get("context") or "").lower()
        tail = ctx[-500:]
        has_sig = 1.0 if re.search(r"\b(significant(ly)?|effective|associated with|improved|increased|reduced|higher)\b", tail) else 0.0
        has_no_sig = 1.0 if re.search(r"\b(no significant|not associated|did not|no difference|failed to|neither|not effective)\b", tail) else 0.0
        has_maybe = 1.0 if re.search(r"\b(unclear|inconclusive|further stud|larger stud|may be|suggests|limited evidence)\b", tail) else 0.0
        feats.append([has_sig, has_no_sig, has_maybe])
    return np.array(feats, dtype=np.float64)


def main() -> None:
    train_rows = load_jsonl(PROCESSED_DIR / "pubmedqa_train.jsonl")
    test_rows = load_jsonl(PROCESSED_DIR / "pubmedqa_test.jsonl")
    if not train_rows or not test_rows:
        print("[pubmedqa_model] PubMedQA processed files missing; skipping.")
        return

    train_texts = [f"{r['question']} {r['context']}" for r in train_rows]
    test_texts = [f"{r['question']} {r['context']}" for r in test_rows]
    y_train = [r["label"] for r in train_rows]
    y_test = [r["label"] for r in test_rows]

    vec = TfidfVectorizer(ngram_range=(1, 2), max_features=12000, sublinear_tf=True, stop_words="english")
    X_train_txt = vec.fit_transform(train_texts)
    X_test_txt = vec.transform(test_texts)

    X_train = hstack([X_train_txt, _negation_hedging_features(train_rows)])
    X_test = hstack([X_test_txt, _negation_hedging_features(test_rows)])

    clf = LogisticRegression(C=1.0, max_iter=1000, class_weight="balanced", random_state=42)
    clf.fit(X_train, y_train)

    preds = clf.predict(X_test)
    acc = float(accuracy_score(y_test, preds))
    macro_f1 = float(f1_score(y_test, preds, average="macro"))

    artifact = {
        "model_name": "PubMedQA-TFIDF-LogReg",
        "model_version": "1.0.0",
        "trained_at": datetime.now(timezone.utc).isoformat(),
        "vectorizer": vec,
        "classifier": clf,
        "test_accuracy": round(acc, 4),
        "test_macro_f1": round(macro_f1, 4),
        "test_count": len(y_test),
    }
    out_path = ARTIFACTS_DIR / "pubmedqa_model.joblib"
    joblib.dump(artifact, out_path, compress=3)
    print(f"[pubmedqa_model] Saved {out_path}")
    print(f"[pubmedqa_model] Test metrics (n={len(y_test)}): {json.dumps({'accuracy': round(acc, 4), 'macro_f1': round(macro_f1, 4)})}")


if __name__ == "__main__":
    main()
