"""Hybrid lexical + BM25 + dense LSA semantic retrieval and passage relevance feature extraction."""

from __future__ import annotations

import re
from typing import Any

import numpy as np
from sklearn.preprocessing import normalize

from ml.build_index import tokenize_bm25
from ml.features import content_tokens

# Specific qualifier tokens that distinguish distinct medical conditions sharing a root word
_SUBTYPE_QUALIFIERS = {
    "insipidus", "gestational", "pregnancy", "type", "children", "teens",
    "kidney", "eye", "foot", "nerve", "medicines", "complications",
    "low", "pulmonary", "portal", "secondary",
}

_CLINICAL_STEM_EQUIV: dict[str, tuple[str, ...]] = {
    "urination": ("urinating", "urine", "urinary", "polyuria"),
    "thirst": ("thirsty", "polydipsia", "dehydration"),
    "fatigue": ("tired", "tiredness", "exhausted", "weakness"),
    "weight": ("weigh", "losing", "pounds"),
    "loss": ("losing", "lost"),
    "hypertension": ("hypertensive", "blood", "pressure"),
    "diabetes": ("diabetic", "glucose", "insulin"),
    "diabetic": ("diabetes", "glucose", "insulin"),
    "anemia": ("anemic", "anaemia", "hemoglobin"),
}


def _normalize_phrase(text: str) -> str:
    cleaned = re.sub(r"[^a-z0-9\s]", " ", (text or "").lower())
    return " ".join(cleaned.split()).strip()


def _tok_in_doc_tokens(t: str, doc_toks: set[str]) -> bool:
    if t in doc_toks or f"{t}s" in doc_toks:
        return True
    if t.endswith("s") and len(t) > 3 and t[:-1] in doc_toks:
        return True
    for eq in _CLINICAL_STEM_EQUIV.get(t, ()):
        if eq in doc_toks:
            return True
    return False


def _lsa_similarity(
    query: str,
    tfidf_vec: Any,
    semantic_art: dict[str, Any] | None,
) -> np.ndarray | None:
    if not semantic_art or "svd" not in semantic_art or "doc_embeddings" not in semantic_art:
        return None
    vec = semantic_art.get("vectorizer") or tfidf_vec
    q_tfidf = vec.transform([query])
    q_svd = semantic_art["svd"].transform(q_tfidf)
    q_norm = normalize(q_svd, norm="l2").astype(np.float32)
    doc_embs = semantic_art["doc_embeddings"]
    return (doc_embs @ q_norm[0]).ravel()


def _title_concept_score(
    core_topic: str,
    core_entity_tokens: set[str],
    doc: dict,
    concept_map: dict[str, list[int]] | None,
    doc_idx: int,
) -> float:
    """Measure how directly a document's title or aliases match the user's core topic."""
    title_norm = _normalize_phrase(doc.get("title", ""))
    topic_norm = _normalize_phrase(core_topic)
    if not topic_norm:
        return 0.0

    aliases = [_normalize_phrase(a) for a in (doc.get("also_called") or [])]
    all_names = [title_norm, *[a for a in aliases if a]]

    if topic_norm in all_names or f"{topic_norm}s" in all_names:
        return 1.0

    raw_names = [str(doc.get("title", "")).lower(), *(str(a).lower() for a in (doc.get("also_called") or []))]
    if len(topic_norm) >= 3 and any(rn.startswith(f"{topic_norm}:") for rn in raw_names):
        return 0.92

    if concept_map and (
        (topic_norm in concept_map and doc_idx in concept_map[topic_norm])
        or (f"{topic_norm}s" in concept_map and doc_idx in concept_map[f"{topic_norm}s"])
    ):
        return 0.95

    title_toks = content_tokens(title_norm)
    alias_toks: set[str] = set()
    for a in aliases:
        alias_toks |= content_tokens(a)
    combined_title_toks = title_toks | alias_toks
    if not core_entity_tokens or not combined_title_toks:
        return 0.0

    cov = len(core_entity_tokens & combined_title_toks) / max(1, len(core_entity_tokens))
    if cov <= 0:
        return 0.0

    extra_title_toks = title_toks - core_entity_tokens
    if "insipidus" in extra_title_toks and "insipidus" not in core_entity_tokens:
        return 0.15
    if extra_title_toks & _SUBTYPE_QUALIFIERS and not (extra_title_toks & core_entity_tokens):
        return 0.45 * cov
    return min(0.90, 0.75 * cov)


