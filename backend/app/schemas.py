"""Pydantic v2 schemas for BriefReady request/response validation."""

from typing import Literal
from pydantic import BaseModel, Field, field_validator

MAX_REQUEST_CHARS = 8000
MAX_REPLY_CHARS = 15000

RequirementStatus = Literal["confirmed", "unclear", "missing"]
QuestionPriority = Literal["blocking", "can_wait"]
RiskLevel = Literal["Low", "Medium", "High"]
ProjectType = Literal["website", "app", "design", "other"]
AnalysisMode = Literal["ai", "demo_rules"]
ProviderChoice = Literal["auto", "gemini", "claude", "demo"]
EvidenceSource = Literal["original", "reply"]
RequirementPolarity = Literal["required", "excluded", "optional_future", "uncertain"]
VerificationState = Literal[
    "client_verified", "rejected", "held_unclear", "user_approved", "unverified", "superseded"
]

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


def _sanitize_text(value: str) -> str:
    """Strip null bytes and non-printable control chars (preserving newlines/tabs)."""
    return "".join(ch for ch in value if ch in ("\n", "\r", "\t") or ord(ch) >= 32)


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
    project_type_override: ProjectType | None = Field(
        default=None,
        description="Optional manual correction of detected project type.",
    )

    @field_validator("request_text")
    @classmethod
    def validate_request_text(cls, value: str) -> str:
        cleaned = _sanitize_text(value)
        stripped = cleaned.strip()
        if not stripped:
            raise ValueError("Request text cannot be empty. Please paste a client request.")
        if len(cleaned) > MAX_REQUEST_CHARS:
            raise ValueError(
                f"Request text exceeds {MAX_REQUEST_CHARS} characters (got {len(cleaned)})."
            )
        return cleaned


ConflictStatus = Literal["none", "conflict_detected", "resolved"]
ContradictionStatus = Literal["conflict_detected", "resolved"]


class RequirementItem(BaseModel):
    id: str
    text: str
    category: str
    status: RequirementStatus
    polarity: RequirementPolarity = "required"
    verification_state: VerificationState = "unverified"
    conflict_status: ConflictStatus = "none"
    conflict_id: str | None = None
    quote: str | None = None
    start: int | None = None
    end: int | None = None
    source: EvidenceSource | None = None
    reply_id: str | None = None
    checklist_key: str | None = None
    question: str | None = None
    priority: QuestionPriority | None = None
    why_it_matters: str | None = None
    suggested_default: str | None = None
    manually_edited: bool = False
    original_text: str | None = None
    superseded_by: str | None = None
    rejection_reason: str | None = None


class ReplyRoundRecord(BaseModel):
    reply_id: str
    round_number: int = Field(ge=1)
    text: str


class SupersededItem(BaseModel):
    category: str
    previous_text: str
    previous_quote: str
    previous_source: EvidenceSource
    new_value: str
    new_quote: str
    new_source: EvidenceSource
    reason: str


class ChecklistItem(BaseModel):
    key: str
    label: str
    project_type: ProjectType
    status: RequirementStatus
    summary: str
    quote: str | None = None
    start: int | None = None
    end: int | None = None
    source: EvidenceSource | None = None
    question: str | None = None
    priority: QuestionPriority = "blocking"


class VaguePhraseItem(BaseModel):
    id: str
    phrase: str
    start: int
    end: int
    source: EvidenceSource = "original"
    reason: str
    clarifying_question: str


class ContradictionItem(BaseModel):
    id: str
    title: str
    category: str | None = None
    statement_a: str
    quote_a: str
    start_a: int | None = None
    end_a: int | None = None
    source_a: EvidenceSource = "original"
    statement_b: str
    quote_b: str
    start_b: int | None = None
    end_b: int | None = None
    source_b: EvidenceSource = "original"
    previous_answer: str | None = None
    new_answer: str | None = None
    status: ContradictionStatus = "conflict_detected"
    resolved_choice: Literal["previous", "new"] | None = None
    resolved_value: str | None = None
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
    source: EvidenceSource | None = None


