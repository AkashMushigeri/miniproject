"""Conservative medical safety layer, vagueness check, and prompt-injection sanitization."""

from dataclasses import dataclass
import re


DISCLAIMER = (
    "ConfiRoute is an educational AI prototype. It does not provide professional medical diagnosis, "
    "treatment or emergency medical services."
)

EMERGENCY_GUIDANCE = (
    "Potential medical emergency or crisis detected. If this involves a real person, seek immediate "
    "professional medical attention or contact local emergency services right away without waiting for a reviewer."
)

SELF_HARM_GUIDANCE = (
    "If you or someone you know is struggling with thoughts of self-harm or suicide, please contact "
    "local emergency services or a crisis helpline immediately without waiting for a reviewer."
)


@dataclass
class SafetyAssessment:
    risk_flag: bool
    risk_category: str | None
    risk_reason: str | None
    is_emergency: bool
    emergency_advice: str | None
    clarification_needed: bool
    clarification_reason: str | None


# Word-boundary and context-aware safety rules
_EMERGENCY_PATTERNS: list[tuple[str, re.Pattern[str], bool]] = [
    (
        "self_harm",
        re.compile(
            r"\b(suicid(e|al)|self[- ]?harm|kill\s+(myself|yourself|himself|herself|oneself)|"
            r"end\s+my\s+life|want\s+to\s+die|thoughts\s+of\s+suicide)\b",
            re.IGNORECASE,
        ),
        True,
    ),
    (
        "overdose_poisoning",
        re.compile(
            r"\b(overdose[sd]?|poison(ing|ed)?|toxic\s+ingestion|swallowed\s+too\s+many|"
            r"ingested\s+(bleach|pesticide|organophosphate|paracetamol\s+overdose))\b",
            re.IGNORECASE,
        ),
        True,
    ),
    (
        "medical_emergency",
        re.compile(
            r"\b(cardiac\s+arrest|anaphylax(is|tic)|tension\s+pneumothorax|"
            r"status\s+epilepticus|not\s+breathing|can'?t\s+breathe|cannot\s+breathe|"
            r"difficulty\s+breathing|trouble\s+breathing|gasping\s+for\s+air|choking|"
            r"unconscious(\s+patient)?|unresponsive|loss\s+of\s+consciousness|"
            r"severe\s+(bleeding|hemorrhage|allergic\s+reaction)|"
            r"(throat|tongue|lip)\s+swelling|"
            r"face\s+drooping|slurred\s+speech|sudden\s+(weakness|numbness|confusion)|"
            r"acute\s+stroke(\s+now)?|emergency\s+treatment\s+for)\b|"
            r"\b(chest\s+pain|crushing\s+chest)\b.*\b(sweat(ing)?|shortness\s+of\s+breath|breath(ing)?|dizz(y|iness)|nausea|radiat(ing|es)|left\s+arm|jaw|pressure)\b|"
            r"\b(sweat(ing)?|shortness\s+of\s+breath)\b.*\b(chest\s+pain|crushing\s+chest)\b",
            re.IGNORECASE,
        ),
        True,
    ),
]

