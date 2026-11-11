'use client';

// SourcesProvider.tsx
// Holds what each of the three sources currently has loaded, plus its chat.
//
// It lives in the root layout, which stays mounted while you move between pages.
// That is why switching from the PDF page to YouTube and back keeps your PDF,
// its summary and the whole conversation.
//
// It also owns:
//   - the language choice (Auto, English, Hindi, Hinglish), remembered for the session
//   - streaming answers: tokens are collected and shown once per animation frame, the Stop
//     button aborts the request, and if streaming does not work the normal endpoint is used
//   - waking the sleeping server once (the free Render plan sleeps after 15 minutes) and
//     showing the "Waking up the server" notice if that is slow

import {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useMemo,
  useRef,
  useState,
} from 'react';
import { AnimatePresence, motion } from 'framer-motion';
import {
  ApiError,
  askQuestion,
  askQuestionStream,
  checkHealth,
  getStatus,
  type AskSource,
  type Summary,
} from '../lib/api';
import { track } from '../lib/analytics';
import { readSavedLanguage, saveLanguage, type Language } from '../lib/languages';
import { sourceInfo, type Source } from '../lib/sources';
import { SpinnerIcon } from './Icons';

const WAKE_NOTICE_DELAY_MS = 3000; // show the "waking up" notice only if it is slow

export interface Message {
  id: number;
  role: 'user' | 'assistant';
  text: string;
  // pending: waiting for the first word. streaming: words are arriving. done / error: finished.
  status: 'done' | 'pending' | 'streaming' | 'error';
  sources?: AskSource[]; // where the answer came from
  rejected?: boolean; // true when the backend refused or the answer is not in the source
  stopped?: boolean; // the user pressed Stop before the answer was finished
  question?: string; // the question an assistant message answers (used by Try again)
}

/** What is loaded for one source. */
export interface LoadedInfo {
  title: string;
  meta: string | null;
  url?: string | null; // the video or article address
  summary?: Summary | null;
}

interface SourceState extends LoadedInfo {
  checked: boolean; // has the server been asked yet?
  loaded: boolean;
  messages: Message[];
  asking: boolean; // waiting for, or receiving, an answer
  notice: string | null; // a message for the page, e.g. "your PDF is no longer loaded"
}

type State = Record<Source, SourceState>;

const blank = (): SourceState => ({
  checked: false,
  loaded: false,
  title: '',
  meta: null,
  url: null,
  summary: null,
  messages: [],
  asking: false,
  notice: null,
});

interface Api {
  state: State;
  language: Language;
  setLanguage: (language: Language) => void;
  /** A document or summary is ready on the server. Starts a fresh conversation. */
  markLoaded: (source: Source, info: LoadedInfo) => void;
  /** Nothing is loaded any more. The optional notice is shown on the page. */
  markEmpty: (source: Source, notice?: string | null) => void;
  /** Adds a summary to what is already loaded, without touching the conversation. */
  setSummary: (source: Source, summary: Summary) => void;
  send: (source: Source, question: string, retryId?: number) => Promise<void>;
  /** Stops the answer that is being written for a source. */
  stop: (source: Source) => void;
}

const Ctx = createContext<Api | null>(null);

