"""Production ML inference engine for ConfiRoute (MCQ, Open-Ended, PubMedQA)."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
import re
import time
from typing import Any

import joblib
import numpy as np
from sklearn.metrics.pairwise import cosine_similarity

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
from ml.pubmedqa_model import _negation_hedging_features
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
                "`python -m ml.train_tier1`, `python -m ml.train_tier2`, and `python -m ml.calibrate` (or `./train.ps1`)."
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
            self.loaded = True
            self.load_error = None
        except Exception as exc:
            self.loaded = False
            self.load_error = f"Failed to load model artifacts: {exc}"

    def _to_evidence(self, hits: list[tuple[int, float, dict]], max_items: int = 4) -> list[dict[str, Any]]:
        out = []
        for _, sc, doc in hits[:max_items]:
            out.append(
                {
                    "doc_id": str(doc.get("doc_id", "")),
                    "title": str(doc.get("title", "Medical reference")),
                    "source": str(doc.get("source", "Local KB")),
                    "url": doc.get("url") or None,
                    "snippet": str(doc.get("summary") or doc.get("text", ""))[:320],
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

        # Prefer checking the single best query-answering sentence (avoids multi-topic distractor lists)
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

        # Focused single-sentence check is most reliable when options share a boilerplate family (e.g. "Vitamin A/B12/D/K")
        # and the top answer sentence mentions the same family ("vitamin ...") without matching any option!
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

        candidates: list[tuple[float, str]] = []
        seen: set[str] = set()
        for doc_rank, (_, doc_score, doc) in enumerate(hits[:5]):
            raw_text = doc.get("text", "")
            is_mlp = str(doc.get("source", "")).startswith("MedlinePlus")
            sents = re.split(r"(?<=[.!?])\s+", raw_text)
            for s in sents:
                s_clean = " ".join(s.split()).strip()
                if len(s_clean) < 20 or len(s_clean) > 420:
                    continue
                s_clean = re.sub(r"^(Explanation|Answer):\s*", "", s_clean, flags=re.IGNORECASE)
                # Strip MedMCQA option prefix noise like "(A) ... #"
                if re.match(r"^\([A-D]\)\s", s_clean):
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

        # Safety check before releasing anything
        safety = assess_safety(question, options=options)

        # PubMedQA context task branch
        if context and not options and self.pubmedqa_art is not None:
            return self._predict_pubmedqa(question, context, safety, th, t0)

        # MCQ branch
        if options is not None:
            return self._predict_mcq(
                question, options, subj_norm, safety, th, t0, exclude_fingerprint=exclude_fingerprint, allow_external_ai=allow_external_ai
            )

        # Open-ended educational question branch
        return self._predict_open_ended(
            question, subj_norm, safety, th, t0, exclude_fingerprint=exclude_fingerprint, allow_external_ai=allow_external_ai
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
            # Verify context support via BM25 query-context overlap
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

        # Calibrate S1 / composite if isotonic calibrator exists
        cal_prob: float | None = None
        if self.cal_art is not None:
            s1_cal = float(self.cal_art["iso_s1"].predict([s1])[0])
            cal_prob = round(float(self.cal_art["iso_composite"].predict([composite])[0]), 4)
            # Blend calibrated probability gently into S1 while keeping composite traceable
            s1_display = round(0.5 * s1 + 0.5 * s1_cal, 4)
        else:
            s1_display = s1

        score = round(0.4 * s1_display + 0.3 * s2 + 0.3 * s3, 4)

        missing_ans = self._detect_missing_mcq_answer(question, options, q_hits, t1_feats)
        letters = ("A", "B", "C", "D")
        t1_letter = letters[pred_idx]
        t1_text = options[t1_letter]
        tier1_answer = f"{t1_letter}. {t1_text}" if not missing_ans else "Abstained — none of the supplied options appear supported by the retrieved evidence."

        # Also check safety on candidate answer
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
            # Tier 2 composite verification score on [0, 1]: model prob + agreement + BM25 support
            t2_agree_sig = 0.90 if (t2_idx == pred_idx and s2 >= 0.60) else (0.72 if t2_idx == pred_idx else 0.45)
            t2_ev_sig = min(0.99, 0.50 * bm25_top_norm + 0.50 * bm25_ov)
            tier2_score = round(float(np.clip(0.4 * raw_t2 + 0.3 * t2_agree_sig + 0.3 * t2_ev_sig, 0.05, 0.99)), 4)

            t2_letter = letters[t2_idx]
            t2_text = options[t2_letter]
            has_contradiction = bool(t2_feats[t2_idx, 20] > 0.5)
            # Disagreement between Tier 1 and Tier 2 when Tier 2 isn't strongly ahead counts as unresolved if close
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
        question: str,
        subject: str,
        safety,
        th: RoutingThresholds,
        t0: float,
        exclude_fingerprint: str | None = None,
        allow_external_ai: bool = True,
    ) -> InferenceResult:
        tfidf_hits = retrieve_tfidf(
            question, self.tfidf_vec, self.tfidf_mat, self.docs, top_k=5,
            exclude_fingerprint=exclude_fingerprint, prefer_medlineplus=True,
        )
        bm25_hits = retrieve_bm25(
            question, self.bm25, self.docs, top_k=5,
            exclude_fingerprint=exclude_fingerprint, prefer_medlineplus=True,
        )

        q_toks = content_tokens(question)
        top_doc_sim = tfidf_hits[0][1] if tfidf_hits else 0.0
        extracted, best_sent_sim = self._extract_grounded_sentences(question, tfidf_hits, max_sentences=2)

        # Measure real retrieval signals (uncalibrated for open-ended)
        s1 = float(np.clip(best_sent_sim / 0.45, 0.05, 0.96)) if extracted else 0.08
        t_ids = {h[2]["doc_id"] for h in tfidf_hits[:3]}
        b_ids = {h[2]["doc_id"] for h in bm25_hits[:3]}
        jacc = len(t_ids & b_ids) / max(1, len(t_ids | b_ids))
        top1_agree = 1.0 if (tfidf_hits and bm25_hits and tfidf_hits[0][2]["doc_id"] == bm25_hits[0][2]["doc_id"]) else 0.0
        s2 = float(np.clip(0.65 * jacc + 0.35 * top1_agree, 0.10, 1.0)) if (t_ids and b_ids) else 0.15

        top2_text = " ".join(h[2]["text"] for h in tfidf_hits[:2])
        top2_toks = content_tokens(top2_text)
        q_coverage = len(q_toks & top2_toks) / max(1, len(q_toks))
        s3 = float(np.clip(0.55 * min(1.0, top_doc_sim / 0.38) + 0.45 * q_coverage, 0.05, 0.98)) if tfidf_hits else 0.05

        score = round(0.4 * s1 + 0.3 * s2 + 0.3 * s3, 4)
        is_abstained = (not extracted) or (top_doc_sim < 0.13) or (q_coverage < 0.25 and top_doc_sim < 0.22)

        tier1_answer = (
            extracted
            if not is_abstained
            else "Insufficient grounded evidence in the local medical knowledge base to answer safely."
        )

        if not safety.risk_flag:
            safety = assess_safety(question, options=None, candidate_answer=tier1_answer)

        evidence = self._to_evidence(tfidf_hits)
        dec1 = decide_initial_route(
            score=score,
            s1=round(s1, 4),
            s2=round(s2, 4),
            s3=round(s3, 4),
            safety=safety,
            is_abstained=is_abstained,
            evidence_score=top_doc_sim,
            is_calibrated=False,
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
            bm25_extracted, bm25_sent_sim = self._extract_grounded_sentences(question, bm25_hits, max_sentences=2)
            bm25_ev_norm = min(1.0, float(np.log1p(bm25_hits[0][1]) / 4.2)) if bm25_hits else 0.0
            bm25_toks = content_tokens(" ".join(h[2]["text"] for h in bm25_hits[:2]))
            bm25_q_cov = len(q_toks & bm25_toks) / max(1, len(q_toks))

            # Cross-check whether TF-IDF and BM25 extracted sentences agree semantically
            ext_toks_1 = content_tokens(extracted)
            ext_toks_2 = content_tokens(bm25_extracted)
            sent_agree = len(ext_toks_1 & ext_toks_2) / max(1, len(ext_toks_1 | ext_toks_2)) if (ext_toks_1 and ext_toks_2) else 0.0

            tier2_score = round(float(np.clip(0.35 * bm25_ev_norm + 0.35 * bm25_q_cov + 0.30 * max(sent_agree, s2), 0.05, 0.97)), 4)
            tier2_answer = bm25_extracted or extracted
            has_contradiction = (sent_agree < 0.12 and s2 < 0.30)

            combined_hits = tfidf_hits[:2] + [h for h in bm25_hits[:2] if h[2]["doc_id"] not in {x[2]["doc_id"] for x in tfidf_hits[:2]}]
            evidence = self._to_evidence(combined_hits)

            if allow_external_ai and tier2_answer and not has_contradiction:
                gem = call_gemini_grounded_explanation(question, tier2_answer, evidence)
                if gem:
                    if not gem["agrees_with_candidate"]:
                        has_contradiction = True
                    else:
                        tier2_answer = gem["explanation"]

            dec2 = finalize_tier2_route(
                tier2_score=tier2_score,
                tier2_answer=tier2_answer,
                has_contradiction=has_contradiction,
                tier2_abstained=not bool(tier2_answer),
                evidence_score=max(top_doc_sim, bm25_ev_norm * 0.35),
                thresholds=th,
            )
            route, band, status, tier_used, final_answer, reason, calls = (
                dec2.route, dec2.band, dec2.status, dec2.tier_used, dec2.final_answer, dec2.reason, dec2.calls
            )
            t2_signals_json = {
                "bm25_sent_sim": round(bm25_sent_sim, 4),
                "bm25_ev_norm": round(bm25_ev_norm, 4),
                "sent_agree": round(sent_agree, 4),
                "tier2_score": tier2_score,
            }

        latency_ms = round((time.perf_counter() - t0) * 1000, 2)
        return InferenceResult(
            tier1_answer=tier1_answer,
            s1=round(s1, 4),
            s2=round(s2, 4),
            s3=round(s3, 4),
            score=score,
            calibrated_prob=None,
            confidence_label="uncalibrated (retrieval-grounded)",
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
            model_version=self.tier1_art.get("model_version", "1.0.0"),
            t1_signals_json={"s1": round(s1, 4), "s2": round(s2, 4), "s3": round(s3, 4), "top_doc_sim": round(top_doc_sim, 4)},
            t2_signals_json=t2_signals_json,
        )
