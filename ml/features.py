"""Shared retrieval and candidate feature extraction for Tier 1 and Tier 2 models."""

from __future__ import annotations

import math
import re
from typing import Any

import numpy as np
from sklearn.metrics.pairwise import cosine_similarity

from ml.build_index import tokenize_bm25

STOPWORDS = {
    "a", "an", "the", "is", "are", "was", "were", "be", "been", "being", "have", "has", "had",
    "do", "does", "did", "will", "would", "could", "should", "may", "might", "must", "can",
    "of", "in", "to", "for", "with", "on", "at", "from", "by", "about", "as", "into", "like",
    "through", "after", "over", "between", "out", "against", "during", "without", "before",
    "under", "around", "among", "which", "what", "who", "whom", "this", "that", "these", "those",
    "and", "or", "but", "if", "not", "no", "all", "any", "most", "following", "except", "true",
    "false", "patient", "presents", "years", "year", "old", "male", "female", "man", "woman",
}

NEGATION_WORDS = {"not", "except", "incorrect", "false", "contraindicated", "avoid", "never", "neither"}


def content_tokens(text: str) -> set[str]:
    return {t for t in tokenize_bm25(text) if t not in STOPWORDS and len(t) > 1}


def _top_k_from_scores(
    scores: np.ndarray,
    docs: list[dict],
    top_k: int,
    exclude_fingerprint: str | None = None,
) -> list[tuple[int, float, dict]]:
    n_cand = min(len(scores), top_k + 8)
    if n_cand <= 0:
        return []
    top_idx = np.argpartition(scores, -n_cand)[-n_cand:]
    top_idx = top_idx[np.argsort(scores[top_idx])[::-1]]

    results: list[tuple[int, float, dict]] = []
    for idx in top_idx:
        doc = docs[int(idx)]
        if exclude_fingerprint and doc.get("fingerprint") == exclude_fingerprint:
            continue
        sc = float(scores[int(idx)])
        if sc <= 0:
            continue
        results.append((int(idx), sc, doc))
        if len(results) >= top_k:
            break
    return results


def retrieve_tfidf(
    query: str,
    tfidf_vectorizer: Any,
    tfidf_matrix: Any,
    docs: list[dict],
    top_k: int = 5,
    exclude_fingerprint: str | None = None,
    prefer_medlineplus: bool = False,
) -> list[tuple[int, float, dict]]:
    """Retrieve top-k documents using TF-IDF cosine similarity."""
    q_vec = tfidf_vectorizer.transform([query])
    sims = (tfidf_matrix @ q_vec.T).toarray().ravel()
    if prefer_medlineplus:
        boost = np.array([1.85 if d.get("source", "").startswith("MedlinePlus") else 1.0 for d in docs])
        sims = sims * boost
    return _top_k_from_scores(sims, docs, top_k, exclude_fingerprint=exclude_fingerprint)


def retrieve_bm25(
    query: str,
    bm25: Any,
    docs: list[dict],
    top_k: int = 5,
    exclude_fingerprint: str | None = None,
    prefer_medlineplus: bool = False,
) -> list[tuple[int, float, dict]]:
    """Retrieve top-k documents using SparseBM25 (or BM25Okapi fallback)."""
    if hasattr(bm25, "get_batch_scores"):
        scores = bm25.get_scores(query)
    else:
        tokens = tokenize_bm25(query)
        if not tokens:
            return []
        scores = bm25.get_scores(tokens)
    if prefer_medlineplus:
        boost = np.array([1.65 if d.get("source", "").startswith("MedlinePlus") else 1.0 for d in docs])
        scores = scores * boost
    return _top_k_from_scores(scores, docs, top_k, exclude_fingerprint=exclude_fingerprint)


