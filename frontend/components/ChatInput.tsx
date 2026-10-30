// ChatInput.tsx
// The message box fixed at the bottom of the chat area.
// Enter sends, Shift + Enter adds a new line. The Ask button is disabled
// while a request is in flight so a question can never be sent twice.

import { useEffect, useRef, useState } from 'react';
import { SendIcon, SpinnerIcon } from './Icons';

const MAX_CHARS = 500; // matches MAX_QUESTION_CHARS in app/guardrails.py

interface ChatInputProps {
  enabled: boolean; // false when no document is loaded
  busy: boolean; // true while waiting for an answer
  onSend: (question: string) => void;
}

export default function ChatInput({ enabled, busy, onSend }: ChatInputProps) {
  const [value, setValue] = useState('');
  const box = useRef<HTMLTextAreaElement>(null);

  // Grow the box with the text, up to a limit, then scroll inside it.
  useEffect(() => {
    const el = box.current;
    if (!el) return;
    el.style.height = 'auto';
    el.style.height = `${Math.min(el.scrollHeight, 160)}px`;
  }, [value]);

  const canSend = enabled && !busy && value.trim().length > 0;

  const send = () => {
    if (!canSend) return;
    onSend(value.trim());
    setValue('');
  };

  return (
    <div className="shrink-0 border-t border-line bg-surface p-3 sm:p-4">
      <div className="flex items-end gap-2 rounded-xl border border-line-strong bg-canvas p-2 focus-within:border-fg">
        <label htmlFor="question" className="sr-only">
          Ask a question about your document
        </label>
        <textarea
          id="question"
          ref={box}
          rows={1}
          value={value}
          maxLength={MAX_CHARS}
          disabled={!enabled}
          onChange={(e) => setValue(e.target.value)}
          onKeyDown={(e) => {
            // isComposing: do not send while the user is still choosing
            // characters with an input method (for example Hindi or Chinese).
            if (e.key === 'Enter' && !e.shiftKey && !e.nativeEvent.isComposing) {
              e.preventDefault();
              send();
            }
          }}
          placeholder={enabled ? 'Ask a question about your document' : 'Upload a PDF to start'}
          className="max-h-40 min-h-[40px] flex-1 resize-none bg-transparent px-2 py-2 text-sm leading-6 text-fg placeholder:text-fg-muted focus:outline-none disabled:cursor-not-allowed"
        />
        <button
          type="button"
          onClick={send}
          disabled={!canSend}
          aria-label={busy ? 'Waiting for the answer' : 'Send question'}
          className="inline-flex h-10 shrink-0 items-center gap-2 rounded-lg bg-fg px-4 text-sm font-medium text-inverse transition-colors hover:bg-fg/85 disabled:cursor-not-allowed disabled:bg-raised disabled:text-fg-muted"
        >
          {busy ? <SpinnerIcon className="h-4 w-4" /> : <SendIcon className="h-4 w-4" />}
          <span className="hidden sm:inline">Ask</span>
        </button>
      </div>
      <p className="mt-2 hidden px-1 text-xs text-fg-muted sm:block">
        Enter to send, Shift + Enter for a new line
      </p>
    </div>
  );
}
