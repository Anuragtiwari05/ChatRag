'use client';

// UrlSourceView.tsx
// The page body shared by YouTube and Article. They differ only in wording, in how a
// link is checked, and in the thumbnail, so one component serves both:
//
//   link field -> Summarize -> staged loader -> summary card -> chat
//
// What is loaded is kept in SourcesProvider, so leaving the page and coming back (or even
// reloading it) shows the same summary and conversation.

import { useCallback, useEffect, useRef, useState } from 'react';
import { AnimatePresence, motion, useReducedMotion } from 'framer-motion';
import { ApiError, getStatus, ingestUrl, summarizeLoaded } from '../lib/api';
import { track } from '../lib/analytics';
import type { Language } from '../lib/languages';
import { normalizeWebUrl, parseYouTubeId } from '../lib/youtube';
import { useSource } from './SourcesProvider';
import UrlForm from './UrlForm';
import SummaryLoader from './SummaryLoader';
import SummaryCard from './SummaryCard';
import ChatPanel from './ChatPanel';
import Alert from './Alert';

export type UrlSource = 'youtube' | 'article';

interface Copy {
  heading: string;
  intro: string;
  placeholder: string;
  hint: string; // shown under the field while nothing is loaded
  invalid: string; // the link is not the right kind
  empty: string; // the field is empty
  loading: [string, string, string];
  slow: string;
  chatPlaceholder: string;
  chatDisabled: string;
  chatEmptyTitle: string;
  chatEmptyText: string;
}

const COPY: Record<UrlSource, Copy> = {
  youtube: {
    heading: 'Summarize a YouTube video',
    intro: 'Paste a link to get a summary and the key moments, then ask the video questions.',
    placeholder: 'Paste a YouTube link',
    hint: 'Public and unlisted videos up to 60 minutes. A summary takes 30 to 90 seconds.',
    invalid: 'That is not a YouTube video link. Paste a youtube.com/watch, youtu.be or Shorts link.',
    empty: 'Paste a YouTube link first.',
    loading: ['Watching the video', 'Picking out the key points', 'Writing your summary'],
    slow: 'Taking longer than usual. Long videos can need up to 90 seconds.',
    chatPlaceholder: 'Ask about the video',
    chatDisabled: 'Summarize a video first. Questions unlock once the summary and indexing are done.',
    chatEmptyTitle: 'Ask the video anything',
    chatEmptyText: 'Each answer shows the time it came from. Click a time to open the video there.',
  },
  article: {
    heading: 'Summarize an article',
    intro: 'Paste a link to get a summary and the structure of the article, then ask it questions.',
    placeholder: 'Paste an article link',
    hint: 'Works with most public articles. Pages that need a login or sit behind a paywall cannot be read.',
    invalid: 'That does not look like a web address. Paste a full link, like https://example.com/post.',
    empty: 'Paste an article link first.',
    loading: ['Reading the article', 'Picking out the key points', 'Writing your summary'],
    slow: 'Taking longer than usual. Long articles can need up to a minute.',
    chatPlaceholder: 'Ask about the article',
    chatDisabled: 'Summarize an article first. Questions unlock once the summary and indexing are done.',
    chatEmptyTitle: 'Ask the article anything',
    chatEmptyText: 'Each answer shows the section it came from.',
  },
};

