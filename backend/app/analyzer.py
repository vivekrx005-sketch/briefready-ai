"""LLM + scikit-learn ML + rule-based extraction orchestrator.

Supports:
- LLM_PROVIDER=gemini (Google Gemini API, temp=0, JSON-only)
- LLM_PROVIDER=claude (Anthropic Messages API, temp=0, JSON-only)
- LLM_PROVIDER=demo (or mock): deterministic Python rules + scikit-learn TF-IDF matcher

Honesty rule: Never fake an AI connection. If an API key is missing or the
model call fails/times out, explicitly report the reason in `notices` and run
the transparent ML + rule-based extraction in `demo_rules` mode.
"""

import json
import os
import re
from pathlib import Path
from typing import Any

import httpx
from dotenv import load_dotenv

from app.evidence_validator import (
    build_trust_report,
    find_span_across_sources,
    verify_contradictions_with_audit,
    verify_requirements_with_audit,
)
from app.ml_matcher import evaluate_deliverable_with_ml
from app.risk_engine import build_risk_radar
from app.rules_engine import (
    append_missing_category_gaps,
    demote_conflicting_requirements,
    detect_contradictions,
    detect_project_type_detailed,
    detect_vague_phrases,
    evaluate_project_checklist,
    extract_explicit_corrections,
    extract_requirements_by_rules,
)
from app.schemas import (
    AnalysisMode,
    AnalyzeResponse,
    ChecklistItem,
    ClientQuestionItem,
    ClientReplyResponse,
    ContradictionItem,
    DeliverableItem,
    EvaluateDeliverableResponse,
    ProjectType,
    RecalculateResponse,
    ReplyRoundRecord,
    RequirementItem,
    RequirementTransition,
    ResolveConflictRequest,
    ResolveConflictResponse,
    RiskRadarItem,
    SupersededItem,
    VaguePhraseItem,
)
from app.scoring import (
    build_client_questions,
    build_deliverables,
    build_final_brief,
    compute_readiness,
)

# Load .env from backend/ or repo root if present
load_dotenv(Path(__file__).resolve().parents[2] / ".env")
load_dotenv(Path(__file__).resolve().parents[1] / ".env")

SYSTEM_PROMPT = """You are BriefReady, a strict requirements analyst.
Extract project requirements from the client's raw request (and optional client reply) and return STRICT JSON only.

MANDATORY HONESTY RULES:
1. Never invent pages, features, sensors, budgets, timelines, or integrations not in the text.
2. Every "confirmed" item MUST copy an exact verbatim quote word-for-word from the original request or client reply.
3. If wording is subjective, ambiguous, or unfinalized (e.g. "modern", "quickly", "not finalized"), set status to "unclear" with the verbatim quote.
4. For important unstated areas, set status to "missing" with quote: null.
5. Only report contradictions if BOTH conflicting statements exist verbatim in the provided text.

Return JSON with this exact shape:
{
  "project_type": "website" | "app" | "design" | "other",
  "items": [
    {
      "text": "concise requirement or gap description",
      "category": "project_objective|target_users|deliverables|functional_requirements|technical_requirements|budget|timeline|constraints|integrations|success_criteria",
      "status": "confirmed" | "unclear" | "missing",
      "quote": "exact verbatim substring from request or reply, or null",
      "question": "clarifying question if unclear/missing else null",
      "priority": "blocking" | "can_wait" | null,
      "why_it_matters": "why this matters before development or null",
      "suggested_default": "proposed assumption if missing/unclear else null"
    }
  ],
  "contradictions": [
    {
      "title": "short conflict title",
      "statement_a": "summary of side A",
      "quote_a": "exact verbatim quote A",
      "statement_b": "summary of side B",
      "quote_b": "exact verbatim quote B",
      "explanation": "why these conflict",
      "clarifying_question": "question to resolve conflict"
    }
  ]
}"""

DELIVERABLE_VERIFY_PROMPT = """You are BriefReady's deliverable evidence verifier.
Given a client request and a proposed deliverable item, determine whether the deliverable is:
- "confirmed": explicitly requested by the client, with a verbatim supporting quote from the request.
- "needs_clarification": partially implied or tied to vague/unfinalized wording, with a verbatim quote.
- "assumed": NOT requested in the client's text.

Return STRICT JSON only:
{
  "status": "confirmed" | "needs_clarification" | "assumed",
  "quote": "exact verbatim substring from client request or null",
  "reason": "short honest explanation",
  "clarifying_question": "question for the client if not confirmed, else null"
}"""


def _sanitize_error_message(exc: Exception) -> str:
    """Strip any URL query keys or secret-looking tokens before surfacing errors."""
    msg = str(exc)
    msg = re.sub(r"([?&](?:key|api_key|token)=)[^&\s'\"]+", r"\1[REDACTED]", msg, flags=re.IGNORECASE)
    msg = re.sub(r"\b(?:AIza[0-9A-Za-z_-]{10,}|sk-ant-[0-9A-Za-z_-]{10,}|sk-[0-9A-Za-z_-]{16,})\b", "[REDACTED]", msg)
    return msg


