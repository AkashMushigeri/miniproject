"""Healthcare question understanding, follow-up resolution, intent parsing, and domain detection."""

from __future__ import annotations

from dataclasses import dataclass
import re
from typing import Any

from ml.build_index import tokenize_bm25
from ml.features import STOPWORDS, content_tokens

# Curated clinical & consumer-health synonym expansions (bidirectional concepts)
MEDICAL_SYNONYMS: dict[str, list[str]] = {
    "hypertension": ["high blood pressure", "elevated blood pressure", "htn"],
    "high blood pressure": ["hypertension", "bp"],
    "hypotension": ["low blood pressure"],
    "diabetes": ["diabetes mellitus", "blood glucose", "blood sugar", "insulin"],
    "sugar": ["glucose", "diabetes", "hyperglycemia"],
    "high blood sugar": ["hyperglycemia", "diabetes", "blood glucose"],
    "low blood sugar": ["hypoglycemia", "low blood glucose"],
    "heart attack": ["myocardial infarction", "coronary heart disease", "chest pain"],
    "myocardial infarction": ["heart attack"],
    "stroke": ["cerebrovascular", "ischemic stroke", "hemorrhagic stroke"],
    "kidney": ["renal", "nephropathy"],
    "renal": ["kidney"],
    "liver": ["hepatic", "hepatitis"],
    "hepatic": ["liver"],
    "frequent thirst": ["excessive thirst", "very thirsty", "polydipsia", "diabetes", "blood glucose"],
    "excessive thirst": ["frequent thirst", "very thirsty", "polydipsia", "diabetes"],
    "thirst": ["very thirsty", "polydipsia", "diabetes", "blood sugar"],
    "increased urination": ["frequent urination", "urinating often", "polyuria", "diabetes"],
    "frequent urination": ["increased urination", "urinating often", "polyuria", "diabetes"],
    "urination": ["urinating often", "urine", "diabetes", "bladder"],
    "unexplained weight loss": ["losing weight", "diabetes", "hyperglycemia"],
    "fatigue": ["feeling tired", "tiredness", "diabetes", "anemia"],
    "normal blood pressure": ["hypertension", "high blood pressure", "systolic", "diastolic"],
    "blood pressure range": ["systolic", "diastolic", "hypertension", "high blood pressure"],
    "shortness of breath": ["dyspnea", "breathing problems", "difficulty breathing"],
    "dyspnea": ["shortness of breath", "breathing problems"],
    "fever": ["pyrexia", "high temperature"],
    "headache": ["cephalalgia", "migraine"],
    "cancer": ["malignancy", "carcinoma", "tumor", "neoplasm"],
    "asthma": ["bronchial asthma", "airway", "wheezing", "inhaler"],
    "anemia": ["anaemia", "low hemoglobin", "iron deficiency", "red blood cells"],
    "anaemia": ["anemia", "low hemoglobin"],
    "arthritis": ["joint pain", "joint inflammation", "osteoarthritis", "rheumatoid"],
    "cholesterol": ["hyperlipidemia", "lipids", "ldl", "hdl", "triglycerides"],
    "hdl": ["good cholesterol", "high density lipoprotein"],
    "ldl": ["bad cholesterol", "low density lipoprotein"],
    "obesity": ["overweight", "body mass index", "bmi"],
    "depression": ["major depressive disorder", "mood disorder"],
    "anxiety": ["anxiety disorder", "panic"],
    "flu": ["influenza"],
    "influenza": ["flu"],
    "pneumonia": ["lung infection"],
    "uti": ["urinary tract infection"],
    "urinary tract infection": ["uti", "bladder infection"],
    "gerd": ["acid reflux", "heartburn", "gastroesophageal reflux"],
    "acid reflux": ["gerd", "heartburn"],
    "thyroid": ["hypothyroidism", "hyperthyroidism", "thyroid gland"],
    "vaccination": ["vaccine", "immunization"],
    "vaccine": ["vaccination", "immunization"],
    "medication": ["medicine", "drug", "therapy"],
    "medicines": ["medications", "drugs", "treatment"],
    "vitamin c": ["ascorbic acid", "scurvy"],
    "scurvy": ["vitamin c", "ascorbic acid"],
    "rickets": ["vitamin d", "cholecalciferol"],
    "pellagra": ["niacin", "vitamin b3"],
    "beriberi": ["thiamine", "vitamin b1"],
    "painkiller": ["analgesic", "nsaid", "acetaminophen", "paracetamol", "ibuprofen"],
    "paracetamol": ["acetaminophen", "pain reliever", "fever reducer"],
    "acetaminophen": ["paracetamol", "pain reliever"],
    "ibuprofen": ["nsaid", "anti-inflammatory", "pain reliever"],
    "metformin": ["diabetes medication", "biguanide", "blood glucose"],
    "telemedicine": ["telehealth", "virtual care", "remote healthcare"],
    "telehealth": ["telemedicine", "remote healthcare"],
    "ecg": ["electrocardiogram", "ekg", "heart electrical"],
    "ekg": ["electrocardiogram", "ecg", "heart electrical"],
    "cbc": ["complete blood count", "blood count tests", "red blood cells", "white blood cells"],
    "complete blood count": ["cbc", "blood count tests"],
    "tachycardia": ["fast heart rate", "arrhythmia", "beats per minute"],
    "bradycardia": ["slow heart rate", "arrhythmia"],
    "dna": ["deoxyribonucleic acid", "genes", "genetic disorders"],
    "sleep": ["healthy sleep", "sleep disorders"],
    "viral": ["viral infections", "virus", "viruses"],
    "bacterial": ["bacterial infections", "bacteria"],
    "burn": ["burns", "minor burn", "first aid"],
    "first aid": ["minor burn", "injuries", "emergency care"],
}

