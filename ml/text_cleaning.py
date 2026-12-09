"""Text and HTML cleaning helpers for MedlinePlus and MedMCQA knowledge preprocessing."""

from __future__ import annotations

import html
from html.parser import HTMLParser
import re
from typing import Any


class _MedlinePlusHTMLParser(HTMLParser):
    """Parse MedlinePlus HTML summaries into structured sections and clean plain text."""

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.sections: list[dict[str, Any]] = []
        self._current_heading = "Overview"
        self._current_paras: list[str] = []
        self._current_bullets: list[str] = []
        self._in_heading = False
        self._in_li = False
        self._buf: list[str] = []

    def _flush_buf(self) -> None:
        text = " ".join("".join(self._buf).split()).strip()
        self._buf = []
        if not text:
            return
        # Skip pure NIH attribution footer lines in answer body
        if re.match(r"^NIH:\s*National Institute", text, re.IGNORECASE):
            return
        if self._in_heading:
            self._flush_section()
            self._current_heading = text
        elif self._in_li:
            self._current_bullets.append(text)
        else:
            self._current_paras.append(text)

    def _flush_section(self) -> None:
        if self._current_paras or self._current_bullets:
            body = " ".join(self._current_paras).strip()
            parts = []
            if body:
                parts.append(body)
            for b in self._current_bullets:
                parts.append(f"- {b}")
            self.sections.append(
                {
                    "heading": self._current_heading,
                    "body": body,
                    "bullets": list(self._current_bullets),
                    "text": "\n".join(parts).strip(),
                }
            )
        self._current_paras = []
        self._current_bullets = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        t = tag.lower()
        if t in ("h2", "h3", "h4"):
            self._flush_buf()
            self._in_heading = True
        elif t == "li":
            self._flush_buf()
            self._in_li = True
        elif t in ("p", "br", "ul", "ol"):
            self._flush_buf()

    def handle_endtag(self, tag: str) -> None:
        t = tag.lower()
        if t in ("h2", "h3", "h4"):
            self._flush_buf()
            self._in_heading = False
        elif t == "li":
            self._flush_buf()
            self._in_li = False
        elif t in ("p", "ul", "ol"):
            self._flush_buf()

    def handle_data(self, data: str) -> None:
        if data:
            self._buf.append(data)

    def finalize(self) -> tuple[str, list[dict[str, Any]]]:
        self._flush_buf()
        self._flush_section()
        full_parts: list[str] = []
        for sec in self.sections:
            if sec["heading"] and sec["heading"] != "Overview":
                full_parts.append(f"{sec['heading']}")
            if sec["text"]:
                full_parts.append(sec["text"])
        clean_text = "\n".join(full_parts).strip()
        # Collapse excessive spaces while preserving newlines
        clean_text = re.sub(r"[ \t]+", " ", clean_text)
        clean_text = re.sub(r"\n{2,}", "\n", clean_text).strip()
        return clean_text, self.sections


def parse_medlineplus_html(raw_html: str) -> tuple[str, list[dict[str, Any]]]:
    """Convert raw MedlinePlus HTML summary into clean plain text and structured sections."""
    unescaped = html.unescape(raw_html or "")
    parser = _MedlinePlusHTMLParser()
    parser.feed(unescaped)
    parser.close()
    clean_text, sections = parser.finalize()
    if not clean_text:
        fallback = re.sub(r"<[^>]+>", " ", unescaped)
        clean_text = " ".join(fallback.split()).strip()
        if clean_text:
            sections = [{"heading": "Overview", "body": clean_text, "bullets": [], "text": clean_text}]
    return clean_text, sections


_EXAM_REF_RE = re.compile(
    r"\b(?:Ref(?:er|erence)?\s*[:;\-]?\s*(?:kdt|harrison|robbins|ganong|guyton|tuli|park|kd\s*tripathi|bd\s*chaurasia)?[^.;]*|"
    r"Pg\.?\s*(?:no|num)\.?\s*[:;\-]?\s*\d+[^.;]*|"
    r"Ans(?:\.|wer)?\s*(?:is)?\s*[:\.\-]?\s*\(?[a-dA-D]\)?(?:\s*\([^)]{1,40}\))?|"
    r"[A-Da-d]\s+i\.?e\.?\s+[^.;]+|"
    r"(?:The\s+findings\s+in\s+the\s+question\s+are\s+suggestive\s+of|Among\s+(?:the\s+)?given\s+options)[,:]?\s*|"
    r"(?:AIIMS|NEET\s*PG|AIPGMEE|PGI|JIPMER|DNB|FMGE)\s*(?:\d{2,4})?)\b",
    re.IGNORECASE,
)


def clean_medmcqa_explanation(exp: str) -> str:
    """Remove MCQ exam book citations and answer-letter prefixes from MedMCQA explanations."""
    text = " ".join((exp or "").split()).strip()
    if not text:
        return ""
    text = _EXAM_REF_RE.sub("", text)
    # Remove leading option letter markers like "A:" or "(a)" or stray ":"
    text = re.sub(r"^(?:Explanation|Answer|Ans)\s*[:\-]\s*", "", text, flags=re.IGNORECASE)
    text = re.sub(r"^(?:\(?[A-Da-d]\)?\s*[:\.\-]\s*)+", "", text)
    text = text.lstrip(":;.- ").strip()
    text = re.sub(r"\s{2,}", " ", text).strip(" .;-")
    if len(text) < 12:
        return ""
    if text[-1] not in ".!?":
        text += "."
    return text


_NOISY_TOPIC_RE = re.compile(
    r"\b(all india|neet|aiims|aipgmee|jipmer|pgi|dnb|fmge|exam|q bank|miscellaneous)\b",
    re.IGNORECASE,
)


def clean_medmcqa_title(subject: str, topic: str, question: str) -> str:
    """Build a clean readable title for a MedMCQA knowledge base entry."""
    subj = (subject or "Medicine").strip()
    top = " ".join((topic or "").split()).strip()
    if top and len(top) >= 3 and not _NOISY_TOPIC_RE.search(top):
        return f"{subj}: {top}"
    q_clean = " ".join((question or "").split()).strip()
    if len(q_clean) > 85:
        q_clean = q_clean[:82].rsplit(" ", 1)[0] + "..."
    return f"{subj}: {q_clean}"