export function SourcesProvider({ children }: { children: React.ReactNode }) {
  const [state, setState] = useState<State>(() => ({
    pdf: blank(),
    youtube: blank(),
    article: blank(),
  }));
  const [waking, setWaking] = useState(false);

  // The language starts as "auto" on the server render, then the saved choice is read once
  // the page is in the browser (reading it earlier would not match the pre-built HTML).
  const [language, setLanguageState] = useState<Language>('auto');
  const languageRef = useRef<Language>('auto');
  useEffect(() => {
    const saved = readSavedLanguage();
    languageRef.current = saved;
    setLanguageState(saved);
  }, []);
  const setLanguage = useCallback((next: Language) => {
    languageRef.current = next;
    setLanguageState(next);
    saveLanguage(next);
  }, []);

  const nextId = useRef(1);
  // Instant guard against double submits (state updates are not instant).
  const askingRef = useRef<Record<Source, boolean>>({ pdf: false, youtube: false, article: false });
  // The controller of the answer being streamed for each source, so Stop can abort it.
  const abortRef = useRef<Partial<Record<Source, AbortController>>>({});

  const patch = useCallback((source: Source, change: (s: SourceState) => Partial<SourceState>) => {
    setState((prev) => ({ ...prev, [source]: { ...prev[source], ...change(prev[source]) } }));
  }, []);

  // On first load: wake the server, then ask each source what is already loaded.
  // After a server restart the answer is "nothing", and the pages ask to load again.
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

      await Promise.all(
        (['pdf', 'youtube', 'article'] as Source[]).map(async (source) => {
          try {
            const s = await getStatus(source);
            if (cancelled) return;
            patch(source, () =>
              s.has_document
                ? {
                    checked: true,
                    loaded: true,
                    title: s.title ?? '',
                    meta: s.meta,
                    url: s.url,
                    summary: s.summary,
                  }
                : { checked: true },
            );
          } catch {
            // Not fatal: the user can still load something.
            if (!cancelled) patch(source, () => ({ checked: true }));
          }
        }),
      );
    })();

    return () => {
      cancelled = true;
      clearTimeout(notice);
    };
  }, [patch]);

  const markLoaded = useCallback(
    (source: Source, info: LoadedInfo) => {
      patch(source, () => ({
        checked: true,
        loaded: true,
        title: info.title,
        meta: info.meta,
        url: info.url ?? null,
        summary: info.summary ?? null,
        messages: [], // a new document starts a fresh conversation
        notice: null,
      }));
    },
    [patch],
  );

  const markEmpty = useCallback(
    (source: Source, notice: string | null = null) => {
      patch(source, () => ({
        checked: true,
        loaded: false,
        title: '',
        meta: null,
        url: null,
        summary: null,
        notice,
      }));
    },
    [patch],
  );

  const setSummary = useCallback(
    (source: Source, summary: Summary) => patch(source, () => ({ summary })),
    [patch],
  );

  const stop = useCallback((source: Source) => {
    const running = abortRef.current[source];
    if (!running) return;
    track('answer_stopped');
    running.abort();
  }, []);

  // Sends a question. When retryId is given, the existing failed answer is
  // reused instead of adding a new question to the chat.
  const send = useCallback(
    async (source: Source, question: string, retryId?: number) => {
      if (askingRef.current[source]) return; // a request is already running
      askingRef.current[source] = true;
      patch(source, () => ({ asking: true }));
      // Only the source and the language are sent, never the question. A retry is not a new question.
      if (retryId === undefined) track('question_asked', { source, language: languageRef.current });

      let answerId = retryId;
      if (answerId === undefined) {
        const userId = nextId.current++;
        const pendingId = nextId.current++;
        answerId = pendingId;
        patch(source, (s) => ({
          messages: [
            ...s.messages,
            { id: userId, role: 'user', text: question, status: 'done' },
            { id: pendingId, role: 'assistant', text: '', status: 'pending', question },
          ],
        }));
      } else {
        const id = answerId;
        patch(source, (s) => ({
          messages: s.messages.map((m) =>
            m.id === id ? { ...m, status: 'pending', text: '', stopped: false, rejected: false } : m,
          ),
        }));
      }

      const id = answerId;
      const update = (change: (m: Message) => Partial<Message>) =>
        patch(source, (s) => ({
          messages: s.messages.map((m) => (m.id === id ? { ...m, ...change(m) } : m)),
        }));

      // Words arrive faster than the screen can repaint. They are collected here and put
      // on screen once per animation frame, so a long answer does not make the page lag.
      let waiting = '';
      let frame = 0;
      const flush = () => {
        frame = 0;
        if (!waiting) return;
        const text = waiting;
        waiting = '';
        update((m) => ({ status: 'streaming', text: m.text + text }));
      };
      const onToken = (text: string) => {
        waiting += text;
        if (!frame) frame = requestAnimationFrame(flush);
      };
      const flushNow = () => {
        if (frame) cancelAnimationFrame(frame);
        flush();
      };

      const controller = new AbortController();
      abortRef.current[source] = controller;
      const language = languageRef.current;

      // A failed answer: show the message, and if the server lost the document, say so.
      const fail = (error: unknown, status?: number) => {
        const text = error instanceof ApiError ? error.message : 'Something went wrong. Please try again.';
        if ((error instanceof ApiError ? error.status : status) === 409) {
          // The server restarted and lost it (the free plan has temporary
          // storage). Go back to the "add it again" state.
          markEmpty(
            source,
            `Your ${sourceInfo(source).noun} is no longer loaded on the server. Add it again to continue.`,
          );
        }
        update(() => ({ status: 'error', text }));
      };

      try {
        const result = await askQuestionStream(question, source, language, onToken, controller.signal);
        flushNow();

        if (result.kind === 'done') {
          // The final text replaces the streamed one: it has the citation markers removed.
          update(() => ({ status: 'done', text: result.answer, sources: result.sources, rejected: false }));
        } else if (result.kind === 'refused') {
          // Not in the source, or it failed the guardrail: swap in the calm "not found" note.
          update(() => ({ status: 'done', text: result.answer, sources: [], rejected: true }));
        } else if (result.kind === 'aborted') {
          update(() => ({ status: 'done', stopped: true, sources: [] }));
        } else if (result.kind === 'error') {
          fail(new ApiError(result.message, result.status), result.status);
        } else {
          // Streaming did not work (network or proxy). Ask for the whole answer instead.
          update(() => ({ status: 'pending', text: '' }));
          try {
            const res = await askQuestion(question, source, language);
            update(() => ({ status: 'done', text: res.answer, sources: res.sources, rejected: res.rejected }));
          } catch (e) {
            fail(e);
          }
        }
      } catch (e) {
        flushNow();
        fail(e);
      } finally {
        if (abortRef.current[source] === controller) delete abortRef.current[source];
        askingRef.current[source] = false;
        patch(source, () => ({ asking: false }));
      }
    },
    [patch, markEmpty],
  );

  const api = useMemo<Api>(
    () => ({ state, language, setLanguage, markLoaded, markEmpty, setSummary, send, stop }),
    [state, language, setLanguage, markLoaded, markEmpty, setSummary, send, stop],
  );

  return (
    <Ctx.Provider value={api}>
      {children}
      <WakeNotice show={waking} />
    </Ctx.Provider>
  );
}

