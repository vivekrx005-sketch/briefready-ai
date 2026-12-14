import {
  AnalyzeResponse,
  ClientReplyResponse,
  ContradictionItem,
  EngineStatusResponse,
  EvaluateDeliverableResponse,
  ProjectType,
  ProviderChoice,
  RecalculateResponse,
  ReplyRoundRecord,
  RequirementItem,
  ResolveConflictResponse,
  TrustBenchmarkResponse,
  VaguePhraseItem,
} from '../types/brief';

const DEFAULT_API_BASE =
  typeof window !== 'undefined' &&
  window.location.hostname !== 'localhost' &&
  window.location.hostname !== '127.0.0.1'
    ? '/api'
    : 'http://127.0.0.1:8000';

export const API_BASE_URL = (
  import.meta.env.VITE_API_URL || DEFAULT_API_BASE
).replace(/\/+$/, '');

export class ApiError extends Error {
  status?: number;
  isOffline: boolean;

  constructor(message: string, options?: { status?: number; isOffline?: boolean }) {
    super(message);
    this.name = 'ApiError';
    this.status = options?.status;
    this.isOffline = Boolean(options?.isOffline);
  }
}

async function parseErrorDetail(response: Response): Promise<string> {
  let detail = `Request failed with status ${response.status}.`;
  try {
    const body = await response.json();
    if (typeof body?.detail === 'string') {
      detail = body.detail;
    } else if (Array.isArray(body?.detail) && body.detail[0]?.msg) {
      detail = body.detail[0].msg;
    }
  } catch {
    // Ignore parse errors
  }
  return detail;
}

async function postJson<T>(
  path: string,
  payload: Record<string, unknown>,
  timeoutMs = 25000,
  externalSignal?: AbortSignal
): Promise<T> {
  const controller = new AbortController();
  const timeoutId = window.setTimeout(() => controller.abort(), timeoutMs);
  const onExternalAbort = () => controller.abort();
  if (externalSignal) {
    if (externalSignal.aborted) {
      controller.abort();
    } else {
      externalSignal.addEventListener('abort', onExternalAbort, { once: true });
    }
  }

  try {
    const response = await fetch(`${API_BASE_URL}${path}`, {
      method: 'POST',
      headers: {
        'Content-Type': 'application/json',
      },
      body: JSON.stringify(payload),
      signal: controller.signal,
    });

    if (!response.ok) {
      throw new ApiError(await parseErrorDetail(response), { status: response.status });
    }

    return (await response.json()) as T;
  } catch (err) {
    if (err instanceof ApiError) {
      throw err;
    }
    if (err instanceof DOMException && err.name === 'AbortError') {
      if (externalSignal?.aborted) {
        throw new ApiError('Request superseded by a newer update.');
      }
      throw new ApiError(
        `Request timed out after ${Math.round(timeoutMs / 1000)} seconds. Please try again.`
      );
    }
    throw new ApiError(
      `Unable to reach the BriefReady API at ${API_BASE_URL}. Check that the FastAPI backend is running.`,
      { isOffline: true }
    );
  } finally {
    window.clearTimeout(timeoutId);
    if (externalSignal) {
      externalSignal.removeEventListener('abort', onExternalAbort);
    }
  }
}

export async function fetchEngineStatus(): Promise<EngineStatusResponse> {
  const response = await fetch(`${API_BASE_URL}/status`);
  if (!response.ok) {
    throw new ApiError(`Status check failed (${response.status}).`, {
      status: response.status,
    });
  }
  return (await response.json()) as EngineStatusResponse;
}

export async function analyzeRequest(
  requestText: string,
  options?: {
    provider?: ProviderChoice;
    apiKey?: string;
    projectTypeOverride?: ProjectType | null;
  }
): Promise<AnalyzeResponse> {
  return postJson<AnalyzeResponse>('/analyze', {
    request_text: requestText,
    provider: options?.provider ?? 'auto',
    api_key: options?.apiKey?.trim() || null,
    project_type_override: options?.projectTypeOverride ?? null,
  });
}

export async function submitClientReply(params: {
  originalRequest: string;
  clientReply: string;
  previousReply?: string | null;
  replyHistory?: ReplyRoundRecord[];
  previousReadinessScore?: number;
  projectTypeOverride?: ProjectType | null;
  provider?: ProviderChoice;
  apiKey?: string;
}): Promise<ClientReplyResponse> {
  return postJson<ClientReplyResponse>('/analyze/reply', {
    original_request: params.originalRequest,
    client_reply: params.clientReply,
    previous_reply: params.previousReply ?? null,
    reply_history: params.replyHistory ?? [],
    previous_readiness_score: params.previousReadinessScore ?? null,
    project_type_override: params.projectTypeOverride ?? null,
    provider: params.provider ?? 'auto',
    api_key: params.apiKey?.trim() || null,
  });
}

export async function updateProjectTypeChecklist(params: {
  requestText: string;
  clientReply?: string | null;
  projectType: ProjectType;
  provider?: ProviderChoice;
  apiKey?: string;
}): Promise<AnalyzeResponse> {
  return postJson<AnalyzeResponse>('/project-type/checklist', {
    request_text: params.requestText,
    client_reply: params.clientReply || null,
    project_type: params.projectType,
    provider: params.provider ?? 'auto',
    api_key: params.apiKey?.trim() || null,
  });
}

export async function recalculateBrief(params: {
  originalRequest: string;
  clientReply?: string | null;
  projectType: ProjectType;
  items: RequirementItem[];
  contradictions: ContradictionItem[];
  vaguePhrases: VaguePhraseItem[];
  signal?: AbortSignal;
}): Promise<RecalculateResponse> {
  return postJson<RecalculateResponse>(
    '/brief/recalculate',
    {
      original_request: params.originalRequest,
      client_reply: params.clientReply || null,
      project_type: params.projectType,
      items: params.items,
      contradictions: params.contradictions,
      vague_phrases: params.vaguePhrases,
    },
    25000,
    params.signal
  );
}

export async function resolveBriefConflict(params: {
  originalRequest: string;
  clientReply?: string | null;
  projectType: ProjectType;
  items: RequirementItem[];
  contradictions: ContradictionItem[];
  vaguePhrases: VaguePhraseItem[];
  conflictId: string;
  chosenSide: 'previous' | 'new';
}): Promise<ResolveConflictResponse> {
  return postJson<ResolveConflictResponse>('/brief/resolve-conflict', {
    original_request: params.originalRequest,
    client_reply: params.clientReply || null,
    project_type: params.projectType,
    items: params.items,
    contradictions: params.contradictions,
    vague_phrases: params.vaguePhrases,
    conflict_id: params.conflictId,
    chosen_side: params.chosenSide,
  });
}

export async function evaluateDeliverable(params: {
  requestText: string;
  clientReply?: string | null;
  label: string;
  deliverableId?: string;
  provider?: ProviderChoice;
  apiKey?: string;
}): Promise<EvaluateDeliverableResponse> {
  return postJson<EvaluateDeliverableResponse>(
    '/deliverables/evaluate',
    {
      request_text: params.requestText,
      client_reply: params.clientReply || null,
      label: params.label,
      deliverable_id: params.deliverableId ?? null,
      provider: params.provider ?? 'auto',
      api_key: params.apiKey?.trim() || null,
    },
    20000
  );
}

export async function runTrustBenchmark(): Promise<TrustBenchmarkResponse> {
  return postJson<TrustBenchmarkResponse>('/trust-report/benchmark', {}, 30000);
}
