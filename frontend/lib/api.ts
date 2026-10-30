// api.ts
// All network calls to the FastAPI backend live in this one file.
// The backend serves the frontend, so every path is relative (same origin).
//
// Every call has a timeout, so a slow or sleeping server never leaves the
// screen waiting forever. Failures become an ApiError with a friendly message.

export interface StatusResponse {
  has_document: boolean;
  chunk_count: number;
}

export interface UploadResponse {
  filename: string;
  pages: number;
  chunks: number;
  message: string;
}

export interface AskRequest {
  question: string;
}

export interface AskResponse {
  answer: string;
  sources: number[];
  rejected: boolean;
}

/** What went wrong, so the UI can decide how to react. */
export type ApiErrorKind = 'timeout' | 'network' | 'http';

export class ApiError extends Error {
  status: number;
  kind: ApiErrorKind;
  constructor(message: string, status: number, kind: ApiErrorKind = 'http') {
    super(message);
    this.name = 'ApiError';
    this.status = status;
    this.kind = kind;
  }
}

// How long each kind of request may take before we give up.
// Health and status get a long limit because the free Render instance can
// need about a minute to wake up from sleep.
export const TIMEOUTS_MS = {
  wake: 90_000,
  upload: 120_000, // reading, chunking and embedding a PDF takes a while
  ask: 60_000,
} as const;

const NETWORK_MESSAGE = 'Could not reach the server. Check your connection and try again.';
const TIMEOUT_MESSAGE = 'The server took too long to respond. Please try again.';

/**
 * Sends a request with a timeout and turns every failure into an ApiError.
 * `messages` maps an HTTP status to a friendly message for that status.
 */
async function request<T>(
  path: string,
  init: RequestInit,
  timeoutMs: number,
  messages: Record<number, string> = {},
): Promise<T> {
  // AbortController lets us cancel the fetch when the timer fires.
  const controller = new AbortController();
  const timer = setTimeout(() => controller.abort(), timeoutMs);

  let res: Response;
  try {
    res = await fetch(path, { ...init, signal: controller.signal });
  } catch {
    throw controller.signal.aborted
      ? new ApiError(TIMEOUT_MESSAGE, 0, 'timeout')
      : new ApiError(NETWORK_MESSAGE, 0, 'network');
  } finally {
    clearTimeout(timer);
  }

  if (res.ok) {
    try {
      return (await res.json()) as T;
    } catch {
      throw new ApiError('The server sent an unexpected response.', res.status);
    }
  }

  // Prefer the backend's own message for client errors, never a raw dump.
  let detail = '';
  try {
    const body = await res.json();
    if (typeof body?.detail === 'string') detail = body.detail;
  } catch {
    /* the error body was not JSON, ignore it */
  }

  const message =
    messages[res.status] ??
    (res.status >= 500
      ? 'Something went wrong on the server. Please try again in a moment.'
      : detail || `Request failed (status ${res.status}).`);
  throw new ApiError(message, res.status);
}

/** GET /api/health: used first, to wake a sleeping server. */
export function checkHealth(): Promise<{ status: string }> {
  return request('/api/health', { method: 'GET' }, TIMEOUTS_MS.wake);
}

/** GET /api/status: is a document currently loaded on the server? */
export function getStatus(): Promise<StatusResponse> {
  return request('/api/status', { method: 'GET' }, TIMEOUTS_MS.wake);
}

/** POST /api/upload: sends the PDF as multipart form data. */
export function uploadPdf(file: File): Promise<UploadResponse> {
  const form = new FormData();
  form.append('file', file);
  return request('/api/upload', { method: 'POST', body: form }, TIMEOUTS_MS.upload, {
    413: 'That file is too large. The limit is 5 MB.',
    500: 'The PDF could not be processed. Please try a different file.',
  });
}

/** POST /api/ask: asks one question about the loaded document. */
export function askQuestion(question: string): Promise<AskResponse> {
  const body: AskRequest = { question };
  return request(
    '/api/ask',
    {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(body),
    },
    TIMEOUTS_MS.ask,
    {
      409: 'No document is loaded on the server. Please upload your PDF again.',
      500: 'The answer could not be generated. Please try again.',
    },
  );
}