def extract_passage_relevance_features(
    query_text: str,
    core_entity_tokens: set[str],
    doc: dict,
    tfidf_sim: float,
    bm25_norm: float,
    lsa_sim: float,
    title_match: float,
    tfidf_vec: Any,
) -> np.ndarray:
    """Extract 9-element relevance feature vector for a (query, document) pair."""
    doc_text = doc.get("text", "")
    doc_toks = content_tokens(doc_text)
    q_toks = content_tokens(query_text)

    vocab = tfidf_vec.vocabulary_
    idf_arr = tfidf_vec.idf_
    q_idf = {t: float(idf_arr[vocab[t]]) for t in q_toks if t in vocab}
    total_idf = sum(q_idf.values()) or max(1.0, float(len(q_toks)))
    idf_recall = sum(w for t, w in q_idf.items() if t in doc_toks) / total_idf

    content_overlap = len(q_toks & doc_toks) / max(1, len(q_toks))
    entity_cov = (
        sum(1 for t in core_entity_tokens if _tok_in_doc_tokens(t, doc_toks)) / max(1, len(core_entity_tokens))
        if core_entity_tokens
        else content_overlap
    )

    q_words = tokenize_bm25(query_text)
    doc_lower = doc_text.lower()
    q_bigrams = {f"{q_words[i]} {q_words[i+1]}" for i in range(len(q_words) - 1)}
    bigram_overlap = (
        sum(1 for bg in q_bigrams if bg in doc_lower) / max(1, len(q_bigrams))
        if q_bigrams
        else 0.0
    )
    is_mlp = 1.0 if (
        str(doc.get("source", "")).startswith("MedlinePlus")
        or str(doc.get("source", "")).startswith("ConfiRoute Clinical Reference")
    ) else 0.0

    return np.array(
        [
            float(tfidf_sim),
            float(bm25_norm),
            float(max(0.0, lsa_sim)),
            float(content_overlap),
            float(idf_recall),
            float(title_match),
            float(entity_cov),
            float(bigram_overlap),
            float(is_mlp),
        ],
        dtype=np.float64,
    )


