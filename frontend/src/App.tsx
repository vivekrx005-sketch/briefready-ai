import { useEffect, useMemo, useRef, useState } from 'react';
import {
  analyzeRequest,
  ApiError,
  evaluateDeliverable,
  fetchEngineStatus,
  recalculateBrief,
  resolveBriefConflict,
  runTrustBenchmark,
  submitClientReply,
  updateProjectTypeChecklist,
} from './api/analyze';
import { BucketSection } from './components/BucketSection';
import { ClientReplyPanel } from './components/ClientReplyPanel';
import { ConflictResolutionPanel } from './components/ConflictResolutionPanel';
import { DeliverablesAndBriefPanel } from './components/DeliverablesAndBriefPanel';
import { ProjectTypeChecklistPanel } from './components/ProjectTypeChecklistPanel';
import { QuestionsList } from './components/QuestionsList';
import { ReadinessBar } from './components/ReadinessBar';
import { RequestInputPanel } from './components/RequestInputPanel';
import { ScopeRiskRadar } from './components/ScopeRiskRadar';
import { TrustReportPanel } from './components/TrustReportPanel';
import { VagueAndContradictionsPanel } from './components/VagueAndContradictionsPanel';
import { SAMPLE_REQUESTS, SamplePreset } from './data/sampleRequests';
import {
  AnalyzeResponse,
  ChecklistItem,
  ClientQuestionItem,
  ClientReplyResponse,
  ContradictionItem,
  DeliverableItem,
  EngineStatusResponse,
  FinalBriefDraft,
  HighlightSpan,
  ProjectType,
  ProviderChoice,
  ReadinessBreakdown,
  RequirementItem,
  RequirementStatus,
  RiskRadarItem,
  SupersededItem,
  TrustBenchmarkResponse,
  TrustReportSummary,
} from './types/brief';
import {
  downloadMarkdownBrief,
  exportBriefToPdf,
  ExportFormat,
  formatClientQuestions,
  formatFullBrief,
} from './utils/export';
import {
  DEFAULT_THEME_ID,
  loadSavedTheme,
  THEME_LIST,
  THEME_STORAGE_KEY,
  ThemeId,
  THEMES,
} from './utils/vibes';

type WorkspaceTab = 'dashboard' | 'questions' | 'risks' | 'brief' | 'trust';
type TopNavSection = 'workspace' | 'evidence' | 'risks' | 'reply' | 'trust';

const STORAGE_KEY = 'briefready_round3_workspace_v1';
const SAVED_BRIEFS_KEY = 'briefready_round3_saved_briefs_v1';

interface PersistedWorkspace {
  inputText: string;
  analysedText: string | null;
  analysis: AnalyzeResponse | null;
  items: RequirementItem[];
  checklist: ChecklistItem[];
  contradictions: ContradictionItem[];
  questions: ClientQuestionItem[];
  risks: RiskRadarItem[];
  deliverables: DeliverableItem[];
  finalBrief: FinalBriefDraft | null;
  readiness: ReadinessBreakdown | null;
  trustReport: TrustReportSummary | null;
  supersededItems?: SupersededItem[];
  replyDraft: string;
  replyResult: ClientReplyResponse | null;
  lastReplyChunk: string | null;
  checkedDeliverables: Record<string, boolean>;
  answeredQuestions: Record<string, boolean>;
  activeTab: WorkspaceTab;
}

interface SavedBriefEntry {
  id: string;
  title: string;
  updatedAt: string;
  projectType: ProjectType;
  score: number;
  workspace: PersistedWorkspace;
}

function loadSavedBriefs(): SavedBriefEntry[] {
  try {
    const raw = window.localStorage.getItem(SAVED_BRIEFS_KEY);
    if (!raw) return [];
    const parsed = JSON.parse(raw);
    return Array.isArray(parsed) ? (parsed as SavedBriefEntry[]) : [];
  } catch {
    return [];
  }
}

