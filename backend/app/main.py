"""FastAPI entrypoint for BriefReady."""

import os
from pathlib import Path

from dotenv import load_dotenv
from fastapi import APIRouter, FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware

from app.analyzer import (
    build_complete_analysis,
    evaluate_single_deliverable,
    process_client_reply,
    recalculate_brief_state,
    resolve_brief_conflict,
)
from app.rules_engine import detect_project_type_detailed
from app.schemas import (
    AnalyzeRequest,
    AnalyzeResponse,
    ChecklistRequest,
    ClientReplyRequest,
    ClientReplyResponse,
    EngineStatusResponse,
    EvaluateDeliverableRequest,
    EvaluateDeliverableResponse,
    ProjectTypeDetectRequest,
    ProjectTypeDetectResponse,
    RecalculateRequest,
    RecalculateResponse,
    ResolveConflictRequest,
    ResolveConflictResponse,
    TrustBenchmarkResponse,
)
from app.trust_benchmark import BENCHMARK_CASES, run_trust_benchmark

load_dotenv(Path(__file__).resolve().parents[2] / ".env")
load_dotenv(Path(__file__).resolve().parents[1] / ".env")

app = FastAPI(
    title="BriefReady API",
    description="Evidence-backed project brief analyzer with client reply loop, project-type checklists, and Trust Report verification.",
    version="2.0.0",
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

router = APIRouter()


@router.get("/health")
def health_check() -> dict[str, bool]:
    """Simple health probe."""
    return {"ok": True}


@router.get("/status", response_model=EngineStatusResponse)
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


@router.post("/analyze", response_model=AnalyzeResponse)
def analyze_brief(payload: AnalyzeRequest) -> AnalyzeResponse:
    """Analyze a raw client request through extraction, quote validation, checklist, risk radar, and scoring."""
    return build_complete_analysis(
        payload.request_text,
        provider_override=payload.provider,
        api_key_override=payload.api_key,
        model_override=payload.model_name,
        project_type_override=payload.project_type_override,
    )


@router.post("/analyze/reply", response_model=ClientReplyResponse)
def analyze_client_reply(payload: ClientReplyRequest) -> ClientReplyResponse:
    """Re-analyze original request together with client reply and report Missing/Unclear -> Confirmed transitions."""
    return process_client_reply(
        original_request=payload.original_request,
        client_reply=payload.client_reply,
        previous_reply=payload.previous_reply,
        reply_history=payload.reply_history,
        previous_readiness_score=payload.previous_readiness_score,
        project_type_override=payload.project_type_override,
        provider_override=payload.provider,
        api_key_override=payload.api_key,
        model_override=payload.model_name,
    )


@router.post("/project-type/detect", response_model=ProjectTypeDetectResponse)
def detect_project_type_endpoint(payload: ProjectTypeDetectRequest) -> ProjectTypeDetectResponse:
    """Detect whether a request is a website, mobile app, design, or other project."""
    ptype, confidence, reason, signals = detect_project_type_detailed(payload.request_text)
    return ProjectTypeDetectResponse(
        project_type=ptype,
        confidence=confidence,
        reason=reason,
        matched_signals=signals,
    )


@router.post("/project-type/checklist", response_model=AnalyzeResponse)
def generate_project_type_checklist(payload: ChecklistRequest) -> AnalyzeResponse:
    """Regenerate analysis, checklist, contradictions, and questions for a chosen project type."""
    return build_complete_analysis(
        payload.request_text,
        client_reply=payload.client_reply,
        provider_override=payload.provider,
        api_key_override=payload.api_key,
        model_override=payload.model_name,
        project_type_override=payload.project_type,
    )


@router.post("/brief/recalculate", response_model=RecalculateResponse)
def recalculate_brief(payload: RecalculateRequest) -> RecalculateResponse:
    """Re-verify edited/moved requirement items and recompute readiness, questions, risks, and brief."""
    return recalculate_brief_state(
        original_request=payload.original_request,
        client_reply=payload.client_reply,
        project_type=payload.project_type,
        items=payload.items,
        contradictions=payload.contradictions,
        vague_phrases=payload.vague_phrases,
    )


@router.post("/brief/resolve-conflict", response_model=ResolveConflictResponse)
def resolve_conflict_endpoint(payload: ResolveConflictRequest) -> ResolveConflictResponse:
    """Resolve a detected requirement conflict explicitly and promote the chosen answer to Confirmed."""
    try:
        return resolve_brief_conflict(payload)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post("/deliverables/evaluate", response_model=EvaluateDeliverableResponse)
def evaluate_deliverable(payload: EvaluateDeliverableRequest) -> EvaluateDeliverableResponse:
    """Verify a user-added or edited deliverable against the original request (and reply) via AI/ML."""
    return evaluate_single_deliverable(
        request_text=payload.request_text,
        client_reply=payload.client_reply,
        label=payload.label,
        deliverable_id=payload.deliverable_id,
        provider_override=payload.provider,
        api_key_override=payload.api_key,
        model_override=payload.model_name,
    )


@router.get("/trust-report/samples")
def list_trust_samples() -> list[dict[str, str | bool]]:
    """Return metadata for the built-in Trust Report sample & regression suite."""
    return [
        {
            "id": case.id,
            "title": case.title,
            "category": case.category,
            "expected_project_type": case.expected_project_type,
            "has_reply": bool(case.client_reply),
        }
        for case in BENCHMARK_CASES
    ]


@router.post("/trust-report/benchmark", response_model=TrustBenchmarkResponse)
def run_trust_report_benchmark() -> TrustBenchmarkResponse:
    """Execute all 20 real sample requests through the analysis & evidence validation pipeline."""
    return run_trust_benchmark(provider="demo")


# Serve identically at root paths (local uvicorn) and /api/* paths (Vercel Serverless)
app.include_router(router)
app.include_router(router, prefix="/api")
