'use client';

// ChatMessage.tsx
// One message in the conversation. A message is one of:
//   - the user's question: a white bubble on the right
//   - a pending answer: three pulsing dots, until the first words arrive
//   - an answer: plain text on the left (no bubble). While it is being written it grows word
//     by word with a blinking cursor; when it is done, citation pills pop in under it
//   - a stopped answer: whatever arrived before Stop, marked "Stopped"
//   - a "not in the source" answer: a calm dashed note, not an error
//   - an error: with a Try again button

import { AnimatePresence, motion } from 'framer-motion';
import Markdown from './Markdown';
import { AlertIcon, ArrowUpRightIcon, InfoIcon, RetryIcon } from './Icons';
import { track } from '../lib/analytics';
import { videoLinkAt } from '../lib/youtube';
import type { Source } from '../lib/sources';
import type { Message } from './SourcesProvider';

interface ChatMessageProps {
  message: Message;
  source: Source;
  videoUrl?: string | null; // lets YouTube citations open the video at that time
  onRetry: (id: number) => void;
}

const EASE = [0.22, 1, 0.36, 1] as const;

/** Three softly pulsing dots shown while waiting for an answer. */
function TypingIndicator() {
  return (
    <div className="flex items-center gap-1.5 py-2" role="status" aria-label="Looking for the answer">
      {[0, 1, 2].map((i) => (
        <span
          key={i}
          className="h-2 w-2 animate-dot rounded-full bg-fg-soft"
          style={{ animationDelay: `${i * 0.18}s` }}
        />
      ))}
    </div>
  );
}

/** A small pill saying where the answer came from. YouTube pills open the video at that time. */
function Citation({
  location,
  source,
  videoUrl,
}: {
  location: string;
  source: Source;
  videoUrl?: string | null;
}) {
  const label = location === 'summary' ? 'Summary' : location;
  const base =
    'inline-flex items-center gap-1 rounded-full border border-line-strong bg-raised px-2.5 py-0.5 text-xs font-medium text-fg';

  if (source === 'youtube' && videoUrl && location !== 'summary') {
    return (
      <a
        href={videoLinkAt(videoUrl, location)}
        onClick={() => track('timestamp_clicked')}
        target="_blank"
        rel="noopener noreferrer"
        aria-label={`Open the video at ${label} (opens in a new tab)`}
        // The ::after widens the tap area to 44px without changing how the pill looks.
        className={`${base} relative font-mono transition-colors after:absolute after:-inset-y-2.5 after:inset-x-0 hover:border-fg hover:bg-header`}
      >
        {label}
        <ArrowUpRightIcon className="h-3 w-3 text-fg-soft" />
      </a>
    );
  }
  return <span className={`${base} ${source === 'youtube' ? 'font-mono' : ''}`}>{label}</span>;
}

export default function ChatMessage({ message, source, videoUrl, onRetry }: ChatMessageProps) {
  // ---------- The user's question ----------
  if (message.role === 'user') {
    return (
      <motion.div
        className="flex justify-end"
        initial={{ opacity: 0, y: 8, scale: 0.98 }}
        animate={{ opacity: 1, y: 0, scale: 1 }}
        transition={{ duration: 0.22, ease: EASE }}
      >
        <p className="max-w-[85%] whitespace-pre-wrap break-words rounded-2xl rounded-br-md bg-fg px-4 py-2.5 text-sm leading-6 text-inverse">
          {message.text}
        </p>
      </motion.div>
    );
  }

  // ---------- Assistant messages ----------
  // "Not in the source" is recognised two ways: the backend flag, and the refusal sentence.
  const notFound = message.rejected || message.text.startsWith('I could not find that in the');
  const streaming = message.status === 'streaming';

  // Which look the message has. When this changes, the old look fades out and the new one
  // fades in (so a streamed answer that fails the guardrail is swapped out smoothly).
  // Pending dots -> the first words -> the finished answer: "answer" stays the same view,
  // so the text keeps growing in place instead of being redrawn.
  let view: 'pending' | 'error' | 'stopped' | 'notfound' | 'answer';
  if (message.status === 'pending') view = 'pending';
  else if (message.status === 'error') view = 'error';
  else if (message.stopped && !message.text.trim()) view = 'stopped';
  else if (message.status === 'done' && notFound) view = 'notfound';
  else view = 'answer';

  let body: React.ReactNode;
  if (view === 'pending') {
    body = <TypingIndicator />;
  } else if (view === 'stopped') {
    body = <p className="text-sm italic text-fg-muted">Stopped.</p>;
  } else if (view === 'error') {
    body = (
      <div className="flex flex-col items-start gap-3 rounded-xl border border-line-strong px-4 py-3">
        <p className="flex items-start gap-2 text-sm text-fg">
          <AlertIcon className="mt-0.5 h-4 w-4 shrink-0" />
          <span>{message.text}</span>
        </p>
        <button
          type="button"
          onClick={() => onRetry(message.id)}
          className="inline-flex min-h-11 items-center gap-1.5 rounded-lg border border-line-strong px-3.5 text-sm font-medium text-fg transition-colors hover:bg-raised"
        >
          <RetryIcon className="h-3.5 w-3.5" />
          Try again
        </button>
      </div>
    );
  } else if (view === 'notfound') {
    // Not in the source: a quiet dashed note. This is a normal outcome, not a failure.
    body = (
      <div className="flex items-start gap-2.5 rounded-xl border border-dashed border-line-strong px-4 py-3 text-sm text-fg-soft">
        <InfoIcon className="mt-0.5 h-4 w-4 shrink-0" />
        <Markdown text={message.text} />
      </div>
    );
  } else {
    body = (
      <>
        <div className="text-[15px] text-fg">
          <Markdown text={message.text} streaming={streaming} />
        </div>
        {message.stopped && <p className="mt-2 text-xs italic text-fg-muted">Stopped.</p>}
        {/* The pills arrive only once the answer has passed the guardrail, and pop in one by one. */}
        {!streaming && message.sources && message.sources.length > 0 && (
          <motion.ul
            aria-label="Sources"
            className="mt-3 flex flex-wrap items-center gap-2"
            initial="hidden"
            animate="show"
            variants={{ show: { transition: { staggerChildren: 0.06, delayChildren: 0.15 } } }}
          >
            {message.sources.map((s) => (
              <motion.li
                key={s.location}
                variants={{ hidden: { opacity: 0, scale: 0.9, y: 4 }, show: { opacity: 1, scale: 1, y: 0 } }}
              >
                <Citation location={s.location} source={source} videoUrl={videoUrl} />
              </motion.li>
            ))}
          </motion.ul>
        )}
      </>
    );
  }

  return (
    <div className="flex justify-start">
      <div className="w-full max-w-[94%] sm:max-w-[88%]">
        <AnimatePresence mode="wait" initial={false}>
          <motion.div
            key={view}
            initial={{ opacity: 0, y: 6, filter: 'blur(4px)' }}
            animate={{ opacity: 1, y: 0, filter: 'blur(0px)' }}
            exit={{ opacity: 0, transition: { duration: 0.1 } }}
            transition={{ duration: 0.4, ease: EASE }}
          >
            {body}
          </motion.div>
        </AnimatePresence>
      </div>
    </div>
  );
}
