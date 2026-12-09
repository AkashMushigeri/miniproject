"""Train and evaluate ML models for Medical Domain Detection, Intent Classification, and Open-Ended Relevance."""

from __future__ import annotations

from datetime import datetime, timezone
import json
from pathlib import Path
import random
from typing import Any

import joblib
import numpy as np
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import accuracy_score, f1_score, roc_auc_score
from sklearn.pipeline import FeatureUnion, Pipeline
from sklearn.preprocessing import StandardScaler

from ml.build_index import load_jsonl
from ml.features import content_tokens
from ml.hybrid_retrieval import _title_concept_score, extract_passage_relevance_features
from ml.question_understanding import _strip_conversational_wrappers

PROJECT_ROOT = Path(__file__).resolve().parents[1]
PROCESSED_DIR = PROJECT_ROOT / "data" / "processed"
ARTIFACTS_DIR = PROJECT_ROOT / "artifacts"

# Diverse non-healthcare queries (including lexical traps like "capital", "cup", "bank", "cell")
NON_MEDICAL_TRAIN: list[str] = [
    "Who won the FIFA World Cup in 2022?",
    "What is the capital of France?",
    "What is the capital of Japan?",
    "How do I sort a list in Python?",
    "Explain object-oriented programming in Java",
    "What is the time complexity of binary search?",
    "How do I fix a merge conflict in Git?",
    "What is the quadratic formula in algebra?",
    "Calculate the derivative of x squared",
    "Who painted the Mona Lisa?",
    "When did World War II end?",
    "Who wrote Romeo and Juliet?",
    "What is the tallest mountain in the world?",
    "How deep is the Pacific Ocean?",
    "What is the distance between Earth and Mars?",
    "How does photosynthesis work in plants?",
    "What is the boiling point of water at sea level?",
    "Who won the last NBA championship?",
    "When is the next cricket world cup?",
    "How to make chocolate chip cookies at home?",
    "What is the best recipe for pasta carbonara?",
    "How do I open a savings bank account?",
    "What is compound interest in finance?",
    "How does the stock market work?",
    "What is the GDP of India?",
    "Who is the current CEO of Microsoft?",
    "Recommend a good science fiction movie on Netflix",
    "What are the best tourist attractions in London?",
    "How do I book a cheap flight ticket?",
    "What is the weather forecast for tomorrow?",
    "How to tune an acoustic guitar?",
    "What are the rules of chess?",
    "Explain Newton's three laws of motion",
    "What is a SQL inner join?",
    "How do solar panels generate electricity?",
    "Why is the sky blue during the day?",
    "What is the speed of light in vacuum?",
    "Who invented the World Wide Web?",
    "How do I format a hard drive in Windows?",
    "What is a battery cell in electric cars?",
    "How much does a cup of coffee cost in Seattle?",
    "What is the capital city of Australia?",
    "How to train a dog to sit and stay?",
    "What are the main themes in The Great Gatsby?",
    "How to create a React component with TypeScript?",
    "What is the exchange rate between USD and EUR?",
    "Who won the Academy Award for Best Picture?",
    "How do airplanes stay in the air?",
]

NON_MEDICAL_TEST: list[str] = [
    "What is the capital of Germany?",
    "Who won the UEFA Champions League?",
    "Write a Python function to reverse a string",
    "How do I bake sourdough bread?",
    "What is the Pythagorean theorem?",
    "Who discovered gravity?",
    "What is the currency of Brazil?",
    "How to deploy a static website on Vercel?",
    "What is the population of Tokyo?",
    "Who won the FIFA Women's World Cup?",
    "Explain blockchain and cryptocurrency simply",
    "What is the difference between HTTP and HTTPS?",
    "How many planets are in the solar system?",
    "Which team won the IPL trophy?",
    "How do I calculate monthly mortgage payments?",
    "What is the best camera for landscape photography?",
]

