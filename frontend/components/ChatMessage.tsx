// ChatMessage.tsx
// One message bubble in the conversation. A message is one of:
//   - the user's question
//   - an answer (normal, or "rejected" which gets a gray notice style)
//   - a pending answer (typing indicator)
//   - an error, with a Try again button

import Markdown from './Markdown';
import { AlertIcon, InfoIcon, RetryIcon } from './Icons';

export interface Message {
  id: number;
  role: 'user' | 'assistant';
  text: string;
  status: 'done' | 'pending' | 'error';
  sources?: number[]; // page numbers the answer cited
  rejected?: boolean; // true when the backend refused or blocked the question
  question?: string; // the question this assistant message answers (for retry)
}

interface ChatMessageProps {
  message: Message;
  onRetry: (id: number) => void;
}

/** Three softly pulsing dots shown while waiting for an answer. */
function TypingIndicator() {
  return (
    <div className="flex items-center gap-1.5 py-1" role="status" aria-label="Looking through your document">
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

export default function ChatMessage({ message, onRetry }: ChatMessageProps) {
  // ---------- The user's question: right aligned, white bubble ----------
  if (message.role === 'user') {
    return (
      <div className="flex justify-end animate-rise">
        <p className="max-w-[85%] whitespace-pre-wrap break-words rounded-2xl rounded-br-md bg-fg px-4 py-2.5 text-sm leading-6 text-inverse">
          {message.text}
        </p>
      </div>
    );
  }

  // ---------- Assistant messages: left aligned ----------
  let body: React.ReactNode;
  let boxClass = 'border-line bg-surface';

  if (message.status === 'pending') {
    body = <TypingIndicator />;
  } else if (message.status === 'error') {
    boxClass = 'border-line-strong bg-surface';
    body = (
      <div className="flex flex-col items-start gap-3">
        <p className="flex items-start gap-2 text-sm text-fg">
          <AlertIcon className="mt-0.5 h-4 w-4 shrink-0" />
          <span>{message.text}</span>
        </p>
        <button
          type="button"
          onClick={() => onRetry(message.id)}
          className="inline-flex items-center gap-1.5 rounded-lg border border-line-strong px-3 py-1.5 text-xs font-medium text-fg transition-colors hover:bg-raised"
        >
          <RetryIcon className="h-3.5 w-3.5" />
          Try again
        </button>
      </div>
    );
  } else if (message.rejected) {
    // A refusal or a blocked question: dashed gray notice, clearly not an answer.
    boxClass = 'border-dashed border-line-strong bg-canvas';
    body = (
      <div className="flex items-start gap-2 text-sm text-fg-soft">
        <InfoIcon className="mt-0.5 h-4 w-4 shrink-0" />
        <div>
          <p className="mb-1 text-xs font-medium uppercase tracking-wide text-fg-muted">Not answered</p>
          <Markdown text={message.text} />
        </div>
      </div>
    );
  } else {
    body = (
      <>
        <div className="text-[15px] text-fg">
          <Markdown text={message.text} />
        </div>
        {message.sources && message.sources.length > 0 && (
          <div className="mt-4 flex flex-wrap items-center gap-2 border-t border-line pt-3">
            <span className="text-xs text-fg-muted">Sources</span>
            {message.sources.map((page) => (
              <span
                key={page}
                className="rounded-full border border-line-strong bg-raised px-2.5 py-0.5 text-xs font-medium text-fg"
              >
                Page {page}
              </span>
            ))}
          </div>
        )}
      </>
    );
  }

  return (
    <div className="flex justify-start animate-rise">
      <div className={`w-full max-w-[92%] rounded-2xl rounded-bl-md border px-4 py-3 sm:max-w-[85%] ${boxClass}`}>
        {body}
      </div>
    </div>
  );
}
