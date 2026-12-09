"""Structured, strictly grounded natural-language answer generator for healthcare QA."""

from __future__ import annotations

import re
from typing import Any

from sklearn.metrics.pairwise import cosine_similarity

from ml.features import content_tokens
from ml.question_understanding import QuestionUnderstanding

_INTENT_HEADING_KEYWORDS: dict[str, tuple[str, ...]] = {
    "definition": ("what is", "what are", "overview", "about", "how the", "main functions", "role of", "general uses"),
    "symptoms": ("symptom", "sign", "feel", "warning"),
    "causes": ("cause", "risk", "why", "trigger", "who is at risk", "who is more likely"),
    "prevention": ("prevent", "delay", "lower your risk", "reduce", "avoid", "better sleep"),
    "complications": ("complication", "health problem", "damage", "long-term", "untreated", "problems can", "not getting enough"),
    "treatment": ("treat", "medicine", "medication", "manage", "therapy", "care", "side effect", "used for", "first aid", "steps"),
    "diagnosis": ("diagnos", "test", "screen", "check", "a1c", "why it is done"),
}

_EVALUATION_NOTE = (
    "Consider consulting a qualified healthcare professional if you experience persistent or worsening symptoms, "
    "need diagnostic testing, or want personalized medical guidance."
)


def _clean_sentences(text: str, max_sents: int = 3) -> str:
    sents = re.split(r"(?<=[.!?])\s+", " ".join((text or "").split()))
    kept: list[str] = []
    for s in sents:
        s_clean = s.strip()
        if len(s_clean) < 12:
            continue
        if re.match(r"^NIH:\s*National Institute", s_clean, re.IGNORECASE):
            continue
        kept.append(s_clean)
        if len(kept) >= max_sents:
            break
    return " ".join(kept)


def _format_section_block(sec: dict[str, Any], max_bullets: int = 7, max_body_sents: int = 3) -> str:
    parts: list[str] = []
    body = _clean_sentences(sec.get("body", ""), max_sents=max_body_sents)
    if body:
        parts.append(body)
    bullets = [b.strip() for b in (sec.get("bullets") or []) if len(b.strip()) >= 4]
    if bullets:
        for b in bullets[:max_bullets]:
            parts.append(f"- {b}")
    return "\n".join(parts).strip()


def _score_section_for_intent(
    sec: dict[str, Any],
    intent: str,
    query_text: str,
    core_entity_tokens: set[str],
    tfidf_vec: Any,
    is_single_section: bool = False,
) -> float:
    heading = (sec.get("heading") or "").lower()
    sec_text = f"{heading} {sec.get('text', '')}".strip()
    if not sec_text:
        return 0.0

    kw_list = _INTENT_HEADING_KEYWORDS.get(intent, ())
    heading_bonus = 0.0
    for kw in kw_list:
        if kw in heading:
            heading_bonus = 0.55
            break

    if is_single_section and heading == "overview":
        heading_bonus = max(heading_bonus, 0.45)

    # Special guard: for "definition", avoid matching "What are the symptoms/treatments/complications..."
    if intent == "definition":
        if any(bad in heading for bad in ("symptom", "cause", "treatment", "complication", "prevent", "diagnos", "risk", "side effect", "schedule", "community immunity")):
            heading_bonus = 0.0
        elif heading.startswith("what are the types"):
            heading_bonus = 0.35
        elif "immune response" in heading or "what are vaccines" in heading:
            heading_bonus = 0.85
        elif heading.startswith("what is ") or heading.startswith("how the") or heading.startswith("main functions") or heading.startswith("role of"):
            heading_bonus = 0.80
        elif heading.startswith("what are ") or heading == "overview":
            heading_bonus = 0.65

    # Special guard: for "prevention", prefer "Can type 2..." or "How can I prevent..." over "What is..."
    if intent == "prevention" and "prevent" in heading:
        heading_bonus = 0.80

    # Special guard: for "complications", prefer "health problems" or "complication" and reject "what are the types"
    if intent == "complications":
        if "complication" in heading or "health problem" in heading:
            heading_bonus = 0.85
        elif any(bad in heading for bad in ("what are the types", "what is ", "diagnos", "prevent")):
            return 0.05

    q_vec = tfidf_vec.transform([query_text])
    s_vec = tfidf_vec.transform([sec_text])
    sim = float(cosine_similarity(q_vec, s_vec)[0, 0])

    sec_toks = content_tokens(sec_text)
    ent_cov = len(core_entity_tokens & sec_toks) / max(1, len(core_entity_tokens)) if core_entity_tokens else 0.0
    return heading_bonus + 0.45 * sim + 0.20 * ent_cov