INTENT_EXAMPLES: dict[str, list[str]] = {
    "definition": [
        "What is diabetes?",
        "Explain diabetes in simple language.",
        "Tell me about hypertension.",
        "Define anemia.",
        "What does asthma mean?",
        "Can you give an overview of pneumonia?",
        "Describe hypothyroidism simply.",
        "What is chronic kidney disease?",
    ],
    "symptoms": [
        "What are the symptoms of diabetes?",
        "What are the warning signs of a stroke?",
        "How do you know if you have anemia?",
        "Signs and symptoms of asthma",
        "What does pneumonia feel like?",
        "Early signs of high blood pressure",
        "Common symptoms of urinary tract infection",
    ],
    "causes": [
        "What causes diabetes?",
        "Why does high blood pressure happen?",
        "What are the risk factors for heart disease?",
        "What triggers asthma attacks?",
        "What leads to iron deficiency anemia?",
        "Causes of kidney stones",
        "Why do people get type 2 diabetes?",
    ],
    "prevention": [
        "How can diabetes be prevented?",
        "How to prevent high blood pressure?",
        "Ways to reduce the risk of heart attack",
        "Can type 2 diabetes be avoided?",
        "How can I lower my risk of stroke?",
        "Prevention of osteoporosis",
        "Steps to avoid food poisoning",
    ],
    "comparison": [
        "What is the difference between Type 1 and Type 2 diabetes?",
        "Compare osteoarthritis and rheumatoid arthritis",
        "Viral vs bacterial pneumonia",
        "How does prediabetes differ from diabetes?",
        "Difference between heart attack and cardiac arrest",
        "Type 1 vs Type 2 diabetes",
    ],
    "complications": [
        "What happens if diabetes is not treated?",
        "What are the common complications of diabetes?",
        "Long-term effects of untreated hypertension",
        "What happens if pneumonia is left untreated?",
        "Dangers of chronic high blood sugar",
        "Complications of untreated asthma",
    ],
    "treatment": [
        "How is diabetes treated?",
        "What are the treatments for asthma?",
        "Medicines used for high blood pressure",
        "How is iron deficiency anemia managed?",
        "Treatment options for acid reflux",
        "How do doctors treat hypothyroidism?",
    ],
    "diagnosis": [
        "How is diabetes diagnosed?",
        "What tests check for anemia?",
        "How do doctors test for high blood pressure?",
        "What is the A1C test used for?",
        "Screening tests for colorectal cancer",
        "How is pneumonia diagnosed?",
    ],
}


def train_domain_classifier(
    medmcqa_train: list[dict],
    medmcqa_val: list[dict],
    pubmedqa_train: list[dict],
    medlineplus_docs: list[dict],
) -> tuple[Pipeline, dict[str, Any]]:
    rng = random.Random(42)

    # Positive medical queries: MedMCQA + PubMedQA + natural consumer-health queries from MedlinePlus titles
    pos_train: list[str] = [r["question"] for r in medmcqa_train[:2500]]
    pos_train.extend([r["question"] for r in pubmedqa_train[:400]])
    templates = [
        "What is {}?",
        "What are the symptoms of {}?",
        "What causes {}?",
        "How can {} be prevented?",
        "Explain {} in simple language",
        "How is {} treated?",
        "What are the complications of {}?",
        "Tell me about {}",
    ]
    for d in medlineplus_docs[:350]:
        t = d["title"]
        for tmpl in rng.sample(templates, 2):
            pos_train.append(tmpl.format(t))

    # Replicate non-medical negatives gently so LogisticRegression with class_weight="balanced" has rich coverage
    neg_train = list(NON_MEDICAL_TRAIN) * 8

    X_train = pos_train + neg_train
    y_train = [1] * len(pos_train) + [0] * len(neg_train)

    feats = FeatureUnion(
        [
            ("word", TfidfVectorizer(ngram_range=(1, 2), max_features=20000, sublinear_tf=True)),
            ("char", TfidfVectorizer(analyzer="char_wb", ngram_range=(3, 5), max_features=20000, sublinear_tf=True)),
        ]
    )
    clf = Pipeline(
        [
            ("feats", feats),
            ("clf", LogisticRegression(C=2.0, max_iter=1000, class_weight="balanced", random_state=42)),
        ]
    )
    clf.fit(X_train, y_train)

    # Evaluate on held-out MedMCQA val + consumer-health queries from tail MedlinePlus + NON_MEDICAL_TEST
    pos_test = [r["question"] for r in medmcqa_val[:200]]
    for d in medlineplus_docs[400:460]:
        pos_test.append(f"What is {d['title']}?")
    neg_test = list(NON_MEDICAL_TEST)
    X_test = pos_test + neg_test
    y_test = [1] * len(pos_test) + [0] * len(neg_test)

    preds = clf.predict(X_test)
    probs = clf.predict_proba(X_test)[:, 1]
    metrics = {
        "accuracy": round(float(accuracy_score(y_test, preds)), 4),
        "macro_f1": round(float(f1_score(y_test, preds, average="macro")), 4),
        "roc_auc": round(float(roc_auc_score(y_test, probs)), 4),
        "n_test_pos": len(pos_test),
        "n_test_neg": len(neg_test),
    }
    return clf, metrics


