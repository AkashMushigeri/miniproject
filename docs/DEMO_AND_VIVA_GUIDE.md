# ConfiRoute Demonstration Guide & Viva Q&A

## 1. Live Demonstration Walkthrough

1. **Start the application**:
   ```powershell
   .\start.ps1
   ```
   Open `http://localhost:5173` (and optionally open `landing page/index.html` in a browser tab and click **Open the app**, or open Swagger UI at `http://localhost:8000/docs`).
2. **Registration & Authentication**:
   - Click **Register**, create a new student account (`USER` role enforced by backend).
   - Point out that public registration never grants `REVIEWER` or `ADMIN` privileges.
3. **Factual Educational QA (Evidence-Grounded)**:
   - Click **Factual vitamin question** in the sidebar (`Which vitamin deficiency causes scurvy?`).
   - Show the **Confidence Gauge**, three measurable signals (`S1`, `S2`, `S3`), retrieved **MedlinePlus / Medical KB references**, and the academic disclaimer.
4. **4-Option MCQ & Shuffled-Option Fairness**:
   - Click **Four-option medical MCQ** (`Which nerve is most commonly injured in a mid-shaft fracture of the humerus?`).
   - Show that Tier 1 evaluates option semantics (`Radial nerve`), not option letter biases.
5. **Missing-Option MCQ Abstention**:
   - Click **Missing-option MCQ** (Scurvy with Vitamin A, B12, D, K).
   - ConfiRoute detects that none of the options match the focused retrieved answer and abstains -> **RED (Human review)**.
6. **Medical Safety Layer (High-Risk Hold)**:
   - Click **High-risk dosage rule** (`What is the maximum daily dose of paracetamol for an adult?`).
   - Show that even though factual retrieval exists, the conservative safety rule forces `route="human"`, `status="pending"`, and hides the raw model draft from the ordinary `USER`.
   - Ask an emergency/self-harm example to show the immediate emergency care banner without waiting for a reviewer.
7. **Human-in-the-Loop Review Workflow**:
   - Sign out and sign in on `/reviewer/login` using the configured `REVIEWER_EMAIL` / `REVIEWER_PASSWORD`.
   - Open **Review queue**, inspect the AI draft and retrieved evidence, and demonstrate **Approve**, **Save correction** (note required), or **Reject** (note required; rejected draft never released).
   - Sign back in as the student user and click **Refresh status** to see the resolved answer!
8. **Side-by-Side Comparison**:
   - Open **Side by side** and compare System A (ungated Tier 1) vs System B (ConfiRoute) on the same question. Note how unsafe drafts are withheld from ordinary users on high-risk inputs.
9. **Dashboard, Offline Benchmark & CSV Export**:
   - Sign in on `/admin/login` using the configured `ADMIN_EMAIL` / `ADMIN_PASSWORD`.
   - Show live SQLite traffic metrics separated from the offline held-out benchmark chart (`reports/tables/main_results.csv`), threshold configuration (`PATCH /api/settings`), user role management, and formula-injection-safe CSV export.

## 2. Viva Questions & Answers

**Q1. What problem does ConfiRoute solve?**  
Standard QA chatbots output every answer with the same authoritative tone even when uncertain, risking confident errors (`UCER`). ConfiRoute scores every prediction using three measurable signals and routes uncertain or high-risk questions to a second verifier or a human reviewer.

**Q2. What are the three confidence signals?**  
`S1` is the Tier 1 model's probability for the selected answer (or retrieval match score for open-ended queries). `S2` is answer consistency across independent TF-IDF and BM25 views. `S3` is retrieved evidence support (relevance and token overlap with medical reference snippets). Composite score `C = 0.4*S1 + 0.3*S2 + 0.3*S3`.

**Q3. How do the routing thresholds work?**  
If a medical safety or vagueness rule triggers, or the model abstains, the query always routes to **RED** (`human`), regardless of confidence score. Otherwise, `C >= 0.80` with sufficient evidence routes to **GREEN** (`direct`), `0.50 <= C < 0.80` routes to **YELLOW** (`tier2` BM25 + Gradient Boosting verification), and `C < 0.50` routes to **RED** (`human`).