# Domain-indicative medical vocabulary (covers consumer health + clinical + biomedical terms)
MEDICAL_VOCAB_RE = re.compile(
    r"\b("
    r"disease|diseases|illness|disorder|disorders|syndrome|condition|conditions|symptom|symptoms|sign|signs|diagnosis|diagnose|diagnostic|"
    r"treatment|treat|treated|untreated|therapy|medication|medicine|medicines|drug|drugs|pill|dose|dosage|"
    r"prevent|prevention|prevented|complication|complications|risk\s+factor|prognosis|screening|test|tests|"
    r"diabetes|insulin|glucose|blood\s+sugar|hypertension|blood\s+pressure|cholesterol|hdl|ldl|asthma|cancer|tumor|"
    r"infection|infections|virus|viral|bacteria|bacterial|fungal|antibiotic|antibiotics|vaccine|vaccination|immunization|"
    r"fever|cough|pain|ache|headache|migraine|nausea|vomiting|diarrhea|constipation|fatigue|dizziness|thirst|urination|urinating|polydipsia|polyuria|weight\s+loss|"
    r"rash|swelling|inflammation|bleeding|fracture|injury|injuries|wound|allergy|allergic|anaphylaxis|"
    r"heart|cardiac|tachycardia|bradycardia|arrhythmia|lung|pulmonary|liver|hepatic|kidney|kidneys|renal|brain|neuro|nerve|"
    r"stomach|gastric|bowel|blood|anemia|anaemia|thyroid|hormone|pancreas|immune|immunity|autoimmune|pregnancy|gestational|pediatric|"
    r"vitamin|deficiency|scurvy|rickets|obesity|arthritis|osteoporosis|stroke|tia|seizure|epilepsy|"
    r"depression|anxiety|mental\s+health|sleep|sleep\s+apnea|insomnia|dehydration|gerd|acid\s+reflux|"
    r"covid|tuberculosis|malaria|dengue|pneumonia|bronchitis|ulcer|hepatitis|cirrhosis|dialysis|chemotherapy|surgery|surgical|biopsy|"
    r"paracetamol|acetaminophen|ibuprofen|aspirin|metformin|amoxicillin|omeprazole|statin|statins|antihistamine|warfarin|blood\s+thinner|nsaid|"
    r"dna|rna|gene|genes|genetic|genetics|protein|metabolism|organ|organs|tissue|first\s+aid|burn|burns|sprain|cpr|choking|"
    r"mri|ct\s+scan|x[- ]?ray|ecg|ekg|electrocardiogram|cbc|complete\s+blood\s+count|a1c|hba1c|bmi|"
    r"telemedicine|telehealth|clinic|doctor|physician|healthcare|health\s+care|health|"
    r"medical|clinical|patient|anatomy|physiology|pharmacology|pathology|artery|vein|muscle|bone|cell|cells|"
    r"side\s+effect|side\s+effects|overdose|poisoning|suicide|self[- ]?harm|chest\s+pain|shortness\s+of\s+breath"
    r")\b",
    re.IGNORECASE,
)