def train_intent_classifier(medmcqa_train: list[dict], medlineplus_docs: list[dict]) -> Pipeline:
    X: list[str] = []
    y: list[str] = []
    for intent, examples in INTENT_EXAMPLES.items():
        for ex in examples:
            X.append(ex)
            y.append(intent)
    # Add MedlinePlus section headings as real labeled examples
    for d in medlineplus_docs[:400]:
        title = d["title"]
        X.append(f"What is {title}?")
        y.append("definition")
        X.append(f"What are the symptoms of {title}?")
        y.append("symptoms")
        X.append(f"What causes {title}?")
        y.append("causes")
        X.append(f"How to prevent {title}?")
        y.append("prevention")
        X.append(f"How is {title} treated?")
        y.append("treatment")
        X.append(f"What are the complications of {title}?")
        y.append("complications")
        X.append(f"How is {title} diagnosed?")
        y.append("diagnosis")

    for r in medmcqa_train[:400]:
        X.append(r["question"])
        y.append("mechanism_factual")

    pipe = Pipeline(
        [
            ("tfidf", TfidfVectorizer(ngram_range=(1, 2), max_features=12000, sublinear_tf=True)),
            ("clf", LogisticRegression(C=2.0, max_iter=1000, class_weight="balanced", random_state=42)),
        ]
    )
    pipe.fit(X, y)
    return pipe


def train_relevance_classifier(
    medmcqa_train: list[dict],
    medmcqa_cal: list[dict],
    docs: list[dict],
    tfidf_vec: Any,
    tfidf_mat: Any,
    bm25: Any,
    semantic_art: dict[str, Any],
) -> tuple[StandardScaler, LogisticRegression, dict[str, Any]]:
    """Train and evaluate open-ended passage relevance classifier on MedMCQA + MedlinePlus pairs."""
    rng = random.Random(42)
    doc_by_id = {d["doc_id"]: (i, d) for i, d in enumerate(docs)}
    concept_map = semantic_art.get("concept_map")
    mlp_indices = [
        i
        for i, d in enumerate(docs)
        if str(d.get("source", "")).startswith("MedlinePlus")
        or str(d.get("source", "")).startswith("ConfiRoute Clinical Reference")
    ]

    def build_pairs(mcqa_rows: list[dict], n_mcqa: int, mlp_slice: list[int]) -> tuple[np.ndarray, np.ndarray]:
        items: list[tuple[str, set[str], int]] = []

        # 1. MedMCQA positive items
        for r in mcqa_rows:
            if not (r.get("explanation") or "").strip():
                continue
            did = f"kb_mcqa_{r['id']}"
            if did not in doc_by_id:
                continue
            pos_idx, _ = doc_by_id[did]
            q = r["question"]
            core = _strip_conversational_wrappers(q)
            items.append((q, content_tokens(core), pos_idx))
            if len(items) >= n_mcqa:
                break

        # 2. MedlinePlus consumer-health positive items (diverse paraphrases)
        q_templates = [
            "What is {}?",
            "What are the symptoms of {}?",
            "What causes {}?",
            "How can {} be prevented?",
            "Explain {} in simple language",
            "What happens when someone has {}?",
            "What happens if {} is lacking or untreated?",
            "Tell me about {}",
        ]
        for idx in mlp_slice:
            d = docs[idx]
            title = d["title"]
            q = rng.choice(q_templates).format(title)
            items.append((q, content_tokens(title), idx))

        X_rows: list[np.ndarray] = []
        y_rows: list[int] = []
        from sklearn.preprocessing import normalize as l2_norm

        batch_size = 200
        for start in range(0, len(items), batch_size):
            batch = items[start : start + batch_size]
            queries = [b[0] for b in batch]
            q_vecs = tfidf_vec.transform(queries)
            sims_mat = (tfidf_mat @ q_vecs.T).toarray()  # (n_docs, b)
            bm_mat = bm25.get_batch_scores(queries)       # (n_docs, b)
            sem_vec = semantic_art.get("vectorizer")
            sem_q_vecs = sem_vec.transform(queries) if sem_vec is not None else q_vecs
            q_svd = l2_norm(semantic_art["svd"].transform(sem_q_vecs), norm="l2").astype(np.float32)
            lsa_mat = semantic_art["doc_embeddings"] @ q_svd.T  # (n_docs, b)

            for j, (q, core_toks, pos_idx) in enumerate(batch):
                pos_doc = docs[pos_idx]
                core = _strip_conversational_wrappers(q)
                sims = sims_mat[:, j]
                bm_scores = bm_mat[:, j]
                lsa_sims = lsa_mat[:, j]

                pos_feat = extract_passage_relevance_features(
                    q,
                    core_toks,
                    pos_doc,
                    float(sims[pos_idx]),
                    min(1.0, float(np.log1p(max(0.0, bm_scores[pos_idx])) / 4.2)),
                    float(lsa_sims[pos_idx]),
                    _title_concept_score(core, core_toks, pos_doc, concept_map, pos_idx),
                    tfidf_vec,
                )
                X_rows.append(pos_feat)
                y_rows.append(1)

                # Hard negative: high TF-IDF doc that is NOT pos_idx and lacks core entity overlap (or random)
                top_cand = np.argpartition(sims, -15)[-15:]
                top_cand = top_cand[np.argsort(sims[top_cand])[::-1]]
                neg_idx = None
                for ci in top_cand:
                    ci = int(ci)
                    if ci != pos_idx:
                        d_toks = content_tokens(docs[ci].get("text", ""))
                        if not core_toks or len(core_toks & d_toks) / max(1, len(core_toks)) < 0.5:
                            neg_idx = ci
                            break
                if neg_idx is None:
                    neg_idx = rng.choice(mlp_indices)
                    while neg_idx == pos_idx:
                        neg_idx = rng.choice(mlp_indices)

                neg_doc = docs[neg_idx]
                neg_feat = extract_passage_relevance_features(
                    q,
                    core_toks,
                    neg_doc,
                    float(sims[neg_idx]),
                    min(1.0, float(np.log1p(max(0.0, bm_scores[neg_idx])) / 4.2)),
                    float(lsa_sims[neg_idx]),
                    _title_concept_score(core, core_toks, neg_doc, concept_map, neg_idx),
                    tfidf_vec,
                )
                X_rows.append(neg_feat)
                y_rows.append(0)

        return np.vstack(X_rows), np.array(y_rows, dtype=np.int64)

    X_train, y_train = build_pairs(medmcqa_train[:1200], n_mcqa=600, mlp_slice=mlp_indices[:500])
    X_val, y_val = build_pairs(medmcqa_train[1200:1800], n_mcqa=250, mlp_slice=mlp_indices[500:750])

    scaler = StandardScaler()
    X_train_s = scaler.fit_transform(X_train)
    X_val_s = scaler.transform(X_val)

    clf = LogisticRegression(C=1.0, max_iter=1000, random_state=42)
    clf.fit(X_train_s, y_train)

    val_preds = clf.predict(X_val_s)
    val_probs = clf.predict_proba(X_val_s)[:, 1]
    metrics = {
        "val_accuracy": round(float(accuracy_score(y_val, val_preds)), 4),
        "val_f1": round(float(f1_score(y_val, val_preds)), 4),
        "val_roc_auc": round(float(roc_auc_score(y_val, val_probs)), 4),
        "n_train_pairs": int(len(y_train)),
        "n_val_pairs": int(len(y_val)),
    }
    return scaler, clf, metrics


