# BriefReady AI — Team Innovexa (We Code Coders Round 3 Final)

**BriefReady AI** turns unstructured, vague client messages (emails, WhatsApp notes, RFPs) into structured, **evidence-backed** project briefs.

> **Core Honesty Rule:** *If the client did not say it, never present it as a fact.* Every **Confirmed** requirement must carry a word-for-word supporting quote verified against the original client request or a verified client reply.

---

## Problem Statement

Software agencies, freelance teams, and product leads frequently receive ambiguous, incomplete, or self-contradictory client requests (e.g., *"Build a modern website quickly"* or *"Work offline in basements with real-time AI predictions in 15 days on ₹40,000"*). Guessing missing scope or treating AI assumptions as facts leads to budget overruns, missed deadlines, and contract disputes.

BriefReady AI solves this by separating **Confirmed** (verbatim-quoted), **Unclear** (vague/unfinalized), and **Missing** requirements, surfacing contradictions and risks before kickoff, and closing gaps through a verified **Client Reply Loop**.

---

## Key Features

- **Evidence Viewer & Verbatim Quote Highlighting**: Clicking any confirmed requirement, checklist item, contradiction side, risk, or deliverable highlights and scrolls to its exact character span in the original request or client reply.
- **Confirmed / Unclear / Missing Buckets**: Editable requirement items with guarded status transitions (prevents promoting unquoted assumptions into Confirmed) and live backend readiness recalculation.
- **Scope Risk Radar**: Prioritized High / Medium / Low delivery risks grounded in contradictions, unresolved ambiguities, and missing critical decisions.
- **Prioritized Client Questions**: Deduplicated **Blocking** vs. **Can Wait** questions with explanations of why each matters and suggested defaults (explicitly labeled as unconfirmed assumptions).
- **Editable Deliverables & Export**: Live-verified milestones using `scikit-learn` TF-IDF + optional LLM verification, plus Plain Text, Markdown (`.md` download), and PDF (`.pdf` download) brief export.
- **Premium Three-Theme UI (`Neon Galaxy`, `Cyber Mint`, `Solar Flare`)**: CSS-token driven dark themes with instant switching, `localStorage` persistence, adaptive charts/progress bars, and accessible contrast.
- **Transparent Engine Modes**: Works out of the box in `Demo Mode` (`scikit-learn` TF-IDF locally / pure-Python TF-IDF fallback in Vercel serverless + Python rules engine) or with Google Gemini / Anthropic Claude APIs, with honest automatic fallback and API-key redaction in notices.

---

## Three Round 3 Upgrades Implemented

1. **Client Reply Loop & Conflict Resolution (`POST /analyze/reply`, `POST /brief/resolve-conflict`)**
   - Paste client answers to missing-information questions directly under the generated brief.
   - Preserves the original request separately from the client reply and detects numerical, date, budget, and semantic conflicts across original requests and multi-round replies.
   - Verifies every new quote word-for-word against the original request or client reply (`source: "original" | "reply"`), holding conflicting items as `CONFLICT DETECTED` until explicitly resolved via **Confirm Previous** or **Accept New**.
   - Displays **Before → After** readiness scores, delta, `Confirmed: before → after` exact transitions, remaining `Missing` / `Unclear` items, Risk Radar updates, and Conflict Resolution actions.
2. **Project-Type Analysis (`POST /project-type/detect`, `POST /project-type/checklist`)**
   - Automatically detects **Website**, **Mobile App**, **Design**, or **Other** projects with confidence score and matched signals.
   - Applies dedicated 10-item checklists for **Website**, **Mobile App**, and **Design** projects, generating contextually distinct questions and deterministic contradiction rules.
   - Supports manual project-type correction in the UI, updating the checklist and questions immediately.
3. **Trust Report & 52-Request Live Benchmark (`POST /trust-report/benchmark`)**
   - Audits every extracted claim checked by the Evidence Validator, showing `Verified Claims`, `Rejected / Held Claims`, `Total Claims Checked`, real `Verification Rate (%)`, verbatim evidence, and rejection reasons.
   - Includes a built-in **52-Request Automated Trust Benchmark** covering websites, mobile apps, designs, vague briefs, missing specs, contradictions, and client replies executed through the live pipeline.

