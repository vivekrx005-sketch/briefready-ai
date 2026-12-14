export type RequirementStatus = 'confirmed' | 'unclear' | 'missing';
export type ProjectType = 'website' | 'app' | 'design' | 'other';
export type QuestionPriority = 'blocking' | 'can_wait';
export type RiskLevel = 'Low' | 'Medium' | 'High';
export type AnalysisMode = 'ai' | 'demo_rules';
export type ProviderChoice = 'auto' | 'gemini' | 'claude' | 'demo';
export type EvidenceSource = 'original' | 'reply';

export type ConflictStatus = 'none' | 'conflict_detected' | 'resolved';
export type RequirementPolarity = 'required' | 'excluded' | 'optional_future' | 'uncertain';
export type VerificationState =
  | 'client_verified'
  | 'rejected'
  | 'held_unclear'
  | 'user_approved'
  | 'unverified'
  | 'superseded';

export interface RequirementItem {
  id: string;
  text: string;
  category: string;
  status: RequirementStatus;
  polarity?: RequirementPolarity;
  verification_state?: VerificationState;
  conflict_status?: ConflictStatus;
  conflict_id?: string | null;
  quote: string | null;
  start: number | null;
  end: number | null;
  source?: EvidenceSource | null;
  reply_id?: string | null;
  checklist_key?: string | null;
  question: string | null;
  priority: QuestionPriority | null;
  why_it_matters: string | null;
  suggested_default: string | null;
  manually_edited?: boolean;
  original_text?: string | null;
  superseded_by?: string | null;
  rejection_reason?: string | null;
}

export interface ReplyRoundRecord {
  reply_id: string;
  round_number: number;
  text: string;
}

export interface SupersededItem {
  category: string;
  previous_text: string;
  previous_quote: string;
  previous_source: EvidenceSource;
  new_value: string;
  new_quote: string;
  new_source: EvidenceSource;
  reason: string;
}

export interface ChecklistItem {
  key: string;
  label: string;
  project_type: ProjectType;
  status: RequirementStatus;
  summary: string;
  quote: string | null;
  start: number | null;
  end: number | null;
  source?: EvidenceSource | null;
  question: string | null;
  priority: QuestionPriority;
}

export interface VaguePhraseItem {
  id: string;
  phrase: string;
  start: number;
  end: number;
  source?: EvidenceSource;
  reason: string;
  clarifying_question: string;
}

export interface ContradictionItem {
  id: string;
  title: string;
  category?: string | null;
  statement_a: string;
  quote_a: string;
  start_a: number | null;
  end_a: number | null;
  source_a?: EvidenceSource;
  statement_b: string;
  quote_b: string;
  start_b: number | null;
  end_b: number | null;
  source_b?: EvidenceSource;
  previous_answer?: string | null;
  new_answer?: string | null;
  status?: 'conflict_detected' | 'resolved';
  resolved_choice?: 'previous' | 'new' | null;
  resolved_value?: string | null;
  explanation: string;
  clarifying_question: string;
}

export interface ClientQuestionItem {
  id: string;
  question: string;
  priority: QuestionPriority;
  category: string;
  why_it_matters: string;
  related_requirement_id: string | null;
  suggested_default: string | null;
}

export interface RiskRadarItem {
  id: string;
  title: string;
  evidence_or_gap: string;
  impact: string;
  risk_level: RiskLevel;
  recommended_action: string;
  source_quote: string | null;
  start: number | null;
  end: number | null;
  source?: EvidenceSource | null;
}

export interface DeliverableItem {
  id: string;
  label: string;
  status: 'confirmed' | 'needs_clarification' | 'assumed';
  source_quote: string | null;
  start: number | null;
  end: number | null;
  source?: EvidenceSource | null;
  confidence: number | null;
  verification_note: string | null;
}

export interface VerifiedClaimItem {
  claim_text: string;
  category: string;
  quote: string;
  source: EvidenceSource;
  start: number;
  end: number;
  verification_note: string;
}

export interface RejectedClaimItem {
  claim_text: string;
  category: string;
  attempted_quote: string | null;
  reason: string;
  action_taken: string;
}

export interface TrustReportSummary {
  total_claims_checked: number;
  verified_claims_count: number;
  rejected_claims_count: number;
  held_claims_count?: number;
  unsupported_edits_count?: number;
  superseded_claims_count?: number;
  original_evidence_count?: number;
  reply_evidence_count?: number;
  contradictions_count?: number;
  verification_rate: number;
  status_message?: string | null;
  verified_claims: VerifiedClaimItem[];
  rejected_claims: RejectedClaimItem[];
}

export interface EvaluateDeliverableResponse {
  deliverable: DeliverableItem;
  analysis_mode: AnalysisMode;
  model_used: string;
  suggested_question: ClientQuestionItem | null;
  suggested_risk: RiskRadarItem | null;
  assumption_note: string | null;
}