def main() -> None:
    docs = joblib.load(ARTIFACTS_DIR / "kb_docs.joblib")
    tfidf_b = joblib.load(ARTIFACTS_DIR / "tfidf_index.joblib")
    bm25_b = joblib.load(ARTIFACTS_DIR / "bm25_index.joblib")
    sem_b = joblib.load(ARTIFACTS_DIR / "semantic_index.joblib")

    medmcqa_train = load_jsonl(PROCESSED_DIR / "medmcqa_train.jsonl")
    medmcqa_val = load_jsonl(PROCESSED_DIR / "medmcqa_val.jsonl")
    medmcqa_cal = load_jsonl(PROCESSED_DIR / "medmcqa_cal.jsonl")
    pubmedqa_train = load_jsonl(PROCESSED_DIR / "pubmedqa_train.jsonl")
    mlp_docs = [
        d
        for d in docs
        if str(d.get("source", "")).startswith("MedlinePlus")
        or str(d.get("source", "")).startswith("ConfiRoute Clinical Reference")
    ]

    print("[train_nlp] Training Medical Domain Classifier...")
    domain_clf, domain_metrics = train_domain_classifier(medmcqa_train, medmcqa_val, pubmedqa_train, mlp_docs)

    print("[train_nlp] Training Question Intent Classifier...")
    intent_clf = train_intent_classifier(medmcqa_train, mlp_docs)

    print("[train_nlp] Training Open-Ended Passage Relevance Classifier...")
    rel_scaler, rel_clf, rel_metrics = train_relevance_classifier(
        medmcqa_train,
        medmcqa_cal,
        docs,
        tfidf_b["vectorizer"],
        tfidf_b["matrix"],
        bm25_b["bm25"],
        sem_b,
    )

    artifact = {
        "model_name": "ConfiRoute-NLP-Domain-Intent-Relevance",
        "model_version": "2.0.0",
        "trained_at": datetime.now(timezone.utc).isoformat(),
        "domain_clf": domain_clf,
        "domain_metrics": domain_metrics,
        "intent_clf": intent_clf,
        "relevance_scaler": rel_scaler,
        "relevance_clf": rel_clf,
        "relevance_metrics": rel_metrics,
    }
    out_path = ARTIFACTS_DIR / "nlp_models.joblib"
    joblib.dump(artifact, out_path, compress=3)
    print(f"[train_nlp] Saved {out_path}")
    print("[train_nlp] Domain metrics:", json.dumps(domain_metrics, indent=2))
    print("[train_nlp] Relevance metrics:", json.dumps(rel_metrics, indent=2))


if __name__ == "__main__":
    main()