# Strong non-healthcare cues (to guard against lexical traps like "capital", "world cup", "bank", "python")
NON_MEDICAL_CUES_RE = re.compile(
    r"\b("
    r"fifa|world\s+cup|cricket|football|soccer|basketball|tennis|olympics|ipl|premier\s+league|"
    r"capital\s+of|country|continent|ocean|mountain|river|population\s+of|currency\s+of|"
    r"president|prime\s+minister|election|parliament|government|war|empire|century|"
    r"python|javascript|typescript|java|c\+\+|html|css|sql|react|algorithm|software|coding|database|"
    r"movie|film|actor|actress|singer|song|album|netflix|celebrity|oscars|"
    r"stock\s+market|bitcoin|crypto|gdp|inflation\s+rate|interest\s+rate|"
    r"recipe|bake|roast|restaurant|hotel|flight|train\s+ticket|weather|forecast"
    r")\b",
    re.IGNORECASE,
)

_CONVERSATIONAL_NOISE_WORDS = {
    "tell", "explain", "describe", "define", "simple", "language", "terms", "words", "plain",
    "easy", "understand", "please", "kindly", "help", "know", "want", "need", "happens", "happen",
    "difference", "between", "compare", "comparison", "versus", "vs", "common", "usual", "main",
    "possible", "potential", "reasons", "reason", "causes", "cause", "symptoms", "symptom", "signs",
    "warning", "prevent", "prevented", "prevention", "avoid", "treated", "treat", "treatment", "treatments",
    "manage", "managed", "complications", "complication", "effect", "effects", "side", "mean", "meaning",
    "means", "briefly", "detail", "details", "information", "info", "overview", "summary", "about", "regarding",
    "type", "types", "form", "forms", "someone", "person", "people", "body", "human", "get", "getting",
    "when", "lacks", "lack", "missing", "low", "enough", "diet", "their", "they", "them",
    "role", "benefits", "benefit", "function", "functions", "purpose", "purposes", "used", "use", "using",
    "work", "works", "working", "done", "relate", "relates", "related", "home", "health", "healthcare",
    "it", "its", "this", "that", "these", "those", "such", "same", "above", "previous",
    "mention", "list", "state", "include", "identify", "discuss", "two", "three", "four", "five",
    "normal", "range", "values", "value", "reading", "readings", "average", "level", "levels",
    "condition", "conditions", "biological", "mechanism", "mechanisms", "pathophysiology",
    "diagnostic", "tests", "test", "considerations", "relevant", "factors", "factor", "risk",
    "year", "years", "old", "age", "adult", "man", "woman", "male", "female", "patient",
    "safely", "take", "taking", "dosage", "dose", "frequently", "frequent", "increased", "excessive", "unexplained",
    "would", "could", "might", "should", "have", "has", "having",
}

_DEMOGRAPHIC_PREFIX_RE = re.compile(
    r"^(?:a\s+|an\s+)?\d{1,3}[- ]year[- ]old\s+(?:person|patient|man|woman|male|female|adult|child|boy|girl)\s+"
    r"(?:has|presents\s+with|experiences|is\s+experiencing|reports|complains\s+of|with)\s+",
    re.IGNORECASE,
)

_META_INSTRUCTION_SENTENCE_RE = re.compile(
    r"^(?:explain|describe|discuss|mention|list|identify|name|state|outline|summarize)\s+"
    r"(?:the\s+)?(?:disease|possible\s+(?:medical\s+)?condition|biological\s+mechanism|diagnostic\s+tests?|"
    r"its\s+(?:normal|causes|symptoms|risk\s+factors)|and\s+.+)+$",
    re.IGNORECASE,
)

_FOLLOWUP_PRONOUN_RE = re.compile(
    r"\b(it|its|it's|this|that|they|their|them|these|those|such|same|above|previous)\b",
    re.IGNORECASE,
)

_ELLIPTICAL_FOLLOWUP_RE = re.compile(
    r"^\s*(?:and\s+|what\s+about\s+|how\s+about\s+|what\s+are\s+(?:the\s+)?|what\s+is\s+(?:the\s+)?|how\s+(?:is|can|to)\s+)?"
    r"(?:symptoms|signs|causes|risk\s+factors|prevention|prevent|prevented|treatment|treatments|treated|"
    r"medicines|medications|complications|side\s+effects|diagnosis|diagnosed|cured|cure|"
    r"if\s+(?:left\s+)?untreated|in\s+simple\s+(?:language|terms)|explain\s+(?:simply|more)|tell\s+me\s+more)\b",
    re.IGNORECASE,
)


@dataclass
class QuestionUnderstanding:
    original_question: str
    effective_question: str
    is_followup: bool
    followup_topic: str | None
    followup_unresolved: bool
    is_medical_domain: bool
    domain_score: float
    domain_reason: str
    intents: list[str]
    primary_intent: str
    core_topic: str
    comparison_entities: tuple[str, str] | None
    retrieval_queries: list[str]
    expanded_query: str
    core_entity_tokens: set[str]
    simple_language: bool
    is_ambiguous: bool
    ambiguity_reason: str | None
    query_complexity: str = "direct"
    clean_clinical_query: str = ""


