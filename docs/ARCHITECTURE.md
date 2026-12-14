# BriefReady AI — System Architecture

## Architectural Principles

1. **Evidence-First Truthfulness**: Every `confirmed` requirement, checklist item, deliverable, and contradiction side must pass verbatim span verification (`find_verbatim_span` / `find_span_across_sources`) against either `original_request` or `client_reply`.
2. **Source Preservation**: `original_request` and `client_reply` are never destructively concatenated into a single unattributed blob. Every extracted quote carries `source: "original" | "reply"` and exact `[start, end]` character offsets in its respective string.
3. **Single Pipeline Reuse**: `/analyze`, `/analyze/reply`, `/project-type/checklist`, and the 20-request Trust Benchmark all invoke `build_complete_analysis()` in `backend/app/analyzer.py`, preventing logic drift.
4. **Honest Fallback**: When `LLM_PROVIDER` is `demo` or when Gemini/Claude keys are missing or fail, `analyzer.py` falls back cleanly to `demo_rules` (`rules_engine.py` + `ml_matcher.py`) and explains why in `notices`.

## Backend Modules (`backend/app/`)

- **`schemas.py`**: Pydantic v2 contracts (`AnalyzeRequest`, `AnalyzeResponse`, `ClientReplyRequest`, `ClientReplyResponse`, `ChecklistItem`, `TrustReportSummary`, `TrustBenchmarkResponse`, `RecalculateRequest`, etc.) and control-character sanitization.
- **`rules_engine.py`**:
  - `detect_project_type_detailed()`: Weighted word-boundary scoring across `website`, `app`, `design`, and `other`.
  - `WEBSITE_CHECKLIST_SPECS`, `APP_CHECKLIST_SPECS`, `DESIGN_CHECKLIST_SPECS`: Exact 10-item checklists evaluated via `evaluate_project_checklist()`.
  - `detect_vague_phrases()`: Offset-accurate vague lexicon scanner.
  - `detect_contradictions()`: Deterministic cross-source conflict rules.
  - `extract_requirements_by_rules()` & `append_missing_category_gaps()`: Domain-agnostic sentence classifier + project-type-aware missing gap generator.
- **`evidence_validator.py`**:
  - `verify_requirements_with_audit()` and `verify_contradictions_with_audit()`: Verify verbatim quotes, block unfinalized/TBD wording from `confirmed`, demote unsupported `confirmed` items to `unclear`, and record `VerifiedClaimItem` / `RejectedClaimItem` records for `build_trust_report()`.
- **`ml_matcher.py`**: `scikit-learn` `TfidfVectorizer` (1–2 n-grams) + cosine similarity + stemmed lexical overlap for verifying custom/edited deliverables (`POST /deliverables/evaluate`).
- **`risk_engine.py`**: Converts contradictions, unclear items, missing critical categories, and aggregate vague wording into prioritized High / Medium / Low `RiskRadarItem` entries.
- **`scoring.py`**: Computes prioritized `ClientQuestionItem` list (contradictions + checklist gaps + requirement gaps + vague phrases), deliverables checklist, transparent `0–100` `ReadinessBreakdown`, and the 10-section `FinalBriefDraft`.
- **`trust_benchmark.py`**: Defines the 20 real benchmark scenarios (`BENCHMARK_CASES`) and `run_trust_benchmark()` executor.

## Frontend Modules (`frontend/src/`)

- **`api/analyze.ts`**: Typed fetch wrapper with `AbortController` timeouts (`25s`/`30s`), `ApiError`, and offline detection.
- **`App.tsx`**: Central workspace state, `localStorage` persistence (excluding runtime API keys), synchronous `useRef` duplicate-submission guards, tab/nav routing, and backend recalculation sync.
- **`components/RequestInputPanel.tsx`**: Request composer, multi-stage loading progress bar, and dual-source Evidence Viewer (Original Request + Client Reply).
- **`components/ProjectTypeChecklistPanel.tsx`**: Detected project type badge, manual correction buttons, and 10-item checklist grid.
- **`components/ClientReplyPanel.tsx`**: Client Reply Loop form, Before/After score delta banner, `Moved to Confirmed` transitions, and remaining gaps.
- **`components/BucketSection.tsx`**: Editable Confirmed / Unclear / Missing requirement lists with quote-required guard on `Confirmed`.
- **`components/TrustReportPanel.tsx`**: Current brief claim audit + 20-request live benchmark runner with category filters.
- **`utils/export.ts`**: Plain text, Markdown (`.md` download), and `jspdf` `.pdf` brief export.
