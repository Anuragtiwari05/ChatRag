'use client';

// page.tsx
// The only page of the app. It owns all the state (document, chat history,
// loading flags) and passes it down to small display components:
//   Header      status of the loaded document
//   UploadPanel drag and drop upload
//   ChatMessage one bubble per question or answer
//   ChatInput   the box at the bottom
//
// Flow: wake the server -> ask /api/status if a document is loaded ->
// user uploads a PDF -> user asks questions -> answers appear in the chat.

import { useCallback, useEffect, useRef, useState } from 'react';
import { ApiError, askQuestion, checkHealth, getStatus, uploadPdf } from '../lib/api';
import Header, { type DocStatus } from '../components/Header';
import UploadPanel, { type DocInfo } from '../components/UploadPanel';
import ChatMessage, { type Message } from '../components/ChatMessage';
import ChatInput from '../components/ChatInput';
import EmptyState from '../components/EmptyState';
import { SpinnerIcon } from '../components/Icons';

const MAX_BYTES = 5 * 1024 * 1024; // must match MAX_UPLOAD_BYTES in app/main.py
const WAKE_NOTICE_DELAY_MS = 3000; // show the "waking up" notice only if it is slow

export default function Home() {
  // ---------- Document state ----------
  const [docStatus, setDocStatus] = useState<DocStatus>('checking');
  const [waking, setWaking] = useState(false);
  const [doc, setDoc] = useState<DocInfo | null>(null);
  const [uploading, setUploading] = useState(false);
  const [uploadError, setUploadError] = useState<string | null>(null);
  const [retryFile, setRetryFile] = useState<File | null>(null); // last file that failed to upload

  // ---------- Chat state ----------
  const [messages, setMessages] = useState<Message[]>([]);
  const [asking, setAsking] = useState(false);
  const nextId = useRef(1);
  const askingRef = useRef(false); // instant guard against double submits
  const chatScroll = useRef<HTMLDivElement>(null);

  // On first load: wake the server (the free tier sleeps), then ask whether a
  // document is already loaded. After a server restart the answer is "no",
  // and the UI simply asks the user to upload again.
  useEffect(() => {
    let cancelled = false;
    const notice = setTimeout(() => {
      if (!cancelled) setWaking(true);
    }, WAKE_NOTICE_DELAY_MS);

    (async () => {
      try {
        await checkHealth();
      } catch {
        /* Expected while the server is still waking, try status anyway. */
      }
      clearTimeout(notice);
      if (cancelled) return;
      setWaking(false);
      try {
        const s = await getStatus();
        if (cancelled) return;
        if (s.has_document) {
          setDoc({ chunks: s.chunk_count });
          setDocStatus('loaded');
        } else {
          setDocStatus('empty');
        }
      } catch {
        // Not fatal: the user can still upload.
        if (!cancelled) setDocStatus('empty');
      }
    })();

    return () => {
      cancelled = true;
      clearTimeout(notice);
    };
  }, []);

  // Keep the newest message in view. Smooth scrolling is skipped for users
  // who asked their system for reduced motion.
  useEffect(() => {
    const el = chatScroll.current;
    if (!el) return;
    const reduce = window.matchMedia('(prefers-reduced-motion: reduce)').matches;
    el.scrollTo({ top: el.scrollHeight, behavior: reduce ? 'auto' : 'smooth' });
  }, [messages]);

  // ---------- Upload ----------
  const handleFile = useCallback(async (file: File | undefined) => {
    if (!file) return;
    setUploadError(null);
    setRetryFile(null);

    // Check the file in the browser first, for instant friendly feedback.
    if (!file.name.toLowerCase().endsWith('.pdf')) {
      setUploadError('That is not a PDF. Please choose a file that ends in .pdf.');
      return;
    }
    if (file.size === 0) {
      setUploadError('That file is empty. Please choose a different PDF.');
      return;
    }
    if (file.size > MAX_BYTES) {
      setUploadError('That file is over the 5 MB limit. Please choose a smaller PDF.');
      return;
    }

    setUploading(true);
    try {
      const res = await uploadPdf(file);
      setDoc({ filename: res.filename, pages: res.pages, chunks: res.chunks });
      setDocStatus('loaded');
      // A new document starts a fresh conversation.
      setMessages([]);
    } catch (e) {
      setUploadError(e instanceof ApiError ? e.message : 'Upload failed. Please try again.');
      // Offer "Try again" only for problems that may be temporary.
      if (!(e instanceof ApiError) || e.kind !== 'http' || e.status >= 500) setRetryFile(file);
    } finally {
      setUploading(false);
    }
  }, []);

  // ---------- Asking ----------
  // Sends a question. When retryId is given, the existing failed answer is
  // reused instead of adding a new question to the chat.
  const send = useCallback(async (question: string, retryId?: number) => {
    if (askingRef.current) return; // a request is already running
    askingRef.current = true;
    setAsking(true);

    let answerId = retryId;
    if (answerId === undefined) {
      const userId = nextId.current++;
      answerId = nextId.current++;
      const pendingId = answerId;
      setMessages((m) => [
        ...m,
        { id: userId, role: 'user', text: question, status: 'done' },
        { id: pendingId, role: 'assistant', text: '', status: 'pending', question },
      ]);
    } else {
      const id = answerId;
      setMessages((m) => m.map((x) => (x.id === id ? { ...x, status: 'pending' } : x)));
    }

    const id = answerId;
    try {
      const res = await askQuestion(question);
      setMessages((m) =>
        m.map((x) =>
          x.id === id
            ? { ...x, status: 'done', text: res.answer, sources: res.sources, rejected: res.rejected }
            : x,
        ),
      );
    } catch (e) {
      const text = e instanceof ApiError ? e.message : 'Something went wrong. Please try again.';
      if (e instanceof ApiError && e.status === 409) {
        // The server restarted and lost the document (the free plan has
        // temporary storage). Go back to the upload state.
        setDoc(null);
        setDocStatus('empty');
        setUploadError('Your document is no longer loaded on the server. Please upload the PDF again.');
      }
      setMessages((m) => m.map((x) => (x.id === id ? { ...x, status: 'error', text } : x)));
    } finally {
      askingRef.current = false;
      setAsking(false);
    }
  }, []);

  const retryAnswer = useCallback(
    (id: number) => {
      const target = messages.find((m) => m.id === id);
      if (target?.question) send(target.question, id);
    },
    [messages, send],
  );

  const hasDocument = doc !== null;
  const statusLabel = doc?.filename ?? (doc ? `${doc.chunks} chunks` : undefined);

  return (
    <div className="flex h-[100dvh] flex-col bg-canvas">
      <Header status={docStatus} label={statusLabel} />

      {/* The page can scroll on small screens, the chat card keeps its own scroll. */}
      <main className="mx-auto flex min-h-0 w-full max-w-4xl flex-1 flex-col gap-4 overflow-y-auto px-4 py-4">
        {waking && (
          <div
            role="status"
            className="flex items-center gap-2 rounded-lg border border-line bg-surface px-4 py-3 text-sm text-fg-soft"
          >
            <SpinnerIcon className="h-4 w-4 shrink-0" />
            Waking up the server. This can take up to a minute on the free plan.
          </div>
        )}

        <UploadPanel
          doc={doc}
          uploading={uploading}
          error={uploadError}
          onFile={handleFile}
          onRetry={retryFile ? () => handleFile(retryFile) : undefined}
        />

        {/* The chat card: messages scroll, the input stays at the bottom. */}
        <section
          aria-label="Conversation"
          className="flex min-h-[340px] flex-1 flex-col overflow-hidden rounded-2xl border border-line bg-surface shadow-card"
        >
          <div
            ref={chatScroll}
            role="log"
            aria-live="polite"
            aria-busy={asking}
            className="flex min-h-0 flex-1 flex-col gap-4 overflow-y-auto p-4 sm:p-5"
          >
            {messages.length === 0 ? (
              <EmptyState hasDocument={hasDocument} onPick={send} disabled={asking || !hasDocument} />
            ) : (
              messages.map((m) => <ChatMessage key={m.id} message={m} onRetry={retryAnswer} />)
            )}
          </div>

          <ChatInput enabled={hasDocument && !uploading} busy={asking} onSend={send} />
        </section>
      </main>
    </div>
  );
}
