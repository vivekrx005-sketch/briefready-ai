import { useEffect, useMemo, useState } from 'react';
import {
  analyzeRequest,
  ApiError,
  evaluateDeliverable,
  fetchEngineStatus,
} from './api/analyze';
import { BucketSection } from './components/BucketSection';
import { DeliverablesAndBriefPanel } from './components/DeliverablesAndBriefPanel';
import { QuestionsList } from './components/QuestionsList';
import { ReadinessBar } from './components/ReadinessBar';
import { RequestInputPanel } from './components/RequestInputPanel';
import { ScopeRiskRadar } from './components/ScopeRiskRadar';
import { VagueAndContradictionsPanel } from './components/VagueAndContradictionsPanel';
import { SAMPLE_REQUESTS, SamplePreset } from './data/sampleRequests';
import {
  AnalyzeResponse,
  ClientQuestionItem,
  DeliverableItem,
  EngineStatusResponse,
  FinalBriefDraft,
  HighlightSpan,
  ProviderChoice,
  RequirementItem,
  RequirementStatus,
  RiskRadarItem,
} from './types/brief';
import { ExportFormat, formatClientQuestions, formatFullBrief } from './utils/export';

type WorkspaceTab = 'dashboard' | 'questions' | 'risks' | 'brief';
type TopNavSection = 'workspace' | 'evidence' | 'risks';

function triggerHaptic(ms = 8): void {
  if (typeof navigator !== 'undefined' && typeof navigator.vibrate === 'function') {
    navigator.vibrate(ms);
  }
}

async function writeToClipboard(text: string): Promise<void> {
  if (navigator.clipboard?.writeText) {
    await navigator.clipboard.writeText(text);
    return;
  }
  const el = document.createElement('textarea');
  el.value = text;
  el.setAttribute('readonly', '');
  el.style.position = 'absolute';
  el.style.left = '-9999px';
  document.body.appendChild(el);
  el.select();
  document.execCommand('copy');
  document.body.removeChild(el);
}

function buildSyncedDeliverableLines(
  list: DeliverableItem[],
  checkedMap: Record<string, boolean>
): string[] {
  return list.map(
    (d) =>
      `[${checkedMap[d.id] ? 'x' : ' '}] [${d.status.replace('_', ' ').toUpperCase()}] ${d.label}`
  );
}

