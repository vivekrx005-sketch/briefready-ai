# BriefReady — Team Innovexa (We Code Coders Round 2)

**BriefReady** turns unstructured, vague client messages into clear, structured, **evidence-backed** project briefs.

> **Core Honesty Rule:** Every **Confirmed** requirement must carry a word-for-word supporting quote verified against the original client request. Assumptions are never disguised as facts.

---

## Project Structure

```text
.
├── backend/
│   ├── app/
│   │   ├── main.py                # FastAPI app, CORS, /health, /status, /analyze, /deliverables/evaluate
│   │   ├── schemas.py             # Pydantic v2 input/output models
│   │   ├── analyzer.py            # Gemini / Claude / ML+Rules orchestrator
│   │   ├── ml_matcher.py          # scikit-learn TF-IDF semantic evidence matcher
│   │   ├── rules_engine.py        # Vague language, contradictions, dynamic extraction, gaps
│   │   ├── evidence_validator.py  # Word-for-word quote verification & demotion
│   │   ├── risk_engine.py         # Scope Risk Radar generator
│   │   └── scoring.py             # Transparent 0–100 readiness score, questions, brief draft
│   ├── tests/
│   │   └── test_briefready.py     # Pytest suite (10 tests: AquaShare, ML evaluation, validator, fallback)
│   └── requirements.txt
├── frontend/
│   └── src/
│       ├── api/analyze.ts         # Typed API client reading VITE_API_URL
│       ├── components/            # Input & Evidence Viewer, Dashboard, Questions, Risk Radar, Brief Editor
│       ├── data/sampleRequests.ts # AquaShare & test presets
│       ├── types/brief.ts         # TypeScript interfaces matching backend schemas
│       └── utils/export.ts        # Plain Text & Markdown brief/question formatters
├── .env.example
└── README.md
```

---

## Setup & Run Commands

### 1. Configure Environment (Optional for Demo Mode)
Copy `.env.example` to `.env`:
```powershell
Copy-Item .env.example .env
```
- By default (`LLM_PROVIDER=demo`), BriefReady runs completely offline using transparent rule-based extraction (`Demo Mode`) — no API key required.
- To enable AI extraction, set `LLM_PROVIDER=gemini` with `GEMINI_API_KEY` (or `LLM_PROVIDER=claude` with `ANTHROPIC_API_KEY`). If an AI call fails or a key is missing, BriefReady automatically explains why and falls back to Demo Mode.

### 2. Start the Backend (FastAPI)
From the project root:
```powershell
cd backend
pip install -r requirements.txt
$env:LLM_PROVIDER="demo"
python -m uvicorn app.main:app --host 127.0.0.1 --port 8000 --reload
```
Verify backend health at: `http://127.0.0.1:8000/health`

### 3. Start the Frontend (React + Vite + Tailwind CSS)
In a second terminal from the project root:
```powershell
cd frontend
npm install
npm run dev -- --host 127.0.0.1 --port 5173
```
Open **http://127.0.0.1:5173/** in your browser.

---

## Running Backend Tests

From the project root:
```powershell
python -m pytest backend/tests/test_briefready.py -v
```
Tests verify:
1. **AquaShare** dynamic analysis (budget, timeline, unfinalized sensor/payment items never marked Confirmed, contradictions, High risks in Scope Risk Radar)
2. Short vague request (`"Build a modern website quickly."`)
3. Contradictory requirements
4. Clear budget and timeline request
5. Empty & oversized input validation (`422`)
6. Evidence validator demoting unverified Confirmed items
7. Automatic fallback to Demo Mode when an AI key is missing/failing

---

## Deploying to Vercel (Frontend) + Backend

- The root [vercel.json](vercel.json) builds `frontend/` automatically into `frontend/dist`.
- Deploy the FastAPI backend (`/backend`) to Render, Railway, or Fly.io (`uvicorn app.main:app --host 0.0.0.0 --port $PORT`, setting `CORS_ORIGINS` to your Vercel URL).
- In Vercel Project **Settings → Environment Variables**, set `VITE_API_URL` to your deployed backend URL (e.g. `https://your-backend.onrender.com`).
- Alternatively, deploy directly from your terminal with Vercel CLI:
  ```powershell
  npx vercel --prod
  ```