def _strip_code_fences(raw: str) -> str:
    cleaned = raw.strip()
    fence_match = re.search(r"```(?:json)?\s*([\s\S]*?)```", cleaned)
    if fence_match:
        return fence_match.group(1).strip()
    return cleaned


def _parse_llm_payload(
    raw_text: str,
) -> tuple[ProjectType, list[RequirementItem], list[ContradictionItem]]:
    data: dict[str, Any] = json.loads(_strip_code_fences(raw_text))
    ptype = data.get("project_type", "other")
    if ptype not in ("website", "app", "design", "other"):
        ptype = "other"

    items: list[RequirementItem] = []
    for idx, entry in enumerate(data.get("items", []), start=1):
        status = entry.get("status", "unclear")
        if status not in ("confirmed", "unclear", "missing"):
            status = "unclear"
        priority = entry.get("priority")
        if priority not in ("blocking", "can_wait", None):
            priority = "can_wait"
        items.append(
            RequirementItem(
                id=f"req-{idx}",
                text=str(entry.get("text", "")).strip() or "Unspecified requirement",
                category=str(entry.get("category", "functional_requirements")).strip(),
                status=status,
                quote=entry.get("quote"),
                question=entry.get("question"),
                priority=priority,
                why_it_matters=entry.get("why_it_matters"),
                suggested_default=entry.get("suggested_default"),
            )
        )

    contradictions: list[ContradictionItem] = []
    for idx, c in enumerate(data.get("contradictions", []), start=1):
        contradictions.append(
            ContradictionItem(
                id=f"contra-{idx}",
                title=str(c.get("title", "Potential requirement conflict")),
                statement_a=str(c.get("statement_a", "")),
                quote_a=str(c.get("quote_a", "")),
                statement_b=str(c.get("statement_b", "")),
                quote_b=str(c.get("quote_b", "")),
                explanation=str(c.get("explanation", "")),
                clarifying_question=str(c.get("clarifying_question", "")),
            )
        )

    return ptype, items, contradictions


def _call_gemini(system_prompt: str, user_prompt: str, api_key: str, model: str) -> str:
    url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"
    payload = {
        "systemInstruction": {"parts": [{"text": system_prompt}]},
        "contents": [{"role": "user", "parts": [{"text": user_prompt}]}],
        "generationConfig": {
            "temperature": 0.0,
            "responseMimeType": "application/json",
        },
    }
    with httpx.Client(timeout=20.0) as client:
        resp = client.post(url, params={"key": api_key}, json=payload)
        resp.raise_for_status()
        body = resp.json()
    return body["candidates"][0]["content"]["parts"][0]["text"]


def _call_claude(system_prompt: str, user_prompt: str, api_key: str, model: str) -> str:
    url = "https://api.anthropic.com/v1/messages"
    headers = {
        "x-api-key": api_key,
        "anthropic-version": "2023-06-01",
        "content-type": "application/json",
    }
    payload = {
        "model": model,
        "max_tokens": 2048,
        "temperature": 0.0,
        "system": system_prompt,
        "messages": [{"role": "user", "content": user_prompt}],
    }
    with httpx.Client(timeout=20.0) as client:
        resp = client.post(url, headers=headers, json=payload)
        resp.raise_for_status()
        body = resp.json()
    return body["content"][0]["text"]


def _resolve_provider(
    provider_override: str | None = None,
    api_key_override: str | None = None,
    model_override: str | None = None,
) -> tuple[str, str, str]:
    """Return (provider, api_key, model_name)."""
    env_provider = os.getenv("LLM_PROVIDER", "demo").strip().lower()
    chosen = (provider_override or "auto").strip().lower()

    if chosen == "auto":
        if api_key_override and api_key_override.strip():
            chosen = "gemini" if env_provider in ("auto", "demo", "mock", "rules") else env_provider
        else:
            chosen = env_provider

    if chosen == "claude":
        api_key = (api_key_override or os.getenv("ANTHROPIC_API_KEY", "")).strip()
        model = (model_override or os.getenv("CLAUDE_MODEL", "claude-haiku-5-5")).strip()
        return "claude", api_key, model

    if chosen == "gemini":
        api_key = (api_key_override or os.getenv("GEMINI_API_KEY", "")).strip()
        model = (model_override or os.getenv("GEMINI_MODEL", "gemini-2.5-flash")).strip()
        return "gemini", api_key, model

    return "demo", "", "scikit-learn-tfidf + rules-engine"