def _strip_conversational_wrappers(q: str) -> str:
    s = " ".join((q or "").split()).strip()
    s = re.sub(r"[?!.]+$", "", s).strip()
    s = _DEMOGRAPHIC_PREFIX_RE.sub("", s).strip()
    patterns = [
        r"^(?:can\s+you\s+|could\s+you\s+|please\s+)?(?:explain|describe|tell\s+me\s+about|define|give\s+an\s+overview\s+of)\s+",
        r"^(?:what\s+is\s+the\s+difference\s+between|compare|contrast)\s+",
        r"^(?:what\s+happens\s+(?:if|when))\s+",
        r"^(?:what\s+(?:is|are)\s+(?:the\s+|its\s+|their\s+)?(?:possible\s+|common\s+|main\s+|early\s+)?(?:reasons\s+for|causes\s+of|symptoms\s+of|signs\s+of|warning\s+signs\s+of|complications\s+of|treatments\s+for|risk\s+factors\s+for|benefits\s+of|role\s+of|function\s+of|purpose\s+of))\s+",
        r"^(?:what\s+(?:is|are)\s+(?:the\s+|its\s+|their\s+)?(?:common\s+|main\s+|early\s+)?(?:symptoms|signs|causes|complications|treatments|risk\s+factors)\s*(?:of|for)?)\s*",
        r"^(?:what\s+(?:causes|triggers|leads\s+to))\s+",
        r"^(?:how\s+(?:can|do|does|to)\s+(?:(?:i|we|you|one|someone)\b\s*)?(?:prevent|avoid|manage|treat|diagnose|reduce\s+(?:the\s+)?risk\s+of)?\s*)",
        r"^(?:how\s+(?:is|are))\s+",
        r"^(?:what\s+(?:is|are))\s+",
    ]
    for pat in patterns:
        s2 = re.sub(pat, "", s, flags=re.IGNORECASE).strip()
        if len(s2) >= 0 and s2 != s:
            s = s2
    # Remove trailing multi-intent lists and conversational modifiers
    s = re.sub(
        r"(?:,?\s+(?:and\s+)?(?:its\s+|their\s+)?(?:symptoms|causes|prevention|complications|treatments|side\s+effects))+$",
        "",
        s,
        flags=re.IGNORECASE,
    ).strip()
    s = re.sub(
        r"\s+(?:in\s+simple\s+(?:language|terms|words)|simply|briefly|in\s+detail|"
        r"in\s+(?:their|the|a|your)\s+(?:diet|human\s+body|body|healthcare)|"
        r"for\s+health|at\s+home(?:\s+with\s+first\s+aid)?|"
        r"works?(?:\s+in\s+(?:the\s+|human\s+)?body)?|"
        r"(?:is|are)\s+not\s+treated|if\s+untreated|be\s+prevented|be\s+treated|"
        r"used\s+for(?:\s+and\s+what\s+are\s+its\s+common\s+side\s+effects)?|"
        r"and\s+what\s+(?:does\s+it\s+mean|is\s+it\s+done|why\s+is\s+it\s+done|are\s+its\s+(?:common\s+side\s+effects|symptoms))|"
        r"and\s+(?:why\s+is\s+it\s+done|how\s+(?:can\s+it\s+be\s+managed|does\s+it\s+relate\s+to\s+[^?]+))|"
        r"and\s+its\s+symptoms|treated|prevented|diagnosed|managed)$",
        "",
        s,
        flags=re.IGNORECASE,
    ).strip()
    s = re.sub(r"^(?:a|an|the)\s+", "", s, flags=re.IGNORECASE).strip()
    return s


