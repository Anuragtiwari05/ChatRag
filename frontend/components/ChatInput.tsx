'use client';

// ChatInput.tsx
// The message box fixed at the bottom of the chat panel.
// Enter sends, Shift + Enter adds a new line. The box grows with the text.
// While an answer is being written the box is disabled (a question can never be sent
// twice) and the Ask button becomes a Stop button that cuts the answer short.
// Under the box: a hint on the left, the reply language picker on the right.

import { useEffect, useRef, useState } from 'react';
import LanguageSelect from './LanguageSelect';
import { SendIcon, StopIcon } from './Icons';
import type { Language } from '../lib/languages';

const MAX_CHARS = 500; // matches MAX_QUESTION_CHARS in app/guardrails.py

interface ChatInputProps {
  enabled: boolean; // false until the source is ready
  busy: boolean; // true while an answer is on its way
  placeholder: string;
  hint: string; // shown under the box: why it is disabled, or how to use it
  language: Language;
  onLanguage: (language: Language) => void;
  onSend: (question: string) => void;
  onStop: () => void;
}

export default function ChatInput({
  enabled,
  busy,
  placeholder,
  hint,
  language,
  onLanguage,
  onSend,
  onStop,
}: ChatInputProps) {
  const [value, setValue] = useState('');
  const box = useRef<HTMLTextAreaElement>(null);
  const hadFocus = useRef(false);

  // Grow the box with the text, up to a limit, then scroll inside it.
  useEffect(() => {
    const el = box.current;
    if (!el) return;
    el.style.height = 'auto';
    el.style.height = `${Math.min(el.scrollHeight, 160)}px`;
  }, [value]);

  // A disabled box loses focus. Give it back when the answer arrives, so the
  // user can keep typing without reaching for the mouse.
  useEffect(() => {
    if (!busy && enabled && hadFocus.current) {
      box.current?.focus();
      hadFocus.current = false;
    }
  }, [busy, enabled]);

  const canSend = enabled && !busy && value.trim().length > 0;

  const send = () => {
    if (!canSend) return;
    hadFocus.current = document.activeElement === box.current;
    onSend(value.trim());
    setValue('');
  };

  return (
    // On phones the box sticks to the bottom of the screen while the conversation is in view,
    // and keeps clear of the home bar. From md up it is simply the bottom of the panel.
    <div className="sticky bottom-0 z-20 shrink-0 rounded-b-xl border-t border-line bg-surface p-3 pb-[max(0.75rem,env(safe-area-inset-bottom))] sm:p-4 sm:pb-[max(1rem,env(safe-area-inset-bottom))] md:static">
      <div className="flex items-end gap-2 rounded-xl border border-line-strong bg-canvas p-2 focus-within:border-fg focus-within:outline focus-within:outline-2 focus-within:outline-offset-2 focus-within:outline-fg">
        <label htmlFor="question" className="sr-only">
          Your question
        </label>
        <textarea
          id="question"
          ref={box}
          rows={1}
          value={value}
          maxLength={MAX_CHARS}
          disabled={!enabled || busy}
          aria-describedby="question-hint"
          onChange={(e) => setValue(e.target.value)}
          onKeyDown={(e) => {
            // isComposing: do not send while the user is still choosing
            // characters with an input method (for example Hindi or Chinese).
            if (e.key === 'Enter' && !e.shiftKey && !e.nativeEvent.isComposing) {
              e.preventDefault();
              send();
            }
          }}
          placeholder={placeholder}
          className="max-h-40 min-h-[44px] flex-1 resize-none bg-transparent px-2 py-2.5 text-base leading-6 text-fg placeholder:text-fg-muted focus:outline-none disabled:cursor-not-allowed disabled:opacity-60 sm:text-sm"
        />
        {busy ? (
          <button
            type="button"
            onClick={onStop}
            className="inline-flex h-11 shrink-0 items-center gap-2 rounded-lg border border-line-strong bg-raised px-4 text-sm font-medium text-fg transition-colors hover:bg-header"
          >
            <StopIcon className="h-4 w-4" />
            Stop
          </button>
        ) : (
          <button
            type="button"
            onClick={send}
            disabled={!canSend}
            className="inline-flex h-11 shrink-0 items-center gap-2 rounded-lg bg-fg px-4 text-sm font-medium text-inverse transition-colors hover:bg-fg/85 disabled:cursor-not-allowed disabled:bg-raised disabled:text-fg-muted"
          >
            <SendIcon className="h-4 w-4" />
            Ask
          </button>
        )}
      </div>

      <div className="mt-2 flex items-center justify-between gap-3">
        <p id="question-hint" className="min-w-0 flex-1 px-1 text-xs text-fg-muted">
          {hint}
        </p>
        <LanguageSelect value={language} onChange={onLanguage} label="Reply language" />
      </div>
    </div>
  );
}