def run_extraction(
    request_text: str,
    provider_override: str | None = None,
    api_key_override: str | None = None,
    model_override: str | None = None,
    client_reply: str | None = None,
    project_type_override: ProjectType | None = None,
) -> dict[str, Any]:
    """Extract requirements using configured LLM provider, or fall back to ML + rule-based demo mode."""
    provider, api_key, model = _resolve_provider(
        provider_override, api_key_override, model_override
    )
    notices: list[str] = []

    detected_type, confidence, type_reason, _ = detect_project_type_detailed(request_text)
    if detected_type == "other" and client_reply:
        reply_type, reply_conf, reply_reason, _ = detect_project_type_detailed(client_reply)
        if reply_type != "other":
            detected_type, confidence, type_reason = reply_type, reply_conf, reply_reason

    effective_type: ProjectType = project_type_override or detected_type
    if project_type_override and project_type_override != detected_type:
        type_reason = (
            f"Manually set to {project_type_override} (auto-detected: {detected_type})."
        )

    vague_phrases = detect_vague_phrases(request_text, source="original")
    if client_reply and client_reply.strip():
        vague_phrases.extend(detect_vague_phrases(client_reply, source="reply"))

    superseded_items, superseded_quotes = extract_explicit_corrections(
        request_text, client_reply=client_reply
    )
    rule_contradictions = detect_contradictions(
        request_text,
        client_reply=client_reply,
        project_type=effective_type,
        superseded_quotes=superseded_quotes,
    )

    if provider in ("demo", "mock", "rules"):
        extracted_items = extract_requirements_by_rules(
            request_text,
            client_reply=client_reply,
            contradictions=rule_contradictions,
            superseded_quotes=superseded_quotes,
        )
        items = append_missing_category_gaps(extracted_items, project_type=effective_type)
        notices.append(
            "Demo Mode (ML & Rule-Based Extraction): Running locally with Python rules engine + scikit-learn TF-IDF matcher (no external AI key used)."
        )
        return {
            "analysis_mode": "demo_rules",
            "model_used": "scikit-learn-tfidf + rules-engine",
            "project_type": effective_type,
            "detected_project_type": detected_type,
            "project_type_confidence": confidence,
            "project_type_reason": type_reason,
            "items": items,
            "contradictions": rule_contradictions,
            "superseded_items": superseded_items,
            "superseded_quotes": superseded_quotes,
            "vague_phrases": vague_phrases,
            "notices": notices,
        }

    # Try configured AI provider
    try:
        if not api_key:
            env_var = "ANTHROPIC_API_KEY" if provider == "claude" else "GEMINI_API_KEY"
            raise RuntimeError(f"{env_var} is not set")

        user_prompt = f"Original client request:\n{request_text}"
        if client_reply and client_reply.strip():
            user_prompt += f"\n\nClient reply to clarifying questions:\n{client_reply}"

        if provider == "claude":
            raw_json = _call_claude(SYSTEM_PROMPT, user_prompt, api_key, model)
        else:
            raw_json = _call_gemini(SYSTEM_PROMPT, user_prompt, api_key, model)

        llm_ptype, llm_items, llm_contradictions = _parse_llm_payload(raw_json)
        final_detected = llm_ptype if llm_ptype != "other" else detected_type
        final_effective = project_type_override or final_detected
        merged_items = append_missing_category_gaps(
            llm_items, project_type=final_effective
        )

        seen_titles = {c.title.lower() for c in llm_contradictions}
        all_contradictions = list(llm_contradictions)
        for rc in rule_contradictions:
            if rc.title.lower() not in seen_titles:
                all_contradictions.append(rc)

        merged_items = demote_conflicting_requirements(merged_items, all_contradictions)

        mode: AnalysisMode = "ai"
        return {
            "analysis_mode": mode,
            "model_used": f"{provider}:{model}",
            "project_type": final_effective,
            "detected_project_type": final_detected,
            "project_type_confidence": confidence,
            "project_type_reason": (
                f"Manually set to {project_type_override} (AI detected: {final_detected})."
                if project_type_override and project_type_override != final_detected
                else type_reason
            ),
            "items": merged_items,
            "contradictions": all_contradictions,
            "superseded_items": superseded_items,
            "superseded_quotes": superseded_quotes,
            "vague_phrases": vague_phrases,
            "notices": notices,
        }
    except Exception as exc:
        notices.append(
            f"AI extraction unavailable ({_sanitize_error_message(exc)}); switched to transparent ML + Rule-Based Demo Mode."
        )
        extracted_items = extract_requirements_by_rules(
            request_text,
            client_reply=client_reply,
            contradictions=rule_contradictions,
            superseded_quotes=superseded_quotes,
        )
        items = append_missing_category_gaps(extracted_items, project_type=effective_type)
        return {
            "analysis_mode": "demo_rules",
            "model_used": "scikit-learn-tfidf + rules-engine",
            "project_type": effective_type,
            "detected_project_type": detected_type,
            "project_type_confidence": confidence,
            "project_type_reason": type_reason,
            "items": items,
            "contradictions": rule_contradictions,
            "superseded_items": superseded_items,
            "superseded_quotes": superseded_quotes,
            "vague_phrases": vague_phrases,
            "notices": notices,
        }


