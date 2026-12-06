"""FastAPI entrypoint for BriefReady."""

import os
from pathlib import Path

from dotenv import load_dotenv
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.analyzer import evaluate_single_deliverable, run_extraction
from app.evidence_validator import (
    verify_contradictions_evidence,
    verify_requirements_evidence,
)
from app.risk_engine import build_risk_radar
from app.schemas import (
    AnalyzeRequest,
    AnalyzeResponse,
    EngineStatusResponse,
    EvaluateDeliverableRequest,
    EvaluateDeliverableResponse,
)
from app.scoring import (
    build_client_questions,
    build_deliverables,
    build_final_brief,
    compute_readiness,
)

load_dotenv(Path(__file__).resolve().parents[2] / ".env")
load_dotenv(Path(__file__).resolve().parents[1] / ".env")

app = FastAPI(
    title="BriefReady API",
    description="Evidence-backed project brief analyzer with LLM + scikit-learn ML verification.",
    version="1.1.0",
)

raw_origins = os.getenv(
    "CORS_ORIGINS",
    "http://localhost:5173,http://127.0.0.1:5173",
)
allowed_origins = [o.strip() for o in raw_origins.split(",") if o.strip()]

app.add_middleware(
    CORSMiddleware,
    allow_origins=allowed_origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.get("/health")
def health_check() -> dict[str, bool]:
    """Simple health probe."""
    return {"ok": True}


@app.get("/status", response_model=EngineStatusResponse)
def engine_status() -> EngineStatusResponse:
    """Report active AI/ML configuration honestly to the frontend."""
    return EngineStatusResponse(
        ok=True,
        default_provider=os.getenv("LLM_PROVIDER", "demo").strip().lower(),
        ml_engine="scikit-learn TF-IDF + cosine similarity",
        gemini_configured=bool(os.getenv("GEMINI_API_KEY", "").strip()),
        claude_configured=bool(os.getenv("ANTHROPIC_API_KEY", "").strip()),
        gemini_model=os.getenv("GEMINI_MODEL", "gemini-2.5-flash"),
        claude_model=os.getenv("CLAUDE_MODEL", "claude-haiku-5-5"),
    )


@app.post("/analyze", response_model=AnalyzeResponse)
def analyze_brief(payload: AnalyzeRequest) -> AnalyzeResponse:
    """Analyze a raw client request through extraction, quote validation, risk radar, and scoring."""
    request_text = payload.request_text
    extracted = run_extraction(
        request_text,
        provider_override=payload.provider,
        api_key_override=payload.api_key,
        model_override=payload.model_name,
    )

    verified_items, validation_notices = verify_requirements_evidence(
        request_text, extracted["items"]
    )
    verified_contradictions = verify_contradictions_evidence(
        request_text, extracted["contradictions"]
    )
    vague_phrases = extracted["vague_phrases"]

    risks = build_risk_radar(verified_items, verified_contradictions, vague_phrases)
    questions = build_client_questions(
        verified_items, verified_contradictions, vague_phrases
    )
    deliverables = build_deliverables(verified_items)
    readiness = compute_readiness(
        verified_items, verified_contradictions, questions, risks
    )
    final_brief = build_final_brief(
        verified_items, questions, deliverables, extracted["project_type"]
    )

    notices = list(extracted["notices"]) + validation_notices

    return AnalyzeResponse(
        analysis_mode=extracted["analysis_mode"],
        model_used=extracted["model_used"],
        project_type=extracted["project_type"],
        readiness=readiness,
        items=verified_items,
        vague_phrases=vague_phrases,
        contradictions=verified_contradictions,
        questions=questions,
        risks=risks,
        deliverables=deliverables,
        final_brief=final_brief,
        notices=notices,
    )


@app.post("/deliverables/evaluate", response_model=EvaluateDeliverableResponse)
def evaluate_deliverable(payload: EvaluateDeliverableRequest) -> EvaluateDeliverableResponse:
    """Verify a user-added or edited deliverable against the original request via AI/ML."""
    return evaluate_single_deliverable(
        request_text=payload.request_text,
        label=payload.label,
        deliverable_id=payload.deliverable_id,
        provider_override=payload.provider,
        api_key_override=payload.api_key,
        model_override=payload.model_name,
    )