def _extract_core_and_clinical_query(effective: str) -> tuple[str, str]:
    """Separate the primary topic from instructional tail sentences and build a clean retrieval query."""
    parts = [p.strip() for p in re.split(r"(?<=[?.!])\s+", (effective or "").strip()) if p.strip()]
    if len(parts) <= 1:
        cleaned = _strip_conversational_wrappers(effective)
        return cleaned, cleaned or effective

    first = parts[0]
    first_stripped = _strip_conversational_wrappers(first)
    first_tokens = [
        t for t in tokenize_bm25(first_stripped)
        if t not in STOPWORDS and t not in _CONVERSATIONAL_NOISE_WORDS and len(t) > 1
    ]

    non_meta_parts: list[str] = []
    for idx, part in enumerate(parts):
        part_no_punct = re.sub(r"[?!.]+$", "", part).strip()
        if idx > 0 and _META_INSTRUCTION_SENTENCE_RE.match(part_no_punct):
            continue
        cleaned_part = _strip_conversational_wrappers(part_no_punct)
        part_toks = [
            t for t in tokenize_bm25(cleaned_part)
            if t not in STOPWORDS and t not in _CONVERSATIONAL_NOISE_WORDS and len(t) > 1
        ]
        if idx == 0 or part_toks:
            non_meta_parts.append(cleaned_part or part_no_punct)

    # Prefer the first sentence as core topic if it ends with '?' or states a clean topic/presentation
    if first_tokens and (first.endswith("?") or len(parts) > 1):
        core = first_stripped
    else:
        core = _strip_conversational_wrappers(" ".join(non_meta_parts) if non_meta_parts else effective)

    # Remove leading meta instruction words in non-meta tails (e.g. "Explain its normal blood pressure range...")
    clinical_chunks: list[str] = []
    for chunk in (non_meta_parts or [core]):
        c = re.sub(r"\bmention\s+(?:two|three|four|five|\d+)\s+(?:common\s+)?", "", chunk, flags=re.IGNORECASE).strip()
        c = re.sub(r"^(?:explain|describe|discuss|mention|list)\s+(?:its|the)?\s*", "", c, flags=re.IGNORECASE).strip()
        if c:
            clinical_chunks.append(c)

    clean_clinical = " ".join(clinical_chunks).strip() or core or effective
    return core or effective, clean_clinical


def _extract_comparison_entities(q: str) -> tuple[str, str] | None:
    m = re.search(
        r"(?:difference\s+between|compare|contrast)\s+(.+?)\s+(?:and|vs\.?|versus)\s+(.+?)(?:\?|$)",
        q,
        re.IGNORECASE,
    )
    if not m:
        m = re.search(r"(.+?)\s+(?:vs\.?|versus)\s+(.+?)(?:\?|$)", q, re.IGNORECASE)
    if not m:
        return None
    left = re.sub(r"^(?:a|an|the)\s+", "", m.group(1).strip(), flags=re.IGNORECASE)
    right = re.sub(r"^(?:a|an|the)\s+", "", m.group(2).strip(), flags=re.IGNORECASE)
    # Handle shorthand like "Type 1 and Type 2 diabetes" -> ("type 1 diabetes", "type 2 diabetes")
    left_toks = left.split()
    right_toks = right.split()
    if len(left_toks) <= 2 and len(right_toks) >= 2 and left_toks[-1].lower() != right_toks[-1].lower():
        if right_toks[-1].lower() not in ("1", "2", "i", "ii", "a", "b"):
            left = f"{left} {right_toks[-1]}"
    if len(left) >= 2 and len(right) >= 2:
        return (left, right)
    return None


def detect_intents(question: str, nlp_models: dict[str, Any] | None = None) -> tuple[list[str], str]:
    """Identify one or more healthcare question intents using structural cues + trained intent model."""
    q = " ".join((question or "").split()).strip()
    ql = q.lower()
    intents: list[str] = []

    is_which_specific = bool(re.match(r"^\s*which\s+", ql))

    if re.search(r"\b(difference\s+between|compare|contrast|versus|\bvs\.?\b|how\s+does\s+.+\s+differ)\b", ql):
        intents.append("comparison")
    if (
        re.search(
            r"\b(?:what\s+(?:is|are)\s+(?!(?:the|its|their)\s+(?:possible\s+|common\s+|main\s+|early\s+)?(?:reasons|symptoms|signs|warning\s+signs|causes|complications|treatments|risk\s+factors|side\s+effects)\b)|"
            r"define|meaning\s+of|what\s+does\s+.+\s+mean|explain|tell\s+me\s+about|overview\s+of|function\s+of|role\s+of|benefits\s+of|how\s+(?:do|does)\s+.+\s+work)\b",
            ql,
        )
        and "comparison" not in intents
    ):
        intents.append("definition")
    if re.search(
        r"\b(symptom|symptoms|sign|signs|feel\s+like|warning\s+signs|manifestations|"
        r"thirst|urination|polydipsia|polyuria|fatigue|tiredness|weight\s+loss|"
        r"shortness\s+of\s+breath|chest\s+pain|nausea|vomiting|dizziness|fever|headache)\b",
        ql,
    ):
        intents.append("symptoms")
    if (
        re.search(
            r"\b(cause|causes|caused\s+by|reasons?\s+for|why\s+does|etiology|risk\s+factors|trigger|triggers|"
            r"biological\s+mechanism|mechanism|pathophysiology)\b",
            ql,
        )
        and not is_which_specific
    ):
        intents.append("causes")
    if re.search(r"\b(prevent|prevented|prevention|avoid|reduce\s+(?:the\s+)?risk|lower\s+risk)\b", ql):
        intents.append("prevention")
    if re.search(r"\b(complication|complications|untreated|not\s+treated|long[- ]?term\s+effect|if\s+ignored|danger|dangers)\b", ql):
        intents.append("complications")
    if re.search(r"\b(treat|treated|treatment|treatments|manage|management|managed|therapy|cure|medicine|medicines|medication|medications|drug|drugs|used\s+for|side\s+effects?|first\s+aid)\b", ql) and not re.search(
        r"\b(not\s+treated|untreated)\b", ql
    ):
        intents.append("treatment")
    if re.search(
        r"\b(diagnos(?:is|tic|tics|ed|e|ing)?|screening|screen|blood\s+test|tests?\s+for|"
        r"test\s+used\s+for|diagnostic\s+tests?|why\s+is\s+it\s+done|detected|how\s+do\s+doctors\s+test|a1c|hba1c)\b",
        ql,
    ):
        intents.append("diagnosis")

    if not intents and nlp_models and nlp_models.get("intent_clf") is not None:
        try:
            pred = str(nlp_models["intent_clf"].predict([q])[0])
            intents.append(pred)
        except Exception:
            pass

    if not intents:
        intents.append("mechanism_factual")

    # Preserve order while deduplicating
    deduped = list(dict.fromkeys(intents))
    return deduped, deduped[0]


