// api.ts
// All network calls to the FastAPI backend live in this one file.
// The backend serves the frontend, so every path is relative (same origin).
//
// Every call has a timeout, so a slow or sleeping server never leaves the
// screen waiting forever. Failures become an ApiError with a friendly message.

import type { Source } from './sources';

export interface KeyPoint {
  heading: string; // short bold headline
  detail: string; // two or three sentences with the specifics
  location: string; // where it comes from: "04:12", "Page 3" or a section name. May be empty
}

/**
 * What POST /api/ingest-url and POST /api/summarize return, and what a reload gets back
 * from /api/status. The same shape for all three sources.
 */
export interface Summary {
  title: string;
  meta: string | null;
  tldr: string;
  overview: string;
  key_points: KeyPoint[];
  notable_details: string[];
  takeaways: string[];
  outline: { location: string; label: string }[]; // timestamps, sections or pages
  suggested_questions: string[];
}

export interface StatusResponse {
  has_document: boolean;
  chunk_count: number;
  title: string | null;
  meta: string | null;
  url: string | null;
  summary: Summary | null;
}

export interface UploadResponse {
  filename: string;
  pages: number;
  chunks: number;
  message: string;
}

export interface AskRequest {
  question: string;
  source: Source;
}

/** Where an answer came from: "Page 4", "12:30", "Section 3" or "summary". */
export interface AskSource {
  location: string;
}

export interface AskResponse {
  answer: string;
  sources: AskSource[];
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
  ingest: 180_000, // watching a video can take 30 to 90 seconds
  ask: 60_000,
} as const;

const NETWORK_MESSAGE = 'Could not reach the server. Check your connection and try again.';
const TIMEOUT_MESSAGE = 'The server took too long to respond. Please try again.';

/** Builds the error for a failed response. `detail` is the backend's own message. */
function failure(
  status: number,
  detail: string,
  messages: Record<number, string>,
  trustDetail: boolean,
): ApiError {
  // The ingest endpoint writes messages meant for the screen, so show them as they are.
  // Everywhere else a server error stays generic, so no raw error text leaks through.
  const message =
    (trustDetail && detail) ||
    messages[status] ||
    (status >= 500
      ? 'Something went wrong on the server. Please try again in a moment.'
      : detail || `Request failed (status ${status}).`);
  return new ApiError(message, status);
}

/**
 * Sends a request with a timeout and turns every failure into an ApiError.
 * `messages` maps an HTTP status to a friendly message for that status.
 */
async function request<T>(
  path: string,
  init: RequestInit,
  timeoutMs: number,
  messages: Record<number, string> = {},
  trustDetail = false,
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

  let detail = '';
  try {
    const body = await res.json();
    if (typeof body?.detail === 'string') detail = body.detail;
  } catch {
    /* the error body was not JSON, ignore it */
  }
  throw failure(res.status, detail, messages, trustDetail);
}

/** GET /api/health: used first, to wake a sleeping server. */
export function checkHealth(): Promise<{ status: string }> {
  return request('/api/health', { method: 'GET' }, TIMEOUTS_MS.wake);
}

/** GET /api/status?source=...: is something loaded for this source, and what? */
export function getStatus(source: Source): Promise<StatusResponse> {
  return request(`/api/status?source=${source}`, { method: 'GET' }, TIMEOUTS_MS.wake);
}

const UPLOAD_MESSAGES = {
  413: 'That file is too large. The limit is 5 MB.',
  500: 'The PDF could not be processed. Please try a different file.',
};

/**
 * POST /api/upload: sends the PDF as multipart form data.
 * Uses XMLHttpRequest instead of fetch because only XHR reports upload progress.
 * onProgress receives 0 to 1 while the file travels to the server.
 */
export function uploadPdf(file: File, onProgress?: (fraction: number) => void): Promise<UploadResponse> {
  return new Promise((resolve, reject) => {
    const xhr = new XMLHttpRequest();
    xhr.open('POST', '/api/upload');
    xhr.timeout = TIMEOUTS_MS.upload;

    xhr.upload.onprogress = (e) => {
      if (e.lengthComputable) onProgress?.(e.loaded / e.total);
    };
    xhr.upload.onload = () => onProgress?.(1);

    xhr.onload = () => {
      let body: { detail?: unknown } | null = null;
      try {
        body = JSON.parse(xhr.responseText);
      } catch {
        /* not JSON */
      }
      if (xhr.status >= 200 && xhr.status < 300 && body) {
        resolve(body as unknown as UploadResponse);
        return;
      }
      const detail = typeof body?.detail === 'string' ? body.detail : '';
      reject(failure(xhr.status, detail, UPLOAD_MESSAGES, false));
    };
    xhr.onerror = () => reject(new ApiError(NETWORK_MESSAGE, 0, 'network'));
    xhr.ontimeout = () => reject(new ApiError(TIMEOUT_MESSAGE, 0, 'timeout'));

    const form = new FormData();
    form.append('file', file);
    xhr.send(form);
  });
}

/** POST /api/ingest-url: reads a video or article, summarizes it, indexes it for questions. */
export function ingestUrl(url: string, source: 'youtube' | 'article'): Promise<Summary> {
  return request(
    '/api/ingest-url',
    {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ url, source }),
    },
    TIMEOUTS_MS.ingest,
    {},
    true,
  );
}

/** POST /api/summarize: writes the optional summary of the PDF that is loaded. */
export function summarizePdf(): Promise<Summary> {
  return request(
    '/api/summarize',
    {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ source: 'pdf' }),
    },
    TIMEOUTS_MS.ingest,
    {},
    true,
  );
}

/** POST /api/ask: asks one question about one source. */
export function askQuestion(question: string, source: Source): Promise<AskResponse> {
  const body: AskRequest = { question, source };
  return request(
    '/api/ask',
    {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(body),
    },
    TIMEOUTS_MS.ask,
    {
      409: 'Nothing is loaded on the server for this page. Add it again to continue.',
      500: 'The answer could not be generated. Please try again.',
    },
  );
}