export interface EngineStatusResponse {
  ok: boolean;
  default_provider: string;
  ml_engine: string;
  gemini_configured: boolean;
  claude_configured: boolean;
  gemini_model: string;
  claude_model: string;
}

export interface ReadinessBreakdown {
  score: number;
  confirmed_count: number;
  unclear_count: number;
  missing_count: number;
  blocking_question_count: number;
  risk_count: number;
  missing_critical: string[];
  unresolved_ambiguities: string[];
  explanation: string;
  disclaimer: string;
}

export interface FinalBriefDraft {
  project_overview: string;
  objectives: string[];
  confirmed_scope: string[];
  confirmed_exclusions?: string[];
  unclear_requirements: string[];
  missing_information: string[];
  technical_constraints: string[];
  budget_and_timeline: string[];
  client_questions: string[];
  assumptions_requiring_approval: string[];
  deliverables_checklist: string[];
}

export interface AnalyzeResponse {
  analysis_mode: AnalysisMode;
  model_used: string;
  project_type: ProjectType;
  detected_project_type: ProjectType;
  project_type_confidence: number;
  project_type_reason: string;
  readiness: ReadinessBreakdown;
  items: RequirementItem[];
  checklist: ChecklistItem[];
  vague_phrases: VaguePhraseItem[];
  contradictions: ContradictionItem[];
  superseded_items?: SupersededItem[];
  reply_history?: ReplyRoundRecord[];
  questions: ClientQuestionItem[];
  risks: RiskRadarItem[];
  deliverables: DeliverableItem[];
  final_brief: FinalBriefDraft;
  trust_report: TrustReportSummary;
  notices: string[];
}

export interface RequirementTransition {
  label: string;
  category: string;
  from_status: RequirementStatus;
  to_status: RequirementStatus;
  quote: string | null;
  source: EvidenceSource | null;
  start: number | null;
  end: number | null;
}

export interface ClientReplyResponse {
  original_request: string;
  client_reply: string;
  reply_history?: ReplyRoundRecord[];
  analysis: AnalyzeResponse;
  before_score: number;
  after_score: number;
  score_delta: number;
  confirmed_before?: number;
  confirmed_after?: number;
  before_risks_count?: number;
  after_risks_count?: number;
  resolved_risks_count?: number;
  moved_to_confirmed: RequirementTransition[];
  newly_introduced?: RequirementItem[];
  resolved_questions?: string[];
  resolved_risks?: string[];
  superseded_requirements?: SupersededItem[];
  still_missing: RequirementItem[];
  still_unclear: RequirementItem[];
  new_contradictions: ContradictionItem[];
  change_summary: string;
  notices: string[];
}

export interface RecalculateResponse {
  items: RequirementItem[];
  checklist: ChecklistItem[];
  contradictions?: ContradictionItem[];
  superseded_items?: SupersededItem[];
  questions: ClientQuestionItem[];
  risks: RiskRadarItem[];
  deliverables: DeliverableItem[];
  readiness: ReadinessBreakdown;
  final_brief: FinalBriefDraft;
  trust_report: TrustReportSummary;
  notices: string[];
}

export interface ResolveConflictResponse {
  resolved_conflict_id: string;
  chosen_side: 'previous' | 'new';
  chosen_answer: string;
  items: RequirementItem[];
  checklist: ChecklistItem[];
  contradictions: ContradictionItem[];
  superseded_items?: SupersededItem[];
  questions: ClientQuestionItem[];
  risks: RiskRadarItem[];
  deliverables: DeliverableItem[];
  readiness: ReadinessBreakdown;
  final_brief: FinalBriefDraft;
  trust_report: TrustReportSummary;
  notices: string[];
}

export interface BenchmarkCaseResult {
  id: string;
  title: string;
  category: string;
  request_preview: string;
  has_reply: boolean;
  detected_project_type: ProjectType;
  expected_project_type: ProjectType;
  readiness_score: number;
  confirmed_count: number;
  unclear_count: number;
  missing_count: number;
  contradictions_count: number;
  verified_claims_count: number;
  rejected_claims_count: number;
  verification_rate: number;
  passed: boolean;
  checks_summary: string;
  failure_reasons: string[];
}

export interface TrustBenchmarkResponse {
  total_tests: number;
  passed_tests: number;
  failed_tests: number;
  overall_pass_rate: number;
  total_claims_checked: number;
  total_verified_claims: number;
  total_rejected_claims: number;
  overall_verification_rate: number;
  average_readiness_score: number;
  execution_ms: number;
  results: BenchmarkCaseResult[];
}

export interface HighlightSpan {
  sourceId: string;
  start: number;
  end: number;
  quote: string;
  source?: EvidenceSource;
}
