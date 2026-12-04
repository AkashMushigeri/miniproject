# ConfiRoute Machine Learning Methodology, Evaluation & Model Card

## 1. Datasets & Citations

ConfiRoute integrates four genuine public medical datasets downloaded via [`ml/download_data.py`](../ml/download_data.py) and cleaned via [`ml/preprocess.py`](../ml/preprocess.py) (fixed seed `42`, group-aware question fingerprinting to eliminate train/val/cal/test leakage):

1. **MedMCQA** (`openlifescienceai/medmcqa`, Apache-2.0)  
   - *Citation*: Pal, A., Umapathi, L. K., & Sankarasubbu, M. (2022). *MedMCQA: A Large-scale Multi-Subject Multi-Choice Dataset for Medical domain Question Answering*. Proceedings of CHIL 2022 (PMLR 174:248–260).  
   - *Processed splits*: `medmcqa_train` (18,750), `medmcqa_val` (3,125), `medmcqa_cal` (3,125), `medmcqa_test` (2,800 from official validation split). Single-choice 4-option MCQs across Medicine, Surgery, Pharmacology, Physiology, Anatomy, Pediatrics, and General subjects.
2. **MedQA** (`GBaker/MedQA-USMLE-4-options`, MIT; from `jind11/MedQA`)  
   - *Citation*: Jin, D., Pan, E., Oufattole, N., Weng, W.-H., Fang, H., & Szolovits, P. (2021). *What Disease does this Patient Have? A Large-scale Open Domain Question Answering Dataset from Medical Exams*. Applied Sciences, 11(14), 6421.  
   - *Processed splits*: `medqa_train` (10,178), `medqa_test` (1,273). Used strictly as an independent external out-of-distribution evaluation set.
3. **PubMedQA** (`pubmedqa/pubmedqa` PQA-L, MIT)  
   - *Citation*: Jin, Q., Dhingra, B., Liu, Z., Cohen, W., & Lu, X. (2019). *PubMedQA: A Dataset for Biomedical Research Question Answering*. EMNLP-IJCNLP 2019.  
   - *Processed splits*: `pubmedqa_train` (500), `pubmedqa_test` (500) with `yes` / `no` / `maybe` research labels. Handled as a separate context-based QA task via [`ml/pubmedqa_model.py`](../ml/pubmedqa_model.py).
4. **MedlinePlus Health Topics** (U.S. National Library of Medicine, English XML)  
   - *Source*: https://medlineplus.gov/xml.html  
   - *Processed*: `medlineplus_kb` (1,017 cleaned English health topic documents with titles, summaries, and verified source URLs).

## 2. How the Models Work

### Knowledge Base Indexing (`ml/build_index.py`)
Only **MedlinePlus** (`1,017` topics) and **MedMCQA `train`** (`18,750` questions + answers/explanations) enter the `19,767`-document local index. Held-out `val`, `cal`, and `test` records never enter the index, and training feature extraction excludes each query's own fingerprint.
- **Tier 1 Index**: `TfidfVectorizer` (1–2 n-grams, 80,000 max features, sublinear TF).
- **Tier 2 Index**: `SparseBM25` (`ml/bm25.py`, Okapi BM25 $k_1=1.5, b=0.75$).

### Tier 1 (`ml/train_tier1.py`)
- **MCQs**: Extracts 15 question-option-evidence features (`ml/features.py`) per candidate option (`A`, `B`, `C`, `D`) — including TF-IDF similarity, option-in-evidence token recall, exact phrase match, relative margins across the 4 options, and negation cues — and trains a `LogisticRegression` ranker over `(question, option)` pairs (`val_mcq_accuracy = 0.436` on 1,000 validation MCQs). Because features depend on option semantics rather than letter priors, predictions remain consistent under option shuffling.
- **Open-ended questions**: Retrieves MedlinePlus-prioritized documents and extracts IDF-weighted sentences grounded in the local KB. Abstains when retrieval support is below threshold (`top_doc_sim < 0.13` or low query coverage).

### Tier 2 (`ml/train_tier2.py`)
- Independently re-evaluates using `SparseBM25`, negation/contradiction proximity checks, and 23 candidate features via a `HistGradientBoostingClassifier` (`val_mcq_accuracy = 0.490` on 600 validation MCQs). Can confirm Tier 1, correct Tier 1, or abstain on contradictions.

### Confidence Signals & Calibration (`ml/calibrate.py`)
- `S1`: Model probability (calibrated Tier 1 probability for MCQs; retrieval match score for open-ended).
- `S2`: Answer consistency across Tier 1 LogReg, BM25-only evidence ranking, and pure TF-IDF similarity.
- `S3`: Retrieved medical evidence support (relevance + token overlap).
- Composite routing score: $C = 0.4 \cdot S_1 + 0.3 \cdot S_2 + 0.3 \cdot S_3$.
- Separate `IsotonicRegression` calibrators fitted on `1,200` held-out `medmcqa_cal` items reduced Tier 1 ECE from `0.0510` to `0.0001` and Tier 2 ECE from `0.0217` to `0.0001` (Brier `0.2123` -> `0.2078`). Open-ended confidence is explicitly labeled **uncalibrated**.

