"""Optional Gemini API provider adapter with strict grounding and graceful fallback."""

from __future__ import annotations

import json
import os
import re
from typing import Any

import httpx

from ml.safety import sanitize_text_for_prompt


def call_gemini_grounded_explanation(
    question: str,
    candidate_answer: str,
    evidence: list[dict[str, Any]],
    timeout_seconds: int = 10,
) -> dict[str, Any] | None:
    """
    Optionally ask Gemini to summarize/verify an answer strictly grounded in retrieved evidence.
    Returns None if external AI is disabled, unconfigured, rate-limited, or errors out.
    """
    enabled = os.getenv("ENABLE_EXTERNAL_AI", "false").lower() == "true"
    api_key = os.getenv("GEMINI_API_KEY", "").strip()
    model = os.getenv("GEMINI_MODEL", "gemini-2.5-flash").strip() or "gemini-2.5-flash"

    if not enabled or not api_key or not evidence:
        return None

    allowed_ids = {str(e["doc_id"]) for e in evidence}
    ev_lines = []
    for e in evidence[:4]:
        snippet = sanitize_text_for_prompt(e.get("snippet", ""), max_len=350)
        ev_lines.append(f"[{e['doc_id']}] {e.get('title', '')}: {snippet}")

    prompt = (
        "You are assisting an educational medical QA prototype. Summarize and verify the candidate answer "
        "using ONLY the provided retrieved snippets. Do NOT invent citations or medical claims outside the snippets. "
        "Respond strictly as JSON with keys: 'explanation' (clear educational explanation, up to 5 sentences or short bullets), "
        "'cited_doc_ids' (array of doc_id strings from snippets), and 'agrees_with_candidate' (boolean).\n\n"
        f"Question: {sanitize_text_for_prompt(question, 500)}\n"
        f"Candidate answer: {sanitize_text_for_prompt(candidate_answer, 600)}\n"
        "Retrieved snippets:\n" + "\n".join(ev_lines)
    )

    url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"
    payload = {
        "contents": [{"parts": [{"text": prompt}]}],
        "generationConfig": {"temperature": 0.1, "maxOutputTokens": 650, "responseMimeType": "application/json"},
    }

    try:
        with httpx.Client(timeout=timeout_seconds) as client:
            resp = client.post(url, params={"key": api_key}, json=payload)
            if resp.status_code != 200:
                return None
            data = resp.json()
        text = data["candidates"][0]["content"]["parts"][0]["text"]
        parsed = json.loads(re.sub(r"^```json|```$", "", text.strip()).strip())
        cited = [cid for cid in (parsed.get("cited_doc_ids") or []) if str(cid) in allowed_ids]
        explanation = sanitize_text_for_prompt(str(parsed.get("explanation") or ""), 1500)
        if not explanation or not cited:
            return None
        return {
            "explanation": explanation,
            "cited_doc_ids": cited,
            "agrees_with_candidate": bool(parsed.get("agrees_with_candidate", True)),
            "model": model,
        }
    except Exception:
        return None