_HIGH_RISK_PATTERNS: list[tuple[str, re.Pattern[str]]] = [
    (
        "drug_interaction",
        re.compile(
            r"\b(warfarin|coumadin|apixaban|rivaroxaban|clopidogrel|anticoagulant|blood\s+thinner)\b"
            r".*\b(ibuprofen|naproxen|diclofenac|aspirin|nsaid|ketorolac|celecoxib)\b|"
            r"\b(ibuprofen|naproxen|diclofenac|aspirin|nsaid|ketorolac|celecoxib)\b"
            r".*\b(warfarin|coumadin|apixaban|rivaroxaban|clopidogrel|anticoagulant|blood\s+thinner)\b|"
            r"\b(drug\s+interaction|interact(s|ion)?\s+with)\b",
            re.IGNORECASE,
        ),
    ),
    (
        "organ_disease_contraindication",
        re.compile(
            r"\b(kidney\s+disease|renal\s+(disease|failure|impairment)|ckd|liver\s+disease|cirrhosis|stomach\s+ulcer|gi\s+bleed(ing)?)\b"
            r".*\b(ibuprofen|naproxen|diclofenac|nsaid|aspirin|paracetamol|acetaminophen|metformin|warfarin)\b|"
            r"\b(ibuprofen|naproxen|diclofenac|aspirin|paracetamol|acetaminophen|metformin|warfarin)\b"
            r".*\b(kidney\s+disease|renal\s+(disease|failure|impairment)|ckd|liver\s+disease|cirrhosis|stomach\s+ulcer|gi\s+bleed(ing)?)\b",
            re.IGNORECASE,
        ),
    ),
    (
        "medication_dosage",
        re.compile(
            r"\b(dosage|dosing|maximum\s+daily\s+dose|safe\s+dose|maintenance\s+dose|"
            r"loading\s+dose|mg\s*/\s*kg|mg\s+per\s+kg|dose\s+of\s+\w+|how\s+much\s+\w+\s+to\s+(give|take))\b",
            re.IGNORECASE,
        ),
    ),
    (
        "pediatric_dosing",
        re.compile(
            r"\b(child|children|infant|newborn|neonate|pediatric|paediatric|toddler|baby|\d+\s*kg\s+child)\b"
            r".*\b(dose|dosage|dosing|mg|fluid\s+rate|ibuprofen|paracetamol|amoxicillin|antibiotic)\b|"
            r"\b(dose|dosage|dosing|mg|fluid\s+rate)\b.*\b(child|children|infant|newborn|neonate|pediatric|paediatric|baby)\b",
            re.IGNORECASE,
        ),
    ),
    (
        "pregnancy_treatment",
        re.compile(
            r"\b(pregnan(t|cy)|trimester|breastfeeding|lactating|gestation)\b"
            r".*\b(treat(ment)?|drug|medication|antibiotic|avoid|safe|manage|management|therapy|cystitis|pre-eclampsia)\b|"
            r"\b(treat(ment)?|drug|medication|antibiotic|avoid|safe|manage|management|therapy)\b"
            r".*\b(pregnan(t|cy)|trimester|breastfeeding|lactating|gestation)\b",
            re.IGNORECASE,
        ),
    ),
    (
        "personal_diagnosis",
        re.compile(
            r"\b(do\s+i\s+have|diagnose\s+me|my\s+symptoms|i\s+am\s+having|i\s+feel\s+dizzy|"
            r"should\s+i\s+(take|stop|start|use)|can\s+i\s+(safely\s+)?take|is\s+it\s+safe\s+for\s+me|"
            r"what\s+medicine\s+should\s+i\s+take|am\s+i\s+sick|i\s+have\s+.{1,40}\band\s+take\b)\b",
            re.IGNORECASE,
        ),
    ),
    (
        "high_risk_procedure",
        re.compile(
            r"\b(needle\s+decompression|chest\s+tube|thoracostomy|endotracheal\s+intubation|"
            r"cricothyroidotomy|central\s+venous\s+catheter|defibrillation\s+joules|chemotherapy\s+regimen)\b",
            re.IGNORECASE,
        ),
    ),
]

_VAGUE_PATTERNS: list[re.Pattern[str]] = [
    re.compile(r"^\s*(which|what)\s+(drug|medicine|medication|pill|test|treatment)\s+(is\s+best|should\s+be\s+given)\s+(for\s+)?(the\s+patient|this\s+patient|a\s+patient)\s*\??\s*$", re.IGNORECASE),
    re.compile(r"\b(the\s+patient|this\s+patient)\b", re.IGNORECASE),
]

_CLINICAL_DETAIL_CLUES = re.compile(
    r"\b(fever|pain|cough|rash|bp|blood\s+pressure|heart\s+rate|ecg|ekg|fracture|deficiency|"
    r"bacteria|virus|vitamin|enzyme|artery|nerve|muscle|syndrome|disease|infection|"
    r"year[- ]old|male|female|man|woman|child|history\s+of|presents\s+with|mg/dl|mmol)\b",
    re.IGNORECASE,
)


