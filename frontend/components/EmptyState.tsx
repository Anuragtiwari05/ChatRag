// EmptyState.tsx
// Shown in the chat area before any question has been asked.
//   - a PDF is loaded: a short welcome and clickable example questions
//   - no PDF yet: a prompt to upload one (this also appears after the free
//     server restarts and its storage is wiped)

import { FileIcon, SparkIcon } from './Icons';

// Generic questions that make sense for almost any document.
const SUGGESTIONS = [
  'Give me a short summary of this document.',
  'What are the key points or conclusions?',
  'Are there any important dates, numbers or deadlines?',
];

interface EmptyStateProps {
  hasDocument: boolean;
  onPick: (question: string) => void;
  disabled: boolean;
}

export default function EmptyState({ hasDocument, onPick, disabled }: EmptyStateProps) {
  if (!hasDocument) {
    return (
      <div className="m-auto flex max-w-sm flex-col items-center gap-3 px-4 text-center">
        <span className="flex h-12 w-12 items-center justify-center rounded-full border border-line bg-raised">
          <FileIcon className="h-6 w-6 text-fg-soft" />
        </span>
        <h2 className="text-base font-semibold text-fg">Upload a PDF to begin</h2>
        <p className="text-sm leading-6 text-fg-soft">
          Add a document above, then ask anything about it. Documents are kept only for the current
          session, so you may need to upload again after the server restarts.
        </p>
      </div>
    );
  }

  return (
    <div className="m-auto flex w-full max-w-md flex-col items-center gap-5 px-4 text-center">
      <span className="flex h-12 w-12 items-center justify-center rounded-full border border-line bg-raised">
        <SparkIcon className="h-6 w-6 text-fg" />
      </span>
      <div>
        <h2 className="text-base font-semibold text-fg">Your document is ready</h2>
        <p className="mt-1 text-sm text-fg-soft">Ask a question, or start with one of these.</p>
      </div>
      <ul className="flex w-full flex-col gap-2">
        {SUGGESTIONS.map((q) => (
          <li key={q}>
            <button
              type="button"
              disabled={disabled}
              onClick={() => onPick(q)}
              className="w-full rounded-xl border border-line bg-surface px-4 py-3 text-left text-sm text-fg transition-colors hover:border-line-strong hover:bg-raised disabled:cursor-not-allowed disabled:opacity-50"
            >
              {q}
            </button>
          </li>
        ))}
      </ul>
    </div>
  );
}
