// Header.tsx
// The gray top bar: app name, tagline, and a small indicator that shows
// whether a PDF is currently loaded on the server (from GET /api/status).

export type DocStatus = 'checking' | 'loaded' | 'empty';

interface HeaderProps {
  status: DocStatus;
  label?: string; // short text for the loaded state, e.g. the file name
}

export default function Header({ status, label }: HeaderProps) {
  const text =
    status === 'checking'
      ? 'Checking...'
      : status === 'loaded'
        ? label || 'Document loaded'
        : 'No document';

  return (
    <header className="shrink-0 border-b border-line bg-header">
      <div className="mx-auto flex h-16 w-full max-w-4xl items-center justify-between gap-4 px-4">
        <div className="min-w-0">
          <h1 className="text-base font-semibold tracking-tight text-fg">PDF Chat</h1>
          <p className="truncate text-xs text-fg-soft">
            Ask questions about your PDF. Every answer cites its pages.
          </p>
        </div>

        {/* Status pill. role="status" lets screen readers announce changes. */}
        <div
          role="status"
          aria-label={`Document status: ${text}`}
          className="flex min-w-0 max-w-[50%] items-center gap-2 rounded-full border border-line bg-canvas/40 px-3 py-1.5 text-xs text-fg-soft"
        >
          <span
            aria-hidden="true"
            className={`h-2 w-2 shrink-0 rounded-full ${
              status === 'loaded'
                ? 'bg-fg'
                : status === 'checking'
                  ? 'animate-pulse bg-fg-muted'
                  : 'border border-fg-muted'
            }`}
          />
          <span className="truncate">{text}</span>
        </div>
      </div>
    </header>
  );
}