def _pick_best_section_for_intent(
    intent: str,
    hits: list[tuple[int, float, dict, dict[str, float]]],
    qu: QuestionUnderstanding,
    tfidf_vec: Any,
    used_headings: set[str],
) -> tuple[str, dict[str, Any], dict] | None:
    best: tuple[float, dict[str, Any], dict] | None = None
    query_for_intent = f"{qu.core_topic} {intent}".strip()

    for rank, (_, doc_score, doc, sig) in enumerate(hits[:4]):
        sections = doc.get("sections") or []
        if not sections:
            continue
        is_single = len(sections) == 1
        base_rank = 0.32 if (rank == 0 and sig.get("title_match", 0.0) >= 0.75) else 0.16
        doc_rank_bonus = max(0.0, base_rank - 0.08 * rank)
        for sec in sections:
            h_key = f"{doc.get('doc_id')}:{sec.get('heading', '').lower()}"
            if h_key in used_headings:
                continue
            sc = _score_section_for_intent(
                sec, intent, query_for_intent, qu.core_entity_tokens, tfidf_vec, is_single_section=is_single
            )
            title_l = (doc.get("title") or "").lower()
            if intent == "prevention" and "prevent" in title_l:
                sc += 0.25
            if intent == "complications" and "complication" in title_l:
                sc += 0.25
            sc += doc_rank_bonus
            if best is None or sc > best[0]:
                best = (sc, sec, doc)

    if best and best[0] >= 0.35:
        h_key = f"{best[2].get('doc_id')}:{best[1].get('heading', '').lower()}"
        used_headings.add(h_key)
        heading_out = best[1].get("heading") or intent.title()
        if heading_out.lower() == "overview" and best[2].get("title"):
            heading_out = str(best[2]["title"])
        return heading_out, best[1], best[2]
    return None