def build_complete_analysis(
    request_text: str,
    client_reply: str | None = None,
    provider_override: str | None = None,
    api_key_override: str | None = None,
    model_override: str | None = None,
    project_type_override: ProjectType | None = None,
) -> AnalyzeResponse:
    """Run the full BriefReady extraction, evidence validation, checklist, risk, and scoring pipeline."""
    extracted = run_extraction(
        request_text,
        provider_override=provider_override,
        api_key_override=api_key_override,
        model_override=model_override,
        client_reply=client_reply,
        project_type_override=project_type_override,
    )

    superseded_items: list[SupersededItem] = extracted.get("superseded_items", [])
    superseded_quotes: set[str] = extracted.get("superseded_quotes", set())

    verified_items, validation_notices, (verified_claims, rejected_claims) = (
        verify_requirements_with_audit(
            request_text,
            extracted["items"],
            client_reply=client_reply,
            superseded_quotes=superseded_quotes,
            superseded_items=superseded_items,
        )
    )
    verified_contradictions, rejected_contras = verify_contradictions_with_audit(
        request_text, extracted["contradictions"], client_reply=client_reply
    )
    rejected_claims.extend(rejected_contras)

    vague_phrases: list[VaguePhraseItem] = extracted["vague_phrases"]
    project_type: ProjectType = extracted["project_type"]

    checklist: list[ChecklistItem] = evaluate_project_checklist(
        request_text,
        project_type=project_type,
        items=verified_items,
        client_reply=client_reply,
        contradictions=verified_contradictions,
        superseded_quotes=superseded_quotes,
    )

    risks = build_risk_radar(verified_items, verified_contradictions, vague_phrases)
    questions = build_client_questions(
        verified_items, verified_contradictions, vague_phrases, checklist=checklist
    )
    deliverables = build_deliverables(verified_items)
    readiness = compute_readiness(
        verified_items,
        verified_contradictions,
        questions,
        risks,
        checklist=checklist,
    )
    final_brief = build_final_brief(
        verified_items, questions, deliverables, project_type
    )
    active_contradictions = [
        c for c in verified_contradictions if getattr(c, "status", "conflict_detected") != "resolved"
    ]
    trust_report = build_trust_report(
        verified_claims,
        rejected_claims,
        contradictions_count=len(active_contradictions),
        superseded_items=superseded_items,
    )

    notices = list(extracted["notices"]) + validation_notices

    return AnalyzeResponse(
        analysis_mode=extracted["analysis_mode"],
        model_used=extracted["model_used"],
        project_type=project_type,
        detected_project_type=extracted["detected_project_type"],
        project_type_confidence=extracted["project_type_confidence"],
        project_type_reason=extracted["project_type_reason"],
        readiness=readiness,
        items=verified_items,
        checklist=checklist,
        vague_phrases=vague_phrases,
        contradictions=verified_contradictions,
        superseded_items=superseded_items,
        questions=questions,
        risks=risks,
        deliverables=deliverables,
        final_brief=final_brief,
        trust_report=trust_report,
        notices=notices,
    )