function loadPersistedWorkspace(): Partial<PersistedWorkspace> | null {
  try {
    const raw = window.localStorage.getItem(STORAGE_KEY);
    if (!raw) return null;
    return JSON.parse(raw) as Partial<PersistedWorkspace>;
  } catch {
    return null;
  }
}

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
  const initialSaved = useMemo(() => loadPersistedWorkspace(), []);

  const [inputText, setInputText] = useState<string>(initialSaved?.inputText ?? '');
  const [analysedText, setAnalysedText] = useState<string | null>(
    initialSaved?.analysedText ?? null
  );
  const [analysis, setAnalysis] = useState<AnalyzeResponse | null>(
    initialSaved?.analysis ?? null
  );
  const [items, setItems] = useState<RequirementItem[]>(initialSaved?.items ?? []);
  const [checklist, setChecklist] = useState<ChecklistItem[]>(initialSaved?.checklist ?? []);
  const [contradictions, setContradictions] = useState<ContradictionItem[]>(
    initialSaved?.contradictions ?? initialSaved?.analysis?.contradictions ?? []
  );
  const [resolvingConflictId, setResolvingConflictId] = useState<string | null>(null);
  const [conflictError, setConflictError] = useState<string | null>(null);
  const [questions, setQuestions] = useState<ClientQuestionItem[]>(
    initialSaved?.questions ?? []
  );
  const [risks, setRisks] = useState<RiskRadarItem[]>(initialSaved?.risks ?? []);
  const [deliverables, setDeliverables] = useState<DeliverableItem[]>(
    initialSaved?.deliverables ?? []
  );
  const [finalBrief, setFinalBrief] = useState<FinalBriefDraft | null>(
    initialSaved?.finalBrief ?? null
  );
  const [readiness, setReadiness] = useState<ReadinessBreakdown | null>(
    initialSaved?.readiness ?? null
  );
  const [trustReport, setTrustReport] = useState<TrustReportSummary | null>(
    initialSaved?.trustReport ?? null
  );
  const [supersededItems, setSupersededItems] = useState<SupersededItem[]>(
    initialSaved?.supersededItems ?? initialSaved?.analysis?.superseded_items ?? []
  );

  // Client Reply Loop state
  const [replyDraft, setReplyDraft] = useState<string>(initialSaved?.replyDraft ?? '');
  const [replyResult, setReplyResult] = useState<ClientReplyResponse | null>(
    initialSaved?.replyResult ?? null
  );
  const [lastReplyChunk, setLastReplyChunk] = useState<string | null>(
    initialSaved?.lastReplyChunk ?? null
  );
  const [isSubmittingReply, setIsSubmittingReply] = useState(false);
  const [replyError, setReplyError] = useState<string | null>(null);
  const [successNotice, setSuccessNotice] = useState<string | null>(null);
  const [savedBriefs, setSavedBriefs] = useState<SavedBriefEntry[]>(() => loadSavedBriefs());

  // Trust Benchmark state
  const [benchmark, setBenchmark] = useState<TrustBenchmarkResponse | null>(null);
  const [isRunningBenchmark, setIsRunningBenchmark] = useState(false);
  const [benchmarkError, setBenchmarkError] = useState<string | null>(null);

  // Project-Type override state
  const [isUpdatingProjectType, setIsUpdatingProjectType] = useState(false);
  const [moveWarning, setMoveWarning] = useState<string | null>(null);

  const [checkedDeliverables, setCheckedDeliverables] = useState<Record<string, boolean>>(
    initialSaved?.checkedDeliverables ?? {}
  );
  const [answeredQuestions, setAnsweredQuestions] = useState<Record<string, boolean>>(
    initialSaved?.answeredQuestions ?? {}
  );
  const [activeHighlight, setActiveHighlight] = useState<HighlightSpan | null>(null);
  const [activeTab, setActiveTab] = useState<WorkspaceTab>(
    initialSaved?.activeTab ?? 'dashboard'
  );
  const [activeNav, setActiveNav] = useState<TopNavSection>('workspace');
  const [spotlightEvidence, setSpotlightEvidence] = useState(false);
  const [spotlightRight, setSpotlightRight] = useState(false);
  const [showTeamModal, setShowTeamModal] = useState(false);
  const [exportFormat, setExportFormat] = useState<ExportFormat>('markdown');
  const [isLoading, setIsLoading] = useState(false);
  const [isEvaluatingDeliverable, setIsEvaluatingDeliverable] = useState(false);
  const [deliverableError, setDeliverableError] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  // Backend & AI/ML engine state (never persisted with API key)
  const [engineStatus, setEngineStatus] = useState<EngineStatusResponse | null>(null);
  const [provider, setProvider] = useState<ProviderChoice>('auto');
  const [runtimeApiKey, setRuntimeApiKey] = useState<string>('');
  const [showModelSettings, setShowModelSettings] = useState(false);
  const [theme, setTheme] = useState<ThemeId>(() => loadSavedTheme());
  const activeTheme = THEMES[theme] ?? THEMES[DEFAULT_THEME_ID];

  useEffect(() => {
    document.documentElement.dataset.theme = theme;
    try {
      window.localStorage.setItem(THEME_STORAGE_KEY, theme);
    } catch {
      // Ignore storage errors
    }
  }, [theme]);

  // Synchronous duplicate-submission guards & stale-recalc abort control
  const isAnalyzingRef = useRef(false);
  const isReplyingRef = useRef(false);
  const isBenchmarkingRef = useRef(false);
  const recalcAbortRef = useRef<AbortController | null>(null);
  const recalcSeqRef = useRef(0);

  useEffect(() => {
    fetchEngineStatus()
      .then((status) => setEngineStatus(status))
      .catch(() => setEngineStatus(null));

    if (initialSaved?.analysedText && initialSaved?.analysis && initialSaved?.items?.length) {
      void syncWithBackendRecalculate(initialSaved.items, {
        originalRequest: initialSaved.analysedText,
        clientReply: initialSaved.replyResult?.client_reply ?? null,
        projectType: initialSaved.analysis.project_type,
        contradictions: initialSaved.contradictions ?? initialSaved.analysis.contradictions ?? [],
        vaguePhrases: initialSaved.analysis.vague_phrases ?? [],
      });
    }
    // Run once on initial mount to check backend status and revalidate restored local state.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  // Persist non-sensitive workspace state across page refreshes (local browser storage only)
  useEffect(() => {
    try {
      const payload: PersistedWorkspace = {
        inputText,
        analysedText,
        analysis,
        items,
        checklist,
        contradictions,
        questions,
        risks,
        deliverables,
        finalBrief,
        readiness,
        trustReport,
        supersededItems,
        replyDraft,
        replyResult,
        lastReplyChunk,
        checkedDeliverables,
        answeredQuestions,
        activeTab,
      };
      window.localStorage.setItem(STORAGE_KEY, JSON.stringify(payload));

      if (analysedText && analysis && readiness) {
        const entryId = analysedText.trim().slice(0, 80);
        const title =
          analysedText.trim().split(/[\r\n]+/)[0].slice(0, 56) || 'Untitled Brief';
        const nextEntry: SavedBriefEntry = {
          id: entryId,
          title,
          updatedAt: new Date().toISOString(),
          projectType: analysis.project_type,
          score: readiness.score,
          workspace: payload,
        };
        setSavedBriefs((prev) => {
          const filtered = prev.filter((item) => item.id !== entryId);
          const updated = [nextEntry, ...filtered].slice(0, 6);
          try {
            window.localStorage.setItem(SAVED_BRIEFS_KEY, JSON.stringify(updated));
          } catch {
            // Ignore quota errors
          }
          return updated;
        });
      }
    } catch {
      // Ignore storage quota errors
    }
  }, [
    inputText,
    analysedText,
    analysis,
    items,
    checklist,
    contradictions,
    questions,
    risks,
    deliverables,
    finalBrief,
    readiness,
    trustReport,
    supersededItems,
    replyDraft,
    replyResult,
    lastReplyChunk,
    checkedDeliverables,
    answeredQuestions,
    activeTab,
  ]);

  const flashEvidenceSpotlight = () => {
    setSpotlightEvidence(true);
    window.setTimeout(() => setSpotlightEvidence(false), 1150);
  };

  const flashRightSpotlight = () => {
    setSpotlightRight(true);
    window.setTimeout(() => setSpotlightRight(false), 1150);
  };

  const applyAnalyzeResponse = (
    result: AnalyzeResponse,
    targetTab: WorkspaceTab = 'dashboard'
  ) => {
    setAnalysis(result);
    setItems(result.items);
    setChecklist(result.checklist);
    setContradictions(result.contradictions);
    setConflictError(null);
    setQuestions(result.questions);
    setRisks(result.risks);
    setDeliverables(result.deliverables);
    setFinalBrief(result.final_brief);
    setReadiness(result.readiness);
    setTrustReport(result.trust_report);
    setSupersededItems(result.superseded_items ?? []);
    setActiveTab(targetTab);
  };

  const highlightAndScrollToEvidence = (span: HighlightSpan) => {
    triggerHaptic(6);
    setActiveNav('evidence');
    setActiveHighlight(span);
    flashEvidenceSpotlight();
    window.setTimeout(() => {
      document.getElementById('evidence-viewer')?.scrollIntoView({
        behavior: 'smooth',
        block: 'center',
      });
    }, 30);
  };

  const handleLoadSample = (sample: SamplePreset) => {
    triggerHaptic(8);
    setInputText(sample.text);
    setReplyDraft(sample.suggestedReply ?? '');
    setError(null);
    setReplyError(null);
    setMoveWarning(null);
  };

  const handleReopenSavedBrief = (entry: SavedBriefEntry) => {
    triggerHaptic(8);
    const w = entry.workspace;
    setInputText(w.inputText);
    setAnalysedText(w.analysedText);
    setAnalysis(w.analysis);
    setItems(w.items);
    setChecklist(w.checklist);
    setContradictions(w.contradictions ?? w.analysis?.contradictions ?? []);
    setConflictError(null);
    setQuestions(w.questions);
    setRisks(w.risks);
    setDeliverables(w.deliverables ?? []);
    setFinalBrief(w.finalBrief ?? null);
    setReadiness(w.readiness ?? null);
    setTrustReport(w.trustReport ?? null);
    setSupersededItems(w.supersededItems ?? w.analysis?.superseded_items ?? []);
    setReplyDraft(w.replyDraft ?? '');
    setReplyResult(w.replyResult ?? null);
    setLastReplyChunk(w.lastReplyChunk ?? null);
    setCheckedDeliverables(w.checkedDeliverables ?? {});
    setAnsweredQuestions(w.answeredQuestions ?? {});
    setActiveHighlight(null);
    setActiveTab(w.activeTab ?? 'dashboard');
    setError(null);
    setReplyError(null);
    setMoveWarning(null);
    setSuccessNotice(`Reopened locally saved brief: "${entry.title}"`);
    if (w.analysedText && w.analysis && w.items) {
      void syncWithBackendRecalculate(w.items, {
        originalRequest: w.analysedText,
        clientReply: w.replyResult?.client_reply ?? null,
        projectType: w.analysis.project_type,
        contradictions: w.contradictions ?? w.analysis.contradictions ?? [],
        vaguePhrases: w.analysis.vague_phrases ?? [],
      });
    }
  };

  const handleResetWorkspace = () => {
    triggerHaptic(8);
    recalcAbortRef.current?.abort();
    recalcAbortRef.current = null;
    setInputText('');
    setAnalysedText(null);
    setAnalysis(null);
    setItems([]);
    setChecklist([]);
    setContradictions([]);
    setConflictError(null);
    setResolvingConflictId(null);
    setQuestions([]);
    setRisks([]);
    setDeliverables([]);
    setFinalBrief(null);
    setReadiness(null);
    setTrustReport(null);
    setSupersededItems([]);
    setReplyDraft('');
    setReplyResult(null);
    setLastReplyChunk(null);
    setCheckedDeliverables({});
    setAnsweredQuestions({});
    setActiveHighlight(null);
    setError(null);
    setReplyError(null);
    setMoveWarning(null);
    setSuccessNotice(null);
    setActiveTab('dashboard');
    setActiveNav('workspace');
    try {
      window.localStorage.removeItem(STORAGE_KEY);
    } catch {
      // Ignore
    }
    window.scrollTo({ top: 0, behavior: 'smooth' });
  };

  const runAnalysisForText = async (
    textToAnalyze: string,
    targetTab: WorkspaceTab = 'dashboard',
    afterAnalyze?: () => void
  ) => {
    if (isAnalyzingRef.current) return;

    const trimmed = textToAnalyze.trim();
    if (!trimmed) {
      setError('Please paste a client project request before clicking Analyze Brief.');
      return;
    }
    if (textToAnalyze.length > 8000) {
      setError('Request exceeds the 8,000 character limit.');
      return;
    }

    isAnalyzingRef.current = true;
    setIsLoading(true);
    setError(null);
    setDeliverableError(null);
    setReplyError(null);
    setMoveWarning(null);
    setSuccessNotice(null);

    try {
      const result = await analyzeRequest(textToAnalyze, {
        provider,
        apiKey: runtimeApiKey,
      });
      setAnalysedText(textToAnalyze);
      setReplyResult(null);
      setLastReplyChunk(null);
      applyAnalyzeResponse(result, targetTab);
      setCheckedDeliverables({});
      setAnsweredQuestions({});
      setActiveHighlight(null);
      setSuccessNotice(
        `Brief checked (${result.readiness.confirmed_count} confirmed, ${result.readiness.unclear_count} unclear, ${result.readiness.missing_count} missing).`
      );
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
      isAnalyzingRef.current = false;
      setIsLoading(false);
    }
  };

  const handleAnalyse = async () => {
    triggerHaptic(12);
    setActiveNav('workspace');
    await runAnalysisForText(inputText, 'dashboard');
  };

  // Client Reply Loop handler (Feature 1)
  const handleSubmitClientReply = async (replyText: string) => {
    if (!analysedText || !analysis || isReplyingRef.current) return;

    const cleanChunk = replyText.trim();
    if (!cleanChunk) return;
    if (lastReplyChunk && lastReplyChunk === cleanChunk) {
      setReplyError(
        'This exact client reply was just processed. Paste new answers to run another update.'
      );
      return;
    }

    // Support repeated client replies by preserving prior reply rounds alongside new answers
    const previousReply = replyResult?.client_reply ?? null;
    const combinedReply = previousReply
      ? `${previousReply.trim()}\n\n${cleanChunk}`
      : cleanChunk;

    isReplyingRef.current = true;
    setIsSubmittingReply(true);
    setReplyError(null);
    setMoveWarning(null);
    setSuccessNotice(null);
    triggerHaptic(10);

    try {
      const res = await submitClientReply({
        originalRequest: analysedText,
        clientReply: combinedReply,
        previousReply,
        replyHistory: replyResult?.reply_history ?? analysis.reply_history ?? [],
        previousReadinessScore: readiness?.score ?? analysis.readiness.score,
        projectTypeOverride:
          analysis.project_type !== analysis.detected_project_type
            ? analysis.project_type
            : null,
        provider,
        apiKey: runtimeApiKey,
      });
      setReplyResult(res);
      setLastReplyChunk(cleanChunk);
      applyAnalyzeResponse(res.analysis, 'dashboard');
      setReplyDraft('');
      setSuccessNotice(res.change_summary);
    } catch (err) {
      // Preserve existing analysis intact if reply submission fails
      setReplyError(
        err instanceof Error
          ? err.message
          : 'Failed to process client reply. Existing brief has been preserved.'
      );
    } finally {
      isReplyingRef.current = false;
      setIsSubmittingReply(false);
    }
  };

  // Project-Type Manual Correction handler (Feature 2)
  const handleChangeProjectType = async (nextType: ProjectType) => {
    if (!analysedText || !analysis || isUpdatingProjectType) return;
    setIsUpdatingProjectType(true);
    setError(null);
    setSuccessNotice(null);
    triggerHaptic(8);

    try {
      const updated = await updateProjectTypeChecklist({
        requestText: analysedText,
        clientReply: replyResult?.client_reply ?? null,
        projectType: nextType,
        provider,
        apiKey: runtimeApiKey,
      });
      applyAnalyzeResponse(updated, activeTab);
      setSuccessNotice(`Switched checklist & questions to ${nextType.toUpperCase()}.`);
    } catch (err) {
      setError(
        err instanceof Error ? err.message : 'Failed to update project-type checklist.'
      );
    } finally {
      setIsUpdatingProjectType(false);
    }
  };

  // Trust Benchmark handler (Feature 3)
  const handleRunTrustBenchmark = async () => {
    if (isBenchmarkingRef.current) return;
    isBenchmarkingRef.current = true;
    setIsRunningBenchmark(true);
    setBenchmarkError(null);
    triggerHaptic(10);

    try {
      const res = await runTrustBenchmark();
      setBenchmark(res);
    } catch (err) {
      setBenchmarkError(
        err instanceof Error ? err.message : 'Failed to run 20-request Trust Benchmark.'
      );
    } finally {
      isBenchmarkingRef.current = false;
      setIsRunningBenchmark(false);
    }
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

  const handleNavReplyLoop = async () => {
    triggerHaptic(10);
    setActiveNav('reply');
    if (analysis) {
      setActiveTab('dashboard');
      window.setTimeout(() => {
        document.getElementById('client-reply-loop')?.scrollIntoView({
          behavior: 'smooth',
          block: 'center',
        });
      }, 50);
      return;
    }
    const bakerySample = SAMPLE_REQUESTS[1];
    setInputText(bakerySample.text);
    setReplyDraft(bakerySample.suggestedReply ?? '');
    await runAnalysisForText(bakerySample.text, 'dashboard', () => {
      document.getElementById('client-reply-loop')?.scrollIntoView({
        behavior: 'smooth',
        block: 'center',
      });
    });
  };

  const handleNavTrustReport = () => {
    triggerHaptic(10);
    setActiveNav('trust');
    setActiveTab('trust');
    window.setTimeout(() => {
      document.getElementById('right-workspace')?.scrollIntoView({
        behavior: 'smooth',
        block: 'start',
      });
      flashRightSpotlight();
    }, 40);
  };

  const handleSelectItem = (item: RequirementItem) => {
    if (item.quote === null || item.start === null || item.end === null) return;
    highlightAndScrollToEvidence({
      sourceId: item.id,
      start: item.start,
      end: item.end,
      quote: item.quote,
      source: item.source ?? 'original',
    });
  };

  const syncWithBackendRecalculate = async (
    nextItems: RequirementItem[],
    overrideContext?: {
      originalRequest: string;
      clientReply: string | null;
      projectType: ProjectType;
      contradictions: ContradictionItem[];
      vaguePhrases: AnalyzeResponse['vague_phrases'];
    }
  ) => {
    const targetRequest = overrideContext?.originalRequest ?? analysedText;
    const targetProjectType = overrideContext?.projectType ?? analysis?.project_type;
    if (!targetRequest || !targetProjectType) return;

    recalcAbortRef.current?.abort();
    const controller = new AbortController();
    recalcAbortRef.current = controller;
    const seq = ++recalcSeqRef.current;

    try {
      const res = await recalculateBrief({
        originalRequest: targetRequest,
        clientReply:
          overrideContext !== undefined
            ? overrideContext.clientReply
            : (replyResult?.client_reply ?? null),
        projectType: targetProjectType,
        items: nextItems,
        contradictions: overrideContext?.contradictions ?? contradictions,
        vaguePhrases: overrideContext?.vaguePhrases ?? (analysis?.vague_phrases ?? []),
        signal: controller.signal,
      });
      if (seq !== recalcSeqRef.current || controller.signal.aborted) return;
      setItems(res.items);
      setChecklist(res.checklist);
      const nextContradictions = res.contradictions ?? [];
      setContradictions(nextContradictions);
      setQuestions(res.questions);
      setRisks(res.risks);
      setDeliverables(res.deliverables);
      setReadiness(res.readiness);
      setFinalBrief(res.final_brief);
      setTrustReport(res.trust_report);
      setSupersededItems(res.superseded_items ?? []);
      setAnalysis((prev) =>
        prev
          ? {
              ...prev,
              items: res.items,
              checklist: res.checklist,
              contradictions: nextContradictions,
              questions: res.questions,
              risks: res.risks,
              deliverables: res.deliverables,
              readiness: res.readiness,
              final_brief: res.final_brief,
              trust_report: res.trust_report,
              superseded_items: res.superseded_items ?? prev.superseded_items,
            }
          : prev
      );
    } catch {
      // Keep local edited list if backend recalculation fails or was superseded by a newer request
    } finally {
      if (recalcAbortRef.current === controller) {
        recalcAbortRef.current = null;
      }
    }
  };

  const handleResolveConflict = async (
    conflictId: string,
    chosenSide: 'previous' | 'new'
  ) => {
    if (!analysedText || !analysis || resolvingConflictId) return;
    setResolvingConflictId(conflictId);
    setConflictError(null);
    setSuccessNotice(null);
    triggerHaptic(10);

    try {
      const res = await resolveBriefConflict({
        originalRequest: analysedText,
        clientReply: replyResult?.client_reply ?? null,
        projectType: analysis.project_type,
        items,
        contradictions,
        vaguePhrases: analysis.vague_phrases,
        conflictId,
        chosenSide,
      });
      setItems(res.items);
      setChecklist(res.checklist);
      const nextContradictions = res.contradictions ?? [];
      setContradictions(nextContradictions);
      setQuestions(res.questions);
      setRisks(res.risks);
      setDeliverables(res.deliverables);
      setReadiness(res.readiness);
      setFinalBrief(res.final_brief);
      setTrustReport(res.trust_report);
      setSupersededItems(res.superseded_items ?? []);
      setAnalysis((prev) =>
        prev
          ? {
              ...prev,
              items: res.items,
              checklist: res.checklist,
              contradictions: nextContradictions,
              questions: res.questions,
              risks: res.risks,
              deliverables: res.deliverables,
              readiness: res.readiness,
              final_brief: res.final_brief,
              trust_report: res.trust_report,
              superseded_items: res.superseded_items ?? prev.superseded_items,
            }
          : prev
      );
      setSuccessNotice(
        `Conflict resolved: Confirmed "${res.chosen_answer}" (Readiness now ${res.readiness.score}%).`
      );
    } catch (err) {
      setConflictError(
        err instanceof Error ? err.message : 'Failed to resolve conflict. Please try again.'
      );
    } finally {
      setResolvingConflictId(null);
    }
  };

  const handleEditItem = (id: string, newText: string) => {
    triggerHaptic(6);
    setMoveWarning(null);
    const nextItems = items.map((it) =>
      it.id === id
        ? {
            ...it,
            text: newText,
            manually_edited: true,
            original_text: it.original_text ?? it.text,
            verification_state: 'unverified' as const,
            rejection_reason: null,
          }
        : it
    );
    setItems(nextItems);
    void syncWithBackendRecalculate(nextItems);
  };

  const handleMoveItem = (id: string, nextStatus: RequirementStatus) => {
    triggerHaptic(8);
    const target = items.find((it) => it.id === id);
    if (!target) return;

    // Core honesty rule: NEVER promote an unquoted or rejected claim into Confirmed!
    if (
      nextStatus === 'confirmed' &&
      (!target.quote ||
        !target.quote.trim() ||
        target.verification_state === 'rejected' ||
        (target.manually_edited && target.verification_state !== 'client_verified'))
    ) {
      setMoveWarning(
        target.rejection_reason
          ? `Cannot mark "${target.text}" as Confirmed: ${target.rejection_reason}`
          : `Cannot mark "${target.text}" as Confirmed without verified client evidence. Paste a client reply with supporting evidence first.`
      );
      return;
    }

    setMoveWarning(null);
    const nextItems = items.map((it) =>
      it.id === id ? { ...it, status: nextStatus } : it
    );
    setItems(nextItems);
    void syncWithBackendRecalculate(nextItems);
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
        clientReply: replyResult?.client_reply ?? null,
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
        clientReply: replyResult?.client_reply ?? null,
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

  const liveReadiness = readiness ?? analysis?.readiness ?? null;

  const handleUpdateBriefSection = (key: keyof FinalBriefDraft, value: string | string[]) => {
    setFinalBrief((prev) => (prev ? { ...prev, [key]: value } : prev));
  };

  const navPillClass = (active: boolean) =>
    `haptic-btn relative rounded-full px-3.5 py-1.5 text-xs font-semibold cursor-pointer border ${
      active
        ? 'theme-active-pill border-transparent'
        : 'border-transparent text-[var(--br-text-secondary)] hover:bg-[var(--br-accent-soft)] hover:border-[var(--br-border)] hover:text-[var(--br-text-primary)]'
    }`;

  const showRightTrustViewWithoutAnalysis = !analysis && activeTab === 'trust';

  return (
    <div
      data-theme={theme}
      className="theme-shell min-h-screen flex flex-col transition-colors duration-300"
    >
      {/* Sticky Header with Navigation & Engine Controls */}
      <header className="theme-header sticky top-0 z-30 backdrop-blur-md border-b">
        <div className="mx-auto max-w-7xl px-4 sm:px-6 lg:px-8 h-16 flex items-center justify-between gap-3">
          <div className="flex items-center gap-4 lg:gap-5">
            <button
              type="button"
              onClick={handleResetWorkspace}
              className="haptic-btn flex items-center gap-2.5 cursor-pointer rounded-xl px-1 py-0.5"
              title="Reset BriefReady Workspace"
            >
              <span className={`flex h-8 w-8 items-center justify-center rounded-lg text-sm font-extrabold ${activeTheme.stepBadgeClass}`}>
                B
              </span>
              <span className="text-xl font-extrabold tracking-tight text-[var(--br-text-primary)]">
                BriefReady<span className={activeTheme.featureTitleClass}>.</span>
              </span>
            </button>

            <nav aria-label="Primary navigation" className="hidden md:flex items-center gap-1">
              <button
                type="button"
                onClick={handleNavBriefWorkspace}
                className={navPillClass(activeNav === 'workspace')}
              >
                Workspace
              </button>

              <button
                type="button"
                onClick={() => void handleNavEvidenceVerifier()}
                className={navPillClass(activeNav === 'evidence')}
              >
                Evidence
              </button>

              <button
                type="button"
                onClick={() => void handleNavReplyLoop()}
                className={navPillClass(activeNav === 'reply')}
              >
                Reply Loop
              </button>

              <button
                type="button"
                onClick={() => void handleNavScopeRiskRadar()}
                className={navPillClass(activeNav === 'risks')}
              >
                <span className="inline-flex items-center gap-1.5">
                  Risk Radar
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
                onClick={handleNavTrustReport}
                className={navPillClass(activeNav === 'trust')}
              >
                Trust Report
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
            {analysis && (
              <button
                type="button"
                onClick={handleResetWorkspace}
                className="haptic-btn hidden sm:inline-flex rounded-full border border-[var(--br-border)] bg-[var(--br-card)] px-3 py-1.5 text-xs font-semibold text-[var(--br-text-primary)] hover:border-[var(--br-border-strong)] cursor-pointer"
              >
                New Brief
              </button>
            )}

            <button
              type="button"
              onClick={() => {
                triggerHaptic(8);
                setShowModelSettings((prev) => !prev);
              }}
              className="haptic-btn inline-flex items-center gap-2 rounded-full border border-[var(--br-border)] bg-[var(--br-card)] px-3.5 py-1.5 font-semibold text-[var(--br-text-primary)] hover:border-[var(--br-border-strong)] cursor-pointer"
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
        <div className="md:hidden border-t border-[var(--br-border)] bg-[var(--br-bg-secondary)] px-4 py-2 flex items-center gap-1.5 overflow-x-auto">
          <button
            type="button"
            onClick={handleNavBriefWorkspace}
            className={`${navPillClass(activeNav === 'workspace')} shrink-0`}
          >
            Workspace
          </button>
          <button
            type="button"
            onClick={() => void handleNavEvidenceVerifier()}
            className={`${navPillClass(activeNav === 'evidence')} shrink-0`}
          >
            Evidence
          </button>
          <button
            type="button"
            onClick={() => void handleNavReplyLoop()}
            className={`${navPillClass(activeNav === 'reply')} shrink-0`}
          >
            Reply Loop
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
            onClick={handleNavTrustReport}
            className={`${navPillClass(activeNav === 'trust')} shrink-0`}
          >
            Trust Report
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
                    Optional Runtime API Key (memory only, never stored)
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
                <strong className="text-[#181818]">scikit-learn TF-IDF</strong> verifies added
                deliverables & falls back cleanly whenever an AI key is unavailable.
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
                  We Code Coders • Round 3 Final
                </span>
                <h2 className="mt-1.5 text-lg font-extrabold text-[#181818]">
                  Team Innovexa — BriefReady AI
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
              BriefReady enforces an evidence-first pipeline: if the client did not say it, it is
              never presented as a confirmed fact.
            </p>

            <div className="grid grid-cols-1 sm:grid-cols-2 gap-2.5 text-xs">
              <div className="rounded-xl border border-[#E4E5E7] bg-[#F7F8FA] p-3">
                <p className="font-bold text-[#181818]">1. Client Reply Loop</p>
                <p className="mt-0.5 text-[#62646A]">
                  Re-analyzes client answers, preserves original text, and tracks Missing → Confirmed transitions.
                </p>
              </div>
              <div className="rounded-xl border border-[#E4E5E7] bg-[#F7F8FA] p-3">
                <p className="font-bold text-[#181818]">2. Project-Type Checklists</p>
                <p className="mt-0.5 text-[#62646A]">
                  Separate 10-point checklists & contradiction rules for Website, Mobile App, and Design.
                </p>
              </div>
              <div className="rounded-xl border border-[#E4E5E7] bg-[#F7F8FA] p-3">
                <p className="font-bold text-[#181818]">3. Live Trust Report</p>
                <p className="mt-0.5 text-[#62646A]">
                  Real claim verification/rejection rates plus a 20-request live pipeline benchmark.
                </p>
              </div>
              <div className="rounded-xl border border-[#E4E5E7] bg-[#F7F8FA] p-3">
                <p className="font-bold text-[#181818]">4. Scope Risk & Export</p>
                <p className="mt-0.5 text-[#62646A]">
                  Pre-contract risk radar plus Markdown & PDF export with full quote traceability.
                </p>
              </div>
            </div>

            <div className="flex flex-wrap items-center justify-end gap-2 pt-2 border-t border-[#F0F1F3]">
              <button
                type="button"
                onClick={() => {
                  triggerHaptic(10);
                  setShowTeamModal(false);
                  handleNavTrustReport();
                }}
                className="haptic-btn rounded-full border border-[#E4E5E7] px-4 py-2 text-xs font-semibold text-[#181818] hover:bg-slate-50 cursor-pointer"
              >
                Open Trust Report
              </button>
              <button
                type="button"
                onClick={() => {
                  triggerHaptic(10);
                  setShowTeamModal(false);
                  void handleNavScopeRiskRadar();
                }}
                className="haptic-btn rounded-full bg-[#14A800] px-4 py-2 text-xs font-semibold text-white hover:bg-[#108A00] cursor-pointer"
              >
                Try AquaShare Demo →
              </button>
            </div>
          </div>
        </div>
      )}

      {/* Theme Selector Bar + Hero Showcase */}
      <section className={`transition-colors duration-300 ${activeTheme.heroSectionClass}`}>
        <div className="mx-auto max-w-7xl px-4 sm:px-6 lg:px-8 pt-5 pb-6">
          {/* Interactive 3-Theme Selector Cards */}
          <div
            role="radiogroup"
            aria-label="Select visual theme"
            className="mb-6 flex flex-col sm:flex-row items-stretch sm:items-center justify-center gap-2.5"
          >
            <span className={`text-xs font-semibold self-center sm:mr-1 ${activeTheme.subtitleClass}`}>
              Visual Theme:
            </span>
            <div className="grid grid-cols-1 sm:grid-cols-3 gap-2.5 w-full sm:w-auto">
              {THEME_LIST.map((item) => {
                const isSelected = theme === item.id;
                return (
                  <button
                    key={item.id}
                    type="button"
                    role="radio"
                    aria-checked={isSelected}
                    onClick={() => {
                      triggerHaptic(8);
                      setTheme(item.id);
                    }}
                    className={`haptic-btn flex items-center justify-between gap-3 rounded-xl px-3.5 py-2 text-left cursor-pointer border transition-all duration-200 ${
                      isSelected
                        ? `${item.primaryBtnClass} border-transparent ring-2 ring-white/25`
                        : 'border-[var(--br-border)] bg-[var(--br-card)]/85 text-[var(--br-text-primary)] hover:border-[var(--br-border-strong)]'
                    }`}
                  >
                    <div className="flex items-center gap-2.5 min-w-0">
                      <span
                        className="flex h-6 w-6 shrink-0 items-center justify-center rounded-lg border border-white/20 shadow-xs"
                        style={{
                          background: `linear-gradient(135deg, ${item.swatches.bg} 0%, ${item.swatches.primary} 55%, ${item.swatches.secondaryAccent} 100%)`,
                        }}
                      />
                      <div className="min-w-0">
                        <span className="block text-xs font-bold leading-tight truncate">
                          {item.label}
                        </span>
                        <span
                          className={`block text-[10px] truncate ${
                            isSelected ? 'opacity-90' : 'text-[var(--br-text-secondary)]'
                          }`}
                        >
                          {item.tagline}
                        </span>
                      </div>
                    </div>
                    {isSelected && (
                      <span className="rounded-full bg-black/25 px-2 py-0.5 text-[9px] font-extrabold uppercase tracking-wider shrink-0">
                        Active
                      </span>
                    )}
                  </button>
                );
              })}
            </div>
          </div>

          {!analysis && !showRightTrustViewWithoutAnalysis && (
            <div className="space-y-8 pb-4">
              {/* Hero Two-Column Layout */}
              <div className="grid grid-cols-1 lg:grid-cols-12 gap-8 items-center">
                <div className="lg:col-span-7 space-y-4">
                  <p className={`text-xs font-bold uppercase tracking-[0.2em] ${activeTheme.eyebrowStyle}`}>
                    CODECRAFTERS INDIA 2026
                  </p>
                  <h1 className={`text-5xl sm:text-6xl font-extrabold tracking-tight leading-none ${activeTheme.titleGradientClass}`}>
                    BriefReady
                  </h1>
                  <p className={`max-w-xl text-sm sm:text-base leading-relaxed ${activeTheme.subtitleClass}`}>
                    Vague client requests cause late projects and angry invoices. Paste the request
                    here and BriefReady turns it into a checked, editable brief. Every confirmed
                    point shows the exact words it came from, so you always know what the client
                    really said.
                  </p>

                  <div className="flex flex-wrap items-center gap-2.5 pt-1">
                    {['No sign-in needed', 'Works without an API key', 'You approve every brief'].map(
                      (pill) => (
                        <span
                          key={pill}
                          className={`rounded-full px-3.5 py-1.5 text-xs font-medium ${activeTheme.chipClass}`}
                        >
                          {pill}
                        </span>
                      )
                    )}
                  </div>
                </div>

                {/* Circular Neon Portrait Visual */}
                <div className="lg:col-span-5 flex justify-center lg:justify-end">
                  <div className={`w-56 h-56 sm:w-64 sm:h-64 ${activeTheme.ringGlowClass}`}>
                    <div
                      className="w-full h-full rounded-full overflow-hidden"
                      style={{ backgroundColor: activeTheme.swatches.bg }}
                    >
                      <img
                        src="/hero-neon.jpg"
                        alt="Holographic BriefReady project brief emblem with verified scope badges"
                        className="w-full h-full object-cover"
                      />
                    </div>
                  </div>
                </div>
              </div>

              {/* 4-Step Process Cards: Paste -> Review -> Edit -> Share */}
              <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-3.5">
                {[
                  {
                    num: '1',
                    title: 'Paste',
                    body: "Copy the client's message exactly as they wrote it, including any greeting or extra detail. Do not tidy it up first.",
                    onClick: () => document.getElementById('client-request-input')?.focus(),
                  },
                  {
                    num: '2',
                    title: 'Review',
                    body: 'BriefReady sorts every point into Confirmed, Unclear or Missing, and shows the exact words each point came from.',
                    onClick: () => void handleNavEvidenceVerifier(),
                  },
                  {
                    num: '3',
                    title: 'Edit',
                    body: 'Fill the gaps in the brief with the Client Reply Loop. Anything unknown stays Unclear or Missing, so nothing is guessed.',
                    onClick: () => void handleNavReplyLoop(),
                  },
                  {
                    num: '4',
                    title: 'Share',
                    body: 'Copy or download the brief, checklist or client questions as Markdown or PDF. BriefReady never sends anything for you.',
                    onClick: () => void handleNavScopeRiskRadar(),
                  },
                ].map((step) => (
                  <button
                    key={step.num}
                    type="button"
                    onClick={step.onClick}
                    className={`haptic-btn text-left p-5 cursor-pointer flex flex-col gap-2.5 ${activeTheme.cardClass}`}
                  >
                    <div className="flex items-center gap-2.5">
                      <span
                        className={`flex h-7 w-7 items-center justify-center rounded-full text-xs font-extrabold shrink-0 ${activeTheme.stepBadgeClass}`}
                      >
                        {step.num}
                      </span>
                      <span className="text-sm font-bold">{step.title}</span>
                    </div>
                    <p className={`text-xs leading-relaxed ${activeTheme.subtitleClass}`}>
                      {step.body}
                    </p>
                  </button>
                ))}
              </div>

              {/* 4 Feature Highlight Cards */}
              <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-3.5">
                {[
                  {
                    title: 'Quote-checked',
                    body: 'Every confirmed point must match words that are really in the request. If a quote cannot be found, it is never treated as confirmed.',
                  },
                  {
                    title: 'Vague-word detector',
                    body: 'Words such as "modern", "quick", "ASAP" and "all features" mean different things to different people and are flagged automatically.',
                  },
                  {
                    title: 'Missing decisions',
                    body: 'Every project needs a deadline, a clear scope, an owner for the content, and a project-type checklist before development begins.',
                  },
                  {
                    title: 'Editable brief',
                    body: 'The result is a brief you can change before you use it. Copy it, download it as .md, or export a client-ready .pdf.',
                  },
                ].map((feat) => (
                  <div key={feat.title} className={`p-5 space-y-2 ${activeTheme.cardClass}`}>
                    <h3 className={`text-sm font-bold ${activeTheme.featureTitleClass}`}>
                      {feat.title}
                    </h3>
                    <p className={`text-xs leading-relaxed ${activeTheme.subtitleClass}`}>
                      {feat.body}
                    </p>
                  </div>
                ))}
              </div>
            </div>
          )}
        </div>
      </section>

      {/* Main Responsive Workspace */}
      <main id="workspace-top" className="vibe-workspace scroll-mt-20 flex-1 mx-auto w-full max-w-7xl px-4 sm:px-6 lg:px-8 py-6">
        <div className="grid grid-cols-1 lg:grid-cols-12 gap-6 items-start">
          {/* Left Sticky Column: Composer + Evidence Viewer */}
          <div className="lg:col-span-5 lg:sticky lg:top-20">
            <RequestInputPanel
              inputText={inputText}
              onInputChange={setInputText}
              analysedText={analysedText}
              clientReplyText={replyResult?.client_reply ?? null}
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

          {/* Right Column: Sample Catalog OR Trust Report OR Structured Workspace */}
          <div
            id="right-workspace"
            className={`scroll-mt-20 lg:col-span-7 space-y-4 rounded-2xl transition-all ${
              spotlightRight ? 'section-spotlight-active ring-2 ring-[#14A800]/50 p-1 -m-1' : ''
            }`}
          >
            {savedBriefs.length > 0 && !showRightTrustViewWithoutAnalysis && (
              <div className="rounded-2xl border border-[#E4E5E7] bg-white px-4 py-3 shadow-xs">
                <div className="flex flex-wrap items-center justify-between gap-2 mb-2">
                  <span className="text-[11px] font-bold uppercase tracking-wide text-[#404145]">
                    Recent Local Briefs
                  </span>
                  <span className="text-[10px] text-slate-500">
                    Stored locally in this browser (no cloud database)
                  </span>
                </div>
                <div className="flex flex-wrap gap-1.5">
                  {savedBriefs.map((entry) => {
                    const isCurrent = analysedText?.trim().slice(0, 80) === entry.id;
                    return (
                      <button
                        key={entry.id}
                        type="button"
                        onClick={() => handleReopenSavedBrief(entry)}
                        className={`rounded-full border px-3 py-1 text-[11px] font-medium transition cursor-pointer ${
                          isCurrent
                            ? 'border-[#14A800] bg-emerald-50 text-[#108A00] font-semibold'
                            : 'border-[#E4E5E7] bg-[#F7F8FA] text-[#404145] hover:border-[#14A800]'
                        }`}
                        title={`Reopen saved brief (${entry.score}% ready)`}
                      >
                        {entry.title.length > 34 ? `${entry.title.slice(0, 34)}...` : entry.title}{' '}
                        <span className="font-mono text-[10px] opacity-80">({entry.score}%)</span>
                      </button>
                    );
                  })}
                </div>
              </div>
            )}

            {successNotice && (
              <div
                role="status"
                aria-live="polite"
                className="flex items-center justify-between gap-2 rounded-2xl border border-emerald-300 bg-emerald-50 px-4 py-2.5 text-xs font-medium text-emerald-950"
              >
                <span>{successNotice}</span>
                <button
                  type="button"
                  onClick={() => setSuccessNotice(null)}
                  className="text-[11px] font-bold text-emerald-800 hover:underline cursor-pointer shrink-0"
                >
                  Dismiss
                </button>
              </div>
            )}

            {showRightTrustViewWithoutAnalysis ? (
              <div className="space-y-4">
                <div className="flex items-center justify-between">
                  <button
                    type="button"
                    onClick={() => {
                      setActiveTab('dashboard');
                      setActiveNav('workspace');
                    }}
                    className="rounded-full border border-[#E4E5E7] bg-white px-3.5 py-1.5 text-xs font-semibold text-[#181818] hover:border-[#14A800] cursor-pointer"
                  >
                    ← Back to Sample Briefs
                  </button>
                </div>
                <TrustReportPanel
                  trustReport={null}
                  benchmark={benchmark}
                  isRunningBenchmark={isRunningBenchmark}
                  benchmarkError={benchmarkError}
                  onRunBenchmark={handleRunTrustBenchmark}
                />
              </div>
            ) : !analysis || !liveReadiness || !finalBrief ? (
              <section className="space-y-4">
                <div className="flex items-center justify-between gap-2">
                  <div>
                    <h2 className="text-base font-bold text-[#181818]">
                      Explore Sample Client Briefs
                    </h2>
                    <p className="text-xs text-[#62646A]">
                      Click any card below to load a realistic client message into the composer.
                    </p>
                  </div>
                  <button
                    type="button"
                    onClick={handleNavTrustReport}
                    className="haptic-btn shrink-0 rounded-full border border-[#14A800]/40 bg-emerald-50 px-3.5 py-1.5 text-xs font-bold text-[#108A00] hover:bg-emerald-100 cursor-pointer"
                  >
                    Run 20-Test Trust Report →
                  </button>
                </div>

                {/* Sample Preset Cards */}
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
                      <span className="font-bold text-amber-700">Project-Type Checklists</span>
                      <p className="mt-1 text-[#62646A]">
                        Tailored 10-point audits for Website, Mobile App, and Design.
                      </p>
                    </div>
                    <div className="rounded-xl bg-[#F7F8FA] p-3">
                      <span className="font-bold text-[#181818]">Trust Report Audit</span>
                      <p className="mt-1 text-[#62646A]">
                        See every verified & rejected claim plus 20 real test cases.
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

                {/* Dashboard Tab Navigation */}
                <nav
                  aria-label="BriefReady dashboard views"
                  className="flex flex-wrap gap-1 rounded-2xl border border-[#E4E5E7] bg-white p-1.5 shadow-xs"
                >
                  {(
                    [
                      { id: 'dashboard', label: 'Overview & Scope' },
                      { id: 'questions', label: `Questions (${questions.length})` },
                      { id: 'risks', label: `Risk Radar (${risks.length})` },
                      { id: 'brief', label: 'Deliverables & Export' },
                      {
                        id: 'trust',
                        label: `Trust Report (${trustReport?.verification_rate ?? 0}%)`,
                      },
                    ] as const
                  ).map((tab) => (
                    <button
                      key={tab.id}
                      type="button"
                      onClick={() => {
                        triggerHaptic(8);
                        setActiveTab(tab.id);
                        setActiveNav(
                          tab.id === 'risks'
                            ? 'risks'
                            : tab.id === 'trust'
                            ? 'trust'
                            : 'workspace'
                        );
                      }}
                      className={`haptic-btn flex-1 min-w-[115px] rounded-xl px-3 py-2 text-xs font-bold cursor-pointer ${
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

                    <ProjectTypeChecklistPanel
                      projectType={analysis.project_type}
                      detectedProjectType={analysis.detected_project_type}
                      confidence={analysis.project_type_confidence}
                      reason={analysis.project_type_reason}
                      checklist={checklist}
                      isUpdatingType={isUpdatingProjectType}
                      onChangeProjectType={(nextType) => void handleChangeProjectType(nextType)}
                      onHighlightSpan={highlightAndScrollToEvidence}
                    />

                    <VagueAndContradictionsPanel
                      vaguePhrases={analysis.vague_phrases}
                      contradictions={contradictions}
                      onHighlightSpan={highlightAndScrollToEvidence}
                    />

                    <ConflictResolutionPanel
                      contradictions={contradictions}
                      resolvingId={resolvingConflictId}
                      error={conflictError}
                      onResolveConflict={handleResolveConflict}
                      onHighlightSpan={highlightAndScrollToEvidence}
                    />

                    <BucketSection
                      status="confirmed"
                      items={confirmedItems}
                      activeHighlight={activeHighlight}
                      onSelectItem={handleSelectItem}
                      onEditItem={handleEditItem}
                      onMoveItem={handleMoveItem}
                      moveWarning={moveWarning}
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

                    {/* Feature 1: Client Reply Loop right under the generated brief */}
                    <ClientReplyPanel
                      replyDraft={replyDraft}
                      onReplyDraftChange={setReplyDraft}
                      replyResult={replyResult}
                      lastSingleReply={lastReplyChunk}
                      suggestedSampleReply={
                        SAMPLE_REQUESTS.find((s) => s.text.trim() === analysedText?.trim())
                          ?.suggestedReply
                      }
                      isSubmitting={isSubmittingReply}
                      error={replyError}
                      onSubmitReply={handleSubmitClientReply}
                      onHighlightSpan={highlightAndScrollToEvidence}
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
                    onHighlightSpan={highlightAndScrollToEvidence}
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
                    onHighlightSpan={highlightAndScrollToEvidence}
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
                        exportFormat,
                        {
                          projectType: analysis.project_type,
                          originalRequest: analysedText,
                          contradictions,
                          replyResult,
                          supersededItems,
                        }
                      );
                      await writeToClipboard(text);
                    }}
                    onDownloadMarkdown={() => {
                      triggerHaptic(10);
                      downloadMarkdownBrief(
                        finalBrief,
                        liveReadiness,
                        deliverables,
                        checkedDeliverables,
                        {
                          projectType: analysis.project_type,
                          originalRequest: analysedText,
                          contradictions,
                          replyResult,
                          supersededItems,
                        }
                      );
                    }}
                    onExportPdf={() => {
                      triggerHaptic(10);
                      exportBriefToPdf(
                        finalBrief,
                        liveReadiness,
                        deliverables,
                        checkedDeliverables,
                        {
                          projectType: analysis.project_type,
                          originalRequest: analysedText,
                          contradictions,
                          replyResult,
                          supersededItems,
                        }
                      );
                    }}
                  />
                )}

                {activeTab === 'trust' && (
                  <TrustReportPanel
                    trustReport={trustReport}
                    benchmark={benchmark}
                    isRunningBenchmark={isRunningBenchmark}
                    benchmarkError={benchmarkError}
                    onRunBenchmark={handleRunTrustBenchmark}
                    onHighlightSpan={highlightAndScrollToEvidence}
                  />
                )}
              </>
            )}
          </div>
        </div>
      </main>

      <footer className="theme-footer border-t py-5">
        <div className="mx-auto max-w-7xl px-4 sm:px-6 lg:px-8 flex flex-wrap items-center justify-between gap-2 text-xs">
          <p className="font-semibold text-[var(--br-text-primary)]">
            Core Rule: If the client did not say it, BriefReady never presents it as a confirmed fact.
          </p>
          <p>BriefReady AI • Team Innovexa (We Code Coders Round 3 Final)</p>
        </div>
      </footer>
    </div>
  );
}

export default App;