def _build_comparison_answer(
    qu: QuestionUnderstanding,
    hits: list[tuple[int, float, dict, dict[str, float]]],
    tfidf_vec: Any,
) -> str | None:
    if not qu.comparison_entities:
        return None
    ent_a, ent_b = qu.comparison_entities
    from ml.build_index import tokenize_bm25
    from ml.features import STOPWORDS

    def _toks_with_nums(s: str) -> set[str]:
        return {t for t in tokenize_bm25(s) if t not in STOPWORDS}

    ent_a_toks = _toks_with_nums(ent_a)
    ent_b_toks = _toks_with_nums(ent_b)

    def find_doc_for_entity(toks: set[str], label: str) -> dict | None:
        best_doc = None
        best_sc = -1.0
        lbl_l = label.lower()
        for _, _, doc, _ in hits:
            title_l = (doc.get("title") or "").lower()
            t_toks = _toks_with_nums(title_l)
            sc = len(toks & t_toks) / max(1, len(toks))
            if lbl_l in title_l:
                sc += 0.6
            # Penalize if title mentions the OTHER entity's distinguishing number/word
            other_toks = (ent_b_toks if toks == ent_a_toks else ent_a_toks) - toks
            if other_toks & t_toks:
                sc -= 0.5
            if str(doc.get("source", "")).startswith("MedlinePlus") or str(doc.get("source", "")).startswith("ConfiRoute Clinical Reference"):
                sc += 0.70
            if sc > best_sc:
                best_sc = sc
                best_doc = doc
        return best_doc if best_sc >= 0.4 else None

    doc_a = find_doc_for_entity(ent_a_toks, ent_a)
    doc_b = find_doc_for_entity(ent_b_toks, ent_b)

    blocks: list[str] = []
    if doc_a and doc_b and doc_a.get("doc_id") != doc_b.get("doc_id"):
        for label, d in ((doc_a.get("title", ent_a.title()), doc_a), (doc_b.get("title", ent_b.title()), doc_b)):
            secs = d.get("sections") or []
            def_sec = secs[0] if secs else {"body": d.get("summary", ""), "bullets": []}
            cause_sec = next((s for s in secs if "cause" in s.get("heading", "").lower()), None)
            treat_sec = next(
                (s for s in secs if any(k in s.get("heading", "").lower() for k in ("treat", "side effect", "safety"))),
                None,
            )
            lines = [f"### {label}"]
            body = _format_section_block(def_sec, max_bullets=4, max_body_sents=3)
            if body:
                lines.append(body)
            if cause_sec:
                c_txt = _format_section_block(cause_sec, max_bullets=3, max_body_sents=2)
                if c_txt:
                    lines.append(f"**Causes / Risk factors:** {c_txt}")
            if treat_sec and treat_sec is not def_sec:
                t_txt = _format_section_block(treat_sec, max_bullets=3, max_body_sents=2)
                if t_txt:
                    lines.append(f"**Treatment / Safety Notes:** {t_txt}")
            blocks.append("\n".join(lines))
    else:
        # Look inside a shared overview doc (e.g. "Diabetes" section "What are the types of diabetes?")
        for _, _, d, _ in hits[:3]:
            for sec in d.get("sections") or []:
                txt_l = sec.get("text", "").lower()
                if any(t in txt_l for t in ent_a_toks) and any(t in txt_l for t in ent_b_toks):
                    formatted = _format_section_block(sec, max_bullets=6, max_body_sents=3)
                    if formatted:
                        blocks.append(f"### {sec.get('heading', 'Comparison')}\n{formatted}")
                        break
            if blocks:
                break

    if not blocks:
        return None
    blocks.append(f"### Medical Evaluation\n{_EVALUATION_NOTE}")
    return "\n\n".join(blocks)


def _extract_factual_explanation(
    qu: QuestionUnderstanding,
    hits: list[tuple[int, float, dict, dict[str, float]]],
    tfidf_vec: Any,
) -> str:
    """Synthesize a clean natural-language answer from MedlinePlus + MedMCQA explanations."""
    q_vec = tfidf_vec.transform([qu.effective_question])
    q_toks = content_tokens(qu.effective_question)
    vocab = tfidf_vec.vocabulary_
    idf_arr = tfidf_vec.idf_
    q_idf = {t: float(idf_arr[vocab[t]]) for t in q_toks if t in vocab}
    total_idf = sum(q_idf.values()) or max(1.0, float(len(q_toks)))

    candidates: list[tuple[float, str, str]] = []
    seen: set[str] = set()

    for rank, (_, doc_sc, doc, _) in enumerate(hits[:5]):
        is_mlp = str(doc.get("source", "")).startswith("MedlinePlus")
        # Prefer clean explanation_text for MedMCQA, or clean sentences for MedlinePlus
        if not is_mlp and doc.get("explanation_text"):
            ans = (doc.get("answer_text") or "").strip()
            exp = doc["explanation_text"]
            text_pool = [exp] if (ans and ans.lower() in exp.lower()) else [f"{exp} (Key answer: {ans})." if ans else exp]
        else:
            raw = doc.get("text", "")
            text_pool = re.split(r"(?<=[.!?])\s+|\n+", raw)

        for sent in text_pool:
            s_clean = " ".join(sent.split()).strip()
            s_clean = re.sub(r"^(Explanation|Answer|Ans)\s*[:\-]\s*", "", s_clean, flags=re.IGNORECASE)
            if len(s_clean) < 18 or len(s_clean) > 480:
                continue
            if re.match(r"^\([A-D]\)\s", s_clean):
                continue
            if re.match(r"^NIH:\s*National Institute", s_clean, re.IGNORECASE):
                continue
            key = s_clean[:65].lower()
            if key in seen:
                continue
            seen.add(key)

            s_toks = content_tokens(s_clean)
            if not s_toks:
                continue
            idf_rec = sum(w for t, w in q_idf.items() if t in s_toks) / total_idf
            ent_cov = len(qu.core_entity_tokens & s_toks) / max(1, len(qu.core_entity_tokens)) if qu.core_entity_tokens else idf_rec
            s_vec = tfidf_vec.transform([s_clean])
            sim = float(cosine_similarity(q_vec, s_vec)[0, 0])
            sc = 0.42 * sim + 0.35 * idf_rec + 0.23 * ent_cov + (0.08 if is_mlp else 0.04) + max(0.0, 0.08 - 0.02 * rank)
            if ent_cov > 0 or idf_rec > 0.20 or sim > 0.20:
                candidates.append((sc, s_clean, doc.get("title", "Medical reference")))

    if not candidates:
        return ""
    candidates.sort(key=lambda x: x[0], reverse=True)
    chosen = [c[1] for c in candidates[:3]]
    return " ".join(chosen)