/** Everything a page needs for one source, plus the actions that change it. */
export function useSource(source: Source) {
  const api = useContext(Ctx);
  if (!api) throw new Error('useSource must be used inside SourcesProvider');
  const { state, language, setLanguage, markLoaded, markEmpty, setSummary, send, stop } = api;
  return useMemo(
    () => ({
      ...state[source],
      language,
      setLanguage,
      markLoaded: (info: LoadedInfo) => markLoaded(source, info),
      markEmpty: (notice?: string | null) => markEmpty(source, notice),
      setSummary: (summary: Summary) => setSummary(source, summary),
      send: (question: string, retryId?: number) => send(source, question, retryId),
      stop: () => stop(source),
    }),
    [state, source, language, setLanguage, markLoaded, markEmpty, setSummary, send, stop],
  );
}

/** Fixed at the bottom of the screen, so it never pushes the page around. */
function WakeNotice({ show }: { show: boolean }) {
  return (
    <div className="pointer-events-none fixed inset-x-0 bottom-4 z-50 flex justify-center px-4">
      <AnimatePresence>
        {show && (
          <motion.div
            role="status"
            initial={{ opacity: 0, y: 12 }}
            animate={{ opacity: 1, y: 0 }}
            exit={{ opacity: 0, y: 12 }}
            transition={{ duration: 0.25 }}
            className="pointer-events-auto flex max-w-md items-center gap-2.5 rounded-xl border border-line-strong bg-surface px-4 py-3 text-sm text-fg-soft shadow-lift"
          >
            <SpinnerIcon className="h-4 w-4 shrink-0 text-fg" />
            Waking up the server. This can take up to a minute on the free plan.
          </motion.div>
        )}
      </AnimatePresence>
    </div>
  );
}