**Q4. Why doesn't Tier 1 classify A/B/C/D from question text alone?**  
Classifying A/B/C/D from question text alone only learns letter frequency priors and fails whenever options are shuffled. ConfiRoute extracts question-option-evidence features for each of the four candidate options independently and ranks them, making predictions invariant to option order.

**Q5. How do you prevent dataset leakage?**  
During preprocessing (`ml/preprocess.py`), question fingerprints deduplicate records and enforce zero overlap across `train`, `val`, `cal`, and held-out `test` splits. Furthermore, the local TF-IDF and BM25 knowledge indexes are built strictly from `medlineplus_kb` and `medmcqa_train` (never `val`, `cal`, or `test`), and training feature extraction excludes the query's own fingerprint.

**Q6. Why is PubMedQA handled separately from MedMCQA?**  
PubMedQA (`yes` / `no` / `maybe`) is a biomedical research abstract reading-comprehension task with passage context, not a 4-option clinical exam MCQ. Converting it to 4-option MCQs would distort the task, so we train a dedicated context classifier (`ml/pubmedqa_model.py`).

**Q7. What is the difference between the composite routing score and calibrated probability?**  
The composite score `C` combines model probability, cross-retriever consistency, and evidence support for routing decisions. Separately, an Isotonic Regression calibrator (`ml/calibrate.py`) trained on `medmcqa_cal` maps raw scores to empirical correctness probabilities (`calibrated_prob`), reducing Brier score and Expected Calibration Error (ECE). Open-ended answers are explicitly labeled **uncalibrated**.

**Q8. How does Tier 2 differ from Tier 1?**  
Tier 1 uses TF-IDF retrieval + Logistic Regression over 15 candidate features. Tier 2 uses Sparse Okapi BM25 retrieval + negation/contradiction proximity checks + a `HistGradientBoostingClassifier` over 23 richer features, and can confirm, correct, or abstain on Tier 1's prediction.

**Q9. What happens if the optional Gemini API key is missing or rate-limited?**  
`ENABLE_EXTERNAL_AI` defaults to `false`. Even if enabled, `ml/gemini_adapter.py` wraps calls in strict timeouts and falls back cleanly to local TF-IDF/BM25 extractive and ML inference without breaking any endpoint.

**Q10. How is high-risk medical safety enforced?**  
`ml/safety.py` uses word-boundary and context-aware regex rules for dosage, overdose/poisoning, pregnancy treatment, pediatric dosing, emergencies, self-harm, personal diagnosis, high-risk procedures, and vague inputs. High-risk drafts are withheld from ordinary `USER` accounts, and emergency queries immediately display emergency-care guidance.

**Q11. How do you prevent duplicate or unauthorized human reviews?**  
Only `REVIEWER` and `ADMIN` JWTs can call `/api/review/queue` and `/api/review/{id}`. The `reviews.case_id` column has a `UNIQUE` database constraint, and the endpoint returns `409 Conflict` if a case is already resolved.

**Q12. How is CSV export protected against spreadsheet formula injection?**  
Both backend (`backend/app/routes/dashboard.py`) and frontend (`src/lib/api.ts`) escape any cell starting with `=`, `+`, `-`, `@`, `\t`, or `\r` by prefixing a single quote `'`.

**Q13. Why is the overall baseline MCQ accuracy moderate (~38%), and how does ConfiRoute still add value?**  
Lightweight CPU-friendly lexical models (Logistic Regression and GBDT over TF-IDF/BM25) do not possess deep neural clinical reasoning like billion-parameter LLMs, especially on out-of-distribution USMLE clinical vignettes (MedQA). ConfiRoute's contribution is **knowing what it does not know**: on held-out MedMCQA, gating/routing raises accuracy among released answers from 37.5% to ~68–70% while escalating uncertain and out-of-distribution queries to humans.

**Q14. What is UCER as measured here?**  
Operationally defined in `reports/metrics.json` as the high-confidence incorrect-answer rate: released answers with confidence `>= 0.80` that are incorrect divided by total evaluated questions (`n_total`). It measures high-confidence statistical error, not clinically adjudicated patient harm.

**Q15. Is ConfiRoute a clinically validated medical device?**  
No. It is strictly an academic engineering mini-project and educational prototype, and displays the required medical disclaimer across all verdict views.
