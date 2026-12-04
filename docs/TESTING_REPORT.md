# ConfiRoute Testing Report

## 1. Test Coverage Matrix

| Category | Test Suite / Command | Verified Scope |
| --- | --- | --- |
| Authentication & RBAC | `backend/tests/test_auth_and_rbac.py` | User registration (forces `USER` role), duplicate registration (`409`), login, invalid credentials (`401`), server-side JWT logout revocation, unauthorized access (`401`), RBAC enforcement (`403` on review/admin endpoints), cross-user case & history isolation (`403`) |
| ML Routing, Safety & Leakage | `backend/tests/test_ml_routing_and_safety.py` | Exact threshold boundaries at `0.50` and `0.80`, safety patterns (dosage, overdose, suicide, pregnancy, pediatric dosing, personal diagnosis, vague queries), real inference on factual scurvy question, shuffled 4-option MCQ invariance, missing-option MCQ abstention, unknown query handling, missing artifact `RuntimeError`, Gemini failure fallback, zero train/val/cal/test fingerprint leakage |
| API Integration & Persistence | `backend/tests/test_api_integration.py` | `/api/health`, `/api/ready`, high-risk draft redaction for `USER`, reviewer queue, edit/reject note validation (`422`), duplicate review prevention (`409`), rejected draft non-release, `/api/compare` baseline safety restriction, `/api/dashboard/summary` & `/analytics`, formula-injection-escaped CSV export, SQLite persistence |
| TypeScript & Production Bundle | `npx tsc --noEmit`, `npm run build` | Strict TypeScript compilation (`0` errors) and Vite singlefile production build |
| Browser End-to-End | `scripts/e2e_browser_test.py` | Chromium Playwright UI test against live FastAPI + Vite servers: landing page at `/`, nav & hero `Open the app` transitions, browser Back return to `/`, direct `/app` navigation, student registration, factual & high-risk chat, side-by-side compare, dashboard, reviewer approval, admin settings & role management, and mobile (`390x844`) responsive checks |

## 2. How to Run All Tests

```powershell
.\test.ps1
.\.venv\Scripts\python.exe scripts\e2e_browser_test.py
```
