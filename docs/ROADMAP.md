# BriefReady AI — Product Roadmap

## Completed (Round 2 + Round 3 Final)

- Evidence-backed extraction pipeline (`demo_rules` with `scikit-learn` TF-IDF + optional Gemini / Claude)
- Verbatim Evidence Validator (no unquoted claims marked Confirmed)
- Scope Risk Radar & Prioritized Client Questions
- **Round 3 Commitment 1**: Client Reply Loop with preserved original text, reply evidence offsets, Before/After readiness, and Missing → Confirmed transitions
- **Round 3 Commitment 2**: Project-Type Detection & 10-item Checklists for Website, Mobile App, and Design with manual override & deterministic contradictions
- **Round 3 Commitment 3**: Trust Report audit panel + live 20-request pipeline benchmark
- Interactive Evidence Viewer scrolling, guarded requirement edits/moves, multi-stage loading feedback, `localStorage` refresh persistence, Markdown (`.md`) and PDF (`.pdf`) export

## Future Plans (Post-Hackathon)

- **Multi-language Client Requests**: Add localized vague-word lexicons and checklist extractors for non-English client briefs.
- **Email / Slack / Jira Intake Connectors**: Optional webhook ingestion for agencies wanting direct thread imports (intentionally excluded from hackathon scope).
- **Custom Agency Checklists**: Allow teams to customize checklist weights and default contract clauses per service line.
- **Live AI Benchmark Mode**: Optional benchmark toggle to compare local rules vs. Gemini/Claude side-by-side when an API key is provided.
