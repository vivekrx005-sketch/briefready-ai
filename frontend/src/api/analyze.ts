import {
  AnalyzeResponse,
  EngineStatusResponse,
  EvaluateDeliverableResponse,
  ProviderChoice,
} from '../types/brief';

export const API_BASE_URL = (
  import.meta.env.VITE_API_URL || 'http://127.0.0.1:8000'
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
    } else if (Array.isArray(body?.detail) && body[0]?.msg) {
      detail = body[0].msg;
    } else if (Array.isArray(body?.detail) && body.detail[0]?.msg) {
      detail = body.detail[0].msg;
    }
  } catch {
    // Ignore parse errors
  }
  return detail;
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

/**
 * Send a client project request to POST /analyze and return the structured brief.
 */
export async function analyzeRequest(
  requestText: string,
  options?: { provider?: ProviderChoice; apiKey?: string }
): Promise<AnalyzeResponse> {
  const controller = new AbortController();
  const timeoutId = window.setTimeout(() => controller.abort(), 25000);

  try {
    const response = await fetch(`${API_BASE_URL}/analyze`, {
      method: 'POST',
      headers: {
        'Content-Type': 'application/json',
      },
      body: JSON.stringify({
        request_text: requestText,
        provider: options?.provider ?? 'auto',
        api_key: options?.apiKey?.trim() || null,
      }),
      signal: controller.signal,
    });

    if (!response.ok) {
      throw new ApiError(await parseErrorDetail(response), { status: response.status });
    }

    return (await response.json()) as AnalyzeResponse;
  } catch (err) {
    if (err instanceof ApiError) {
      throw err;
    }
    if (err instanceof DOMException && err.name === 'AbortError') {
      throw new ApiError('The analysis request timed out after 25 seconds. Please try again.');
    }
    throw new ApiError(
      `Unable to reach the BriefReady API at ${API_BASE_URL}. Check that the FastAPI backend is running.`,
      { isOffline: true }
    );
  } finally {
    window.clearTimeout(timeoutId);
  }
}

/**
 * Verify a newly added or edited deliverable against the original request via POST /deliverables/evaluate.
 */
export async function evaluateDeliverable(params: {
  requestText: string;
  label: string;
  deliverableId?: string;
  provider?: ProviderChoice;
  apiKey?: string;
}): Promise<EvaluateDeliverableResponse> {
  const controller = new AbortController();
  const timeoutId = window.setTimeout(() => controller.abort(), 20000);

  try {
    const response = await fetch(`${API_BASE_URL}/deliverables/evaluate`, {
      method: 'POST',
      headers: {
        'Content-Type': 'application/json',
      },
      body: JSON.stringify({
        request_text: params.requestText,
        label: params.label,
        deliverable_id: params.deliverableId ?? null,
        provider: params.provider ?? 'auto',
        api_key: params.apiKey?.trim() || null,
      }),
      signal: controller.signal,
    });

    if (!response.ok) {
      throw new ApiError(await parseErrorDetail(response), { status: response.status });
    }

    return (await response.json()) as EvaluateDeliverableResponse;
  } catch (err) {
    if (err instanceof ApiError) {
      throw err;
    }
    throw new ApiError(
      `Unable to verify deliverable with backend API at ${API_BASE_URL}.`,
      { isOffline: true }
    );
  } finally {
    window.clearTimeout(timeoutId);
  }
}