def expand_medical_query(query: str, concept_map: dict[str, list[int]] | None = None, docs: list[dict] | None = None) -> str:
    """Expand a query with standard medical synonyms and MedlinePlus concept aliases."""
    ql = " ".join((query or "").lower().split())
    extra: list[str] = []
    for term, syns in MEDICAL_SYNONYMS.items():
        if re.search(rf"\b{re.escape(term)}\b", ql):
            extra.extend(syns[:3])
    if concept_map and docs:
        norm = re.sub(r"[^a-z0-9\s]", " ", ql)
        norm = " ".join(norm.split()).strip()
        if norm in concept_map:
            for idx in concept_map[norm][:2]:
                d = docs[idx]
                extra.append(d.get("title", ""))
                extra.extend((d.get("also_called") or [])[:2])
    if not extra:
        return query
    return f"{query} {' '.join(extra)}".strip()


def _extract_topic_from_history(conversation_history: list[dict[str, Any]]) -> str | None:
    """Recover the most recent clear medical topic from prior conversation turns."""
    for turn in reversed(conversation_history):
        prev_q = " ".join(str(turn.get("question") or "").split()).strip()
        if not prev_q:
            continue
        comp = _extract_comparison_entities(prev_q)
        if comp:
            w1 = set(content_tokens(comp[0]))
            w2 = set(content_tokens(comp[1]))
            shared = w1 & w2
            if shared:
                return " ".join(sorted(shared))
            return f"{comp[0]} and {comp[1]}"
        stripped, _ = _extract_core_and_clinical_query(prev_q)
        toks = [t for t in tokenize_bm25(stripped) if t not in STOPWORDS and t not in _CONVERSATIONAL_NOISE_WORDS]
        if toks:
            return " ".join(toks[:5])
    return None


def _has_known_concept_match(text: str, concept_map: dict[str, list[int]] | None) -> bool:
    if not concept_map:
        return False
    norm = re.sub(r"[^a-z0-9\s]", " ", (text or "").lower())
    norm = " ".join(norm.split()).strip()
    if norm in concept_map:
        return True
    words = norm.split()
    for n in (3, 2, 1):
        for i in range(max(0, len(words) - n + 1)):
            gram = " ".join(words[i : i + n])
            if len(gram) >= 4 and gram in concept_map:
                return True
    return False


def _detect_query_complexity(
    effective: str,
    intents: list[str],
    is_medical: bool,
    has_options: bool,
    has_context: bool,
) -> str:
    """Classify open-ended queries as straightforward ('direct') vs multi-concept clinical reasoning ('moderate')."""
    if has_options or has_context or not is_medical:
        return "direct"
    ql = effective.lower()
    has_vignette = bool(
        _DEMOGRAPHIC_PREFIX_RE.search(effective)
        or re.search(r"\b(possible\s+(?:medical\s+)?condition|differential|presenting\s+with|clinical\s+presentation)\b", ql)
    )
    has_reasoning = bool(re.search(r"\b(biological\s+mechanism|mechanism|pathophysiology|diagnostic\s+tests?)\b", ql))
    symptom_hits = len(
        re.findall(
            r"\b(thirst|urination|fatigue|weight\s+loss|shortness\s+of\s+breath|chest\s+pain|nausea|vomiting|dizziness|fever|headache|blurred\s+vision)\b",
            ql,
        )
    )
    if has_vignette:
        return "moderate"
    if has_reasoning and len(intents) >= 3:
        return "moderate"
    if symptom_hits >= 3 and len(intents) >= 2:
        return "moderate"
    if len(intents) >= 4:
        return "moderate"
    return "direct"


