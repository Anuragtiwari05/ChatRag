'use client';

// SourcesProvider.tsx
// Holds what each of the three sources currently has loaded, plus its chat.
//
// It lives in the root layout, which stays mounted while you move between pages.
// That is why switching from the PDF page to YouTube and back keeps your PDF,
// its summary and the whole conversation.
//
// It also wakes the sleeping server once (the free Render plan sleeps after
// 15 minutes) and shows the "Waking up the server" notice if that is slow.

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
  checkHealth,
  getStatus,
  type AskSource,
  type Summary,
} from '../lib/api';
import { sourceInfo, type Source } from '../lib/sources';
import { SpinnerIcon } from './Icons';

const WAKE_NOTICE_DELAY_MS = 3000; // show the "waking up" notice only if it is slow

export interface Message {
  id: number;
  role: 'user' | 'assistant';
  text: string;
  status: 'done' | 'pending' | 'error';
  sources?: AskSource[]; // where the answer came from
  rejected?: boolean; // true when the backend refused or the answer is not in the source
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
  asking: boolean;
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
  /** A document or summary is ready on the server. Starts a fresh conversation. */
  markLoaded: (source: Source, info: LoadedInfo) => void;
  /** Nothing is loaded any more. The optional notice is shown on the page. */
  markEmpty: (source: Source, notice?: string | null) => void;
  /** Adds a summary to what is already loaded, without touching the conversation. */
  setSummary: (source: Source, summary: Summary) => void;
  send: (source: Source, question: string, retryId?: number) => Promise<void>;
}

const Ctx = createContext<Api | null>(null);

export function SourcesProvider({ children }: { children: React.ReactNode }) {
  const [state, setState] = useState<State>(() => ({
    pdf: blank(),
    youtube: blank(),
    article: blank(),
  }));
  const [waking, setWaking] = useState(false);

  const nextId = useRef(1);
  // Instant guard against double submits (state updates are not instant).
  const askingRef = useRef<Record<Source, boolean>>({ pdf: false, youtube: false, article: false });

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

  // Sends a question. When retryId is given, the existing failed answer is
  // reused instead of adding a new question to the chat.
  const send = useCallback(
    async (source: Source, question: string, retryId?: number) => {
      if (askingRef.current[source]) return; // a request is already running
      askingRef.current[source] = true;
      patch(source, () => ({ asking: true }));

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
          messages: s.messages.map((m) => (m.id === id ? { ...m, status: 'pending' } : m)),
        }));
      }

      const id = answerId;
      const update = (change: Partial<Message>) =>
        patch(source, (s) => ({
          messages: s.messages.map((m) => (m.id === id ? { ...m, ...change } : m)),
        }));

      try {
        const res = await askQuestion(question, source);
        update({ status: 'done', text: res.answer, sources: res.sources, rejected: res.rejected });
      } catch (e) {
        const text = e instanceof ApiError ? e.message : 'Something went wrong. Please try again.';
        if (e instanceof ApiError && e.status === 409) {
          // The server restarted and lost it (the free plan has temporary
          // storage). Go back to the "add it again" state.
          markEmpty(
            source,
            `Your ${sourceInfo(source).noun} is no longer loaded on the server. Add it again to continue.`,
          );
        }
        update({ status: 'error', text });
      } finally {
        askingRef.current[source] = false;
        patch(source, () => ({ asking: false }));
      }
    },
    [patch, markEmpty],
  );

  const api = useMemo<Api>(
    () => ({ state, markLoaded, markEmpty, setSummary, send }),
    [state, markLoaded, markEmpty, setSummary, send],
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
  const { state, markLoaded, markEmpty, setSummary, send } = api;
  return useMemo(
    () => ({
      ...state[source],
      markLoaded: (info: LoadedInfo) => markLoaded(source, info),
      markEmpty: (notice?: string | null) => markEmpty(source, notice),
      setSummary: (summary: Summary) => setSummary(source, summary),
      send: (question: string, retryId?: number) => send(source, question, retryId),
    }),
    [state, source, markLoaded, markEmpty, setSummary, send],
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
