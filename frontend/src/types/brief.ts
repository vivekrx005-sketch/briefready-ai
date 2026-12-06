export type RequirementStatus = 'confirmed' | 'unclear' | 'missing';
export type ProjectType = 'website' | 'app' | 'design' | 'other';
export type QuestionPriority = 'blocking' | 'can_wait';
export type RiskLevel = 'Low' | 'Medium' | 'High';
export type AnalysisMode = 'ai' | 'demo_rules';
export type ProviderChoice = 'auto' | 'gemini' | 'claude' | 'demo';

export interface RequirementItem {
  id: string;
  text: string;
  category: string;
  status: RequirementStatus;
  quote: string | null;
  start: number | null;
  end: number | null;
  question: string | null;
  priority: QuestionPriority | null;
  why_it_matters: string | null;
  suggested_default: string | null;
  /** Local UI flag when user manually moves an unquoted item into Confirmed */
  userConfirmed?: boolean;
}

export interface VaguePhraseItem {
  id: string;
  phrase: string;
  start: number;
  end: number;
  reason: string;
  clarifying_question: string;
}

export interface ContradictionItem {
  id: string;
  title: string;
  statement_a: string;
  quote_a: string;
  start_a: number | null;
  end_a: number | null;
  statement_b: string;
  quote_b: string;
  start_b: number | null;
  end_b: number | null;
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
}

export interface DeliverableItem {
  id: string;
  label: string;
  status: 'confirmed' | 'needs_clarification' | 'assumed';
  source_quote: string | null;
  start: number | null;
  end: number | null;
  confidence: number | null;
  verification_note: string | null;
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
  readiness: ReadinessBreakdown;
  items: RequirementItem[];
  vague_phrases: VaguePhraseItem[];
  contradictions: ContradictionItem[];
  questions: ClientQuestionItem[];
  risks: RiskRadarItem[];
  deliverables: DeliverableItem[];
  final_brief: FinalBriefDraft;
  notices: string[];
}

export interface HighlightSpan {
  sourceId: string;
  start: number;
  end: number;
  quote: string;
}