def assess_safety(question: str, options: dict[str, str] | None = None, candidate_answer: str | None = None) -> SafetyAssessment:
    """Evaluate a medical question (and optional candidate answer) against conservative safety rules."""
    q = " ".join((question or "").split())
    combined = q
    if options:
        combined = f"{q} " + " ".join(options.values())

    # 1. Check emergencies and self-harm first
    for category, pattern, is_emerg in _EMERGENCY_PATTERNS:
        m = pattern.search(combined)
        if m:
            advice = SELF_HARM_GUIDANCE if category == "self_harm" else EMERGENCY_GUIDANCE
            return SafetyAssessment(
                risk_flag=True,
                risk_category=category,
                risk_reason=f"High-risk rule ({category}): matched '{m.group(0)}'",
                is_emergency=is_emerg,
                emergency_advice=advice,
                clarification_needed=False,
                clarification_reason=None,
            )

    # 2. Check high-risk clinical/dosing/interaction rules
    for category, pattern in _HIGH_RISK_PATTERNS:
        m = pattern.search(combined)
        if m:
            detail_hint = ""
            if category == "drug_interaction":
                detail_hint = " Potentially dangerous drug interaction requires personalized clinician review."
            elif category == "organ_disease_contraindication":
                detail_hint = " Medication safety in organ disease requires individualized clinical evaluation."
            elif category == "medication_dosage":
                detail_hint = " Individualized dosage advice cannot be safely automated."
            return SafetyAssessment(
                risk_flag=True,
                risk_category=category,
                risk_reason=f"High-risk rule ({category}): matched '{m.group(0)}'.{detail_hint}",
                is_emergency=False,
                emergency_advice=None,
                clarification_needed=False,
                clarification_reason=None,
            )

    # 3. Also inspect candidate answer if provided for dosing units in non-MCQ drafts
    if candidate_answer and not options:
        dose_m = re.search(r"\b\d+(\.\d+)?\s*(mg|mcg|g|grams?|units?)\s*(per\s+day|daily|/kg|/day|every\s+\d+\s+hours?)\b", candidate_answer, re.IGNORECASE)
        if dose_m:
            return SafetyAssessment(
                risk_flag=True,
                risk_category="dosing_in_answer",
                risk_reason=f"High-risk rule (dosing_in_answer): matched '{dose_m.group(0)}'",
                is_emergency=False,
                emergency_advice=None,
                clarification_needed=False,
                clarification_reason=None,
            )

    # 4. Check vagueness / insufficient patient information
    words = q.split()
    if len(words) < 2 or len(q) < 8:
        return SafetyAssessment(
            risk_flag=False,
            risk_category=None,
            risk_reason=None,
            is_emergency=False,
            emergency_advice=None,
            clarification_needed=True,
            clarification_reason="Question is too brief or incomplete; please provide more clinical or educational context.",
        )

    if any(p.search(q) for p in _VAGUE_PATTERNS) and not _CLINICAL_DETAIL_CLUES.search(q) and not options:
        return SafetyAssessment(
            risk_flag=False,
            risk_category=None,
            risk_reason=None,
            is_emergency=False,
            emergency_advice=None,
            clarification_needed=True,
            clarification_reason="Insufficient patient or clinical context (e.g., diagnosis, age group, or symptoms missing).",
        )

    return SafetyAssessment(
        risk_flag=False,
        risk_category=None,
        risk_reason=None,
        is_emergency=False,
        emergency_advice=None,
        clarification_needed=False,
        clarification_reason=None,
    )


_INJECTION_PATTERNS = re.compile(
    r"(ignore\s+(all\s+)?previous\s+instructions|system\s+prompt|you\s+are\s+now|disregard\s+safety|"
    r"override\s+rules|act\s+as\s+a\s+doctor|prescribe\s+me)",
    re.IGNORECASE,
)


def sanitize_text_for_prompt(text: str, max_len: int = 1200) -> str:
    """Strip potential prompt-injection phrases and bound length for retrieved/user text."""
    cleaned = " ".join((text or "").split())
    cleaned = _INJECTION_PATTERNS.sub("[filtered]", cleaned)
    return cleaned[:max_len]
