"""Build local TF-IDF (Tier 1), SparseBM25 (Tier 2), and Semantic LSA knowledge base indexes."""

from __future__ import annotations

import json
from pathlib import Path
import re

import joblib
import numpy as np
from sklearn.decomposition import TruncatedSVD
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.preprocessing import normalize

from ml.bm25 import SparseBM25
from ml.clinical_reference import get_clinical_reference_docs
from ml.text_cleaning import clean_medmcqa_explanation, clean_medmcqa_title, parse_medlineplus_html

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


def _normalize_concept_key(text: str) -> str:
    cleaned = re.sub(r"[^a-z0-9\s]", " ", (text or "").lower())
    return " ".join(cleaned.split()).strip()


def build_kb_documents() -> list[dict]:
    """
    Assemble the local medical knowledge base strictly from permitted sources:
    1. MedlinePlus English Health Topics XML (all cleaned topics + structured sections)
    2. MedMCQA TRAIN split questions with cleaned explanations (never val/cal/test!)
    """
    docs: list[dict] = []

    medlineplus = load_jsonl(PROCESSED_DIR / "medlineplus_kb.jsonl")
    for item in medlineplus:
        raw_text = item.get("text") or ""
        sections = item.get("sections") or []
        # Safety check: if raw HTML remained, strip it cleanly
        if "<p>" in raw_text or "<h3>" in raw_text or not sections:
            clean_text, parsed_sections = parse_medlineplus_html(raw_text)
            if not sections:
                sections = parsed_sections
        else:
            clean_text = raw_text

        also = item.get("also_called") or []
        also_str = " ".join(also)
        groups = item.get("groups") or []
        full_text = f"{item['title']}. {also_str} {clean_text}".strip()
        summary_base = item.get("meta_desc") or (sections[0]["body"] if sections and sections[0].get("body") else clean_text)
        docs.append(
            {
                "doc_id": item["doc_id"],
                "title": item["title"],
                "source": "MedlinePlus (NLM)",
                "url": item.get("url", ""),
                "subject": "General",
                "fingerprint": "",
                "text": full_text,
                "summary": " ".join(str(summary_base).split())[:600],
                "also_called": also,
                "groups": groups,
                "sections": sections,
            }
        )

    medmcqa_train = load_jsonl(PROCESSED_DIR / "medmcqa_train.jsonl")
    for item in medmcqa_train:
        raw_exp = (item.get("explanation") or "").strip()
        clean_exp = clean_medmcqa_explanation(raw_exp)
        ans_text = item["options"][item["correct_letter"]]
        q_text = " ".join(str(item["question"]).split()).strip()
        full_text = f"{q_text} Answer: {ans_text}."
        if clean_exp:
            full_text = f"{full_text} Explanation: {clean_exp}"
        clean_summary = clean_exp if clean_exp else f"{q_text} Correct answer: {ans_text}."
        docs.append(
            {
                "doc_id": f"kb_mcqa_{item['id']}",
                "title": clean_medmcqa_title(item.get("subject", "Medicine"), item.get("topic", ""), q_text),
                "source": "MedMCQA Training Knowledge Base",
                "url": "https://medmcqa.github.io/",
                "subject": item.get("subject", "General"),
                "fingerprint": item.get("fingerprint", ""),
                "text": full_text,
                "summary": clean_summary[:600],
                "question_text": q_text,
                "answer_text": ans_text,
                "explanation_text": clean_exp,
            }
        )

    docs.extend(get_clinical_reference_docs())
    return docs


def build_concept_map(docs: list[dict]) -> dict[str, list[int]]:
    """Map normalized MedlinePlus and Clinical Reference titles/aliases to document indices."""
    cmap: dict[str, list[int]] = {}
    for idx, doc in enumerate(docs):
        src = str(doc.get("source", ""))
        if not (src.startswith("MedlinePlus") or src.startswith("ConfiRoute Clinical Reference")):
            continue
        candidates = [doc.get("title", ""), *(doc.get("also_called") or [])]
        for cand in candidates:
            key = _normalize_concept_key(str(cand))
            if len(key) >= 2:
                cmap.setdefault(key, [])
                if idx not in cmap[key]:
                    cmap[key].append(idx)
                if key.endswith("s") and len(key) > 4:
                    sing = key[:-1]
                    cmap.setdefault(sing, [])
                    if idx not in cmap[sing]:
                        cmap[sing].append(idx)
    return cmap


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

    print("[build_index] Building Dense Semantic LSA (TruncatedSVD) index + concept map...")
    sem_vectorizer = TfidfVectorizer(
        ngram_range=(1, 2),
        max_features=16000,
        min_df=2,
        sublinear_tf=True,
        stop_words="english",
    )
    sem_tfidf = sem_vectorizer.fit_transform(corpus)
    n_comp = min(128, max(16, sem_tfidf.shape[1] - 1), max(16, sem_tfidf.shape[0] - 1))
    svd = TruncatedSVD(n_components=n_comp, random_state=42)
    doc_emb_raw = svd.fit_transform(sem_tfidf)
    svd.components_ = svd.components_.astype(np.float32)
    doc_embeddings = normalize(doc_emb_raw, norm="l2").astype(np.float32)
    concept_map = build_concept_map(docs)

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
    joblib.dump(
        {
            "vectorizer": sem_vectorizer,
            "svd": svd,
            "doc_embeddings": doc_embeddings,
            "concept_map": concept_map,
        },
        ARTIFACTS_DIR / "semantic_index.joblib",
        compress=3,
    )
    print(
        f"[build_index] Saved kb_docs ({len(docs)}), tfidf_index, bm25_index, and "
        f"semantic_index ({doc_embeddings.shape}, concepts={len(concept_map)}) to {ARTIFACTS_DIR}"
    )


if __name__ == "__main__":
    main()