class DeliverableItem(BaseModel):
    id: str
    label: str
    status: Literal["confirmed", "needs_clarification", "assumed"]
    source_quote: str | None = None
    start: int | None = None
    end: int | None = None
    source: EvidenceSource | None = None
    confidence: float | None = None
    verification_note: str | None = None


class VerifiedClaimItem(BaseModel):
    claim_text: str
    category: str
    quote: str
    source: EvidenceSource
    start: int
    end: int
    verification_note: str


class RejectedClaimItem(BaseModel):
    claim_text: str
    category: str
    attempted_quote: str | None = None
    reason: str
    action_taken: str


class TrustReportSummary(BaseModel):
    total_claims_checked: int = Field(ge=0)
    verified_claims_count: int = Field(ge=0)
    rejected_claims_count: int = Field(ge=0)
    held_claims_count: int = Field(default=0, ge=0)
    unsupported_edits_count: int = Field(default=0, ge=0)
    superseded_claims_count: int = Field(default=0, ge=0)
    original_evidence_count: int = Field(default=0, ge=0)
    reply_evidence_count: int = Field(default=0, ge=0)
    verification_rate: float = Field(ge=0.0, le=100.0)
    contradictions_count: int = Field(default=0, ge=0)
    status_message: str | None = None
    verified_claims: list[VerifiedClaimItem]
    rejected_claims: list[RejectedClaimItem]


class EvaluateDeliverableRequest(BaseModel):
    request_text: str = Field(..., min_length=1, max_length=MAX_REQUEST_CHARS)
    client_reply: str | None = Field(default=None, max_length=MAX_REPLY_CHARS)
    label: str = Field(..., min_length=1, max_length=300)
    deliverable_id: str | None = None
    provider: ProviderChoice = "auto"
    api_key: str | None = None
    model_name: str | None = None

    @field_validator("request_text")
    @classmethod
    def validate_eval_req(cls, value: str) -> str:
        cleaned = _sanitize_text(value)
        if not cleaned.strip():
            raise ValueError("Request text cannot be empty.")
        return cleaned

    @field_validator("label")
    @classmethod
    def validate_label(cls, value: str) -> str:
        stripped = _sanitize_text(value).strip()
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
    confirmed_exclusions: list[str] = Field(default_factory=list)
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
    detected_project_type: ProjectType
    project_type_confidence: float = Field(ge=0.0, le=1.0)
    project_type_reason: str
    readiness: ReadinessBreakdown
    items: list[RequirementItem]
    checklist: list[ChecklistItem]
    vague_phrases: list[VaguePhraseItem]
    contradictions: list[ContradictionItem]
    superseded_items: list[SupersededItem] = Field(default_factory=list)
    reply_history: list[ReplyRoundRecord] = Field(default_factory=list)
    questions: list[ClientQuestionItem]
    risks: list[RiskRadarItem]
    deliverables: list[DeliverableItem]
    final_brief: FinalBriefDraft
    trust_report: TrustReportSummary
    notices: list[str]


class ClientReplyRequest(BaseModel):
    original_request: str = Field(..., description="Original client project request")
    client_reply: str = Field(..., description="Cumulative or current client reply")
    previous_reply: str | None = Field(
        default=None,
        max_length=MAX_REPLY_CHARS,
        description="Optional prior reply text before the latest reply (for accurate repeated-reply diffing).",
    )
    reply_history: list[ReplyRoundRecord] = Field(default_factory=list)
    previous_readiness_score: int | None = Field(default=None, ge=0, le=100)
    project_type_override: ProjectType | None = None
    provider: ProviderChoice = "auto"
    api_key: str | None = None
    model_name: str | None = None

    @field_validator("original_request")
    @classmethod
    def validate_original(cls, value: str) -> str:
        cleaned = _sanitize_text(value)
        if not cleaned.strip():
            raise ValueError("Original request cannot be empty.")
        if len(cleaned) > MAX_REQUEST_CHARS:
            raise ValueError(f"Original request exceeds {MAX_REQUEST_CHARS} characters.")
        return cleaned

    @field_validator("client_reply")
    @classmethod
    def validate_reply(cls, value: str) -> str:
        cleaned = _sanitize_text(value)
        if not cleaned.strip():
            raise ValueError("Client reply cannot be empty. Please paste the client's response.")
        if len(cleaned) > MAX_REPLY_CHARS:
            raise ValueError(f"Client reply exceeds {MAX_REPLY_CHARS} characters.")
        return cleaned