def analyze_question(
    question: str,
    subject: str = "General",
    conversation_history: list[dict[str, Any]] | None = None,
    has_options: bool = False,
    has_context: bool = False,
    nlp_models: dict[str, Any] | None = None,
    concept_map: dict[str, list[int]] | None = None,
    docs: list[dict] | None = None,
) -> QuestionUnderstanding:
    """Run full question understanding: follow-up resolution, domain check, intent, and query expansion."""
    orig = " ".join((question or "").split()).strip()
    effective = orig
    is_followup = False
    followup_topic: str | None = None
    followup_unresolved = False

    # 1. Follow-up & conversation context resolution
    has_pronoun_ref = bool(_FOLLOWUP_PRONOUN_RE.search(orig))
    has_elliptical = bool(_ELLIPTICAL_FOLLOWUP_RE.match(orig))
    explicit_med_hit = bool(MEDICAL_VOCAB_RE.search(orig)) or _has_known_concept_match(orig, concept_map)

    stripped_raw, _ = _extract_core_and_clinical_query(orig)
    raw_topic_toks = [t for t in tokenize_bm25(stripped_raw) if t not in STOPWORDS and t not in _CONVERSATIONAL_NOISE_WORDS]

    if not has_options and not has_context and (has_pronoun_ref or has_elliptical) and not raw_topic_toks:
        is_followup = True
        if conversation_history:
            followup_topic = _extract_topic_from_history(conversation_history)
        if followup_topic:
            effective = f"{re.sub(r'[?!.]+$', '', orig)} ({followup_topic})"
        else:
            followup_unresolved = True
    elif not has_options and not has_context and has_pronoun_ref and conversation_history and not explicit_med_hit:
        is_followup = True
        followup_topic = _extract_topic_from_history(conversation_history)
        if followup_topic:
            effective = f"{re.sub(r'[?!.]+$', '', orig)} regarding {followup_topic}"

    # 2. Intent & core topic extraction
    intents, primary_intent = detect_intents(effective, nlp_models=nlp_models)
    simple_language = bool(re.search(r"\b(simple\s+language|simple\s+terms|easy\s+to\s+understand|layman|simply|plain\s+english)\b", effective, re.IGNORECASE))
    comp_entities = _extract_comparison_entities(effective)

    if followup_topic and not raw_topic_toks:
        core_topic = followup_topic
        clean_clinical_query = f"{followup_topic} {stripped_raw}".strip()
    elif comp_entities:
        core_topic = f"{comp_entities[0]} {comp_entities[1]}"
        clean_clinical_query = core_topic
    else:
        core_topic, clean_clinical_query = _extract_core_and_clinical_query(effective)
        if not core_topic or len(core_topic) < 2:
            core_topic = effective
        if not clean_clinical_query or len(clean_clinical_query) < 2:
            clean_clinical_query = core_topic

    # Core entity tokens (medical terms excluding filler/intent words)
    entity_source = followup_topic if (followup_topic and not raw_topic_toks) else core_topic
    core_entity_tokens = {
        t
        for t in tokenize_bm25(entity_source)
        if t not in STOPWORDS and t not in _CONVERSATIONAL_NOISE_WORDS and len(t) > 1
    }
    # Preserve vitamin letters (e.g., vitamin c -> ascorbic, scurvy)
    if re.search(r"\bvitamin\s+c\b", effective, re.IGNORECASE):
        core_entity_tokens.update({"vitamin", "ascorbic", "scurvy"})
    elif re.search(r"\bvitamin\s+d\b", effective, re.IGNORECASE):
        core_entity_tokens.update({"vitamin", "rickets", "cholecalciferol"})
    elif re.search(r"\bvitamin\s+b12\b", effective, re.IGNORECASE):
        core_entity_tokens.update({"vitamin", "b12", "cobalamin"})
    if not core_entity_tokens:
        core_entity_tokens = content_tokens(entity_source)

    # 3. Domain detection (Healthcare vs Non-Healthcare)
    vocab_match = bool(MEDICAL_VOCAB_RE.search(effective))
    concept_match = _has_known_concept_match(core_topic, concept_map) or _has_known_concept_match(effective, concept_map)
    non_med_match = bool(NON_MEDICAL_CUES_RE.search(effective))

    clf_prob = 0.5
    if nlp_models and nlp_models.get("domain_clf") is not None:
        try:
            clf_prob = float(nlp_models["domain_clf"].predict_proba([effective])[0, 1])
        except Exception:
            clf_prob = 0.5

    if has_options or has_context:
        is_medical = True
        domain_score = max(0.85, clf_prob)
        domain_reason = "Structured medical QA input (MCQ or PubMed abstract context)."
    elif non_med_match and not vocab_match and not concept_match:
        is_medical = False
        domain_score = min(0.15, clf_prob)
        domain_reason = "Out of scope: query appears to be outside the healthcare and medical domain."
    elif vocab_match or concept_match:
        is_medical = True
        domain_score = max(0.85, clf_prob)
        domain_reason = "Detected healthcare/medical concepts."
    elif followup_unresolved:
        is_medical = True
        domain_score = 0.5
        domain_reason = "Ambiguous follow-up question without a clear prior medical topic."
    else:
        is_medical = clf_prob >= 0.55
        domain_score = clf_prob
        domain_reason = (
            "Classified as healthcare-related query."
            if is_medical
            else "Out of scope: this appears to be a non-healthcare question. ConfiRoute only answers educational healthcare questions."
        )

    # 4. Ambiguity detection for open-ended queries lacking specific clinical/topic focus
    is_ambiguous = False
    ambiguity_reason: str | None = None
    if is_medical and not has_options and not has_context:
        if followup_unresolved:
            is_ambiguous = True
            ambiguity_reason = (
                "Your question looks like a follow-up (e.g., referring to 'it' or 'symptoms' without naming a condition). "
                "Please mention which health condition, symptom, or medication you are asking about."
            )
        elif re.match(
            r"^\s*(what\s+(?:causes|is)\s+(?:pain|fever|rash|cough|headache|dizziness)|"
            r"(?:which|what)\s+(?:drug|medicine|medication|test|treatment)\s+(?:is\s+best|should\s+i\s+take|should\s+be\s+given)|"
            r"pain|fever|symptoms|help|diabetes|hypertension|asthma)\s*\??\s*$",
            orig,
            re.IGNORECASE,
        ):
            if len(orig.split()) <= 2 and primary_intent == "mechanism_factual":
                is_ambiguous = True
                ambiguity_reason = (
                    f"Could you clarify what you would like to know about '{orig.rstrip('?')}' "
                    "(for example: definition, symptoms, causes, prevention, or treatment)?"
                )
            elif re.search(r"\b(what\s+causes\s+pain|which\s+drug\s+is\s+best)\b", orig, re.IGNORECASE):
                is_ambiguous = True
                ambiguity_reason = (
                    "Your question is too broad or lacks clinical context. "
                    "Please specify the location, duration, or medical condition you are asking about."
                )

    query_complexity = _detect_query_complexity(effective, intents, is_medical, has_options, has_context)

    # 5. Build retrieval queries (primary clean topic + clean clinical context + expanded terms)
    expanded_core = expand_medical_query(core_topic, concept_map=concept_map, docs=docs)
    expanded_clinical = expand_medical_query(clean_clinical_query, concept_map=concept_map, docs=docs)
    retrieval_queries: list[str] = []
    if comp_entities:
        retrieval_queries.append(expand_medical_query(comp_entities[0], concept_map=concept_map, docs=docs))
        retrieval_queries.append(expand_medical_query(comp_entities[1], concept_map=concept_map, docs=docs))
    retrieval_queries.append(expanded_core)
    if clean_clinical_query.lower() != core_topic.lower():
        retrieval_queries.append(expanded_clinical)
    if effective.lower() not in (core_topic.lower(), clean_clinical_query.lower()):
        retrieval_queries.append(expand_medical_query(effective, concept_map=concept_map, docs=docs))

    retrieval_queries = list(dict.fromkeys(q for q in retrieval_queries if q.strip()))

    return QuestionUnderstanding(
        original_question=orig,
        effective_question=effective,
        is_followup=is_followup,
        followup_topic=followup_topic,
        followup_unresolved=followup_unresolved,
        is_medical_domain=is_medical,
        domain_score=round(float(domain_score), 4),
        domain_reason=domain_reason,
        intents=intents,
        primary_intent=primary_intent,
        core_topic=core_topic,
        comparison_entities=comp_entities,
        retrieval_queries=retrieval_queries,
        expanded_query=expanded_core,
        core_entity_tokens=core_entity_tokens,
        simple_language=simple_language,
        is_ambiguous=is_ambiguous,
        ambiguity_reason=ambiguity_reason,
        query_complexity=query_complexity,
        clean_clinical_query=clean_clinical_query,
    )