def extract_tier1_option_features(
    question: str,
    options: dict[str, str],
    subject: str,
    tfidf_vectorizer: Any,
    tfidf_matrix: Any,
    docs: list[dict],
    exclude_fingerprint: str | None = None,
) -> tuple[np.ndarray, list[tuple[int, float, dict]]]:
    """
    Build a (4, 15) feature matrix for the 4 MCQ options A/B/C/D using batched
    question-option-evidence TF-IDF similarity, token overlap, and relative margin.
    """
    opt_letters = ("A", "B", "C", "D")
    opt_texts = [options[k] for k in opt_letters]
    qo_texts = [f"{question} {options[k]}" for k in opt_letters]

    # Single batched TF-IDF transform + sparse matmul for [question, qo_A..D, opt_A..D]
    all_vecs = tfidf_vectorizer.transform([question, *qo_texts, *opt_texts])
    q_vec = all_vecs[0:1]
    qo_vecs = all_vecs[1:5]
    opt_vecs = all_vecs[5:9]

    # Compute retrieval similarities for question and all 4 (q+opt) in one sparse matmul
    sim_matrix = (tfidf_matrix @ all_vecs[0:5].T).toarray()  # shape (n_docs, 5)
    q_hits = _top_k_from_scores(sim_matrix[:, 0], docs, top_k=5, exclude_fingerprint=exclude_fingerprint)

    q_tokens = content_tokens(question)
    q_has_neg = 1.0 if any(w in tokenize_bm25(question) for w in NEGATION_WORDS) else 0.0

    q_ev_text = " ".join(d["text"] for _, _, d in q_hits)
    q_ev_tokens = content_tokens(q_ev_text)
    q_ev_vec = tfidf_vectorizer.transform([q_ev_text]) if q_ev_text else None

    q_opt_sims = cosine_similarity(q_vec, opt_vecs).ravel()
    opt_ev_sims = cosine_similarity(opt_vecs, q_ev_vec).ravel() if q_ev_vec is not None else np.zeros(4)
    qo_ev_sims = cosine_similarity(qo_vecs, q_ev_vec).ravel() if q_ev_vec is not None else np.zeros(4)

    mean_opt_len = max(1.0, float(np.mean([len(o.split()) for o in opt_texts])))
    q_ev_lower = q_ev_text.lower()

    raw_rows = []
    for i in range(4):
        opt = opt_texts[i]
        o_tokens = content_tokens(opt)

        qo_hits = _top_k_from_scores(sim_matrix[:, i + 1], docs, top_k=3, exclude_fingerprint=exclude_fingerprint)
        top1_qo_score = qo_hits[0][1] if qo_hits else 0.0
        mean3_qo_score = float(np.mean([h[1] for h in qo_hits])) if qo_hits else 0.0

        qo_ev_tokens = content_tokens(" ".join(h[2]["text"] for h in qo_hits))
        overlap_q_ev = (len(o_tokens & q_ev_tokens) / max(1, len(o_tokens))) if o_tokens else 0.0
        overlap_qo_ev = (len(o_tokens & qo_ev_tokens) / max(1, len(o_tokens))) if o_tokens else 0.0
        exact_in_q_ev = 1.0 if (len(opt.strip()) >= 3 and opt.strip().lower() in q_ev_lower) else 0.0

        q_o_overlap = len(q_tokens & o_tokens) / max(1, len(o_tokens))
        opt_len_ratio = len(opt.split()) / mean_opt_len
        subj_match = 1.0 if qo_hits and qo_hits[0][2].get("subject", "").lower() == (subject or "").lower() else 0.0

        raw_rows.append([
            float(opt_ev_sims[i]),       # 0
            float(qo_ev_sims[i]),        # 1
            float(top1_qo_score),        # 2
            float(mean3_qo_score),       # 3
            float(overlap_q_ev),         # 4
            float(overlap_qo_ev),        # 5
            float(exact_in_q_ev),        # 6
            float(q_opt_sims[i]),        # 7
            float(q_o_overlap),          # 8
            float(opt_len_ratio),        # 9
            float(q_has_neg),            # 10
            float(subj_match),           # 11
        ])

    mat = np.array(raw_rows, dtype=np.float64)
    rel_cols = np.column_stack([
        mat[:, 0] - mat[:, 0].mean(),
        mat[:, 2] - mat[:, 2].mean(),
        mat[:, 4] - mat[:, 4].mean(),
    ])
    features = np.hstack([mat, rel_cols])
    return features, q_hits