def process_client_reply(
    original_request: str,
    client_reply: str,
    previous_readiness_score: int | None = None,
    project_type_override: ProjectType | None = None,
    provider_override: str | None = None,
    api_key_override: str | None = None,
    model_override: str | None = None,
    previous_reply: str | None = None,
    reply_history: list[ReplyRoundRecord] | None = None,
) -> ClientReplyResponse:
    """Re-analyze original_request together with client_reply and compute exact transitions."""
    history = list(reply_history or [])
    if not history:
        if previous_reply and previous_reply.strip():
            for idx, chunk in enumerate(
                [p.strip() for p in re.split(r"\n\s*\n", previous_reply) if p.strip()],
                start=1,
            ):
                history.append(
                    ReplyRoundRecord(reply_id=f"reply-{idx}", round_number=idx, text=chunk)
                )
        latest_chunk = client_reply.strip()
        if previous_reply and previous_reply.strip() and latest_chunk.startswith(previous_reply.strip()):
            delta_chunk = latest_chunk[len(previous_reply.strip()) :].strip()
            if delta_chunk:
                history.append(
                    ReplyRoundRecord(
                        reply_id=f"reply-{len(history) + 1}",
                        round_number=len(history) + 1,
                        text=delta_chunk,
                    )
                )
        elif not history or history[-1].text.strip() != latest_chunk:
            history.append(
                ReplyRoundRecord(
                    reply_id=f"reply-{len(history) + 1}",
                    round_number=len(history) + 1,
                    text=latest_chunk,
                )
            )
    else:
        latest_chunk = client_reply.strip()
        if previous_reply and previous_reply.strip() and latest_chunk.startswith(previous_reply.strip()):
            delta_chunk = latest_chunk[len(previous_reply.strip()) :].strip()
            if delta_chunk and (not history or history[-1].text.strip() != delta_chunk):
                history.append(
                    ReplyRoundRecord(
                        reply_id=f"reply-{len(history) + 1}",
                        round_number=len(history) + 1,
                        text=delta_chunk,
                    )
                )

    baseline = build_complete_analysis(
        original_request,
        client_reply=previous_reply,
        provider_override=provider_override,
        api_key_override=api_key_override,
        model_override=model_override,
        project_type_override=project_type_override,
    )

    updated = build_complete_analysis(
        original_request,
        client_reply=client_reply,
        provider_override=provider_override,
        api_key_override=api_key_override,
        model_override=model_override,
        project_type_override=project_type_override or baseline.project_type,
    )

    latest_reply_id = history[-1].reply_id if history else "reply-1"
    prev_reply_len = len(previous_reply.strip()) if previous_reply and previous_reply.strip() else 0
    attributed_items: list[RequirementItem] = []
    for item in updated.items:
        if item.source == "reply" and item.start is not None:
            rid = (
                latest_reply_id
                if item.start >= prev_reply_len
                else (history[0].reply_id if history else "reply-1")
            )
            attributed_items.append(item.model_copy(update={"reply_id": rid}))
        else:
            attributed_items.append(item)
    updated = updated.model_copy(update={"items": attributed_items, "reply_history": history})

    before_score = (
        previous_readiness_score
        if previous_readiness_score is not None and not previous_reply
        else baseline.readiness.score
    )
    after_score = updated.readiness.score
    score_delta = after_score - before_score

    confirmed_before = baseline.readiness.confirmed_count
    confirmed_after = updated.readiness.confirmed_count
    before_risks_count = len(baseline.risks)
    after_risks_count = len(updated.risks)
    resolved_risks_count = max(0, before_risks_count - after_risks_count)

    moved_to_confirmed: list[RequirementTransition] = []
    matched_quotes: set[str] = set()

    base_confirmed_keys = {
        (i.category, i.text.lower()) for i in baseline.items if i.status == "confirmed"
    }
    base_confirmed_quotes = {
        (i.quote or "").strip().lower() for i in baseline.items if i.status == "confirmed" and i.quote
    }
    base_status_by_cat: dict[str, str] = {}
    for i in baseline.items:
        if i.category not in base_status_by_cat:
            base_status_by_cat[i.category] = i.status

    base_chk_by_key = {c.key: c for c in baseline.checklist}
    base_confirmed_cats = {
        i.category for i in baseline.items if i.status == "confirmed" and i.polarity != "excluded"
    }
    superseded_cats = {s.category for s in updated.superseded_items}
    newly_confirmed_items = [
        i
        for i in updated.items
        if i.status == "confirmed"
        and (i.category, i.text.lower()) not in base_confirmed_keys
        and (
            i.polarity == "excluded"
            or (
                (i.quote or "").strip().lower() not in base_confirmed_quotes
                and not (i.category in superseded_cats and i.category in base_confirmed_cats)
            )
        )
    ]

    for item in newly_confirmed_items:
        item_quote_norm = (item.quote or "").strip().lower()
        from_st = base_status_by_cat.get(item.category, "missing")
        if from_st not in ("missing", "unclear"):
            from_st = "missing"

        matched_chk = next(
            (
                chk
                for chk in updated.checklist
                if chk.status == "confirmed"
                and (base_chk_by_key.get(chk.key) is None or base_chk_by_key[chk.key].status != "confirmed")
                and chk.quote
                and item_quote_norm
                and (chk.quote.strip().lower() in item_quote_norm or item_quote_norm in chk.quote.strip().lower())
                and chk.quote.strip().lower() not in matched_quotes
            ),
            None,
        )

        if matched_chk and matched_chk.quote and item.polarity != "excluded":
            matched_quotes.add(matched_chk.quote.strip().lower())
            prev_chk = base_chk_by_key.get(matched_chk.key)
            chk_from = prev_chk.status if prev_chk and prev_chk.status in ("missing", "unclear") else from_st
            moved_to_confirmed.append(
                RequirementTransition(
                    label=matched_chk.label,
                    category=matched_chk.key,
                    from_status=chk_from,  # type: ignore[arg-type]
                    to_status="confirmed",
                    quote=matched_chk.quote,
                    source=matched_chk.source,
                    start=matched_chk.start,
                    end=matched_chk.end,
                )
            )
        else:
            if item_quote_norm:
                matched_quotes.add(item_quote_norm)
            moved_to_confirmed.append(
                RequirementTransition(
                    label=item.text,
                    category=item.category,
                    from_status=from_st,  # type: ignore[arg-type]
                    to_status="confirmed",
                    quote=item.quote,
                    source=item.source,
                    start=item.start,
                    end=item.end,
                )
            )

    still_missing = [i for i in updated.items if i.status == "missing"]
    still_unclear = [i for i in updated.items if i.status == "unclear"]

    base_item_sigs = {(i.category, i.text.lower()) for i in baseline.items}
    newly_introduced = [
        i for i in updated.items if i.status != "missing" and (i.category, i.text.lower()) not in base_item_sigs
    ]

    updated_q_set = {q.question.strip().lower() for q in updated.questions}
    resolved_questions = [
        q.question for q in baseline.questions if q.question.strip().lower() not in updated_q_set
    ]

    updated_r_set = {(r.title.strip().lower(), r.evidence_or_gap.strip().lower()) for r in updated.risks}
    resolved_risks = [
        r.title
        for r in baseline.risks
        if (r.title.strip().lower(), r.evidence_or_gap.strip().lower()) not in updated_r_set
    ]

    base_contra_titles = {c.title.lower() for c in baseline.contradictions}
    new_contradictions = [
        c for c in updated.contradictions if c.title.lower() not in base_contra_titles
    ]
    superseded_requirements = list(updated.superseded_items)

    if moved_to_confirmed:
        moved_names = ", ".join(t.label for t in moved_to_confirmed[:4])
        extra = f" (+{len(moved_to_confirmed) - 4} more)" if len(moved_to_confirmed) > 4 else ""
        parts = [
            f"{len(moved_to_confirmed)} requirement(s) moved to Confirmed from verified reply evidence "
            f"(Confirmed: {confirmed_before} → {confirmed_after}): {moved_names}{extra}.",
            f"Readiness changed from {before_score}% to {after_score}% ({'+' if score_delta >= 0 else ''}{score_delta}%).",
        ]
        if superseded_requirements:
            parts.append(f"Superseded {len(superseded_requirements)} prior statement(s) via explicit correction.")
        if resolved_questions:
            parts.append(f"Resolved {len(resolved_questions)} question(s).")
        if new_contradictions:
            parts.append(f"Warning: {len(new_contradictions)} conflict(s) detected and held for clarification.")
        change_summary = " ".join(parts)
    elif superseded_requirements:
        change_summary = (
            f"Applied {len(superseded_requirements)} explicit correction(s) "
            f"(Superseded prior value; Readiness: {before_score}% → {after_score}%)."
        )
    elif new_contradictions:
        change_summary = (
            f"CONFLICT DETECTED in client reply ({len(new_contradictions)} conflict(s): "
            f"{new_contradictions[0].title}). Both answers preserved and marked for clarification "
            f"(Confirmed: {confirmed_before} → {confirmed_after}, Readiness: {before_score}% → {after_score}%)."
        )
    else:
        change_summary = (
            f"No requirements moved to Confirmed from this reply. "
            f"Readiness is {after_score}% ({len(still_missing)} missing, {len(still_unclear)} unclear)."
        )

    notices = list(updated.notices)
    if new_contradictions:
        notices.append(
            f"Alert: Client reply introduced {len(new_contradictions)} new conflict(s) requiring clarification."
        )

    return ClientReplyResponse(
        original_request=original_request,
        client_reply=client_reply,
        reply_history=history,
        analysis=updated,
        before_score=before_score,
        after_score=after_score,
        score_delta=score_delta,
        confirmed_before=confirmed_before,
        confirmed_after=confirmed_after,
        before_risks_count=before_risks_count,
        after_risks_count=after_risks_count,
        resolved_risks_count=resolved_risks_count,
        moved_to_confirmed=moved_to_confirmed,
        newly_introduced=newly_introduced,
        resolved_questions=resolved_questions,
        resolved_risks=resolved_risks,
        superseded_requirements=superseded_requirements,
        still_missing=still_missing,
        still_unclear=still_unclear,
        new_contradictions=new_contradictions,
        change_summary=change_summary,
        notices=notices,
    )


