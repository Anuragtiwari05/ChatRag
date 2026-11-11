'use client';

// ChatPanel.tsx
// The conversation, shared by the PDF, YouTube and Article pages.
// It reads and writes the chat of one source through useSource, so a conversation
// survives moving to another page and back.
// On larger screens the panel has a fixed height and scrolls inside, so new answers never
// push the page. On phones it grows with the conversation and the page scrolls, and the
// input box (ChatInput) sticks to the bottom of the screen.

import { useEffect, useRef } from 'react';
import { useReducedMotion } from 'framer-motion';
import { useSource } from './SourcesProvider';
import ChatMessage from './ChatMessage';
import ChatInput from './ChatInput';
import { SparkIcon } from './Icons';
import type { Source } from '../lib/sources';

interface ChatPanelProps {
  source: Source;
  enabled: boolean; // false until the PDF, summary and indexing are done
  disabledHint: string; // why the box is disabled, shown under it
  placeholder: string;
  emptyTitle: string; // shown before the first question
  emptyText: string;
}

export default function ChatPanel({
  source,
  enabled,
  disabledHint,
  placeholder,
  emptyTitle,
  emptyText,
}: ChatPanelProps) {
  const { messages, asking, send, stop, url, language, setLanguage } = useSource(source);
  const scroller = useRef<HTMLDivElement>(null);
  const end = useRef<HTMLDivElement>(null);
  const firstRun = useRef(true);
  const reduce = useReducedMotion();

  // Keep the newest message in view, including when a pending answer turns into the real
  // (taller) one. Skipped on the first render, so coming back to a page with an old
  // conversation does not jump down to the chat.
  useEffect(() => {
    if (firstRun.current) {
      firstRun.current = false;
      return;
    }
    const scrollToEnd = (behavior: ScrollBehavior) => {
      if (window.matchMedia('(min-width: 768px)').matches) {
        const el = scroller.current;
        el?.scrollTo({ top: el.scrollHeight, behavior });
      } else {
        end.current?.scrollIntoView({ behavior, block: 'end' });
      }
    };
    scrollToEnd(reduce ? 'auto' : 'smooth');

    // The typing dots are replaced by a taller answer a moment later. Keep following the
    // bottom while the newest messages change size, then stop.
    const el = scroller.current;
    if (!el || typeof ResizeObserver === 'undefined') return;
    const watcher = new ResizeObserver(() => scrollToEnd('auto'));
    Array.from(el.children).forEach((child) => watcher.observe(child));
    const stop = setTimeout(() => watcher.disconnect(), 1200);
    return () => {
      clearTimeout(stop);
      watcher.disconnect();
    };
  }, [messages, reduce]);

  const retry = (id: number) => {
    const target = messages.find((m) => m.id === id);
    if (target?.question) send(target.question, id);
  };

  return (
    <section
      id="chat"
      aria-label="Conversation"
      className="flex scroll-mt-20 flex-col rounded-xl border border-line bg-surface md:h-[clamp(26rem,72dvh,41rem)] md:overflow-hidden"
    >
      <div
        ref={scroller}
        role="log"
        aria-live="polite"
        aria-busy={asking}
        className="flex min-h-[min(22rem,55dvh)] flex-1 flex-col gap-5 p-4 sm:p-6 md:min-h-0 md:overflow-y-auto"
      >
        {messages.length === 0 ? (
          <div className="m-auto flex max-w-sm flex-col items-center gap-3 text-center">
            <span className="flex h-11 w-11 items-center justify-center rounded-full border border-line bg-raised">
              <SparkIcon className="h-5 w-5 text-fg-soft" />
            </span>
            <h2 className="text-base font-semibold text-fg">{emptyTitle}</h2>
            <p className="text-sm leading-6 text-fg-soft">{emptyText}</p>
          </div>
        ) : (
          messages.map((m) => (
            <ChatMessage key={m.id} message={m} source={source} videoUrl={url} onRetry={retry} />
          ))
        )}
        {/* Marks the end of the conversation. The margin keeps it clear of the sticky input. */}
        <div ref={end} aria-hidden="true" className="scroll-mb-40" />
      </div>

      <ChatInput
        enabled={enabled}
        busy={asking}
        placeholder={placeholder}
        hint={enabled ? 'Enter to send, Shift + Enter for a new line' : disabledHint}
        language={language}
        onLanguage={setLanguage}
        onSend={(q) => send(q)}
        onStop={stop}
      />
    </section>
  );
}
