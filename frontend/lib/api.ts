// api.ts
// All network calls to the FastAPI backend live in this one file.
// The backend serves the frontend, so every path is relative (same origin).
//
// Every call has a timeout, so a slow or sleeping server never leaves the
// screen waiting forever. Failures become an ApiError with a friendly message.

import type { Language } from './languages';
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
  language?: Language; // which language this summary was asked for
}

export interface StatusResponse {
  has_document: boolean;
  chunk_count: number;
  language: string; // the document's own language, worked out when it was loaded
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
  language: Language;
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
export function ingestUrl(url: string, source: 'youtube' | 'article', language: Language): Promise<Summary> {
  return request(
    '/api/ingest-url',
    {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ url, source, language }),
    },
    TIMEOUTS_MS.ingest,
    {},
    true,
  );
}

/**
 * POST /api/summarize: writes the summary of what is loaded, in the chosen language.
 * For a PDF this is the Summarize button. For a video or article it rewrites the summary
 * in another language without fetching anything again.
 */
export function summarizeLoaded(source: Source, language: Language): Promise<Summary> {
  return request(
    '/api/summarize',
    {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ source, language }),
    },
    TIMEOUTS_MS.ingest,
    {},
    true,
  );
}

/** POST /api/ask: asks one question about one source and waits for the whole answer. */
export function askQuestion(question: string, source: Source, language: Language): Promise<AskResponse> {
  const body: AskRequest = { question, source, language };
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
      429: 'Gemini is getting too many requests right now. Wait a minute and try again.',
      500: 'The answer could not be generated. Please try again.',
    },
  );
}

// ======================= Streaming answers =======================

/** How a streamed answer ended. */
export type StreamResult =
  | { kind: 'done'; answer: string; sources: AskSource[] } // passed the guardrail
  | { kind: 'refused'; answer: string } // not in the source, blocked, or failed the guardrail
  | { kind: 'error'; message: string; status: number } // a clear failure to show
  | { kind: 'aborted' } // the user pressed Stop
  | { kind: 'unavailable' }; // streaming itself did not work: use askQuestion instead

// If nothing at all arrives for this long, the connection is treated as stuck.
const STREAM_IDLE_MS = 60_000;

// A proxy or an older server (these statuses) means streaming is not available, not that
// the question failed, so the caller retries without streaming.
const STREAM_UNAVAILABLE_STATUSES = new Set([404, 405, 502, 503, 504]);

/**
 * POST /api/ask/stream: reads the answer as Server-Sent Events.
 *
 * EventSource cannot send a POST body, so this uses fetch and reads the response body
 * as a stream. The server sends:
 *   token    {text}                          a piece of the answer, passed to onToken
 *   done     {answer, sources}               the answer passed the guardrail
 *   replace  {answer}                        it did not: this message replaces the text
 *   error    {message}
 * If the question is blocked, or nothing relevant is found, the server answers with plain
 * JSON instead and nothing is streamed.
 *
 * Pass an AbortSignal to let the user stop it.
 */
export async function askQuestionStream(
  question: string,
  source: Source,
  language: Language,
  onToken: (text: string) => void,
  signal: AbortSignal,
): Promise<StreamResult> {
  // Our own controller lets an idle timeout cancel the request too. The user's signal feeds it.
  const controller = new AbortController();
  const onUserAbort = () => controller.abort();
  if (signal.aborted) return { kind: 'aborted' };
  signal.addEventListener('abort', onUserAbort);

  let idle: ReturnType<typeof setTimeout> | undefined;
  let timedOut = false;
  const resetIdle = () => {
    clearTimeout(idle);
    idle = setTimeout(() => {
      timedOut = true;
      controller.abort();
    }, STREAM_IDLE_MS);
  };
  const finish = (result: StreamResult): StreamResult => {
    clearTimeout(idle);
    signal.removeEventListener('abort', onUserAbort);
    return result;
  };
  // An abort is either the user's Stop or our idle timeout. Only the first is "aborted".
  const stopped = (): StreamResult => finish(timedOut ? { kind: 'unavailable' } : { kind: 'aborted' });

  try {
    resetIdle();
    let res: Response;
    try {
      const body: AskRequest = { question, source, language };
      res = await fetch('/api/ask/stream', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json', Accept: 'text/event-stream' },
        body: JSON.stringify(body),
        signal: controller.signal,
      });
    } catch {
      return controller.signal.aborted ? stopped() : finish({ kind: 'unavailable' });
    }

    if (!res.ok) {
      if (STREAM_UNAVAILABLE_STATUSES.has(res.status)) return finish({ kind: 'unavailable' });
      let detail = '';
      try {
        const err = await res.json();
        if (typeof err?.detail === 'string') detail = err.detail;
      } catch {
        /* the error body was not JSON */
      }
      const e = failure(res.status, detail, {
        409: 'Nothing is loaded on the server for this page. Add it again to continue.',
        429: 'Gemini is getting too many requests right now. Wait a minute and try again.',
        500: 'The answer could not be generated. Please try again.',
      }, true);
      return finish({ kind: 'error', message: e.message, status: res.status });
    }

    const type = res.headers.get('content-type') ?? '';

    // Blocked question, or nothing relevant: a plain JSON refusal, nothing was streamed.
    if (type.includes('application/json')) {
      try {
        const refusal = (await res.json()) as AskResponse;
        return finish({ kind: 'refused', answer: refusal.answer });
      } catch {
        return controller.signal.aborted ? stopped() : finish({ kind: 'unavailable' });
      }
    }

    if (!res.body || !type.includes('text/event-stream')) return finish({ kind: 'unavailable' });

    const reader = res.body.getReader();
    const decoder = new TextDecoder();
    let buffer = '';

    // One event is "event: name" and "data: {...}" lines, ended by a blank line.
    const handle = (block: string): StreamResult | null => {
      let name = '';
      let data = '';
      for (const line of block.split('\n')) {
        if (line.startsWith('event:')) name = line.slice(6).trim();
        else if (line.startsWith('data:')) data += line.slice(5).trim();
      }
      if (!name || !data) return null;
      let payload: { text?: string; answer?: string; sources?: AskSource[]; message?: string };
      try {
        payload = JSON.parse(data);
      } catch {
        return null;
      }
      if (name === 'token' && payload.text) onToken(payload.text);
      if (name === 'done') return { kind: 'done', answer: payload.answer ?? '', sources: payload.sources ?? [] };
      if (name === 'replace') return { kind: 'refused', answer: payload.answer ?? '' };
      if (name === 'error') return { kind: 'error', message: payload.message ?? 'The answer could not be generated.', status: 500 };
      return null;
    };

    try {
      for (;;) {
        resetIdle();
        const { done, value } = await reader.read();
        if (done) break;
        buffer += decoder.decode(value, { stream: true }).replace(/\r\n/g, '\n');
        let end: number;
        while ((end = buffer.indexOf('\n\n')) !== -1) {
          const result = handle(buffer.slice(0, end));
          buffer = buffer.slice(end + 2);
          if (result) {
            reader.cancel().catch(() => {});
            return finish(result);
          }
        }
      }
    } catch {
      return controller.signal.aborted ? stopped() : finish({ kind: 'unavailable' });
    }
    // The stream ended without a final event: something between us and the server cut it.
    return finish({ kind: 'unavailable' });
  } finally {
    clearTimeout(idle);
    signal.removeEventListener('abort', onUserAbort);
  }
}
