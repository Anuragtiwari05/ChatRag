// All network calls live here. Same origin as the backend, so paths are relative.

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

export class ApiError extends Error {
  status: number;
  constructor(message: string, status: number) {
    super(message);
    this.name = 'ApiError';
    this.status = status;
  }
}

const NETWORK_MESSAGE =
  'Could not reach the server. Check your connection and try again.';

const REQUEST_TIMEOUT_MS = 90_000;

const STARTING_MESSAGE =
  'The server is still starting up. Please wait a moment and try again.';

async function request<T>(
  path: string,
  init: RequestInit,
  messages: Record<number, string>,
): Promise<T> {
  // The free tier can take about a minute to wake from sleep, so wait long
  // before giving up and never surface a raw timeout.
  const controller = new AbortController();
  const timer = setTimeout(() => controller.abort(), REQUEST_TIMEOUT_MS);
  let res: Response;
  try {
    res = await fetch(path, { ...init, signal: controller.signal });
  } catch {
    throw new ApiError(
      controller.signal.aborted ? STARTING_MESSAGE : NETWORK_MESSAGE,
      0,
    );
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
    /* body was not JSON */
  }

  const message =
    messages[res.status] ??
    (res.status >= 500
      ? 'Something went wrong on the server. Please try again in a moment.'
      : detail || `Request failed (status ${res.status}).`);
  throw new ApiError(message, res.status);
}

export function checkHealth(): Promise<{ status: string }> {
  return request<{ status: string }>('/api/health', { method: 'GET' }, {});
}

export function getStatus(): Promise<StatusResponse> {
  return request<StatusResponse>('/api/status', { method: 'GET' }, {});
}

export function uploadPdf(file: File): Promise<UploadResponse> {
  const form = new FormData();
  form.append('file', file);
  return request<UploadResponse>(
    '/api/upload',
    { method: 'POST', body: form },
    {
      413: 'That file is too large. The limit is 5 MB.',
      500: 'The PDF could not be processed. Please try a different file.',
    },
  );
}

export function askQuestion(question: string): Promise<AskResponse> {
  const body: AskRequest = { question };
  return request<AskResponse>(
    '/api/ask',
    {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(body),
    },
    {
      409: 'No document is loaded on the server. Please upload your PDF again.',
      500: 'The answer could not be generated. Please try again.',
    },
  );
}

