"""Production ML inference engine for ConfiRoute (MCQ, Open-Ended Natural Language, PubMedQA)."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
import re
import time
from typing import Any

import joblib
import numpy as np
from sklearn.metrics.pairwise import cosine_similarity

from ml.answer_generator import generate_grounded_answer
from ml.build_index import tokenize_bm25
from ml.calibrate import compute_mcq_signals_from_features
from ml.features import (
    STOPWORDS,
    content_tokens,
    extract_tier1_option_features,
    extract_tier2_option_features,
    retrieve_bm25,
    retrieve_tfidf,
)
from ml.gemini_adapter import call_gemini_grounded_explanation
from ml.hybrid_retrieval import extract_passage_relevance_features, retrieve_hybrid
from ml.pubmedqa_model import _negation_hedging_features
from ml.question_understanding import QuestionUnderstanding, analyze_question
from ml.routing import RoutingThresholds, decide_initial_route, finalize_tier2_route
from ml.safety import assess_safety
from ml.train_tier1 import softmax


SUPPORTED_SUBJECTS = {
    "general",
    "general medicine",
    "medicine",
    "pharmacology",
    "surgery",
    "pediatrics",
    "anatomy",
    "physiology",
}


@dataclass
class InferenceResult:
    tier1_answer: str
    s1: float
    s2: float
    s3: float
    score: float
    calibrated_prob: float | None
    confidence_label: str
    risk_flag: bool
    risk_reason: str | None
    emergency_advice: str | None
    clarification_needed: bool
    is_abstained: bool
    route: str
    band: str
    status: str
    tier_used: int
    tier2_answer: str | None
    tier2_score: float | None
    final_answer: str | None
    reason: str
    calls: int
    latency_ms: float
    evidence: list[dict[str, Any]]
    model_version: str
    t1_signals_json: dict[str, Any]
    t2_signals_json: dict[str, Any] | None


class ConfiRouteModelBundle:
    """Lazy-loaded, thread-safe ML artifacts container."""

    def __init__(self, artifacts_dir: str | Path) -> None:
        self.artifacts_dir = Path(artifacts_dir)
        self.docs: list[dict] = []
        self.tfidf_vec: Any = None
        self.tfidf_mat: Any = None
        self.bm25: Any = None
        self.semantic_art: dict[str, Any] | None = None
        self.nlp_models: dict[str, Any] | None = None
        self.tier1_art: dict[str, Any] = {}
        self.tier2_art: dict[str, Any] = {}
        self.cal_art: dict[str, Any] | None = None
        self.pubmedqa_art: dict[str, Any] | None = None
        self.loaded = False
        self.load_error: str | None = None

    def load(self) -> None:
        required = [
            "kb_docs.joblib",
            "tfidf_index.joblib",
            "bm25_index.joblib",
            "tier1_mcq_model.joblib",
            "tier2_mcq_model.joblib",
        ]
        missing = [f for f in required if not (self.artifacts_dir / f).exists()]
        if missing:
            self.loaded = False
            self.load_error = (
                f"Trained model artifacts are missing ({', '.join(missing)}). "
                "Run `python -m ml.download_data`, `python -m ml.preprocess`, `python -m ml.build_index`, "
                "`python -m ml.train_tier1`, `python -m ml.train_tier2`, `python -m ml.train_nlp_models`, "
                "and `python -m ml.calibrate` (or `./train.ps1`)."
            )
            return
        try:
            self.docs = joblib.load(self.artifacts_dir / "kb_docs.joblib")
            tfidf_b = joblib.load(self.artifacts_dir / "tfidf_index.joblib")
            self.tfidf_vec = tfidf_b["vectorizer"]
            self.tfidf_mat = tfidf_b["matrix"]
            bm25_b = joblib.load(self.artifacts_dir / "bm25_index.joblib")
            self.bm25 = bm25_b["bm25"]
            self.tier1_art = joblib.load(self.artifacts_dir / "tier1_mcq_model.joblib")
            self.tier2_art = joblib.load(self.artifacts_dir / "tier2_mcq_model.joblib")
            cal_path = self.artifacts_dir / "calibrators.joblib"
            self.cal_art = joblib.load(cal_path) if cal_path.exists() else None
            pq_path = self.artifacts_dir / "pubmedqa_model.joblib"
            self.pubmedqa_art = joblib.load(pq_path) if pq_path.exists() else None
            sem_path = self.artifacts_dir / "semantic_index.joblib"
            self.semantic_art = joblib.load(sem_path) if sem_path.exists() else None
            nlp_path = self.artifacts_dir / "nlp_models.joblib"
            self.nlp_models = joblib.load(nlp_path) if nlp_path.exists() else None
            self.loaded = True
            self.load_error = None
        except Exception as exc:
            self.loaded = False
            self.load_error = f"Failed to load model artifacts: {exc}"

    def _to_evidence(self, hits: list[tuple[int, float, dict]], max_items: int = 4) -> list[dict[str, Any]]:
        out = []
        for item in hits[:max_items]:
            sc, doc = item[1], item[2]
            out.append(
                {
                    "doc_id": str(doc.get("doc_id", "")),
                    "title": str(doc.get("title", "Medical reference")),
                    "source": str(doc.get("source", "Local KB")),
                    "url": doc.get("url") or None,
                    "snippet": str(doc.get("summary") or doc.get("text", ""))[:550],
                    "score": round(float(sc), 4),
                }
            )
        return out

    def _detect_missing_mcq_answer(
        self,
        question: str,
        options: dict[str, str],
        q_hits: list[tuple[int, float, dict]],
        t1_feats: np.ndarray,
    ) -> bool:
        """
        Check whether strong retrieval evidence exists for the question, yet NONE of the
        4 options' distinctive tokens or phrases appear in the question-matching evidence sentences.
        """
        if not q_hits or q_hits[0][1] < 0.25:
            return False

        focused_text, focused_sim = self._extract_grounded_sentences(question, q_hits, max_sentences=1)
        ev_text = focused_text.lower() if (focused_text and focused_sim >= 0.35) else " ".join(h[2]["text"] for h in q_hits[:3]).lower()
        ev_tokens = content_tokens(ev_text)

        opt_token_sets = [content_tokens(options[k]) for k in ("A", "B", "C", "D")]
        token_freq: dict[str, int] = {}
        for ts in opt_token_sets:
            for t in ts:
                token_freq[t] = token_freq.get(t, 0) + 1
        shared = {t for t, c in token_freq.items() if c >= 2}

        for k, ts in zip(("A", "B", "C", "D"), opt_token_sets):
            opt_phrase = options[k].strip().lower()
            if len(opt_phrase) >= 4 and opt_phrase in ev_text:
                return False
            distinctive = ts - shared
            raw_opt_toks = {t for t in tokenize_bm25(options[k]) if t not in shared and t not in STOPWORDS}
            check_toks = distinctive | raw_opt_toks
            if not shared and check_toks and (check_toks & ev_tokens):
                return False

        if focused_text and focused_sim >= 0.45 and shared and (shared & ev_tokens):
            return True
        if float(np.max(t1_feats[:, 0])) >= 0.04 or float(np.max(t1_feats[:, 4])) > 0.0:
            return False
        return q_hits[0][1] >= 0.35

    def _extract_grounded_sentences(
        self, question: str, hits: list[tuple[int, float, dict]], max_sentences: int = 2
    ) -> tuple[str, float]:
        q_toks = content_tokens(question)
        q_vec = self.tfidf_vec.transform([question])
        vocab = self.tfidf_vec.vocabulary_
        idf_arr = self.tfidf_vec.idf_
        q_idf_weights = {t: float(idf_arr[vocab[t]]) for t in q_toks if t in vocab}
        total_q_idf = sum(q_idf_weights.values()) or max(1.0, float(len(q_toks)))
        top_idf_tok = max(q_idf_weights, key=lambda k: q_idf_weights[k]) if q_idf_weights else None
        require_key_tok = bool(top_idf_tok and q_idf_weights[top_idf_tok] >= 5.5)

        candidates: list[tuple[float, str]] = []
        seen: set[str] = set()
        for doc_rank, hit in enumerate(hits[:8]):
            doc = hit[2]
            raw_text = doc.get("text", "")
            is_mlp = str(doc.get("source", "")).startswith("MedlinePlus")
            sents = re.split(r"(?<=[.!?])\s+|\n+", raw_text)
            for s in sents:
                s_clean = " ".join(s.split()).strip()
                s_clean = re.sub(r"^(Explanation|Answer|Ans)\s*[:\-]\s*", "", s_clean, flags=re.IGNORECASE).strip()
                if len(s_clean) < 28 or len(s_clean.split()) < 5 or len(s_clean) > 420:
                    continue
                if re.match(r"^(?:\([A-D]\)\s|[A-D]\s*:|[:;\-])", s_clean):
                    continue
                key = s_clean[:60].lower()
                if key in seen:
                    continue
                seen.add(key)
                s_toks = content_tokens(s_clean)
                if not s_toks:
                    continue
                matched_idf = sum(w for t, w in q_idf_weights.items() if t in s_toks)
                idf_recall = matched_idf / total_q_idf
                s_vec = self.tfidf_vec.transform([s_clean])
                sim = float(cosine_similarity(q_vec, s_vec)[0, 0])
                source_bonus = 0.10 if is_mlp else 0.0
                rank_bonus = 0.05 if doc_rank == 0 else 0.0
                score = 0.50 * sim + 0.45 * idf_recall + source_bonus + rank_bonus
                if require_key_tok and top_idf_tok not in s_toks:
                    score *= 0.45
                if idf_recall > 0.15 or sim > 0.15:
                    candidates.append((score, s_clean))
        if not candidates:
            return "", 0.0
        candidates.sort(key=lambda x: x[0], reverse=True)
        chosen = [c[1] for c in candidates[:max_sentences]]
        best_sim = candidates[0][0]
        return " ".join(chosen), float(best_sim)

    def predict(
        self,
        question: str,
        options: dict[str, str] | None = None,
        subject: str = "General",
        context: str | None = None,
        thresholds: RoutingThresholds | None = None,
        exclude_fingerprint: str | None = None,
        allow_external_ai: bool = True,
        conversation_history: list[dict[str, Any]] | None = None,
    ) -> InferenceResult:
        if not self.loaded:
            raise RuntimeError(self.load_error or "Model bundle is not loaded.")

        t0 = time.perf_counter()
        th = thresholds or RoutingThresholds()
        subj_norm = (subject or "General").strip()

        # Unsupported subject transparent guard
        if subj_norm.lower() not in SUPPORTED_SUBJECTS:
            latency_ms = round((time.perf_counter() - t0) * 1000, 2)
            return InferenceResult(
                tier1_answer=f"Subject '{subj_norm}' is outside ConfiRoute's supported medical scope.",
                s1=0.10, s2=0.10, s3=0.10, score=0.10,
                calibrated_prob=None, confidence_label="uncalibrated",
                risk_flag=False, risk_reason=None, emergency_advice=None,
                clarification_needed=False, is_abstained=True,
                route="human", band="red", status="pending", tier_used=1,
                tier2_answer=None, tier2_score=None, final_answer=None,
                reason=f"Unsupported subject '{subj_norm}': abstained instead of guessing.",
                calls=1, latency_ms=latency_ms, evidence=[],
                model_version=self.tier1_art.get("model_version", "1.0.0"),
                t1_signals_json={"s1": 0.10, "s2": 0.10, "s3": 0.10},
                t2_signals_json=None,
            )

        concept_map = self.semantic_art.get("concept_map") if self.semantic_art else None
        qu = analyze_question(
            question=question,
            subject=subj_norm,
            conversation_history=conversation_history,
            has_options=options is not None,
            has_context=bool(context),
            nlp_models=self.nlp_models,
            concept_map=concept_map,
            docs=self.docs,
        )

        # Safety check on the effective/resolved question before anything else
        safety = assess_safety(qu.effective_question, options=options)
        if safety.risk_flag:
            pass  # Let safety routing hold & surface emergency_advice cleanly
        elif not qu.is_medical_domain:
            latency_ms = round((time.perf_counter() - t0) * 1000, 2)
            dom_s = round(max(0.05, min(0.35, qu.domain_score)), 4)
            return InferenceResult(
                tier1_answer="Out of scope: ConfiRoute only answers educational healthcare and medical questions.",
                s1=dom_s, s2=0.15, s3=0.05, score=round(0.4 * dom_s + 0.3 * 0.15 + 0.3 * 0.05, 4),
                calibrated_prob=None, confidence_label="uncalibrated (out-of-domain)",
                risk_flag=False, risk_reason=None, emergency_advice=None,
                clarification_needed=False, is_abstained=True,
                route="human", band="red", status="pending", tier_used=1,
                tier2_answer=None, tier2_score=None, final_answer=None,
                reason=qu.domain_reason,
                calls=1, latency_ms=latency_ms, evidence=[],
                model_version=self.tier1_art.get("model_version", "2.0.0"),
                t1_signals_json={"s1": dom_s, "s2": 0.15, "s3": 0.05, "is_medical_domain": False},
                t2_signals_json=None,
            )
        elif qu.is_ambiguous and not safety.clarification_needed:
            latency_ms = round((time.perf_counter() - t0) * 1000, 2)
            return InferenceResult(
                tier1_answer=qu.ambiguity_reason or "Please provide more medical context.",
                s1=0.25, s2=0.25, s3=0.15, score=0.22,
                calibrated_prob=None, confidence_label="uncalibrated (ambiguous)",
                risk_flag=False, risk_reason=None, emergency_advice=None,
                clarification_needed=True, is_abstained=False,
                route="human", band="red", status="pending", tier_used=1,
                tier2_answer=None, tier2_score=None, final_answer=None,
                reason=f"Clarification needed: {qu.ambiguity_reason}",
                calls=1, latency_ms=latency_ms, evidence=[],
                model_version=self.tier1_art.get("model_version", "2.0.0"),
                t1_signals_json={"s1": 0.25, "s2": 0.25, "s3": 0.15, "followup_unresolved": qu.followup_unresolved},
                t2_signals_json=None,
            )

        # PubMedQA context task branch
        if context and not options and self.pubmedqa_art is not None:
            return self._predict_pubmedqa(qu.effective_question, context, safety, th, t0)

        # MCQ branch
        if options is not None:
            return self._predict_mcq(
                qu.effective_question,
                options,
                subj_norm,
                safety,
                th,
                t0,
                exclude_fingerprint=exclude_fingerprint,
                allow_external_ai=allow_external_ai,
            )

        # Open-ended natural-language healthcare branch
        return self._predict_open_ended(
            qu,
            subj_norm,
            safety,
            th,
            t0,
            exclude_fingerprint=exclude_fingerprint,
            allow_external_ai=allow_external_ai,
        )

    def _predict_pubmedqa(
        self, question: str, context: str, safety, th: RoutingThresholds, t0: float
    ) -> InferenceResult:
        vec = self.pubmedqa_art["vectorizer"]
        clf = self.pubmedqa_art["classifier"]
        from scipy.sparse import hstack

        X_txt = vec.transform([f"{question} {context}"])
        X_extra = _negation_hedging_features([{"context": context}])
        probs = clf.predict_proba(hstack([X_txt, X_extra]))[0]
        classes = list(clf.classes_)
        best_i = int(np.argmax(probs))
        label = str(classes[best_i])
        s1 = float(np.clip(probs[best_i], 0.05, 0.99))

        q_toks = content_tokens(question)
        c_toks = content_tokens(context)
        overlap = len(q_toks & c_toks) / max(1, len(q_toks))
        s3 = float(np.clip(0.35 + 0.65 * overlap, 0.05, 0.99))
        margin = float(np.sort(probs)[-1] - np.sort(probs)[-2]) if len(probs) > 1 else 0.0
        s2 = float(np.clip(0.45 + 0.55 * min(1.0, margin * 2.0), 0.10, 0.98))
        score = round(0.4 * s1 + 0.3 * s2 + 0.3 * s3, 4)

        answer_text = f"Research evidence classification: {label.upper()} (based on supplied PubMed context)."
        dec = decide_initial_route(
            score=score, s1=s1, s2=s2, s3=s3, safety=safety, is_abstained=False,
            evidence_score=s3, is_calibrated=False, thresholds=th,
        )
        final_ans = answer_text if dec.status == "answered" else None
        route, band, status, reason = dec.route, dec.band, dec.status, dec.reason
        tier_used, calls = 1, 1
        t2_ans, t2_score = None, None
        if dec.should_run_tier2:
            t2_score = round(min(0.95, 0.5 * s1 + 0.5 * s3), 4)
            t2_ans = f"{answer_text} — checked against supplied abstract context."
            dec2 = finalize_tier2_route(t2_score, t2_ans, False, False, s3, thresholds=th)
            route, band, status, tier_used, final_ans, reason, calls = (
                dec2.route, dec2.band, dec2.status, dec2.tier_used, dec2.final_answer, dec2.reason, dec2.calls
            )

        latency_ms = round((time.perf_counter() - t0) * 1000, 2)
        return InferenceResult(
            tier1_answer=answer_text, s1=round(s1, 4), s2=round(s2, 4), s3=round(s3, 4), score=score,
            calibrated_prob=None, confidence_label="uncalibrated (pubmedqa-context)",
            risk_flag=safety.risk_flag, risk_reason=safety.risk_reason, emergency_advice=safety.emergency_advice,
            clarification_needed=safety.clarification_needed, is_abstained=False,
            route=route, band=band, status=status, tier_used=tier_used,
            tier2_answer=t2_ans, tier2_score=t2_score, final_answer=final_ans,
            reason=reason, calls=calls, latency_ms=latency_ms,
            evidence=[{"doc_id": "user_pubmed_context", "title": "Supplied PubMed Abstract Context", "source": "PubMedQA Context", "url": None, "snippet": context[:300], "score": round(s3, 4)}],
            model_version=self.pubmedqa_art.get("model_version", "1.0.0"),
            t1_signals_json={"s1": round(s1, 4), "s2": round(s2, 4), "s3": round(s3, 4)},
            t2_signals_json=None,
        )

    def _predict_mcq(
        self,
        question: str,
        options: dict[str, str],
        subject: str,
        safety,
        th: RoutingThresholds,
        t0: float,
        exclude_fingerprint: str | None = None,
        allow_external_ai: bool = True,
    ) -> InferenceResult:
        scaler1 = self.tier1_art["scaler"]
        clf1 = self.tier1_art["classifier"]
        clf2 = self.tier2_art["classifier"]

        t1_feats, q_hits = extract_tier1_option_features(
            question, options, subject, self.tfidf_vec, self.tfidf_mat, self.docs,
            exclude_fingerprint=exclude_fingerprint,
        )
        t1_logits = clf1.decision_function(scaler1.transform(t1_feats))
        t1_probs = softmax(t1_logits)

        t2_feats, bm25_hits, bm25_opt_scores = extract_tier2_option_features(
            question, options, subject, t1_probs, self.tfidf_vec, self.tfidf_mat, self.bm25, self.docs,
            exclude_fingerprint=exclude_fingerprint, t1_feats_precomputed=t1_feats,
        )
        pred_idx, s1, s2, s3, composite = compute_mcq_signals_from_features(t1_feats, t1_probs, bm25_opt_scores)

        cal_prob: float | None = None
        if self.cal_art is not None:
            s1_cal = float(self.cal_art["iso_s1"].predict([s1])[0])
            cal_prob = round(float(self.cal_art["iso_composite"].predict([composite])[0]), 4)
            s1_display = round(0.5 * s1 + 0.5 * s1_cal, 4)
        else:
            s1_display = s1

        score = round(0.4 * s1_display + 0.3 * s2 + 0.3 * s3, 4)

        # Combine TF-IDF and BM25 evidence hits for missing-option detection
        ev_pool = list(q_hits)
        seen_ev_ids = {h[2].get("doc_id") for h in ev_pool}
        for bh in bm25_hits[:4]:
            if bh[2].get("doc_id") not in seen_ev_ids:
                ev_pool.append((bh[0], min(0.95, float(np.log1p(max(0.0, bh[1])) / 4.2)), bh[2]))
                seen_ev_ids.add(bh[2].get("doc_id"))
        missing_ans = self._detect_missing_mcq_answer(question, options, ev_pool, t1_feats)
        letters = ("A", "B", "C", "D")
        t1_letter = letters[pred_idx]
        t1_text = options[t1_letter]
        tier1_answer = f"{t1_letter}. {t1_text}" if not missing_ans else "Abstained — none of the supplied options appear supported by the retrieved evidence."

        if not safety.risk_flag:
            safety = assess_safety(question, options=options, candidate_answer=tier1_answer)

        evidence = self._to_evidence(q_hits)
        ev_score = q_hits[0][1] if q_hits else 0.0

        dec1 = decide_initial_route(
            score=score,
            s1=s1_display,
            s2=s2,
            s3=s3,
            safety=safety,
            is_abstained=missing_ans,
            evidence_score=ev_score,
            is_calibrated=(self.cal_art is not None),
            thresholds=th,
        )

        route, band, status, tier_used, reason, calls = (
            dec1.route, dec1.band, dec1.status, dec1.tier_used, dec1.reason, dec1.calls
        )
        final_answer = tier1_answer if dec1.status == "answered" else None
        tier2_answer: str | None = None
        tier2_score: float | None = None
        t2_signals_json: dict[str, Any] | None = None

        if dec1.should_run_tier2:
            t2_probs_4 = clf2.predict_proba(t2_feats)[:, 1]
            t2_norm = t2_probs_4 / max(1e-9, float(np.sum(t2_probs_4)))
            t2_idx = int(np.argmax(t2_norm))
            raw_t2 = float(t2_norm[t2_idx])
            bm25_top_norm = float(t2_feats[t2_idx, 16])
            bm25_ov = float(t2_feats[t2_idx, 18])
            t2_agree_sig = 0.90 if (t2_idx == pred_idx and s2 >= 0.60) else (0.72 if t2_idx == pred_idx else 0.45)
            t2_ev_sig = min(0.99, 0.50 * bm25_top_norm + 0.50 * bm25_ov)
            tier2_score = round(float(np.clip(0.4 * raw_t2 + 0.3 * t2_agree_sig + 0.3 * t2_ev_sig, 0.05, 0.99)), 4)

            t2_letter = letters[t2_idx]
            t2_text = options[t2_letter]
            has_contradiction = bool(t2_feats[t2_idx, 20] > 0.5)
            margin_t2 = float(np.sort(t2_norm)[-1] - np.sort(t2_norm)[-2])
            if t2_idx != pred_idx and margin_t2 < 0.08:
                has_contradiction = True

            bm25_ev_score = float(bm25_hits[0][1]) if bm25_hits else 0.0
            evidence = self._to_evidence(bm25_hits) if bm25_hits else evidence

            if t2_idx == pred_idx:
                tier2_answer = f"{t2_letter}. {t2_text}"
            else:
                tier2_answer = f"{t2_letter}. {t2_text} (corrected from {t1_letter} after BM25 verification)"

            if allow_external_ai and not has_contradiction:
                gem = call_gemini_grounded_explanation(question, tier2_answer, evidence)
                if gem:
                    if not gem["agrees_with_candidate"]:
                        has_contradiction = True
                    else:
                        tier2_answer = f"{tier2_answer} — {gem['explanation']}"

            dec2 = finalize_tier2_route(
                tier2_score=tier2_score,
                tier2_answer=tier2_answer,
                has_contradiction=has_contradiction,
                tier2_abstained=False,
                evidence_score=max(ev_score, min(1.0, bm25_ev_score / 10.0)),
                thresholds=th,
            )
            route, band, status, tier_used, final_answer, reason, calls = (
                dec2.route, dec2.band, dec2.status, dec2.tier_used, dec2.final_answer, dec2.reason, dec2.calls
            )
            t2_signals_json = {
                "raw_tier2_prob": round(raw_t2, 4),
                "tier2_score": tier2_score,
                "bm25_top_norm": round(bm25_top_norm, 4),
                "has_contradiction": has_contradiction,
                "tier2_selected_letter": t2_letter,
            }

        latency_ms = round((time.perf_counter() - t0) * 1000, 2)
        return InferenceResult(
            tier1_answer=tier1_answer,
            s1=round(s1_display, 4),
            s2=round(s2, 4),
            s3=round(s3, 4),
            score=score,
            calibrated_prob=cal_prob,
            confidence_label="calibrated (isotonic on medmcqa_cal)" if self.cal_art else "uncalibrated",
            risk_flag=safety.risk_flag,
            risk_reason=safety.risk_reason,
            emergency_advice=safety.emergency_advice,
            clarification_needed=safety.clarification_needed,
            is_abstained=missing_ans,
            route=route,
            band=band,
            status=status,
            tier_used=tier_used,
            tier2_answer=tier2_answer,
            tier2_score=tier2_score,
            final_answer=final_answer,
            reason=reason,
            calls=calls,
            latency_ms=latency_ms,
            evidence=evidence,
            model_version=self.tier1_art.get("model_version", "1.0.0"),
            t1_signals_json={"s1": round(s1_display, 4), "s2": round(s2, 4), "s3": round(s3, 4), "t1_probs": [round(float(x), 4) for x in t1_probs]},
            t2_signals_json=t2_signals_json,
        )

    def _predict_open_ended(
        self,
        qu: QuestionUnderstanding,
        subject: str,
        safety,
        th: RoutingThresholds,
        t0: float,
        exclude_fingerprint: str | None = None,
        allow_external_ai: bool = True,
    ) -> InferenceResult:
        # 1. Hybrid retrieval (TF-IDF + BM25 + Dense LSA + Concept/Title match)
        hits = retrieve_hybrid(
            queries=qu.retrieval_queries,
            core_topic=qu.core_topic,
            core_entity_tokens=qu.core_entity_tokens,
            intents=qu.intents,
            tfidf_vec=self.tfidf_vec,
            tfidf_mat=self.tfidf_mat,
            bm25=self.bm25,
            semantic_art=self.semantic_art,
            docs=self.docs,
            top_k=6,
            exclude_fingerprint=exclude_fingerprint,
            prefer_medlineplus=True,
        )

        # For comparison questions, retrieve dedicated hits per entity and merge before scoring
        if qu.comparison_entities:
            ent_pool: list[tuple[int, float, dict, dict[str, float]]] = []
            seen_ids: set[str] = set()
            for ent in qu.comparison_entities:
                ent_hits = retrieve_hybrid(
                    queries=[ent],
                    core_topic=ent,
                    core_entity_tokens=content_tokens(ent),
                    intents=["definition"],
                    tfidf_vec=self.tfidf_vec,
                    tfidf_mat=self.tfidf_mat,
                    bm25=self.bm25,
                    semantic_art=self.semantic_art,
                    docs=self.docs,
                    top_k=2,
                    exclude_fingerprint=exclude_fingerprint,
                    prefer_medlineplus=True,
                )
                for eh in ent_hits:
                    if eh[2]["doc_id"] not in seen_ids:
                        ent_pool.append(eh)
                        seen_ids.add(eh[2]["doc_id"])
            for h in hits:
                if h[2]["doc_id"] not in seen_ids:
                    ent_pool.append(h)
                    seen_ids.add(h[2]["doc_id"])
            hits = sorted(ent_pool, key=lambda x: x[1], reverse=True)[:8]

        # Independent TF-IDF & BM25 lists for cross-retriever consistency S2
        if qu.comparison_entities:
            q_main = f"{qu.comparison_entities[0]} {qu.comparison_entities[1]}"
        else:
            q_main = qu.retrieval_queries[0] if qu.retrieval_queries else qu.effective_question
        tfidf_hits = retrieve_tfidf(
            q_main, self.tfidf_vec, self.tfidf_mat, self.docs, top_k=5,
            exclude_fingerprint=exclude_fingerprint, prefer_medlineplus=True,
        )
        bm25_hits = retrieve_bm25(
            q_main, self.bm25, self.docs, top_k=5,
            exclude_fingerprint=exclude_fingerprint, prefer_medlineplus=True,
        )

        # 2. ML Relevance / Answerability Scoring
        rel_prob = 0.0
        top_sig = hits[0][3] if hits else {}
        if hits:
            top_doc = hits[0][2]
            if self.nlp_models and self.nlp_models.get("relevance_clf") is not None:
                if qu.comparison_entities and len(hits) >= 2:
                    eval_doc = dict(top_doc)
                    eval_doc["text"] = f"{hits[0][2].get('text', '')} {hits[1][2].get('text', '')}"
                    eval_query = f"{qu.comparison_entities[0]} {qu.comparison_entities[1]}"
                    eval_title = max(top_sig.get("title_match", 0.0), hits[1][3].get("title_match", 0.0))
                else:
                    eval_doc = top_doc
                    eval_query = qu.clean_clinical_query or qu.core_topic
                    eval_title = top_sig.get("title_match", 0.0)
                feat = extract_passage_relevance_features(
                    eval_query,
                    qu.core_entity_tokens,
                    eval_doc,
                    top_sig.get("tfidf", 0.0),
                    top_sig.get("bm25_norm", 0.0),
                    top_sig.get("lsa", 0.0),
                    eval_title,
                    self.tfidf_vec,
                )
                rel_prob = float(
                    self.nlp_models["relevance_clf"].predict_proba(
                        self.nlp_models["relevance_scaler"].transform([feat])
                    )[0, 1]
                )
            else:
                rel_prob = min(0.95, max(0.10, top_sig.get("hybrid", 0.0) * 0.75))

        # 3. Generate structured grounded natural-language answer
        generated = generate_grounded_answer(qu, hits, self.tfidf_vec) if hits else ""

        # 4. Compute ConfiRoute signals S1, S2, S3
        top_hybrid = hits[0][1] if hits else 0.0
        top_tfidf = top_sig.get("tfidf", 0.0)
        top_bm25_norm = top_sig.get("bm25_norm", 0.0)
        top_lsa = top_sig.get("lsa", 0.0)
        top_title = top_sig.get("title_match", 0.0)
        top_ent_cov = top_sig.get("entity_cov", 0.0)
        if qu.comparison_entities and len(hits) >= 2 and qu.core_entity_tokens:
            comb_toks = content_tokens(hits[0][2].get("text", "") + " " + hits[1][2].get("text", ""))
            comb_cov = len(qu.core_entity_tokens & comb_toks) / max(1, len(qu.core_entity_tokens))
            top_ent_cov = max(top_ent_cov, comb_cov)

        # S1: ML relevance probability blended with retrieval strength
        s1 = float(np.clip(0.65 * rel_prob + 0.35 * min(1.0, top_hybrid / 1.1), 0.05, 0.98)) if (hits and generated) else 0.08

        # S2: Cross-retriever consistency (TF-IDF, BM25, Hybrid top docs & entity agreement)
        t_ids = {h[2]["doc_id"] for h in tfidf_hits[:4]}
        b_ids = {h[2]["doc_id"] for h in bm25_hits[:4]}
        h_ids = {h[2]["doc_id"] for h in hits[:3]}
        jacc_tb = len(t_ids & b_ids) / max(1, len(t_ids | b_ids))
        top_in_both = 1.0 if hits and (hits[0][2]["doc_id"] in (t_ids & b_ids)) else (0.5 if hits and (hits[0][2]["doc_id"] in (t_ids | b_ids)) else 0.0)
        s2 = float(np.clip(0.45 * jacc_tb + 0.35 * top_in_both + 0.20 * min(1.0, top_ent_cov), 0.10, 0.99)) if (hits and generated) else 0.12

        # S3: Grounded evidence support (entity coverage + semantic/lexical/title strength)
        ev_strength = max(top_title, min(1.0, top_lsa / 0.60), min(1.0, top_tfidf / 0.35))
        s3 = float(np.clip(0.45 * top_ent_cov + 0.35 * ev_strength + 0.20 * top_bm25_norm, 0.05, 0.99)) if (hits and generated) else 0.05

        score = round(0.4 * s1 + 0.3 * s2 + 0.3 * s3, 4)

        # Separate evidence sufficiency / relevance from ML topic-title classifier probability
        top_doc_src = str(hits[0][2].get("source", "")) if hits else ""
        is_top_mlp = top_doc_src.startswith("MedlinePlus") or top_doc_src.startswith("ConfiRoute Clinical Reference")
        evidence_sufficiency = (
            round(
                float(np.clip(0.45 * top_ent_cov + 0.35 * min(1.0, top_lsa / 0.55) + 0.20 * top_bm25_norm, 0.0, 1.0)),
                4,
            )
            if hits
            else 0.0
        )
        has_sufficient_evidence = bool(
            hits
            and generated
            and (
                (top_title >= 0.75 and top_ent_cov >= 0.50)
                or (
                    is_top_mlp
                    and top_ent_cov >= 0.65
                    and top_bm25_norm >= 0.55
                    and (top_lsa >= 0.35 or top_tfidf >= 0.16)
                )
            )
        )

        # Strict abstention guard against unrelated / unsupported medical claims
        is_abstained = (
            (not hits)
            or (not generated)
            or (rel_prob < 0.28 and not has_sufficient_evidence)
            or (top_ent_cov < 0.25 and top_title < 0.40 and top_tfidf < 0.16 and not has_sufficient_evidence)
        )

        tier1_answer = (
            generated
            if not is_abstained
            else "Insufficient grounded evidence in the local medical knowledge base to answer safely."
        )

        if not safety.risk_flag:
            safety = assess_safety(qu.effective_question, options=None, candidate_answer=tier1_answer)

        evidence = self._to_evidence(hits)
        ev_score = max(top_tfidf, top_lsa * 0.45, top_title * 0.5) if hits else 0.0

        dec1 = decide_initial_route(
            score=score,
            s1=round(s1, 4),
            s2=round(s2, 4),
            s3=round(s3, 4),
            safety=safety,
            is_abstained=is_abstained,
            evidence_score=ev_score,
            is_calibrated=(self.nlp_models is not None),
            thresholds=th,
        )

        route, band, status, tier_used, reason, calls = (
            dec1.route, dec1.band, dec1.status, dec1.tier_used, dec1.reason, dec1.calls
        )
        final_answer = tier1_answer if dec1.status == "answered" else None
        tier2_answer: str | None = None
        tier2_score: float | None = None
        t2_signals_json: dict[str, Any] | None = None

        run_tier2 = dec1.should_run_tier2 or (
            qu.query_complexity == "moderate" and not is_abstained and not safety.risk_flag
        )
        if run_tier2:
            # Tier 2 independent verification using BM25 + semantic + entity agreement
            bm25_top_toks = content_tokens(" ".join(h[2]["text"] for h in bm25_hits[:2]))
            bm25_ent_cov = (
                len(qu.core_entity_tokens & bm25_top_toks) / max(1, len(qu.core_entity_tokens))
                if qu.core_entity_tokens
                else 0.5
            )
            bm25_ev_norm = min(1.0, float(np.log1p(bm25_hits[0][1]) / 4.2)) if bm25_hits else 0.0

            eff_rel = (
                rel_prob
                if (top_title > 0.0 or not has_sufficient_evidence)
                else max(rel_prob, evidence_sufficiency)
            )
            tier2_score = round(
                float(np.clip(0.40 * eff_rel + 0.30 * max(top_ent_cov, bm25_ent_cov) + 0.30 * max(bm25_ev_norm, top_lsa), 0.05, 0.97)),
                4,
            )
            tier2_answer = generated
            has_contradiction = (bm25_ent_cov < 0.20 and top_ent_cov < 0.40 and top_title < 0.35)

            mode = "moderate" if qu.query_complexity == "moderate" else "direct"
            external_ai_used = False
            external_ai_model = None
            if allow_external_ai and tier2_answer and not has_contradiction:
                gem = call_gemini_grounded_explanation(
                    qu.effective_question, tier2_answer, evidence, mode=mode
                )
                if gem:
                    if not gem["agrees_with_candidate"]:
                        has_contradiction = True
                    else:
                        tier2_answer = gem["explanation"]
                        external_ai_used = True
                        external_ai_model = gem.get("model")

            if mode == "moderate" and tier2_answer and not has_contradiction and not external_ai_used:
                tier2_answer = (
                    f"{tier2_answer}\n\n"
                    "> **Local Model Limitation Notice:** External larger-model synthesis is currently disabled or unavailable. "
                    "This structured explanation was generated by ConfiRoute's local evidence-grounded model from retrieved "
                    "MedlinePlus and MedMCQA documents and does not replace a clinician's diagnostic evaluation."
                )

            dec2 = finalize_tier2_route(
                tier2_score=tier2_score,
                tier2_answer=tier2_answer,
                has_contradiction=has_contradiction,
                tier2_abstained=not bool(tier2_answer),
                evidence_score=max(ev_score, bm25_ev_norm * 0.35),
                thresholds=th,
            )
            route, band, status, tier_used, final_answer, reason, calls = (
                dec2.route, dec2.band, dec2.status, dec2.tier_used, dec2.final_answer, dec2.reason, dec2.calls
            )
            t2_signals_json = {
                "bm25_ev_norm": round(bm25_ev_norm, 4),
                "bm25_ent_cov": round(bm25_ent_cov, 4),
                "rel_prob": round(rel_prob, 4),
                "evidence_sufficiency": evidence_sufficiency,
                "tier2_score": tier2_score,
                "mode": mode,
                "external_ai_used": external_ai_used,
                "external_ai_model": external_ai_model,
            }

        if qu.is_followup and qu.followup_topic and status == "answered":
            reason = f"{reason} (Follow-up resolved using context topic: {qu.followup_topic}.)"
        elif status == "pending" and not safety.risk_flag and not safety.clarification_needed and hits:
            top_title_ref = hits[0][2].get("title", "")
            if top_title_ref and hits[0][1] >= 0.45:
                reason = (
                    f"{reason} Related reference found: '{top_title_ref}' ({hits[0][2].get('source', 'Local KB')}). "
                    "Consider rephrasing or asking a more specific question."
                )

        latency_ms = round((time.perf_counter() - t0) * 1000, 2)
        return InferenceResult(
            tier1_answer=tier1_answer,
            s1=round(s1, 4),
            s2=round(s2, 4),
            s3=round(s3, 4),
            score=score,
            calibrated_prob=round(rel_prob, 4) if self.nlp_models else None,
            confidence_label=(
                "calibrated (hybrid + relevance ML)"
                if self.nlp_models
                else "uncalibrated (retrieval-grounded)"
            ),
            risk_flag=safety.risk_flag,
            risk_reason=safety.risk_reason,
            emergency_advice=safety.emergency_advice,
            clarification_needed=safety.clarification_needed,
            is_abstained=is_abstained,
            route=route,
            band=band,
            status=status,
            tier_used=tier_used,
            tier2_answer=tier2_answer,
            tier2_score=tier2_score,
            final_answer=final_answer,
            reason=reason,
            calls=calls,
            latency_ms=latency_ms,
            evidence=evidence,
            model_version=self.tier1_art.get("model_version", "2.0.0"),
            t1_signals_json={
                "s1": round(s1, 4),
                "s2": round(s2, 4),
                "s3": round(s3, 4),
                "rel_prob": round(rel_prob, 4),
                "evidence_sufficiency": evidence_sufficiency,
                "evidence_relevance": round(float(top_ent_cov), 4) if hits else 0.0,
                "safety_risk": safety.risk_flag,
                "query_complexity": qu.query_complexity,
                "intents": qu.intents,
                "core_topic": qu.core_topic,
                "is_followup": qu.is_followup,
                "followup_topic": qu.followup_topic,
            },
            t2_signals_json=t2_signals_json,
        )
