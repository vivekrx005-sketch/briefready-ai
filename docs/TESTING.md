# BriefReady AI — Testing Guide

## Backend Automated Tests (`pytest`)

Run from repository root:

```powershell
python -m pytest backend/tests/test_briefready.py -v
```

### Coverage Breakdown (20 Pytest Cases)
- **Core Analysis & Honesty**:
  - `test_health_endpoint`: `/health` probe.
  - `test_1_aquashare_dynamic_analysis`: Dynamic extraction, unfinalized items never confirmed, budget/timeline quotes, contradictions, High risks, blocking questions.
  - `test_2_short_vague_request`: Low readiness (<50) and vague term detection.
  - `test_3_contradictory_request`: Multiple contradictions & High risks.
  - `test_4_clear_budget_and_timeline_request`: Higher score than vague request + confirmed categories.
  - `test_evidence_validator_demotes_fabricated_quotes`: Demotes hallucinated requirement quotes & drops unverified contradictions.
  - `test_ai_provider_failure_falls_back_cleanly`: Missing Gemini key falls back cleanly to `demo_rules`.
  - `test_status_and_deliverable_ml_evaluation`: `/status` & `/deliverables/evaluate` ML confirmation vs. assumption flagging.
  - `test_background_problems_not_turned_into_deliverables`: Excludes background problem statements from deliverables.
- **Round 3 Features & Edge Cases**:
  - `test_project_type_detection_all_categories`: Website, Mobile App, Design, Other detection.
  - `test_project_type_checklists_and_contextual_questions`: Exact 10-item checklists & distinct questions for identical vague wording across types.
  - `test_manual_project_type_override_updates_checklist`: `/project-type/checklist` manual correction.
  - `test_client_reply_loop_bakery_acceptance`: `"Build a website for my bakery."` + `"The website should have five pages and must be completed by 20 January 2027."` -> `Number of pages` and `Deadline` move to Confirmed with reply quotes & score increase.
  - `test_client_reply_validation_and_repeated_reply`: Rejects empty reply (422) and handles sequential replies.
  - `test_recalculate_enforces_honesty_rule`: `/brief/recalculate` demotes tampered unquoted `confirmed` items back to `unclear`.
  - `test_contradictions_across_original_and_reply`: Detects contradictions spanning original request and client reply.
  - `test_long_valid_request_and_control_chars` & `test_5_empty_and_oversized_requests`: Empty (422), oversized >8000 (422), valid 7900-char + null byte (200).
  - `test_trust_report_audit_and_rejection_reasons`: Verifies verified vs. rejected claim records and reasons.
  - `test_trust_report_20_request_benchmark_endpoint`: Executes all 20 benchmark cases via `/trust-report/benchmark` and `/trust-report/samples`.

## Frontend Automated Tests (`vitest`) & Build

Run from `frontend/`:

```powershell
npm test
npm run build
```