export function App() {
  const [inputText, setInputText] = useState<string>('');
  const [analysedText, setAnalysedText] = useState<string | null>(null);
  const [analysis, setAnalysis] = useState<AnalyzeResponse | null>(null);
  const [items, setItems] = useState<RequirementItem[]>([]);
  const [questions, setQuestions] = useState<ClientQuestionItem[]>([]);
  const [risks, setRisks] = useState<RiskRadarItem[]>([]);
  const [deliverables, setDeliverables] = useState<DeliverableItem[]>([]);
  const [finalBrief, setFinalBrief] = useState<FinalBriefDraft | null>(null);
  const [checkedDeliverables, setCheckedDeliverables] = useState<Record<string, boolean>>({});
  const [answeredQuestions, setAnsweredQuestions] = useState<Record<string, boolean>>({});
  const [activeHighlight, setActiveHighlight] = useState<HighlightSpan | null>(null);
  const [activeTab, setActiveTab] = useState<WorkspaceTab>('dashboard');
  const [activeNav, setActiveNav] = useState<TopNavSection>('workspace');
  const [spotlightEvidence, setSpotlightEvidence] = useState(false);
  const [spotlightRight, setSpotlightRight] = useState(false);
  const [showTeamModal, setShowTeamModal] = useState(false);
  const [exportFormat, setExportFormat] = useState<ExportFormat>('markdown');
  const [isLoading, setIsLoading] = useState(false);
  const [isEvaluatingDeliverable, setIsEvaluatingDeliverable] = useState(false);
  const [deliverableError, setDeliverableError] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  // Backend & AI/ML engine state
  const [engineStatus, setEngineStatus] = useState<EngineStatusResponse | null>(null);
  const [provider, setProvider] = useState<ProviderChoice>('auto');
  const [runtimeApiKey, setRuntimeApiKey] = useState<string>('');
  const [showModelSettings, setShowModelSettings] = useState(false);

  useEffect(() => {
    fetchEngineStatus()
      .then((status) => setEngineStatus(status))
      .catch(() => setEngineStatus(null));
  }, []);

  const flashEvidenceSpotlight = () => {
    setSpotlightEvidence(true);
    window.setTimeout(() => setSpotlightEvidence(false), 1150);
  };

  const flashRightSpotlight = () => {
    setSpotlightRight(true);
    window.setTimeout(() => setSpotlightRight(false), 1150);
  };

  const handleLoadSample = (sample: SamplePreset) => {
    triggerHaptic(8);
    setInputText(sample.text);
    setError(null);
  };

  const runAnalysisForText = async (
    textToAnalyze: string,
    targetTab: WorkspaceTab = 'dashboard',
    afterAnalyze?: () => void
  ) => {
    const trimmed = textToAnalyze.trim();
    if (!trimmed) {
      setError('Please paste a client project request before clicking Analyze Brief.');
      return;
    }
    if (textToAnalyze.length > 8000) {
      setError('Request exceeds the 8,000 character limit.');
      return;
    }

    setIsLoading(true);
    setError(null);
    setDeliverableError(null);

    try {
      const result = await analyzeRequest(textToAnalyze, {
        provider,
        apiKey: runtimeApiKey,
      });
      setAnalysedText(textToAnalyze);
      setAnalysis(result);
      setItems(result.items);
      setQuestions(result.questions);
      setRisks(result.risks);
      setDeliverables(result.deliverables);
      setFinalBrief(result.final_brief);
      setCheckedDeliverables({});
      setAnsweredQuestions({});
      setActiveHighlight(null);
      setActiveTab(targetTab);
      if (afterAnalyze) {
        window.setTimeout(afterAnalyze, 60);
      }
    } catch (err) {
      if (err instanceof ApiError) {
        setError(err.message);
      } else {
        setError('An unexpected error occurred while analyzing the request.');
      }
    } finally {
      setIsLoading(false);
    }
  };

  const handleAnalyse = async () => {
    triggerHaptic(12);
    setActiveNav('workspace');
    await runAnalysisForText(inputText, 'dashboard');
  };

  // Top Navbar Navigation Handlers
  const handleNavBriefWorkspace = () => {
    triggerHaptic(8);
    setActiveNav('workspace');
    if (analysis) {
      setActiveTab('dashboard');
      flashRightSpotlight();
    }
    document.getElementById('workspace-top')?.scrollIntoView({ behavior: 'smooth', block: 'start' });
  };

  const handleNavEvidenceVerifier = async () => {
    triggerHaptic(10);
    setActiveNav('evidence');
    if (analysis && analysedText) {
      document.getElementById('evidence-viewer')?.scrollIntoView({
        behavior: 'smooth',
        block: 'center',
      });
      flashEvidenceSpotlight();
      return;
    }
    const textToUse = inputText.trim() ? inputText : SAMPLE_REQUESTS[0].text;
    if (!inputText.trim()) {
      setInputText(textToUse);
    }
    await runAnalysisForText(textToUse, 'dashboard', () => {
      document.getElementById('evidence-viewer')?.scrollIntoView({
        behavior: 'smooth',
        block: 'center',
      });
      flashEvidenceSpotlight();
    });
  };

  const handleNavScopeRiskRadar = async () => {
    triggerHaptic(10);
    setActiveNav('risks');
    if (analysis) {
      setActiveTab('risks');
      window.setTimeout(() => {
        document.getElementById('right-workspace')?.scrollIntoView({
          behavior: 'smooth',
          block: 'start',
        });
        flashRightSpotlight();
      }, 40);
      return;
    }
    const textToUse = inputText.trim() ? inputText : SAMPLE_REQUESTS[0].text;
    if (!inputText.trim()) {
      setInputText(textToUse);
    }
    await runAnalysisForText(textToUse, 'risks', () => {
      document.getElementById('right-workspace')?.scrollIntoView({
        behavior: 'smooth',
        block: 'start',
      });
      flashRightSpotlight();
    });
  };

  const handleSelectItem = (item: RequirementItem) => {
    if (item.quote === null || item.start === null || item.end === null) return;
    triggerHaptic(6);
    setActiveNav('evidence');
    setActiveHighlight({
      sourceId: item.id,
      start: item.start,
      end: item.end,
      quote: item.quote,
    });
    flashEvidenceSpotlight();
  };

  const handleEditItem = (id: string, newText: string) => {
    triggerHaptic(6);
    setItems((prev) => prev.map((it) => (it.id === id ? { ...it, text: newText } : it)));
  };

  const handleMoveItem = (id: string, nextStatus: RequirementStatus) => {
    triggerHaptic(8);
    setItems((prev) =>
      prev.map((it) =>
        it.id === id
          ? {
              ...it,
              status: nextStatus,
              userConfirmed: nextStatus === 'confirmed' && !it.quote ? true : it.userConfirmed,
            }
          : it
      )
    );
  };

  const syncBriefDeliverables = (
    nextDeliverables: DeliverableItem[],
    nextChecked: Record<string, boolean>,
    extraAssumption?: string | null,
    extraQuestion?: ClientQuestionItem | null
  ) => {
    setFinalBrief((prev) => {
      if (!prev) return prev;
      const nextAssumptions = extraAssumption
        ? [
            ...prev.assumptions_requiring_approval.filter(
              (a) => a !== 'No assumptions required.'
            ),
            extraAssumption,
          ]
        : prev.assumptions_requiring_approval;
      const nextQuestions = extraQuestion
        ? [
            ...prev.client_questions.filter((q) => q !== 'No open questions.'),
            `[${extraQuestion.priority === 'blocking' ? 'BLOCKING' : 'CAN WAIT'}] ${extraQuestion.question}`,
          ]
        : prev.client_questions;
      return {
        ...prev,
        deliverables_checklist: buildSyncedDeliverableLines(nextDeliverables, nextChecked),
        assumptions_requiring_approval: nextAssumptions,
        client_questions: nextQuestions,
      };
    });
  };

  const handleToggleDeliverable = (id: string) => {
    triggerHaptic(6);
    const nextChecked = { ...checkedDeliverables, [id]: !checkedDeliverables[id] };
    setCheckedDeliverables(nextChecked);
    syncBriefDeliverables(deliverables, nextChecked);
  };

  const handleAddDeliverable = async (label: string) => {
    if (!analysedText) return;
    triggerHaptic(10);
    setIsEvaluatingDeliverable(true);
    setDeliverableError(null);
    const customId = `deliv-custom-${Date.now()}`;

    try {
      const evaluated = await evaluateDeliverable({
        requestText: analysedText,
        label,
        deliverableId: customId,
        provider,
        apiKey: runtimeApiKey,
      });

      const nextDeliverables = [...deliverables, evaluated.deliverable];
      setDeliverables(nextDeliverables);

      if (evaluated.suggested_question) {
        setQuestions((prev) => {
          const next = [...prev, evaluated.suggested_question!];
          next.sort(
            (a, b) =>
              (a.priority === 'blocking' ? 0 : 1) - (b.priority === 'blocking' ? 0 : 1)
          );
          return next;
        });
      }
      if (evaluated.suggested_risk) {
        setRisks((prev) => [evaluated.suggested_risk!, ...prev]);
      }

      syncBriefDeliverables(
        nextDeliverables,
        checkedDeliverables,
        evaluated.assumption_note,
        evaluated.suggested_question
      );
    } catch (err) {
      setDeliverableError(
        err instanceof Error ? err.message : 'Failed to verify deliverable against backend.'
      );
    } finally {
      setIsEvaluatingDeliverable(false);
    }
  };

  const handleEditDeliverable = async (id: string, label: string) => {
    if (!analysedText) return;
    triggerHaptic(8);
    setIsEvaluatingDeliverable(true);
    setDeliverableError(null);

    try {
      const evaluated = await evaluateDeliverable({
        requestText: analysedText,
        label,
        deliverableId: id,
        provider,
        apiKey: runtimeApiKey,
      });

      const nextDeliverables = deliverables.map((d) =>
        d.id === id ? evaluated.deliverable : d
      );
      setDeliverables(nextDeliverables);

      if (evaluated.suggested_question) {
        setQuestions((prev) => {
          const filtered = prev.filter((q) => q.id !== `q-${id}`);
          const next = [...filtered, evaluated.suggested_question!];
          next.sort(
            (a, b) =>
              (a.priority === 'blocking' ? 0 : 1) - (b.priority === 'blocking' ? 0 : 1)
          );
          return next;
        });
      }
      if (evaluated.suggested_risk) {
        setRisks((prev) => [
          evaluated.suggested_risk!,
          ...prev.filter((r) => r.id !== `risk-${id}`),
        ]);
      }

      syncBriefDeliverables(
        nextDeliverables,
        checkedDeliverables,
        evaluated.assumption_note,
        evaluated.suggested_question
      );
    } catch (err) {
      setDeliverableError(
        err instanceof Error ? err.message : 'Failed to re-verify edited deliverable.'
      );
    } finally {
      setIsEvaluatingDeliverable(false);
    }
  };

  const handleRemoveDeliverable = (id: string) => {
    triggerHaptic(8);
    const nextDeliverables = deliverables.filter((d) => d.id !== id);
    const nextChecked = { ...checkedDeliverables };
    delete nextChecked[id];
    setDeliverables(nextDeliverables);
    setCheckedDeliverables(nextChecked);
    setQuestions((prev) => prev.filter((q) => q.id !== `q-${id}`));
    setRisks((prev) => prev.filter((r) => r.id !== `risk-${id}`));
    syncBriefDeliverables(nextDeliverables, nextChecked);
  };

  const confirmedItems = useMemo(() => items.filter((i) => i.status === 'confirmed'), [items]);
  const unclearItems = useMemo(() => items.filter((i) => i.status === 'unclear'), [items]);
  const missingItems = useMemo(() => items.filter((i) => i.status === 'missing'), [items]);

  const liveReadiness = useMemo(() => {
    if (!analysis) return null;
    const blockingCount = questions.filter((q) => q.priority === 'blocking').length;
    if (
      confirmedItems.length === analysis.readiness.confirmed_count &&
      unclearItems.length === analysis.readiness.unclear_count &&
      missingItems.length === analysis.readiness.missing_count &&
      blockingCount === analysis.readiness.blocking_question_count &&
      risks.length === analysis.readiness.risk_count
    ) {
      return analysis.readiness;
    }
    const total = Math.max(1, items.length);
    const updatedScore = Math.max(
      0,
      Math.min(100, Math.round((confirmedItems.length / total) * 100))
    );
    return {
      ...analysis.readiness,
      score: updatedScore,
      confirmed_count: confirmedItems.length,
      unclear_count: unclearItems.length,
      missing_count: missingItems.length,
      blocking_question_count: blockingCount,
      risk_count: risks.length,
      explanation: `Live updated: ${confirmedItems.length} confirmed, ${unclearItems.length} unclear, ${missingItems.length} missing, ${blockingCount} blocking questions, ${risks.length} risks.`,
    };
  }, [
    analysis,
    items.length,
    confirmedItems.length,
    unclearItems.length,
    missingItems.length,
    questions,
    risks.length,
  ]);

  const handleUpdateBriefSection = (key: keyof FinalBriefDraft, value: string | string[]) => {
    setFinalBrief((prev) => (prev ? { ...prev, [key]: value } : prev));
  };

  const navPillClass = (active: boolean) =>
    `haptic-btn relative rounded-full px-3.5 py-1.5 text-xs font-semibold cursor-pointer ${
      active
        ? 'bg-[#181818] text-white shadow-xs'
        : 'text-[#62646A] hover:bg-[#F2F4F7] hover:text-[#181818]'
    }`;

  return (
    <div className="min-h-screen flex flex-col bg-[#F7F8FA] text-[#181818]">
      {/* Fiverr / Upwork-inspired Sticky White Navbar with Interactive Haptic Navigation */}
      <header className="sticky top-0 z-30 bg-white/95 backdrop-blur-md border-b border-[#E4E5E7]">
        <div className="mx-auto max-w-7xl px-4 sm:px-6 lg:px-8 h-16 flex items-center justify-between gap-3">
          <div className="flex items-center gap-4 lg:gap-6">
            <button
              type="button"
              onClick={() => {
                triggerHaptic(8);
                setAnalysis(null);
                setAnalysedText(null);
                setActiveNav('workspace');
                window.scrollTo({ top: 0, behavior: 'smooth' });
              }}
              className="haptic-btn flex items-center gap-2.5 cursor-pointer"
              title="Return to BriefReady Home"
            >
              <span className="flex h-8 w-8 items-center justify-center rounded-lg bg-[#14A800] text-sm font-extrabold text-white shadow-xs">
                B
              </span>
              <span className="text-xl font-extrabold tracking-tight text-[#181818]">
                BriefReady<span className="text-[#14A800]">.</span>
              </span>
            </button>

            <nav aria-label="Primary navigation" className="hidden md:flex items-center gap-1.5">
              <button
                type="button"
                onClick={handleNavBriefWorkspace}
                className={navPillClass(activeNav === 'workspace')}
              >
                Brief Workspace
              </button>

              <button
                type="button"
                onClick={() => void handleNavEvidenceVerifier()}
                className={navPillClass(activeNav === 'evidence')}
              >
                Evidence Verifier
              </button>

              <button
                type="button"
                onClick={() => void handleNavScopeRiskRadar()}
                className={navPillClass(activeNav === 'risks')}
              >
                <span className="inline-flex items-center gap-1.5">
                  Scope Risk Radar
                  {risks.length > 0 && (
                    <span
                      className={`rounded-full px-1.5 py-0.2 text-[10px] font-bold ${
                        activeNav === 'risks'
                          ? 'bg-[#14A800] text-white'
                          : 'bg-red-100 text-red-700'
                      }`}
                    >
                      {risks.length}
                    </span>
                  )}
                </span>
              </button>

              <button
                type="button"
                onClick={() => {
                  triggerHaptic(8);
                  setShowTeamModal(true);
                }}
                className="haptic-btn rounded-full bg-emerald-50 hover:bg-emerald-100 border border-emerald-200/80 px-3 py-1.5 text-[11px] font-bold text-[#108A00] cursor-pointer"
              >
                Team Innovexa
              </button>
            </nav>
          </div>

          <div className="flex items-center gap-2 text-xs">
            <button
              type="button"
              onClick={() => {
                triggerHaptic(8);
                setShowModelSettings((prev) => !prev);
              }}
              className="haptic-btn inline-flex items-center gap-2 rounded-full border border-[#E4E5E7] bg-[#F7F8FA] hover:border-[#14A800] px-3.5 py-1.5 font-semibold text-[#181818] cursor-pointer"
            >
              <span
                className={`h-2 w-2 rounded-full ${
                  engineStatus?.ok ? 'bg-[#14A800] animate-pulse' : 'bg-red-500'
                }`}
              />
              <span className="hidden sm:inline">
                {analysis
                  ? analysis.analysis_mode === 'ai'
                    ? `AI • ${analysis.model_used}`
                    : 'ML + Rules Engine'
                  : engineStatus?.ok
                  ? 'Backend Ready'
                  : 'Backend Offline'}
              </span>
              <span className="sm:hidden">Engine</span>
              <svg
                className={`h-3.5 w-3.5 text-slate-500 transition-transform duration-200 ${
                  showModelSettings ? 'rotate-180' : ''
                }`}
                viewBox="0 0 20 20"
                fill="currentColor"
              >
                <path
                  fillRule="evenodd"
                  d="M5.23 7.21a.75.75 0 011.06.02L10 11.168l3.71-3.938a.75.75 0 111.08 1.04l-4.25 4.5a.75.75 0 01-1.08 0l-4.25-4.5a.75.75 0 01.02-1.06z"
                  clipRule="evenodd"
                />
              </svg>
            </button>
          </div>
        </div>

        {/* Mobile Quick Navigation Strip */}
        <div className="md:hidden border-t border-[#F0F1F3] bg-white px-4 py-2 flex items-center gap-1.5 overflow-x-auto">
          <button
            type="button"
            onClick={handleNavBriefWorkspace}
            className={`${navPillClass(activeNav === 'workspace')} shrink-0`}
          >
            Brief Workspace
          </button>
          <button
            type="button"
            onClick={() => void handleNavEvidenceVerifier()}
            className={`${navPillClass(activeNav === 'evidence')} shrink-0`}
          >
            Evidence Verifier
          </button>
          <button
            type="button"
            onClick={() => void handleNavScopeRiskRadar()}
            className={`${navPillClass(activeNav === 'risks')} shrink-0`}
          >
            Risk Radar {risks.length > 0 ? `(${risks.length})` : ''}
          </button>
          <button
            type="button"
            onClick={() => {
              triggerHaptic(8);
              setShowTeamModal(true);
            }}
            className="haptic-btn shrink-0 rounded-full bg-emerald-50 border border-emerald-200 px-3 py-1 text-[11px] font-bold text-[#108A00] cursor-pointer"
          >
            Team Innovexa
          </button>
        </div>

        {/* Collapsible AI / ML Model Settings Bar */}
        {showModelSettings && (
          <div className="border-t border-[#E4E5E7] bg-[#F9FAFB]">
            <div className="mx-auto max-w-7xl px-4 sm:px-6 lg:px-8 py-3 flex flex-wrap items-end gap-3 text-xs">
              <div>
                <label className="block text-[11px] font-bold text-[#404145] mb-1">
                  Extraction Engine
                </label>
                <select
                  value={provider}
                  onChange={(e) => setProvider(e.target.value as ProviderChoice)}
                  className="rounded-lg border border-[#D5D8DC] bg-white px-3 py-1.5 text-xs font-medium text-[#181818] focus:border-[#14A800] focus:outline-none"
                >
                  <option value="auto">Auto (AI if key set, else ML + Rules)</option>
                  <option value="demo">Local ML + Rules (scikit-learn TF-IDF)</option>
                  <option value="gemini">Google Gemini API</option>
                  <option value="claude">Anthropic Claude API</option>
                </select>
              </div>

              {(provider === 'gemini' || provider === 'claude' || provider === 'auto') && (
                <div className="flex-1 min-w-[220px] max-w-md">
                  <label className="block text-[11px] font-bold text-[#404145] mb-1">
                    Optional Runtime API Key (session only, never stored)
                  </label>
                  <input
                    type="password"
                    value={runtimeApiKey}
                    onChange={(e) => setRuntimeApiKey(e.target.value)}
                    placeholder={
                      provider === 'claude'
                        ? 'sk-ant-... (blank uses .env or ML fallback)'
                        : 'AIza... (blank uses .env or ML fallback)'
                    }
                    className="w-full rounded-lg border border-[#D5D8DC] bg-white px-3 py-1.5 text-xs text-[#181818] placeholder:text-slate-400 focus:border-[#14A800] focus:outline-none"
                  />
                </div>
              )}

              <p className="text-[11px] text-[#62646A]">
                <strong className="text-[#181818]">scikit-learn TF-IDF</strong> verifies added deliverables & falls back cleanly whenever an AI key is unavailable.
              </p>
            </div>
          </div>
        )}
      </header>

      {/* Team Innovexa Modal */}
      {showTeamModal && (
        <div
          className="fixed inset-0 z-50 flex items-center justify-center bg-black/45 backdrop-blur-xs p-4"
          onClick={() => setShowTeamModal(false)}
        >
          <div
            className="modal-pop-in w-full max-w-lg rounded-2xl border border-[#E4E5E7] bg-white p-6 shadow-xl space-y-4"
            onClick={(e) => e.stopPropagation()}
          >
            <div className="flex items-start justify-between gap-3">
              <div>
                <span className="rounded-full bg-emerald-50 px-2.5 py-0.5 text-[11px] font-bold text-[#108A00]">
                  We Code Coders • Round 2
                </span>
                <h2 className="mt-1.5 text-lg font-extrabold text-[#181818]">
                  Team Innovexa — BriefReady Architecture
                </h2>
              </div>
              <button
                type="button"
                onClick={() => {
                  triggerHaptic(6);
                  setShowTeamModal(false);
                }}
                className="haptic-btn rounded-full border border-[#E4E5E7] px-2.5 py-1 text-xs font-bold text-slate-600 hover:bg-slate-100 cursor-pointer"
              >
                Close
              </button>
            </div>

            <p className="text-xs text-[#404145] leading-relaxed">
              BriefReady enforces an evidence-first pipeline so software teams never treat guesses as client-confirmed scope.
            </p>

            <div className="grid grid-cols-1 sm:grid-cols-2 gap-2.5 text-xs">
              <div className="rounded-xl border border-[#E4E5E7] bg-[#F7F8FA] p-3">
                <p className="font-bold text-[#181818]">1. Rules & ML Engine</p>
                <p className="mt-0.5 text-[#62646A]">
                  Python rules + scikit-learn TF-IDF semantic matcher + optional Gemini/Claude.
                </p>
              </div>
              <div className="rounded-xl border border-[#E4E5E7] bg-[#F7F8FA] p-3">
                <p className="font-bold text-[#181818]">2. Evidence Validator</p>
                <p className="mt-0.5 text-[#62646A]">
                  Verifies quotes word-for-word; demotes unverified claims to Unclear.
                </p>
              </div>
              <div className="rounded-xl border border-[#E4E5E7] bg-[#F7F8FA] p-3">
                <p className="font-bold text-[#181818]">3. Scope Risk Radar</p>
                <p className="mt-0.5 text-[#62646A]">
                  Flags offline conflicts, unfinalized hardware, and missing sign-off rules.
                </p>
              </div>
              <div className="rounded-xl border border-[#E4E5E7] bg-[#F7F8FA] p-3">
                <p className="font-bold text-[#181818]">4. Live Milestones</p>
                <p className="mt-0.5 text-[#62646A]">
                  Every added deliverable is verified against the original text in real time.
                </p>
              </div>
            </div>

            <div className="flex flex-wrap items-center justify-end gap-2 pt-2 border-t border-[#F0F1F3]">
              <button
                type="button"
                onClick={() => {
                  triggerHaptic(10);
                  setShowTeamModal(false);
                  void handleNavScopeRiskRadar();
                }}
                className="haptic-btn rounded-full bg-[#14A800] px-4 py-2 text-xs font-semibold text-white hover:bg-[#108A00] cursor-pointer"
              >
                Try AquaShare Demo Now →
              </button>
            </div>
          </div>
        </div>
      )}

      {/* Hero Strip (shown cleanly before first analysis) */}
      {!analysis && (
        <section className="bg-gradient-to-br from-[#001E00] via-[#0B3B17] to-[#13544E] text-white">
          <div className="mx-auto max-w-7xl px-4 sm:px-6 lg:px-8 py-8 sm:py-10">
            <div className="max-w-3xl">
              <span className="inline-flex items-center gap-1.5 rounded-full bg-white/10 px-3 py-1 text-[11px] font-semibold text-emerald-200 mb-3">
                Evidence-First Project Scoping
              </span>
              <h1 className="text-2xl sm:text-3xl font-extrabold tracking-tight leading-tight">
                Turn vague client messages into verified, client-ready project briefs.
              </h1>
              <p className="mt-2.5 text-sm text-emerald-100/90 leading-relaxed">
                Separate confirmed quotes from vague assumptions, surface hidden scope risks before signing a contract, and export prioritized client questions in seconds.
              </p>

              {/* 3-Step Interactive Marketplace Flow Strip */}
              <div className="mt-5 grid grid-cols-1 sm:grid-cols-3 gap-2.5 text-xs">
                <button
                  type="button"
                  onClick={() =>
                    document.getElementById('client-request-input')?.focus()
                  }
                  className="haptic-btn text-left rounded-xl bg-white/10 hover:bg-white/15 backdrop-blur-xs px-3.5 py-2.5 border border-white/10 cursor-pointer"
                >
                  <span className="font-bold text-emerald-300">01. Paste Request</span>
                  <p className="mt-0.5 text-emerald-50/80">Drop any raw email, chat, or RFP note.</p>
                </button>
                <button
                  type="button"
                  onClick={() => void handleNavEvidenceVerifier()}
                  className="haptic-btn text-left rounded-xl bg-white/10 hover:bg-white/15 backdrop-blur-xs px-3.5 py-2.5 border border-white/10 cursor-pointer"
                >
                  <span className="font-bold text-emerald-300">02. Verify Quotes & Risks</span>
                  <p className="mt-0.5 text-emerald-50/80">Every fact requires word-for-word proof.</p>
                </button>
                <button
                  type="button"
                  onClick={() => void handleNavScopeRiskRadar()}
                  className="haptic-btn text-left rounded-xl bg-white/10 hover:bg-white/15 backdrop-blur-xs px-3.5 py-2.5 border border-white/10 cursor-pointer"
                >
                  <span className="font-bold text-emerald-300">03. Scope Risk Radar</span>
                  <p className="mt-0.5 text-emerald-50/80">Spot conflicts & finalize milestones.</p>
                </button>
              </div>
            </div>
          </div>
        </section>
      )}

      {/* Main Responsive Workspace */}
      <main id="workspace-top" className="scroll-mt-20 flex-1 mx-auto w-full max-w-7xl px-4 sm:px-6 lg:px-8 py-6">
        <div className="grid grid-cols-1 lg:grid-cols-12 gap-6 items-start">
          {/* Left Sticky Column: Composer + Evidence Viewer */}
          <div className="lg:col-span-5 lg:sticky lg:top-20">
            <RequestInputPanel
              inputText={inputText}
              onInputChange={setInputText}
              analysedText={analysedText}
              vaguePhrases={analysis?.vague_phrases ?? []}
              activeHighlight={activeHighlight}
              spotlightEvidence={spotlightEvidence}
              onClearHighlight={() => {
                triggerHaptic(6);
                setActiveHighlight(null);
              }}
              onLoadSample={handleLoadSample}
              onAnalyse={handleAnalyse}
              isLoading={isLoading}
              error={error}
            />
          </div>

          {/* Right Column: Sample Catalog OR Structured Workspace */}
          <div
            id="right-workspace"
            className={`scroll-mt-20 lg:col-span-7 space-y-4 rounded-2xl transition-all ${
              spotlightRight ? 'section-spotlight-active ring-2 ring-[#14A800]/50 p-1 -m-1' : ''
            }`}
          >
            {!analysis || !liveReadiness || !finalBrief ? (
              <section className="space-y-4">
                <div className="flex items-center justify-between">
                  <div>
                    <h2 className="text-base font-bold text-[#181818]">
                      Explore Sample Client Briefs
                    </h2>
                    <p className="text-xs text-[#62646A]">
                      Click any card below to load a realistic client message into the composer.
                    </p>
                  </div>
                </div>

                {/* Fiverr Gig / Upwork Project Catalog Grid */}
                <div className="grid grid-cols-1 sm:grid-cols-2 gap-3.5">
                  {SAMPLE_REQUESTS.map((preset) => (
                    <button
                      key={preset.id}
                      type="button"
                      onClick={() => handleLoadSample(preset)}
                      className="haptic-btn text-left group rounded-2xl border border-[#E4E5E7] bg-white p-4 shadow-xs hover:border-[#14A800] hover:shadow-md cursor-pointer flex flex-col justify-between"
                    >
                      <div>
                        <div className="flex items-center justify-between gap-2 mb-2">
                          <span className="rounded-full bg-emerald-50 px-2.5 py-0.5 text-[10px] font-bold uppercase tracking-wide text-[#108A00]">
                            {preset.tag}
                          </span>
                          <span className="text-[11px] font-semibold text-[#14A800] opacity-0 group-hover:opacity-100 transition-opacity">
                            Load brief →
                          </span>
                        </div>
                        <h3 className="text-sm font-bold text-[#181818] group-hover:text-[#108A00] transition-colors">
                          {preset.label}
                        </h3>
                        <p className="mt-1 text-xs text-[#62646A] leading-relaxed">
                          {preset.subtitle}
                        </p>
                      </div>
                      <div className="mt-3 pt-2.5 border-t border-[#F0F1F3] flex items-center justify-between text-[11px] font-semibold text-[#404145]">
                        <span>{preset.meta}</span>
                        <span className="text-[#108A00]">Try sample</span>
                      </div>
                    </button>
                  ))}
                </div>

                {/* Honesty Guarantee Callout */}
                <div className="rounded-2xl border border-[#E4E5E7] bg-white p-5 shadow-xs">
                  <h3 className="text-sm font-bold text-[#181818] mb-2">
                    How BriefReady Protects Your Team
                  </h3>
                  <div className="grid grid-cols-1 sm:grid-cols-3 gap-3 text-xs">
                    <div className="rounded-xl bg-[#F7F8FA] p-3">
                      <span className="font-bold text-[#108A00]">Verified Quotes Only</span>
                      <p className="mt-1 text-[#62646A]">
                        Confirmed items must match the client’s exact words.
                      </p>
                    </div>
                    <div className="rounded-xl bg-[#F7F8FA] p-3">
                      <span className="font-bold text-amber-700">Conflict & Risk Detection</span>
                      <p className="mt-1 text-[#62646A]">
                        Flags contradictions and unfinalized tech dependencies early.
                      </p>
                    </div>
                    <div className="rounded-xl bg-[#F7F8FA] p-3">
                      <span className="font-bold text-[#181818]">No Fake AI Mode</span>
                      <p className="mt-1 text-[#62646A]">
                        Runs transparently on local ML + rules when no API key is set.
                      </p>
                    </div>
                  </div>
                </div>
              </section>
            ) : (
              <>
                {analysis.notices.length > 0 && (
                  <div
                    role="status"
                    className="rounded-2xl border border-emerald-200 bg-emerald-50/70 px-4 py-3 text-xs text-[#181818]"
                  >
                    <p className="font-bold text-[#108A00] mb-1">Transparency Notice</p>
                    <ul className="list-disc pl-4 space-y-0.5 text-[#404145]">
                      {analysis.notices.map((notice, idx) => (
                        <li key={idx}>{notice}</li>
                      ))}
                    </ul>
                  </div>
                )}

                {/* Upwork-style Tab Navigation with Haptics */}
                <nav
                  aria-label="BriefReady dashboard views"
                  className="flex flex-wrap gap-1 rounded-2xl border border-[#E4E5E7] bg-white p-1.5 shadow-xs"
                >
                  {(
                    [
                      { id: 'dashboard', label: 'Overview & Scope' },
                      { id: 'questions', label: `Client Questions (${questions.length})` },
                      { id: 'risks', label: `Scope Risk Radar (${risks.length})` },
                      { id: 'brief', label: 'Milestones & Brief' },
                    ] as const
                  ).map((tab) => (
                    <button
                      key={tab.id}
                      type="button"
                      onClick={() => {
                        triggerHaptic(8);
                        setActiveTab(tab.id);
                        setActiveNav(tab.id === 'risks' ? 'risks' : 'workspace');
                      }}
                      className={`haptic-btn flex-1 min-w-[130px] rounded-xl px-3 py-2 text-xs font-bold cursor-pointer ${
                        activeTab === tab.id
                          ? 'bg-[#181818] text-white shadow-xs'
                          : 'text-[#62646A] hover:bg-[#F7F8FA] hover:text-[#181818]'
                      }`}
                    >
                      {tab.label}
                    </button>
                  ))}
                </nav>

                {activeTab === 'dashboard' && (
                  <div className="space-y-4">
                    <ReadinessBar
                      readiness={liveReadiness}
                      projectType={analysis.project_type}
                      confirmedCount={confirmedItems.length}
                      unclearCount={unclearItems.length}
                      missingCount={missingItems.length}
                    />

                    <VagueAndContradictionsPanel
                      vaguePhrases={analysis.vague_phrases}
                      contradictions={analysis.contradictions}
                      onHighlightSpan={(span) => {
                        triggerHaptic(6);
                        setActiveNav('evidence');
                        setActiveHighlight(span);
                        flashEvidenceSpotlight();
                      }}
                    />

                    <BucketSection
                      status="confirmed"
                      items={confirmedItems}
                      activeHighlight={activeHighlight}
                      onSelectItem={handleSelectItem}
                      onEditItem={handleEditItem}
                      onMoveItem={handleMoveItem}
                    />

                    <BucketSection
                      status="unclear"
                      items={unclearItems}
                      activeHighlight={activeHighlight}
                      onSelectItem={handleSelectItem}
                      onEditItem={handleEditItem}
                      onMoveItem={handleMoveItem}
                    />

                    <BucketSection
                      status="missing"
                      items={missingItems}
                      activeHighlight={activeHighlight}
                      onSelectItem={handleSelectItem}
                      onEditItem={handleEditItem}
                      onMoveItem={handleMoveItem}
                    />
                  </div>
                )}

                {activeTab === 'questions' && (
                  <QuestionsList
                    questions={questions}
                    answeredMap={answeredQuestions}
                    onToggle={(id) => {
                      triggerHaptic(6);
                      setAnsweredQuestions((prev) => ({ ...prev, [id]: !prev[id] }));
                    }}
                    exportFormat={exportFormat}
                    onFormatChange={(fmt) => {
                      triggerHaptic(5);
                      setExportFormat(fmt);
                    }}
                    onCopyQuestions={async () => {
                      triggerHaptic(10);
                      const text = formatClientQuestions(
                        questions,
                        answeredQuestions,
                        exportFormat
                      );
                      await writeToClipboard(text);
                    }}
                  />
                )}

                {activeTab === 'risks' && (
                  <ScopeRiskRadar
                    risks={risks}
                    onHighlightSpan={(span) => {
                      triggerHaptic(6);
                      setActiveNav('evidence');
                      setActiveHighlight(span);
                      flashEvidenceSpotlight();
                      document.getElementById('evidence-viewer')?.scrollIntoView({
                        behavior: 'smooth',
                        block: 'center',
                      });
                    }}
                  />
                )}

                {activeTab === 'brief' && (
                  <DeliverablesAndBriefPanel
                    deliverables={deliverables}
                    checkedMap={checkedDeliverables}
                    onToggleDeliverable={handleToggleDeliverable}
                    onAddDeliverable={handleAddDeliverable}
                    onEditDeliverable={handleEditDeliverable}
                    onRemoveDeliverable={handleRemoveDeliverable}
                    onHighlightSpan={(span) => {
                      triggerHaptic(6);
                      setActiveNav('evidence');
                      setActiveHighlight(span);
                      flashEvidenceSpotlight();
                      document.getElementById('evidence-viewer')?.scrollIntoView({
                        behavior: 'smooth',
                        block: 'center',
                      });
                    }}
                    isEvaluatingDeliverable={isEvaluatingDeliverable}
                    deliverableError={deliverableError}
                    finalBrief={finalBrief}
                    onUpdateBriefSection={handleUpdateBriefSection}
                    exportFormat={exportFormat}
                    onFormatChange={(fmt) => {
                      triggerHaptic(5);
                      setExportFormat(fmt);
                    }}
                    onCopyBrief={async () => {
                      triggerHaptic(10);
                      const text = formatFullBrief(
                        finalBrief,
                        liveReadiness,
                        deliverables,
                        checkedDeliverables,
                        exportFormat
                      );
                      await writeToClipboard(text);
                    }}
                  />
                )}
              </>
            )}
          </div>
        </div>
      </main>

      <footer className="border-t border-[#E4E5E7] bg-white py-5">
        <div className="mx-auto max-w-7xl px-4 sm:px-6 lg:px-8 flex flex-wrap items-center justify-between gap-2 text-xs text-[#62646A]">
          <p className="font-semibold text-[#181818]">
            How it works: Every confirmed requirement is checked word-for-word against your original text.
          </p>
          <p>BriefReady • Team Innovexa (We Code Coders Round 2)</p>
        </div>
      </footer>
    </div>
  );
}

export default App;