def recalculate_brief_state(
    original_request: str,
    project_type: ProjectType,
    items: list[RequirementItem],
    contradictions: list[ContradictionItem],
    vague_phrases: list[VaguePhraseItem],
    client_reply: str | None = None,
) -> RecalculateResponse:
    """Re-verify edited/moved items against source evidence and recompute all downstream metrics."""
    superseded_items, superseded_quotes = extract_explicit_corrections(
        original_request, client_reply=client_reply
    )
    verified_items, validation_notices, (verified_claims, rejected_claims) = (
        verify_requirements_with_audit(
            original_request,
            items,
            client_reply=client_reply,
            superseded_quotes=superseded_quotes,
            superseded_items=superseded_items,
        )
    )
    verified_contradictions, rejected_contras = verify_contradictions_with_audit(
        original_request, contradictions, client_reply=client_reply
    )
    rejected_claims.extend(rejected_contras)

    checklist = evaluate_project_checklist(
        original_request,
        project_type=project_type,
        items=verified_items,
        client_reply=client_reply,
        contradictions=verified_contradictions,
        superseded_quotes=superseded_quotes,
    )
    risks = build_risk_radar(verified_items, verified_contradictions, vague_phrases)
    questions = build_client_questions(
        verified_items, verified_contradictions, vague_phrases, checklist=checklist
    )
    deliverables = build_deliverables(verified_items)
    readiness = compute_readiness(
        verified_items,
        verified_contradictions,
        questions,
        risks,
        checklist=checklist,
    )
    final_brief = build_final_brief(
        verified_items, questions, deliverables, project_type
    )
    active_contradictions = [
        c for c in verified_contradictions if getattr(c, "status", "conflict_detected") != "resolved"
    ]
    trust_report = build_trust_report(
        verified_claims,
        rejected_claims,
        contradictions_count=len(active_contradictions),
        superseded_items=superseded_items,
    )

    return RecalculateResponse(
        items=verified_items,
        checklist=checklist,
        contradictions=verified_contradictions,
        superseded_items=superseded_items,
        questions=questions,
        risks=risks,
        deliverables=deliverables,
        readiness=readiness,
        final_brief=final_brief,
        trust_report=trust_report,
        notices=validation_notices,
    )


