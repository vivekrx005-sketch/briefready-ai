"""Pydantic v2 schemas for BriefReady request/response validation."""

from typing import Literal
from pydantic import BaseModel, Field, field_validator

MAX_REQUEST_CHARS = 8000

RequirementStatus = Literal["confirmed", "unclear", "missing"]
QuestionPriority = Literal["blocking", "can_wait"]
RiskLevel = Literal["Low", "Medium", "High"]
ProjectType = Literal["website", "app", "design", "other"]
AnalysisMode = Literal["ai", "demo_rules"]
ProviderChoice = Literal["auto", "gemini", "claude", "demo"]

REQUIREMENT_CATEGORIES = (
    "project_objective",
    "target_users",
    "deliverables",
    "functional_requirements",
    "technical_requirements",
    "budget",
    "timeline",
    "constraints",
    "integrations",
    "success_criteria",
)


class AnalyzeRequest(BaseModel):
    request_text: str = Field(..., description="Raw unstructured client project request")
    provider: ProviderChoice = Field(
        default="auto",
        description="Extraction engine: auto | gemini | claude | demo",
    )
    api_key: str | None = Field(
        default=None,
        description="Optional runtime API key (used for this request only, never stored).",
    )
    model_name: str | None = Field(
        default=None,
        description="Optional override model name for Gemini or Claude.",
    )

    @field_validator("request_text")
    @classmethod
    def validate_request_text(cls, value: str) -> str:
        stripped = value.strip()
        if not stripped:
            raise ValueError("Request text cannot be empty. Please paste a client request.")
        if len(value) > MAX_REQUEST_CHARS:
            raise ValueError(
                f"Request text exceeds {MAX_REQUEST_CHARS} characters (got {len(value)})."
            )
        return value


class RequirementItem(BaseModel):
    id: str
    text: str
    category: str
    status: RequirementStatus
    quote: str | None = None
    start: int | None = None
    end: int | None = None
    question: str | None = None
    priority: QuestionPriority | None = None
    why_it_matters: str | None = None
    suggested_default: str | None = None


class VaguePhraseItem(BaseModel):
    id: str
    phrase: str
    start: int
    end: int
    reason: str
    clarifying_question: str


class ContradictionItem(BaseModel):
    id: str
    title: str
    statement_a: str
    quote_a: str
    start_a: int | None = None
    end_a: int | None = None
    statement_b: str
    quote_b: str
    start_b: int | None = None
    end_b: int | None = None
    explanation: str
    clarifying_question: str


class ClientQuestionItem(BaseModel):
    id: str
    question: str
    priority: QuestionPriority
    category: str
    why_it_matters: str
    related_requirement_id: str | None = None
    suggested_default: str | None = None


class RiskRadarItem(BaseModel):
    id: str
    title: str
    evidence_or_gap: str
    impact: str
    risk_level: RiskLevel
    recommended_action: str
    source_quote: str | None = None
    start: int | None = None
    end: int | None = None


class DeliverableItem(BaseModel):
    id: str
    label: str
    status: Literal["confirmed", "needs_clarification", "assumed"]
    source_quote: str | None = None
    start: int | None = None
    end: int | None = None
    confidence: float | None = None
    verification_note: str | None = None


class EvaluateDeliverableRequest(BaseModel):
    request_text: str = Field(..., min_length=1, max_length=MAX_REQUEST_CHARS)
    label: str = Field(..., min_length=1, max_length=300)
    deliverable_id: str | None = None
    provider: ProviderChoice = "auto"
    api_key: str | None = None
    model_name: str | None = None

    @field_validator("label")
    @classmethod
    def validate_label(cls, value: str) -> str:
        stripped = value.strip()
        if not stripped:
            raise ValueError("Deliverable label cannot be empty.")
        return stripped


class EvaluateDeliverableResponse(BaseModel):
    deliverable: DeliverableItem
    analysis_mode: AnalysisMode
    model_used: str
    suggested_question: ClientQuestionItem | None = None
    suggested_risk: RiskRadarItem | None = None
    assumption_note: str | None = None


class ReadinessBreakdown(BaseModel):
    score: int = Field(ge=0, le=100)
    confirmed_count: int = Field(ge=0)
    unclear_count: int = Field(ge=0)
    missing_count: int = Field(ge=0)
    blocking_question_count: int = Field(ge=0)
    risk_count: int = Field(ge=0)
    missing_critical: list[str]
    unresolved_ambiguities: list[str]
    explanation: str
    disclaimer: str = (
        "This score reflects how completely the request is specified right now; "
        "it does not guarantee project delivery success."
    )


class FinalBriefDraft(BaseModel):
    project_overview: str
    objectives: list[str]
    confirmed_scope: list[str]
    unclear_requirements: list[str]
    missing_information: list[str]
    technical_constraints: list[str]
    budget_and_timeline: list[str]
    client_questions: list[str]
    assumptions_requiring_approval: list[str]
    deliverables_checklist: list[str]


class AnalyzeResponse(BaseModel):
    analysis_mode: AnalysisMode
    model_used: str
    project_type: ProjectType
    readiness: ReadinessBreakdown
    items: list[RequirementItem]
    vague_phrases: list[VaguePhraseItem]
    contradictions: list[ContradictionItem]
    questions: list[ClientQuestionItem]
    risks: list[RiskRadarItem]
    deliverables: list[DeliverableItem]
    final_brief: FinalBriefDraft
    notices: list[str]


class EngineStatusResponse(BaseModel):
    ok: bool
    default_provider: str
    ml_engine: str
    gemini_configured: bool
    claude_configured: bool
    gemini_model: str
    claude_model: str