def extract_tier2_option_features(
    question: str,
    options: dict[str, str],
    subject: str,
    tier1_probs: np.ndarray,
    tfidf_vectorizer: Any,
    tfidf_matrix: Any,
    bm25: Any,
    docs: list[dict],
    exclude_fingerprint: str | None = None,
    t1_feats_precomputed: np.ndarray | None = None,
) -> tuple[np.ndarray, list[tuple[int, float, dict]], np.ndarray]:
    """
    Build richer (4, 23) matrix for Tier 2 using BM25 retrieval + TF-IDF features
    + answer-option cross-checks + contradiction hints.
    """
    if t1_feats_precomputed is not None:
        t1_feats = t1_feats_precomputed
    else:
        t1_feats, _ = extract_tier1_option_features(
            question, options, subject, tfidf_vectorizer, tfidf_matrix, docs, exclude_fingerprint=exclude_fingerprint
        )

    opt_letters = ("A", "B", "C", "D")
    qo_queries = [f"{question} {options[k]}" for k in opt_letters]
    if hasattr(bm25, "get_batch_scores"):
        bm25_mat = bm25.get_batch_scores([question, *qo_queries])
        bm25_q_hits = _top_k_from_scores(bm25_mat[:, 0], docs, top_k=5, exclude_fingerprint=exclude_fingerprint)
    else:
        bm25_mat = None
        bm25_q_hits = retrieve_bm25(
            question, bm25, docs, top_k=5, exclude_fingerprint=exclude_fingerprint
        )
    bm25_q_text = " ".join(h[2]["text"] for h in bm25_q_hits)
    bm25_q_tokens = content_tokens(bm25_q_text)
    lower_ev = bm25_q_text.lower()

    bm25_opt_scores = np.zeros(4, dtype=np.float64)
    extra_rows = []

    for i, k in enumerate(opt_letters):
        opt = options[k]
        o_tokens = content_tokens(opt)
        if bm25_mat is not None:
            qo_bm25 = _top_k_from_scores(bm25_mat[:, i + 1], docs, top_k=3, exclude_fingerprint=exclude_fingerprint)
        else:
            qo_bm25 = retrieve_bm25(
                qo_queries[i], bm25, docs, top_k=3, exclude_fingerprint=exclude_fingerprint
            )
        top1_bm25 = qo_bm25[0][1] if qo_bm25 else 0.0
        mean3_bm25 = float(np.mean([h[1] for h in qo_bm25])) if qo_bm25 else 0.0
        top1_bm25_norm = min(1.0, math.log1p(max(0.0, top1_bm25)) / 4.5)
        mean3_bm25_norm = min(1.0, math.log1p(max(0.0, mean3_bm25)) / 4.5)

        overlap_bm25_q = (len(o_tokens & bm25_q_tokens) / max(1, len(o_tokens))) if o_tokens else 0.0
        exact_bm25 = 1.0 if (len(opt.strip()) >= 3 and opt.strip().lower() in lower_ev) else 0.0

        contradiction_hit = 0.0
        opt_l = opt.strip().lower()
        if len(opt_l) >= 4 and opt_l in lower_ev:
            pos = lower_ev.find(opt_l)
            window = lower_ev[max(0, pos - 40) : pos + len(opt_l) + 40]
            if any(re.search(rf"\b{nw}\b", window) for nw in ("not", "never", "except", "contraindicated", "false")):
                contradiction_hit = 1.0

        bm25_opt_scores[i] = 0.45 * overlap_bm25_q + 0.35 * top1_bm25_norm + 0.20 * exact_bm25
        extra_rows.append([
            float(tier1_probs[i]),
            float(top1_bm25_norm),
            float(mean3_bm25_norm),
            float(overlap_bm25_q),
            float(exact_bm25),
            float(contradiction_hit),
        ])

    extra_mat = np.array(extra_rows, dtype=np.float64)
    rel_bm25 = (extra_mat[:, 1] - extra_mat[:, 1].mean()).reshape(-1, 1)
    rel_ov = (extra_mat[:, 3] - extra_mat[:, 3].mean()).reshape(-1, 1)
    full = np.hstack([t1_feats, extra_mat, rel_bm25, rel_ov])
    return full, bm25_q_hits, bm25_opt_scores