class RequirementTransition(BaseModel):
    label: str
    category: str
    from_status: RequirementStatus
    to_status: RequirementStatus
    quote: str | None = None
    source: EvidenceSource | None = None
    start: int | None = None
    end: int | None = None


class ClientReplyResponse(BaseModel):
    original_request: str
    client_reply: str
    reply_history: list[ReplyRoundRecord] = Field(default_factory=list)
    analysis: AnalyzeResponse
    before_score: int = Field(ge=0, le=100)
    after_score: int = Field(ge=0, le=100)
    score_delta: int
    confirmed_before: int = Field(default=0, ge=0)
    confirmed_after: int = Field(default=0, ge=0)
    before_risks_count: int = Field(default=0, ge=0)
    after_risks_count: int = Field(default=0, ge=0)
    resolved_risks_count: int = Field(default=0, ge=0)
    moved_to_confirmed: list[RequirementTransition]
    newly_introduced: list[RequirementItem] = Field(default_factory=list)
    resolved_questions: list[str] = Field(default_factory=list)
    resolved_risks: list[str] = Field(default_factory=list)
    superseded_requirements: list[SupersededItem] = Field(default_factory=list)
    still_missing: list[RequirementItem]
    still_unclear: list[RequirementItem]
    new_contradictions: list[ContradictionItem]
    change_summary: str
    notices: list[str]


class ProjectTypeDetectRequest(BaseModel):
    request_text: str = Field(..., min_length=1, max_length=MAX_REQUEST_CHARS)

    @field_validator("request_text")
    @classmethod
    def validate_req(cls, value: str) -> str:
        cleaned = _sanitize_text(value)
        if not cleaned.strip():
            raise ValueError("Request text cannot be empty.")
        return cleaned


class ProjectTypeDetectResponse(BaseModel):
    project_type: ProjectType
    confidence: float = Field(ge=0.0, le=1.0)
    reason: str
    matched_signals: list[str]


class ChecklistRequest(BaseModel):
    request_text: str = Field(..., min_length=1, max_length=MAX_REQUEST_CHARS)
    client_reply: str | None = Field(default=None, max_length=MAX_REPLY_CHARS)
    project_type: ProjectType
    provider: ProviderChoice = "auto"
    api_key: str | None = None
    model_name: str | None = None

    @field_validator("request_text")
    @classmethod
    def validate_req(cls, value: str) -> str:
        cleaned = _sanitize_text(value)
        if not cleaned.strip():
            raise ValueError("Request text cannot be empty.")
        return cleaned

    @field_validator("client_reply")
    @classmethod
    def validate_reply(cls, value: str | None) -> str | None:
        if value is None:
            return None
        cleaned = _sanitize_text(value)
        return cleaned if cleaned.strip() else None


class RecalculateRequest(BaseModel):
    original_request: str = Field(..., min_length=1, max_length=MAX_REQUEST_CHARS)
    client_reply: str | None = Field(default=None, max_length=MAX_REPLY_CHARS)
    project_type: ProjectType
    items: list[RequirementItem]
    contradictions: list[ContradictionItem] = Field(default_factory=list)
    vague_phrases: list[VaguePhraseItem] = Field(default_factory=list)

    @field_validator("original_request")
    @classmethod
    def validate_original(cls, value: str) -> str:
        cleaned = _sanitize_text(value)
        if not cleaned.strip():
            raise ValueError("Original request text cannot be empty.")
        return cleaned

    @field_validator("client_reply")
    @classmethod
    def validate_recalc_reply(cls, value: str | None) -> str | None:
        if value is None:
            return None
        cleaned = _sanitize_text(value)
        return cleaned if cleaned.strip() else None