def resolve_brief_conflict(payload: ResolveConflictRequest) -> ResolveConflictResponse:
    """Explicitly resolve a conflicting requirement using the chosen verified quote and recompute all metrics."""
    target = next((c for c in payload.contradictions if c.id == payload.conflict_id), None)
    if target is None:
        raise ValueError(f"Conflict '{payload.conflict_id}' was not found.")

    chosen_quote = target.quote_a if payload.chosen_side == "previous" else target.quote_b
    chosen_source = target.source_a if payload.chosen_side == "previous" else target.source_b
    rejected_quote = target.quote_b if payload.chosen_side == "previous" else target.quote_a
    rejected_source = target.source_b if payload.chosen_side == "previous" else target.source_a

    chosen_span = find_span_across_sources(
        payload.original_request,
        chosen_quote,
        client_reply=payload.client_reply,
        preferred_source=chosen_source,
    )
    if chosen_span is None:
        raise ValueError("Chosen conflict option could not be verified verbatim against source text.")

    start, end, verified_quote, verified_src = chosen_span
    chosen_q_l = verified_quote.strip().lower()
    rejected_q_l = rejected_quote.strip().lower()

    updated_contradictions: list[ContradictionItem] = []
    for c in payload.contradictions:
        if c.id == payload.conflict_id:
            updated_contradictions.append(
                c.model_copy(
                    update={
                        "status": "resolved",
                        "resolved_choice": payload.chosen_side,
                        "resolved_value": verified_quote,
                    }
                )
            )
        else:
            updated_contradictions.append(c)

    next_items: list[RequirementItem] = []
    promoted_chosen = False

    for item in payload.items:
        item_q_l = (item.quote or "").strip().lower()
        item_src = item.source or "original"
        matches_rejected = bool(
            item_q_l
            and item_src == rejected_source
            and (rejected_q_l in item_q_l or item_q_l in rejected_q_l)
        )
        matches_chosen = bool(
            item_q_l
            and item_src == verified_src
            and (chosen_q_l in item_q_l or item_q_l in chosen_q_l)
        )

        if matches_rejected and not matches_chosen:
            # Drop the superseded conflicting item so only the resolved confirmation remains
            continue

        if matches_chosen and not promoted_chosen:
            promoted_chosen = True
            next_items.append(
                item.model_copy(
                    update={
                        "status": "confirmed",
                        "conflict_status": "resolved",
                        "conflict_id": None,
                        "quote": verified_quote,
                        "start": start,
                        "end": end,
                        "source": verified_src,
                        "question": None,
                        "priority": None,
                        "why_it_matters": f'Conflict resolved by client choice ("{verified_quote}").',
                    }
                )
            )
        elif item.conflict_id == payload.conflict_id:
            continue
        else:
            next_items.append(item)

    if not promoted_chosen:
        category = target.category or "constraints"
        label_text = (
            f"Target delivery deadline: {verified_quote}"
            if category == "timeline"
            else f"Deliverable scope size: {verified_quote}"
            if category == "deliverables"
            else f"Resolved requirement: {verified_quote}"
        )
        next_items.insert(
            0,
            RequirementItem(
                id=f"req-resolved-{payload.conflict_id}",
                text=label_text,
                category=category,
                status="confirmed",
                conflict_status="resolved",
                conflict_id=None,
                quote=verified_quote,
                start=start,
                end=end,
                source=verified_src,
                why_it_matters=f'Explicitly confirmed ({payload.chosen_side} option).',
            ),
        )

    # Ensure any other remaining unresolved conflicts stay marked conflict_detected
    next_items = demote_conflicting_requirements(next_items, updated_contradictions)

    recalculated = recalculate_brief_state(
        original_request=payload.original_request,
        client_reply=payload.client_reply,
        project_type=payload.project_type,
        items=next_items,
        contradictions=updated_contradictions,
        vague_phrases=payload.vague_phrases,
    )

    notices = list(recalculated.notices) + [
        f'Resolved "{target.title}" -> Confirmed "{verified_quote}" ({payload.chosen_side} answer).'
    ]

    return ResolveConflictResponse(
        resolved_conflict_id=payload.conflict_id,
        chosen_side=payload.chosen_side,
        chosen_answer=verified_quote,
        items=recalculated.items,
        checklist=recalculated.checklist,
        contradictions=updated_contradictions,
        questions=recalculated.questions,
        risks=recalculated.risks,
        deliverables=recalculated.deliverables,
        readiness=recalculated.readiness,
        final_brief=recalculated.final_brief,
        trust_report=recalculated.trust_report,
        notices=notices,
    )