def generate_grounded_answer(
    qu: QuestionUnderstanding,
    hits: list[tuple[int, float, dict, dict[str, float]]],
    tfidf_vec: Any,
) -> str:
    """
    Generate a clear, structured, educational natural-language answer strictly grounded
    in the retrieved MedlinePlus sections and MedMCQA explanations.
    """
    if not hits:
        return ""

    # 1. Comparison intent
    if "comparison" in qu.intents:
        comp_ans = _build_comparison_answer(qu, hits, tfidf_vec)
        if comp_ans:
            return comp_ans

    # 2. Structured MedlinePlus multi-section generation for consumer/educational intents
    educational_intents = [
        it
        for it in qu.intents
        if it in ("definition", "symptoms", "causes", "prevention", "complications", "treatment", "diagnosis")
    ]

    if educational_intents:
        used_headings: set[str] = set()
        sections_out: list[str] = []

        for intent in educational_intents[:5]:
            picked = _pick_best_section_for_intent(intent, hits, qu, tfidf_vec, used_headings)
            if picked:
                heading, sec, doc = picked
                max_sents = 5 if len(doc.get("sections") or []) == 1 else 3
                formatted = _format_section_block(sec, max_bullets=8, max_body_sents=max_sents)
                if formatted:
                    sections_out.append(f"### {heading}\n{formatted}")

        # If user asked "What is X?" or "Explain X in simple language", also attach key types/facts if concise
        if educational_intents == ["definition"] and hits[0][2].get("sections"):
            top_doc = hits[0][2]
            for sec in top_doc["sections"][1:3]:
                h_l = sec.get("heading", "").lower()
                if any(k in h_l for k in ("type", "symptom", "diagnos")) and f"{top_doc.get('doc_id')}:{h_l}" not in used_headings:
                    formatted = _format_section_block(sec, max_bullets=4, max_body_sents=2)
                    if formatted and len(formatted) < 650:
                        sections_out.append(f"### {sec['heading']}\n{formatted}")
                        break

        if sections_out:
            # Add brief medical evaluation guidance when discussing diseases/symptoms/complications/treatment
            if any(it in ("definition", "symptoms", "complications", "treatment", "causes") for it in educational_intents):
                sections_out.append(f"### When to Seek Medical Evaluation\n{_EVALUATION_NOTE}")
            return "\n\n".join(sections_out)

    # 3. Factual / biomedical / MedMCQA-supported explanation
    factual = _extract_factual_explanation(qu, hits, tfidf_vec)
    if factual:
        return factual

    return ""
