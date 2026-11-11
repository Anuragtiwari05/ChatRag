'use client';

// Alert.tsx
// An inline message that says what went wrong and how to fix it,
// with an optional Try again button. Shared by the PDF and link pages.

import { AlertIcon, RetryIcon } from './Icons';

interface AlertProps {
  children: React.ReactNode;
  onRetry?: () => void;
  className?: string;
}

export default function Alert({ children, onRetry, className = '' }: AlertProps) {
  return (
    <div
      role="alert"
      className={`flex flex-wrap items-center gap-3 rounded-xl border border-line-strong bg-surface px-4 py-3 text-sm text-fg ${className}`}
    >
      <AlertIcon className="h-4 w-4 shrink-0 text-fg-soft" />
      <span className="min-w-0 flex-1 break-words">{children}</span>
      {onRetry && (
        <button
          type="button"
          onClick={onRetry}
          className="inline-flex min-h-11 items-center gap-1.5 rounded-lg border border-line-strong px-3.5 text-sm font-medium text-fg transition-colors hover:bg-raised"
        >
          <RetryIcon className="h-3.5 w-3.5" />
          Try again
        </button>
      )}
    </div>
  );
}