def evaluate_single_deliverable(
    request_text: str,
    label: str,
    deliverable_id: str | None = None,
    provider_override: str | None = None,
    api_key_override: str | None = None,
    model_override: str | None = None,
    client_reply: str | None = None,
) -> EvaluateDeliverableResponse:
    """Verify a user-added or edited deliverable against original request (and optional reply) via LLM + ML matcher."""
    deliv_id = deliverable_id or f"deliv-custom-{abs(hash(label)) % 100000}"
    provider, api_key, model = _resolve_provider(
        provider_override, api_key_override, model_override
    )

    ml_match = evaluate_deliverable_with_ml(request_text, label)
    final_status = ml_match.status
    quote = ml_match.matched_quote
    start = ml_match.start
    end = ml_match.end
    source: str | None = "original" if quote else None
    confidence = max(ml_match.similarity, ml_match.token_overlap)
    reason = ml_match.reason

    # If not confirmed in original request, also check client_reply via ML matcher
    if final_status != "confirmed" and client_reply and client_reply.strip():
        reply_match = evaluate_deliverable_with_ml(client_reply, label)
        reply_conf = max(reply_match.similarity, reply_match.token_overlap)
        if reply_match.status == "confirmed" or (
            final_status == "assumed" and reply_match.status == "needs_clarification"
        ):
            final_status = reply_match.status
            quote = reply_match.matched_quote
            start = reply_match.start
            end = reply_match.end
            source = "reply" if quote else None
            confidence = reply_conf
            reason = f"(Matched in client reply) {reply_match.reason}"

    clarifying_q: str | None = None
    analysis_mode: AnalysisMode = "demo_rules"
    model_used = "scikit-learn-tfidf"

    if provider in ("gemini", "claude") and api_key:
        try:
            prompt = f"Client request:\n{request_text}"
            if client_reply and client_reply.strip():
                prompt += f"\n\nClient reply:\n{client_reply}"
            prompt += f"\n\nProposed deliverable:\n{label}"

            raw = (
                _call_claude(DELIVERABLE_VERIFY_PROMPT, prompt, api_key, model)
                if provider == "claude"
                else _call_gemini(DELIVERABLE_VERIFY_PROMPT, prompt, api_key, model)
            )
            parsed = json.loads(_strip_code_fences(raw))
            ai_status = parsed.get("status", "assumed")
            ai_quote = parsed.get("quote")
            ai_reason = str(parsed.get("reason", "")).strip()
            clarifying_q = parsed.get("clarifying_question")

            span = find_span_across_sources(
                request_text, ai_quote, client_reply=client_reply
            )
            if ai_status == "confirmed" and span is not None:
                final_status = "confirmed"
                start, end, quote, source = span
                confidence = max(confidence, 0.92)
                reason = ai_reason or "Confirmed by AI and verified word-for-word against client text."
            elif ai_status in ("confirmed", "needs_clarification") and span is not None:
                final_status = "needs_clarification"
                start, end, quote, source = span
                confidence = max(confidence, 0.65)
                reason = ai_reason or "Matched client wording, but clarification is needed."
            elif ai_status == "confirmed" and span is None:
                final_status = "needs_clarification"
                quote, start, end, source = None, None, None, None
                reason = "AI could not provide an exact verbatim quote; marked as Needs Clarification."
            else:
                final_status = "assumed"
                quote, start, end, source = None, None, None, None
                reason = ai_reason or "Not found in original client request; marked as Assumption."

            analysis_mode = "ai"
            model_used = f"{provider}:{model}"
        except Exception:
            pass

    deliverable = DeliverableItem(
        id=deliv_id,
        label=label.strip(),
        status=final_status,  # type: ignore[arg-type]
        source_quote=quote,
        start=start,
        end=end,
        source=source,  # type: ignore[arg-type]
        confidence=round(confidence, 2),
        verification_note=reason,
    )

    suggested_question: ClientQuestionItem | None = None
    suggested_risk: RiskRadarItem | None = None
    assumption_note: str | None = None

    if final_status == "assumed":
        q_text = clarifying_q or f'Is "{label.strip()}" required in scope, as it was not stated in the original request?'
        suggested_question = ClientQuestionItem(
            id=f"q-{deliv_id}",
            question=q_text,
            priority="blocking",
            category="deliverables",
            why_it_matters="Deliverables not stated by the client represent unapproved scope assumptions.",
            suggested_default=f'Include "{label.strip()}" only after written client confirmation.',
        )
        suggested_risk = RiskRadarItem(
            id=f"risk-{deliv_id}",
            title=f'Unconfirmed deliverable added: "{label.strip()}"',
            evidence_or_gap="Not mentioned in original client request (ML similarity below threshold).",
            impact="Building unrequested deliverables consumes budget and timeline without client sign-off.",
            risk_level="Medium",
            recommended_action=q_text,
            source_quote=None,
            start=None,
            end=None,
            source=None,
        )
        assumption_note = f'Assumption (not confirmed): "{label.strip()}" added by scoping team.'
    elif final_status == "needs_clarification":
        q_text = clarifying_q or f'Please clarify exact acceptance criteria for deliverable "{label.strip()}".'
        suggested_question = ClientQuestionItem(
            id=f"q-{deliv_id}",
            question=q_text,
            priority="can_wait",
            category="deliverables",
            why_it_matters=reason,
            suggested_default=None,
        )

    return EvaluateDeliverableResponse(
        deliverable=deliverable,
        analysis_mode=analysis_mode,
        model_used=model_used,
        suggested_question=suggested_question,
        suggested_risk=suggested_risk,
        assumption_note=assumption_note,
    )