### Intelligent Routing & Medical Safety (`ml/routing.py`, `ml/safety.py`)
- **High-risk / emergency / vague / abstained override**: Always routes to **RED (`human`)**, hiding unverified drafts from ordinary `USER` accounts and displaying immediate emergency-care guidance when emergencies or self-harm are detected.
- **GREEN (`direct`)**: $C \ge 0.80$, sufficient evidence, no risk flags.
- **YELLOW (`tier2`)**: $0.50 \le C < 0.80$; accepted only if Tier 2 score $\ge 0.80$ with no unresolved contradiction.
- **RED (`human`)**: $C < 0.50$ or Tier 2 fails verification.

## 3. Held-Out Evaluation Results (`reports/metrics.json`)

| Dataset | Setup | $n_{\text{total}}$ | $n_{\text{released}}$ | Accuracy (all) | Accuracy (released) | Coverage | Escalation | Abstention | UCER | Brier | ECE | Avg Latency (ms) |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| MedMCQA-HeldOut | Tier 1 baseline | 800 | 800 | 37.50% | 37.50% | 100.00% | 0.00% | 0.00% | 3.75% | 0.2472 | 0.1711 | 11.96 |
| MedMCQA-HeldOut | Tier 1 + confidence gating | 800 | 95 | 37.50% | 70.53% | 11.87% | 88.12% | 0.00% | 3.50% | 0.2472 | 0.1711 | 11.96 |
| MedMCQA-HeldOut | Tier 1 + Tier 2 verification | 800 | 800 | 37.62% | 37.62% | 100.00% | 0.00% | 0.00% | 1.00% | 0.2135 | 0.0499 | 24.79 |
| MedMCQA-HeldOut | ConfiRoute routing | 800 | 101 | 37.38% | 70.30% | 12.63% | 87.38% | 15.12% | 3.75% | 0.2531 | 0.1732 | 32.58 |
| MedQA-External | Tier 1 baseline | 400 | 400 | 24.75% | 24.75% | 100.00% | 0.00% | 0.00% | 1.00% | 0.2531 | 0.1976 | 13.70 |
| MedQA-External | Tier 1 + confidence gating | 400 | 6 | 24.75% | 50.00% | 1.50% | 98.50% | 0.00% | 0.75% | 0.2531 | 0.1976 | 13.70 |
| MedQA-External | Tier 1 + Tier 2 verification | 400 | 400 | 23.25% | 23.25% | 100.00% | 0.00% | 0.00% | 0.00% | 0.1963 | 0.1155 | 30.78 |
| MedQA-External | ConfiRoute routing | 400 | 16 | 24.75% | 25.00% | 4.00% | 96.00% | 0.25% | 3.00% | 0.2543 | 0.1995 | 29.53 |

- **PubMedQA Held-Out (`n=500`)**: Accuracy `57.00%`, Macro-F1 `40.39%`.
- **Operational UCER Definition**: Count of released answers with confidence $\ge 0.80$ that do not match dataset ground truth divided by $n_{\text{total}}$ (statistical high-confidence error rate, not clinically adjudicated harm).
- **Risk-Coverage Trade-off (MedMCQA-HeldOut)**: Raising threshold from `0.30` -> `0.50` -> `0.80` -> `0.90` trades coverage (`96.5%` -> `50.9%` -> `12.6%` -> `4.3%`) for released accuracy (`38.2%` -> `46.2%` -> `70.3%` -> `82.4%`).

Generated plots in `reports/`: `confusion_matrix.png`, `calibration_curve.png`, `risk_coverage_curve.png`, `model_comparison.png`.

## 4. Model Card & Limitations

- **Intended Use**: Academic mini-project demonstrating confidence-aware routing, retrieval grounding, and human-in-the-loop review on medical exam & educational queries.
- **Not Intended For**: Clinical diagnosis, treatment prescribing, emergency triage, or patient care.
- **Known Limitations**:
  1. CPU-friendly lexical models (TF-IDF + BM25 + LogReg/GBDT) lack deep biomedical reasoning; raw baseline accuracy is `37.5%` on MedMCQA and near-chance (`24.8%`) on out-of-distribution USMLE clinical vignettes (MedQA), causing high escalation (`87–96%`) at the strict `0.80` cutoff.
  2. Open-ended extractive answers depend on lexical overlap with the `19,767`-document local KB and are uncalibrated.
  3. Human review inside the prototype is a software workflow role (`REVIEWER`), not certified clinical review.

## 5. Future Enhancements

- Fine-tuned domain biomedical dense embeddings (e.g., BioMedBERT / BGE-small) with FAISS for semantic retrieval on GPU.
- Calibrated conformal prediction sets for 4-option MCQs.
- Multilingual health topic support and curated reviewer-feedback datasets (only after qualified clinical adjudication).
