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

from app.evidence_validator import find_verbatim_span
from app.ml_matcher import evaluate_deliverable_with_ml
from app.rules_engine import (
    append_missing_category_gaps,
    detect_contradictions,
    detect_project_type,
    detect_vague_phrases,
    extract_requirements_by_rules,
)
from app.schemas import (
    AnalysisMode,
    ClientQuestionItem,
    ContradictionItem,
    DeliverableItem,
    EvaluateDeliverableResponse,
    ProjectType,
    RequirementItem,
    RiskRadarItem,
)

# Load .env from backend/ or repo root if present
load_dotenv(Path(__file__).resolve().parents[2] / ".env")
load_dotenv(Path(__file__).resolve().parents[1] / ".env")

SYSTEM_PROMPT = """You are BriefReady, a strict requirements analyst.
Extract project requirements from the client's raw request and return STRICT JSON only.

MANDATORY HONESTY RULES:
1. Never invent pages, features, sensors, budgets, timelines, or integrations not in the text.
2. Every "confirmed" item MUST copy an exact verbatim quote word-for-word from the request.
3. If wording is subjective, ambiguous, or unfinalized (e.g. "modern", "quickly", "not finalized"), set status to "unclear" with the verbatim quote.
4. For important unstated areas, set status to "missing" with quote: null.
5. Only report contradictions if BOTH conflicting statements exist verbatim in the request.

Return JSON with this exact shape:
{
  "project_type": "website" | "app" | "design" | "other",
  "items": [
    {
      "text": "concise requirement or gap description",
      "category": "project_objective|target_users|deliverables|functional_requirements|technical_requirements|budget|timeline|constraints|integrations|success_criteria",
      "status": "confirmed" | "unclear" | "missing",
      "quote": "exact verbatim substring from request or null",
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


def _strip_code_fences(raw: str) -> str:
    cleaned = raw.strip()
    fence_match = re.search(r"```(?:json)?\s*([\s\S]*?)```", cleaned)
    if fence_match:
        return fence_match.group(1).strip()
    return cleaned


def _parse_llm_payload(raw_text: str) -> tuple[ProjectType, list[RequirementItem], list[ContradictionItem]]:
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
) -> dict[str, Any]:
    """Extract requirements using configured LLM provider, or fall back to ML + rule-based demo mode."""
    provider, api_key, model = _resolve_provider(
        provider_override, api_key_override, model_override
    )
    notices: list[str] = []

    vague_phrases = detect_vague_phrases(request_text)
    rule_contradictions = detect_contradictions(request_text)

    if provider in ("demo", "mock", "rules"):
        items = append_missing_category_gaps(extract_requirements_by_rules(request_text))
        notices.append(
            "Demo Mode (ML & Rule-Based Extraction): Running locally with Python rules engine + scikit-learn TF-IDF matcher (no external AI key used)."
        )
        return {
            "analysis_mode": "demo_rules",
            "model_used": "scikit-learn-tfidf + rules-engine",
            "project_type": detect_project_type(request_text),
            "items": items,
            "contradictions": rule_contradictions,
            "vague_phrases": vague_phrases,
            "notices": notices,
        }

    # Try configured AI provider
    try:
        if not api_key:
            env_var = "ANTHROPIC_API_KEY" if provider == "claude" else "GEMINI_API_KEY"
            raise RuntimeError(f"{env_var} is not set")

        user_prompt = f"Client request:\n{request_text}"
        if provider == "claude":
            raw_json = _call_claude(SYSTEM_PROMPT, user_prompt, api_key, model)
        else:
            raw_json = _call_gemini(SYSTEM_PROMPT, user_prompt, api_key, model)

        project_type, llm_items, llm_contradictions = _parse_llm_payload(raw_json)
        merged_items = append_missing_category_gaps(llm_items)

        seen_titles = {c.title.lower() for c in llm_contradictions}
        all_contradictions = list(llm_contradictions)
        for rc in rule_contradictions:
            if rc.title.lower() not in seen_titles:
                all_contradictions.append(rc)

        mode: AnalysisMode = "ai"
        return {
            "analysis_mode": mode,
            "model_used": f"{provider}:{model}",
            "project_type": project_type,
            "items": merged_items,
            "contradictions": all_contradictions,
            "vague_phrases": vague_phrases,
            "notices": notices,
        }
    except Exception as exc:
        notices.append(
            f"AI extraction unavailable ({exc}); switched to transparent ML + Rule-Based Demo Mode."
        )
        items = append_missing_category_gaps(extract_requirements_by_rules(request_text))
        return {
            "analysis_mode": "demo_rules",
            "model_used": "scikit-learn-tfidf + rules-engine",
            "project_type": detect_project_type(request_text),
            "items": items,
            "contradictions": rule_contradictions,
            "vague_phrases": vague_phrases,
            "notices": notices,
        }


def evaluate_single_deliverable(
    request_text: str,
    label: str,
    deliverable_id: str | None = None,
    provider_override: str | None = None,
    api_key_override: str | None = None,
    model_override: str | None = None,
) -> EvaluateDeliverableResponse:
    """Verify a user-added or edited deliverable against the client request via LLM + ML matcher."""
    deliv_id = deliverable_id or f"deliv-custom-{abs(hash(label)) % 100000}"
    provider, api_key, model = _resolve_provider(
        provider_override, api_key_override, model_override
    )

    ml_match = evaluate_deliverable_with_ml(request_text, label)
    final_status = ml_match.status
    quote = ml_match.matched_quote
    start = ml_match.start
    end = ml_match.end
    confidence = max(ml_match.similarity, ml_match.token_overlap)
    reason = ml_match.reason
    clarifying_q: str | None = None
    analysis_mode: AnalysisMode = "demo_rules"
    model_used = "scikit-learn-tfidf"

    if provider in ("gemini", "claude") and api_key:
        try:
            prompt = (
                f"Client request:\n{request_text}\n\n"
                f"Proposed deliverable:\n{label}"
            )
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

            span = find_verbatim_span(request_text, ai_quote)
            if ai_status == "confirmed" and span is not None:
                final_status = "confirmed"
                start, end, quote = span
                confidence = max(confidence, 0.92)
                reason = ai_reason or "Confirmed by AI and verified word-for-word against client text."
            elif ai_status in ("confirmed", "needs_clarification") and span is not None:
                final_status = "needs_clarification"
                start, end, quote = span
                confidence = max(confidence, 0.65)
                reason = ai_reason or "Matched client wording, but clarification is needed."
            elif ai_status == "confirmed" and span is None:
                # Enforce Golden Honesty Rule: AI claimed confirmed without verbatim quote -> demote!
                final_status = "needs_clarification"
                quote, start, end = None, None, None
                reason = "AI could not provide an exact verbatim quote; marked as Needs Clarification."
            else:
                final_status = "assumed"
                quote, start, end = None, None, None
                reason = ai_reason or "Not found in original client request; marked as Assumption."

            analysis_mode = "ai"
            model_used = f"{provider}:{model}"
        except Exception:
            # Silently fall back to already-computed ML match
            pass

    deliverable = DeliverableItem(
        id=deliv_id,
        label=label.strip(),
        status=final_status,  # type: ignore[arg-type]
        source_quote=quote,
        start=start,
        end=end,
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