class RecalculateResponse(BaseModel):
    items: list[RequirementItem]
    checklist: list[ChecklistItem]
    contradictions: list[ContradictionItem] = Field(default_factory=list)
    superseded_items: list[SupersededItem] = Field(default_factory=list)
    questions: list[ClientQuestionItem]
    risks: list[RiskRadarItem]
    deliverables: list[DeliverableItem]
    readiness: ReadinessBreakdown
    final_brief: FinalBriefDraft
    trust_report: TrustReportSummary
    notices: list[str]


class ResolveConflictRequest(BaseModel):
    original_request: str = Field(..., min_length=1, max_length=MAX_REQUEST_CHARS)
    client_reply: str | None = Field(default=None, max_length=MAX_REPLY_CHARS)
    project_type: ProjectType
    items: list[RequirementItem]
    contradictions: list[ContradictionItem]
    vague_phrases: list[VaguePhraseItem] = Field(default_factory=list)
    conflict_id: str = Field(..., min_length=1)
    chosen_side: Literal["previous", "new"]

    @field_validator("original_request")
    @classmethod
    def validate_conflict_original(cls, value: str) -> str:
        cleaned = _sanitize_text(value)
        if not cleaned.strip():
            raise ValueError("Original request text cannot be empty.")
        return cleaned

    @field_validator("client_reply")
    @classmethod
    def validate_conflict_reply(cls, value: str | None) -> str | None:
        if value is None:
            return None
        cleaned = _sanitize_text(value)
        return cleaned if cleaned.strip() else None


class ResolveConflictResponse(BaseModel):
    resolved_conflict_id: str
    chosen_side: Literal["previous", "new"]
    chosen_answer: str
    items: list[RequirementItem]
    checklist: list[ChecklistItem]
    contradictions: list[ContradictionItem]
    superseded_items: list[SupersededItem] = Field(default_factory=list)
    questions: list[ClientQuestionItem]
    risks: list[RiskRadarItem]
    deliverables: list[DeliverableItem]
    readiness: ReadinessBreakdown
    final_brief: FinalBriefDraft
    trust_report: TrustReportSummary
    notices: list[str]


class BenchmarkCaseResult(BaseModel):
    id: str
    title: str
    category: str
    request_preview: str
    has_reply: bool
    detected_project_type: ProjectType
    expected_project_type: ProjectType
    readiness_score: int = Field(ge=0, le=100)
    confirmed_count: int = Field(ge=0)
    unclear_count: int = Field(ge=0)
    missing_count: int = Field(ge=0)
    contradictions_count: int = Field(ge=0)
    verified_claims_count: int = Field(ge=0)
    rejected_claims_count: int = Field(ge=0)
    verification_rate: float = Field(ge=0.0, le=100.0)
    passed: bool
    checks_summary: str
    failure_reasons: list[str]


class TrustBenchmarkResponse(BaseModel):
    total_tests: int = Field(ge=0)
    passed_tests: int = Field(ge=0)
    failed_tests: int = Field(ge=0)
    overall_pass_rate: float = Field(ge=0.0, le=100.0)
    total_claims_checked: int = Field(ge=0)
    total_verified_claims: int = Field(ge=0)
    total_rejected_claims: int = Field(ge=0)
    overall_verification_rate: float = Field(ge=0.0, le=100.0)
    average_readiness_score: float = Field(ge=0.0, le=100.0)
    execution_ms: int = Field(ge=0)
    results: list[BenchmarkCaseResult]


class EngineStatusResponse(BaseModel):
    ok: bool
    default_provider: str
    ml_engine: str
    gemini_configured: bool
    claude_configured: bool
    gemini_model: str
    claude_model: str