---

## Technology Stack

- **Frontend**: React 18, TypeScript, Vite 6, Tailwind CSS v4, `jspdf` (PDF generation), Vitest
- **Backend**: Python 3.11+, FastAPI, Pydantic v2, `httpx`, `scikit-learn` (TF-IDF + cosine similarity), `python-dotenv`, `pytest`
- **AI Providers (Optional)**: Google Gemini API (`gemini-2.5-flash`), Anthropic Claude API (`claude-haiku-5-5`), or offline `demo` mode

---

## System Architecture

```text
Client Request (+ Optional Client Reply)
   │
   ▼
[Project-Type Detector] ──► Website / Mobile App / Design / Other
   │
   ▼
[Extraction Orchestrator] (Gemini / Claude / Rules + TF-IDF)
   │
   ▼
[Evidence Validator & Trust Auditor] ──► Verifies verbatim quotes & spans
   │                                       Demotes unsupported claims -> Unclear
   ▼
[10-Item Checklist + Contradiction Rules + Risk Radar + Readiness Scorer]
   │
   ▼
[FastAPI JSON Response] ──► React Dashboard, Evidence Viewer, Reply Loop, Trust Report, MD/PDF Export
```

See [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) for full details.

---

## Project Structure

```text
.
├── backend/
│   ├── app/
│   │   ├── main.py                # FastAPI endpoints (/health, /status, /analyze, /analyze/reply, /project-type/*, /brief/recalculate, /deliverables/evaluate, /trust-report/*)
│   │   ├── schemas.py             # Pydantic v2 request/response models
│   │   ├── analyzer.py            # Extraction orchestrator, reply diffing, recalculation
│   │   ├── evidence_validator.py  # Multi-source verbatim verification & Trust Report audit
│   │   ├── rules_engine.py        # Project-type detection, 10-item checklists, vague lexicon, contradictions
│   │   ├── ml_matcher.py          # scikit-learn TF-IDF semantic deliverable matcher (+ stdlib fallback)
│   │   ├── risk_engine.py         # Scope Risk Radar generator
│   │   ├── scoring.py             # Readiness score (0–100), questions, deliverables, final brief
│   │   └── trust_benchmark.py     # 20 real sample requests & benchmark runner
│   ├── tests/
│   │   └── test_briefready.py     # 32 automated pytest cases
│   └── requirements.txt
├── api/
│   └── index.py                   # Vercel Python Serverless entrypoint (/api/*)
├── requirements.txt               # Lightweight runtime dependencies for Vercel Serverless
├── frontend/
│   ├── src/
│   │   ├── api/analyze.ts         # Typed API client with /api & 127.0.0.1:8000 environment routing
│   │   ├── components/            # Composer/Evidence Viewer, Project-Type Checklist, Conflict Resolution Gate, Reply Loop, Buckets, Questions, Risk Radar, Deliverables & Export, Trust Report
│   │   ├── data/sampleRequests.ts # Sample presets (AquaShare, Bakery Reply, Mobile Vague, Brand Design, etc.)
│   │   ├── types/brief.ts         # TypeScript types matching backend schemas
│   │   ├── utils/export.ts        # Plain Text, Markdown (.md), and PDF (.pdf) exporters
│   │   ├── utils/vibes.ts         # Neon Galaxy, Cyber Mint, and Solar Flare theme definitions
│   │   └── utils/export.test.ts   # Frontend Vitest suite (3 tests)
│   ├── package.json
│   └── package-lock.json
├── docs/
│   ├── ARCHITECTURE.md
│   ├── ROUND3_IMPLEMENTATION.md
│   ├── TESTING.md
│   └── ROADMAP.md
├── .env.example
├── vercel.json
└── README.md
```

---

## Installation & Running Locally

### Prerequisites
- Python 3.11+ (with `pip`)
- Node.js 18+ and `npm`

### 1. Environment Variables
Copy `.env.example` to `.env` in the repository root (optional for offline `demo` mode):

```powershell
Copy-Item .env.example .env
```