export default function UrlSourceView({ source }: { source: UrlSource }) {
  const copy = COPY[source];
  const src = useSource(source);
  const { markLoaded, markEmpty, setSummary, language, setLanguage } = src;
  const reduce = useReducedMotion();

  const [value, setValue] = useState('');
  const [touched, setTouched] = useState(false); // the field has been left or submitted once
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  // Put the stored link back in the field after a reload, once.
  const restored = useRef(false);
  useEffect(() => {
    if (!restored.current && src.url) {
      restored.current = true;
      setValue((v) => v || src.url || '');
    }
  }, [src.url]);

  // The link is valid for this source? Returns the address to send, or null.
  const videoId = source === 'youtube' ? parseYouTubeId(value) : null;
  const address = source === 'youtube' ? (videoId ? value.trim() : null) : normalizeWebUrl(value);

  // What to show under the field. Typing never shows an error; leaving the field or pressing
  // Summarize does, and it clears as soon as the link becomes valid.
  const fieldError =
    touched && !address ? (value.trim() ? copy.invalid : copy.empty) : null;

  const submit = useCallback(async () => {
    setTouched(true);
    if (!address || loading) return;

    setError(null);
    setLoading(true);
    try {
      const summary = await ingestUrl(address, source, language);
      track(source === 'youtube' ? 'youtube_summarized' : 'article_summarized'); // never the link
      markLoaded({
        title: summary.title,
        meta: summary.meta,
        url: videoId ? `https://www.youtube.com/watch?v=${videoId}` : address,
        summary,
      });
    } catch (e) {
      setError(e instanceof ApiError ? e.message : 'Something went wrong. Try again.');
      // A failure late in the job can leave the server with nothing loaded. Ask, and match it.
      getStatus(source)
        .then((s) => {
          if (!s.has_document) markEmpty();
        })
        .catch(() => {});
    } finally {
      setLoading(false);
    }
  }, [address, loading, source, videoId, language, markLoaded, markEmpty]);

  // Picking another language on the summary card rewrites the summary from what is already
  // loaded (nothing is fetched or watched again). The same loading animation is shown, and
  // the chat starts answering in that language too.
  const regenerate = useCallback(
    async (next: Language) => {
      if (loading) return;
      track('summary_language_changed', { language: next });
      setLanguage(next);
      setError(null);
      setLoading(true);
      try {
        setSummary(await summarizeLoaded(source, next));
      } catch (e) {
        setError(e instanceof ApiError ? e.message : 'Something went wrong. Try again.');
      } finally {
        setLoading(false);
      }
    },
    [loading, source, setLanguage, setSummary],
  );

  const askFromChip = (question: string) => {
    track('suggested_question_clicked', { source });
    src.send(question);
    // Bring the chat into view so the answer can be seen arriving.
    document.getElementById('chat')?.scrollIntoView({
      behavior: reduce ? 'auto' : 'smooth',
      block: 'center',
    });
  };

  const showNotice = !loading && !src.loaded && !error && src.notice;

  return (
    <div className="mx-auto w-full max-w-3xl px-4 pb-16 pt-10 sm:px-6 md:pt-14">
      <h1 className="text-title sm:text-[2rem]">{copy.heading}</h1>
      <p className="mt-2 text-lead text-fg-soft">{copy.intro}</p>

      <div className="mt-8">
        <UrlForm
          value={value}
          onChange={setValue}
          onBlur={() => value.trim() && setTouched(true)}
          onSubmit={submit}
          placeholder={copy.placeholder}
          busy={loading}
          error={fieldError}
          videoId={videoId}
          showThumbnail={source === 'youtube'}
        />
        {!src.loaded && !loading && !fieldError && (
          <p className="mt-3 text-sm text-fg-muted">{copy.hint}</p>
        )}
        {(error || showNotice) && (
          <Alert className="mt-4" onRetry={error && address && !loading ? submit : undefined}>
            {error ?? src.notice}
          </Alert>
        )}
      </div>

      {/* The loader and the summary swap places. The chat below glides to its new spot. */}
      <div className="mt-8">
        <AnimatePresence mode="wait" initial={false}>
          {loading ? (
            <motion.div
              key="loading"
              initial={{ opacity: 0 }}
              animate={{ opacity: 1 }}
              exit={{ opacity: 0, transition: { duration: 0.15 } }}
            >
              <SummaryLoader lines={copy.loading} slowText={copy.slow} />
            </motion.div>
          ) : src.summary ? (
            <motion.div
              key={`summary-${src.summary.title}`}
              exit={{ opacity: 0, transition: { duration: 0.15 } }}
            >
              <SummaryCard
                source={source}
                summary={src.summary}
                url={src.url ?? null}
                askDisabled={src.asking}
                onAsk={askFromChip}
                onLanguageChange={regenerate}
              />
            </motion.div>
          ) : null}
        </AnimatePresence>
      </div>

      <motion.div layout="position" className="mt-8">
        <ChatPanel
          source={source}
          enabled={src.loaded && !loading}
          disabledHint={copy.chatDisabled}
          placeholder={copy.chatPlaceholder}
          emptyTitle={copy.chatEmptyTitle}
          emptyText={copy.chatEmptyText}
        />
      </motion.div>
    </div>
  );
}
