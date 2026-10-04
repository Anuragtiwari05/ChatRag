'use client';

import { useCallback, useEffect, useRef, useState } from 'react';
import {
  ApiError,
  askQuestion,
  checkHealth,
  getStatus,
  uploadPdf,
  type AskResponse,
} from '../lib/api';

const MAX_BYTES = 5 * 1024 * 1024;
const WAKE_NOTICE_DELAY_MS = 3000;

interface DocInfo {
  filename?: string;
  pages?: number;
  chunks: number;
}

function Spinner({ className = '' }: { className?: string }) {
  return (
    <svg
      className={`animate-spin ${className}`}
      viewBox="0 0 24 24"
      fill="none"
      aria-hidden="true"
    >
      <circle cx="12" cy="12" r="9" stroke="currentColor" strokeWidth="3" opacity="0.2" />
      <path d="M21 12a9 9 0 0 0-9-9" stroke="currentColor" strokeWidth="3" strokeLinecap="round" />
    </svg>
  );
}

export default function Home() {
  const [waking, setWaking] = useState(false);
  const [doc, setDoc] = useState<DocInfo | null>(null);
  const [uploading, setUploading] = useState(false);
  const [uploadError, setUploadError] = useState<string | null>(null);
  const [dragging, setDragging] = useState(false);

  const [question, setQuestion] = useState('');
  const [asking, setAsking] = useState(false);
  const [result, setResult] = useState<AskResponse | null>(null);
  const [askError, setAskError] = useState<string | null>(null);

  const fileInput = useRef<HTMLInputElement>(null);

  // Wake the server first (free tier sleeps), then check for a loaded document.
  useEffect(() => {
    let cancelled = false;
    const notice = setTimeout(() => {
      if (!cancelled) setWaking(true);
    }, WAKE_NOTICE_DELAY_MS);

    (async () => {
      try {
        await checkHealth();
      } catch {
        /* Expected while waking; fall through and try status anyway. */
      }
      clearTimeout(notice);
      if (cancelled) return;
      setWaking(false);
      try {
        const s = await getStatus();
        if (!cancelled && s.has_document) setDoc({ chunks: s.chunk_count });
      } catch {
        /* Not fatal: the user can still upload. */
      }
    })();

    return () => {
      cancelled = true;
      clearTimeout(notice);
    };
  }, []);

  const handleFile = useCallback(async (file: File | undefined) => {
    if (!file) return;
    setUploadError(null);

    if (!file.name.toLowerCase().endsWith('.pdf')) {
      setUploadError('Please choose a PDF file.');
      return;
    }
    if (file.size > MAX_BYTES) {
      setUploadError('That file is too large. The limit is 5 MB.');
      return;
    }

    setUploading(true);
    try {
      const res = await uploadPdf(file);
      setDoc({ filename: res.filename, pages: res.pages, chunks: res.chunks });
      setResult(null);
      setAskError(null);
    } catch (e) {
      setUploadError(e instanceof ApiError ? e.message : 'Upload failed. Please try again.');
    } finally {
      setUploading(false);
      if (fileInput.current) fileInput.current.value = '';
    }
  }, []);

  const submit = useCallback(async () => {
    const q = question.trim();
    if (!q || asking || !doc) return;
    setAsking(true);
    setAskError(null);
    setResult(null);
    try {
      setResult(await askQuestion(q));
    } catch (e) {
      if (e instanceof ApiError && e.status === 409) {
        // Storage is ephemeral: the document is gone, so reopen the upload box.
        setDoc(null);
        setUploadError('Your document is no longer loaded. Upload the PDF again to continue.');
      }
      setAskError(e instanceof ApiError ? e.message : 'Something went wrong. Please try again.');
    } finally {
      setAsking(false);
    }
  }, [question, asking, doc]);

  const canAsk = !!doc && !uploading;

  return (
    <main className="mx-auto flex min-h-screen w-full max-w-[720px] flex-col gap-8 px-4 py-12 sm:py-20">
      <header>
        <h1 className="text-xl font-semibold tracking-tight text-neutral-900">PDF Chat</h1>
        <p className="mt-1 text-sm text-neutral-500">
          Upload a PDF and ask questions. Answers cite the pages they came from.
        </p>
      </header>

      {waking && (
        <div
          role="status"
          className="flex items-center gap-2 rounded-lg border border-neutral-200 bg-white px-4 py-3 text-sm text-neutral-600 shadow-card"
        >
          <Spinner className="h-4 w-4 shrink-0" />
          Waking up the server, this takes up to a minute on the free tier.
        </div>
      )}

      {/* Box one: upload */}
      <section className="rounded-xl border border-neutral-200 bg-white p-4 shadow-card sm:p-6">
        <h2 className="mb-3 text-sm font-medium text-neutral-900">Document</h2>
        <div
          role="button"
          tabIndex={uploading ? -1 : 0}
          aria-disabled={uploading}
          aria-label="Upload a PDF. Click or drop a file here."
          onClick={() => !uploading && fileInput.current?.click()}
          onKeyDown={(e) => {
            if (uploading) return;
            if (e.key === 'Enter' || e.key === ' ') {
              e.preventDefault();
              fileInput.current?.click();
            }
          }}
          onDragOver={(e) => {
            e.preventDefault();
            if (!uploading) setDragging(true);
          }}
          onDragLeave={() => setDragging(false)}
          onDrop={(e) => {
            e.preventDefault();
            setDragging(false);
            if (!uploading) handleFile(e.dataTransfer.files?.[0]);
          }}
          className={`flex min-h-[132px] flex-col items-center justify-center rounded-lg border border-dashed px-4 py-6 text-center transition-colors focus:outline-none focus-visible:ring-2 focus-visible:ring-accent focus-visible:ring-offset-2 ${
            uploading
              ? 'cursor-not-allowed border-neutral-200 bg-neutral-50 opacity-70'
              : dragging
                ? 'cursor-pointer border-accent bg-indigo-50/40'
                : 'cursor-pointer border-neutral-300 hover:border-neutral-400 hover:bg-neutral-50'
          }`}
        >
          <input
            ref={fileInput}
            type="file"
            accept="application/pdf,.pdf"
            className="hidden"
            tabIndex={-1}
            disabled={uploading}
            onChange={(e) => handleFile(e.target.files?.[0])}
          />

          {uploading ? (
            <div className="flex items-center gap-2 text-sm text-neutral-600">
              <Spinner className="h-4 w-4" />
              Processing your PDF…
            </div>
          ) : doc ? (
            <div>
              <p className="break-all text-sm font-medium text-neutral-900">
                {doc.filename ?? 'Document loaded'}
              </p>
              <p className="mt-1 text-sm text-neutral-500">
                {doc.pages !== undefined ? `${doc.pages} pages · ` : ''}
                {doc.chunks} chunks
              </p>
              <p className="mt-3 text-xs text-neutral-400">Click or drop a PDF to replace it</p>
            </div>
          ) : (
            <div>
              <p className="text-sm font-medium text-neutral-900">
                Drop a PDF here, or click to browse
              </p>
              <p className="mt-1 text-xs text-neutral-500">One file, up to 5 MB</p>
            </div>
          )}
        </div>

        {uploadError && (
          <p role="alert" className="mt-3 text-sm text-red-600">
            {uploadError}
          </p>
        )}
      </section>

      {/* Box two: question */}
      <section className="rounded-xl border border-neutral-200 bg-white p-4 shadow-card sm:p-6">
        <label htmlFor="question" className="mb-2 block text-sm font-medium text-neutral-900">
          Ask a question about your document
        </label>
        <textarea
          id="question"
          rows={3}
          value={question}
          disabled={!canAsk}
          onChange={(e) => setQuestion(e.target.value)}
          onKeyDown={(e) => {
            if (e.key === 'Enter' && !e.shiftKey && !e.nativeEvent.isComposing) {
              e.preventDefault();
              submit();
            }
          }}
          placeholder={canAsk ? 'What does the document say about…' : 'Upload a PDF to start'}
          className="block w-full resize-y rounded-lg border border-neutral-200 bg-white px-3 py-2 text-sm text-neutral-900 placeholder:text-neutral-400 transition-colors hover:border-neutral-300 focus:border-accent focus:outline-none focus:ring-2 focus:ring-accent/30 disabled:cursor-not-allowed disabled:bg-neutral-50 disabled:text-neutral-400"
        />
        <div className="mt-3 flex items-center justify-between gap-3">
          <p className="hidden text-xs text-neutral-400 sm:block">
            Enter to send, Shift+Enter for a new line
          </p>
          <button
            type="button"
            onClick={submit}
            disabled={!canAsk || asking || !question.trim()}
            className="ml-auto inline-flex h-9 items-center gap-2 rounded-lg bg-accent px-4 text-sm font-medium text-white transition-colors hover:bg-accent-hover focus:outline-none focus-visible:ring-2 focus-visible:ring-accent focus-visible:ring-offset-2 disabled:cursor-not-allowed disabled:bg-neutral-200 disabled:text-neutral-400"
          >
            {asking && <Spinner className="h-4 w-4" />}
            Ask
          </button>
        </div>
      </section>

      {/* Answer */}
      <section aria-live="polite" aria-busy={asking} className="min-h-[3rem]">
        {asking && (
          <div className="flex items-center gap-2 text-sm text-neutral-500">
            <Spinner className="h-4 w-4" />
            Looking through your document…
          </div>
        )}

        {askError && !asking && (
          <p role="alert" className="text-sm text-red-600">
            {askError}
          </p>
        )}

        {result && !asking && (
          <div>
            <p
              className={`whitespace-pre-wrap text-[15px] leading-7 ${
                result.rejected ? 'text-neutral-500' : 'text-neutral-900'
              }`}
            >
              {result.answer}
            </p>
            {!result.rejected && result.sources.length > 0 && (
              <div className="mt-4 flex flex-wrap items-center gap-2">
                <span className="text-xs text-neutral-500">Cited pages</span>
                {result.sources.map((page) => (
                  <span
                    key={page}
                    className="rounded-full border border-neutral-200 bg-white px-2.5 py-0.5 text-xs font-medium text-neutral-700"
                  >
                    p. {page}
                  </span>
                ))}
              </div>
            )}
          </div>
        )}
      </section>
    </main>
  );
}
