"""Build local TF-IDF (Tier 1) and BM25 (Tier 2) knowledge base indexes from permitted sources only."""

from __future__ import annotations

import json
from pathlib import Path
import re

import joblib
from sklearn.feature_extraction.text import TfidfVectorizer

from ml.bm25 import SparseBM25

PROJECT_ROOT = Path(__file__).resolve().parents[1]
PROCESSED_DIR = PROJECT_ROOT / "data" / "processed"
ARTIFACTS_DIR = PROJECT_ROOT / "artifacts"

TOKEN_RE = re.compile(r"[a-z0-9]+")


def tokenize_bm25(text: str) -> list[str]:
    """Simple lowercase alphanumeric tokenizer for BM25 retrieval."""
    return TOKEN_RE.findall((text or "").lower())


def load_jsonl(path: Path) -> list[dict]:
    if not path.exists():
        return []
    rows = []
    with path.open("r", encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if line:
                rows.append(json.loads(line))
    return rows


def build_kb_documents() -> list[dict]:
    """
    Assemble the local medical knowledge base strictly from permitted sources:
    1. MedlinePlus English Health Topics XML (all cleaned topics)
    2. MedMCQA TRAIN split questions with explanations (never val/cal/test!)
    """
    docs: list[dict] = []

    medlineplus = load_jsonl(PROCESSED_DIR / "medlineplus_kb.jsonl")
    for item in medlineplus:
        also = " ".join(item.get("also_called") or [])
        full_text = f"{item['title']}. {also} {item['text']}".strip()
        docs.append(
            {
                "doc_id": item["doc_id"],
                "title": item["title"],
                "source": "MedlinePlus (NLM)",
                "url": item.get("url", ""),
                "subject": "General",
                "fingerprint": "",
                "text": full_text,
                "summary": item["text"][:600],
            }
        )

    medmcqa_train = load_jsonl(PROCESSED_DIR / "medmcqa_train.jsonl")
    for item in medmcqa_train:
        exp = (item.get("explanation") or "").strip()
        ans_text = item["options"][item["correct_letter"]]
        full_text = f"{item['question']} Answer: {ans_text}."
        if exp:
            full_text = f"{full_text} Explanation: {exp}"
        docs.append(
            {
                "doc_id": f"kb_mcqa_{item['id']}",
                "title": f"{item.get('subject', 'Medicine')}: {item.get('topic') or item['question'][:70]}",
                "source": "MedMCQA Training Knowledge Base",
                "url": "https://medmcqa.github.io/",
                "subject": item.get("subject", "General"),
                "fingerprint": item.get("fingerprint", ""),
                "text": full_text,
                "summary": (exp or f"Correct answer: {ans_text}")[:600],
            }
        )

    return docs


def main() -> None:
    ARTIFACTS_DIR.mkdir(parents=True, exist_ok=True)
    docs = build_kb_documents()
    if not docs:
        raise RuntimeError("No knowledge base documents found. Run download_data.py and preprocess.py first.")

    corpus = [d["text"] for d in docs]
    print(f"[build_index] Building TF-IDF index over {len(docs)} documents...")
    tfidf_vectorizer = TfidfVectorizer(
        ngram_range=(1, 2),
        max_features=80000,
        min_df=2,
        sublinear_tf=True,
        stop_words="english",
    )
    tfidf_matrix = tfidf_vectorizer.fit_transform(corpus)

    print(f"[build_index] Building SparseBM25 index over {len(docs)} documents...")
    bm25 = SparseBM25(k1=1.5, b=0.75, max_features=80000).fit(corpus)

    # Save shared doc store + separate indexes
    joblib.dump(docs, ARTIFACTS_DIR / "kb_docs.joblib", compress=3)
    joblib.dump(
        {"vectorizer": tfidf_vectorizer, "matrix": tfidf_matrix},
        ARTIFACTS_DIR / "tfidf_index.joblib",
        compress=3,
    )
    joblib.dump(
        {"bm25": bm25},
        ARTIFACTS_DIR / "bm25_index.joblib",
        compress=3,
    )
    print(f"[build_index] Saved kb_docs ({len(docs)}), tfidf_index, and bm25_index to {ARTIFACTS_DIR}")


if __name__ == "__main__":
    main()