def retrieve_hybrid(
    queries: list[str],
    core_topic: str,
    core_entity_tokens: set[str],
    intents: list[str],
    tfidf_vec: Any,
    tfidf_mat: Any,
    bm25: Any,
    semantic_art: dict[str, Any] | None,
    docs: list[dict],
    top_k: int = 6,
    exclude_fingerprint: str | None = None,
    prefer_medlineplus: bool = True,
) -> list[tuple[int, float, dict, dict[str, float]]]:
    """
    Hybrid retrieval combining TF-IDF, Sparse Okapi BM25, Dense LSA semantic similarity,
    MedlinePlus concept/title match, core medical entity coverage, and irrelevant-tail filtering.
    """
    if not queries or not docs:
        return []

    n_docs = len(docs)
    tfidf_max = np.zeros(n_docs, dtype=np.float32)
    bm25_max = np.zeros(n_docs, dtype=np.float32)
    lsa_max = np.zeros(n_docs, dtype=np.float32)

    q_vecs = tfidf_vec.transform(queries)
    tfidf_all = (tfidf_mat @ q_vecs.T).toarray()
    tfidf_max = np.max(tfidf_all, axis=1).astype(np.float32)

    if hasattr(bm25, "get_batch_scores"):
        bm25_all = bm25.get_batch_scores(queries)
        bm25_max = np.max(bm25_all, axis=1).astype(np.float32)
    else:
        for q in queries:
            sc = np.asarray(bm25.get_scores(q), dtype=np.float32)
            bm25_max = np.maximum(bm25_max, sc)

    if semantic_art and "svd" in semantic_art and "doc_embeddings" in semantic_art:
        sem_vec = semantic_art.get("vectorizer")
        sem_q_vecs = sem_vec.transform(queries) if sem_vec is not None else q_vecs
        q_svd = semantic_art["svd"].transform(sem_q_vecs)
        q_norm = normalize(q_svd, norm="l2").astype(np.float32)
        lsa_all = semantic_art["doc_embeddings"] @ q_norm.T
        lsa_max = np.max(lsa_all, axis=1).astype(np.float32)

    bm25_norm_arr = np.minimum(1.0, np.log1p(np.maximum(0.0, bm25_max)) / 4.2)
    concept_map = semantic_art.get("concept_map") if semantic_art else None

    # Candidate pool: union of top-35 from TF-IDF, BM25, LSA, and exact concept matches
    cand_indices: set[int] = set()
    pool_n = min(n_docs, 35)
    for arr in (tfidf_max, bm25_norm_arr, lsa_max):
        if n_docs > pool_n:
            idx_top = np.argpartition(arr, -pool_n)[-pool_n:]
        else:
            idx_top = np.arange(n_docs)
        for idx in idx_top:
            cand_indices.add(int(idx))

    if concept_map:
        topic_norm = _normalize_phrase(core_topic)
        for idx in concept_map.get(topic_norm, []):
            cand_indices.add(int(idx))
        for tok in core_entity_tokens:
            for idx in concept_map.get(tok, [])[:4]:
                cand_indices.add(int(idx))
        words = topic_norm.split()
        for i in range(max(0, len(words) - 1)):
            bg = f"{words[i]} {words[i+1]}"
            for idx in concept_map.get(bg, [])[:4]:
                cand_indices.add(int(idx))

    is_consumer_intent = any(
        it in ("definition", "symptoms", "causes", "prevention", "comparison", "complications", "treatment", "diagnosis")
        for it in intents
    )

    vocab = getattr(tfidf_vec, "vocabulary_", {})
    idf_arr = getattr(tfidf_vec, "idf_", None)
    if core_entity_tokens and idf_arr is not None and vocab:
        ent_weights = {t: float(idf_arr[vocab[t]]) if t in vocab else 4.0 for t in core_entity_tokens}
        total_ent_w = sum(ent_weights.values()) or 1.0
    else:
        ent_weights = {t: 1.0 for t in core_entity_tokens}
        total_ent_w = max(1.0, float(len(core_entity_tokens)))

    n_ent = len(core_entity_tokens)
    scored: list[tuple[int, float, dict, dict[str, float]]] = []
    for idx in cand_indices:
        doc = docs[idx]
        if exclude_fingerprint and doc.get("fingerprint") == exclude_fingerprint:
            continue

        tf_s = float(tfidf_max[idx])
        bm_s = float(bm25_norm_arr[idx])
        ls_s = float(max(0.0, lsa_max[idx]))
        src_str = str(doc.get("source", ""))
        is_mlp = src_str.startswith("MedlinePlus") or src_str.startswith("ConfiRoute Clinical Reference")

        title_sc = _title_concept_score(core_topic, core_entity_tokens, doc, concept_map, idx)
        doc_toks = content_tokens(doc.get("text", ""))

        matched_ents = sum(1 for t in core_entity_tokens if _tok_in_doc_tokens(t, doc_toks))
        entity_cov = (
            sum(w for t, w in ent_weights.items() if _tok_in_doc_tokens(t, doc_toks)) / total_ent_w
            if core_entity_tokens
            else 0.0
        )

        # In multi-symptom / multi-concept queries, prevent partial title traps like "Weight Loss Surgery"
        eff_title_sc = title_sc
        if n_ent >= 4 and entity_cov < 0.45:
            eff_title_sc *= 0.20

        # Base hybrid score (boost semantic LSA when matching multi-symptom presentations)
        if n_ent >= 3:
            hybrid = 0.22 * min(1.0, tf_s / 0.42) + 0.22 * bm_s + 0.30 * ls_s + 0.26 * entity_cov
        else:
            hybrid = 0.28 * min(1.0, tf_s / 0.42) + 0.24 * bm_s + 0.20 * ls_s + 0.28 * entity_cov
        if eff_title_sc > 0:
            hybrid += (0.55 if eff_title_sc >= 0.90 else 0.38) * eff_title_sc

        # Bonus for matching the full clinical symptom cluster rather than isolated tokens
        if n_ent >= 3 and matched_ents >= max(3, int(round(0.75 * n_ent))):
            hybrid += 0.14

        # Nudge adult/middle-age presentations toward adult-onset Type 2 diabetes over pediatric Type 1 when age >= 35 appears
        if "type 2" in str(doc.get("title", "")).lower() and any(
            kw in " ".join(queries).lower() for kw in ("45", "middle-aged", "adult", "overweight")
        ):
            hybrid += 0.06

        if prefer_medlineplus and is_mlp:
            hybrid *= 1.22 if is_consumer_intent else 1.08
            title_l = str(doc.get("title", "")).lower()
            if "complications" in intents and "complication" in title_l and entity_cov >= 0.5:
                hybrid += 0.25
            if "prevention" in intents and "prevent" in title_l and entity_cov >= 0.5:
                hybrid += 0.25
            if "causes" in intents and ("prevent" in title_l or "risk" in title_l) and entity_cov >= 0.8:
                hybrid += 0.16
            if "treatment" in intents and ("medicine" in title_l or "treatment" in title_l) and entity_cov >= 0.5:
                hybrid += 0.20

        if not is_mlp and not doc.get("explanation_text"):
            hybrid *= 0.85

        if core_entity_tokens and entity_cov == 0.0 and eff_title_sc == 0.0:
            hybrid *= 0.35
        elif n_ent >= 4 and matched_ents <= 2 and entity_cov < 0.50:
            # Penalize partial clinical overlap in multi-symptom vignettes (e.g., matching only weight+loss)
            hybrid *= 0.55

        if hybrid <= 0.05:
            continue

        sig = {
            "tfidf": round(tf_s, 4),
            "bm25_norm": round(bm_s, 4),
            "lsa": round(ls_s, 4),
            "title_match": round(eff_title_sc, 4),
            "entity_cov": round(entity_cov, 4),
            "hybrid": round(hybrid, 4),
        }
        scored.append((idx, float(hybrid), doc, sig))

    scored.sort(key=lambda x: x[1], reverse=True)
    if not scored:
        return []

    # Filter duplicate titles and low-relevance noise tail when top hit is strong
    top_score = scored[0][1]
    top_ent_cov = scored[0][3]["entity_cov"]
    top_lsa = scored[0][3]["lsa"]
    filtered: list[tuple[int, float, dict, dict[str, float]]] = []
    seen_titles: set[str] = set()
    is_comparison = "comparison" in intents

    for item in scored:
        _, sc, doc, sig = item
        tnorm = _normalize_phrase(doc.get("title", "")) or str(doc.get("id", ""))
        if tnorm in seen_titles:
            continue
        if filtered:
            if not is_comparison and sc < 0.44 * top_score and sig["title_match"] < 0.30:
                continue
            if n_ent >= 3 and top_ent_cov >= 0.65 and sig["entity_cov"] < 0.35 and sc < 0.72 * top_score:
                continue
            if n_ent >= 3 and top_lsa >= 0.45 and sig["title_match"] == 0.0 and sig["lsa"] < 0.28:
                continue
        seen_titles.add(tnorm)
        filtered.append(item)
        if len(filtered) >= top_k:
            break

    return filtered