| Variable | Default | Purpose |
| --- | --- | --- |
| `LLM_PROVIDER` | `demo` | Extraction engine: `demo`, `gemini`, or `claude` |
| `GEMINI_API_KEY` | _(empty)_ | Optional Google Gemini API key |
| `GEMINI_MODEL` | `gemini-2.5-flash` | Gemini model ID |
| `ANTHROPIC_API_KEY` | _(empty)_ | Optional Anthropic Claude API key |
| `CLAUDE_MODEL` | `claude-haiku-5-5` | Claude model ID |
| `CORS_ORIGINS` | `http://localhost:5173,http://127.0.0.1:5173` | Allowed frontend origins |
| `VITE_API_URL` | `http://localhost:8000` | Backend base URL for frontend |

### 2. Backend Setup & Run
From the repository root:

```powershell
cd backend
pip install -r requirements.txt
$env:LLM_PROVIDER="demo"
python -m uvicorn app.main:app --host 127.0.0.1 --port 8000 --reload
```

Verify health: `http://127.0.0.1:8000/health`

### 3. Frontend Setup & Run
In a second terminal from the repository root:

```powershell
cd frontend
npm ci
npm run dev -- --host 127.0.0.1 --port 5173
```

Open https://briefreadyai.vercel.app/ in your browser.

---

## API Documentation

FastAPI provides interactive OpenAPI docs at `http://127.0.0.1:8000/docs` when running locally.

- `GET /health` — Health check (`{"ok": true}`)
- `GET /status` — Reports active provider, ML engine, and whether API keys are configured
- `POST /analyze` — Full analysis of `request_text` (optional `provider`, `api_key`, `project_type_override`)
- `POST /analyze/reply` — Re-analyzes `original_request` + `client_reply` and returns `before_score`, `after_score`, `moved_to_confirmed`, `still_missing`, `still_unclear`, `new_contradictions`, and `change_summary`
- `POST /project-type/detect` — Detects `website | app | design | other` with confidence & signals
- `POST /project-type/checklist` — Regenerates checklist, questions, and analysis for a chosen `project_type`
- `POST /brief/recalculate` — Re-verifies edited/moved items and recalculates readiness, risks, checklist, and brief
- `POST /brief/resolve-conflict` — Resolves a detected conflict (`previous` vs `new`), promotes the verified quote to Confirmed, and recalculates readiness & Risk Radar
- `POST /deliverables/evaluate` — Verifies a user-added/edited deliverable against original request & reply via ML/AI
- `GET /trust-report/samples` — Lists the 20 built-in Trust Report sample scenarios
- `POST /trust-report/benchmark` — Executes all 20 scenarios through the real analysis & validator pipeline

---

## Testing Instructions

### Backend Tests (pytest)
```powershell
python -m pytest backend/tests/test_briefready.py -v
```

### Frontend Build & Tests
```powershell
cd frontend
npm test
npm run build
```

See [docs/TESTING.md](docs/TESTING.md) for test coverage details.

---

## Deployment Instructions

- **Full-Stack Vercel (`vercel.json` + `api/index.py`)**: Deploys `frontend/dist` and the Python FastAPI serverless API under `/api/*` in a single Vercel project (deployed live at https://briefreadyai.vercel.app).
- **Standalone Backend (optional Render / Railway / Fly.io)**: Deploy `/backend` with `uvicorn app.main:app --host 0.0.0.0 --port $PORT`, setting `CORS_ORIGINS` and `LLM_PROVIDER` (`demo`, `gemini`, or `claude`).

---

## Known Limitations

- Deterministic rules and regex extractors in `demo` mode are strongest on English project requests; highly unusual phrasing may require enabling Gemini/Claude mode or using the Client Reply Loop.
- Maximum request length is capped at `8,000` characters (`15,000` for client replies) to keep latency predictable.
- No database or user accounts are included by design (workspace state persists locally in browser `localStorage`; optional runtime API keys are kept strictly in React memory and never persisted).

---

## Product Roadmap

See [docs/ROADMAP.md](docs/ROADMAP.md) for completed Round 3 milestones and post-hackathon plans.
