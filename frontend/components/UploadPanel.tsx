// UploadPanel.tsx
// The upload area. Two looks:
//   - no document yet: a large drag and drop zone
//   - document loaded: a compact bar with the file name, pages and chunks
// Both accept a click (opens the file picker) or a dropped file.
// This component only shows things. Validation and the upload itself happen
// in page.tsx, which receives the chosen file through onFile.

import { useRef, useState } from 'react';
import { FileIcon, RetryIcon, SpinnerIcon, UploadIcon } from './Icons';

export interface DocInfo {
  filename?: string; // missing when we only know a document exists (after a reload)
  pages?: number;
  chunks: number;
}

interface UploadPanelProps {
  doc: DocInfo | null;
  uploading: boolean;
  error: string | null;
  onFile: (file: File | undefined) => void;
  onRetry?: () => void; // shown next to an error when the last file can be resent
}

export default function UploadPanel({ doc, uploading, error, onFile, onRetry }: UploadPanelProps) {
  const fileInput = useRef<HTMLInputElement>(null);
  const [dragging, setDragging] = useState(false);

  const openPicker = () => {
    if (!uploading) fileInput.current?.click();
  };

  // Shared by both looks: drag and drop wiring.
  const dropProps = {
    onDragOver: (e: React.DragEvent) => {
      e.preventDefault();
      if (!uploading) setDragging(true);
    },
    onDragLeave: () => setDragging(false),
    onDrop: (e: React.DragEvent) => {
      e.preventDefault();
      setDragging(false);
      if (!uploading) onFile(e.dataTransfer.files?.[0]);
    },
  };

  // Shared by both looks: Enter or Space opens the picker, so keyboard users
  // can upload without a mouse.
  const keyProps = {
    role: 'button' as const,
    tabIndex: uploading ? -1 : 0,
    'aria-disabled': uploading,
    onClick: openPicker,
    onKeyDown: (e: React.KeyboardEvent) => {
      if (e.key === 'Enter' || e.key === ' ') {
        e.preventDefault();
        openPicker();
      }
    },
  };

  const hiddenInput = (
    <input
      ref={fileInput}
      type="file"
      accept="application/pdf,.pdf"
      className="hidden"
      tabIndex={-1}
      disabled={uploading}
      aria-label="Choose a PDF file"
      onChange={(e) => {
        onFile(e.target.files?.[0]);
        e.target.value = ''; // lets the user pick the same file again
      }}
    />
  );

  return (
    <section aria-label="Document upload">
      {doc && !uploading ? (
        // ---------- Compact look ----------
        <div
          {...keyProps}
          {...dropProps}
          aria-label="Replace the current PDF. Click or drop a file here."
          className={`flex cursor-pointer items-center gap-3 rounded-xl border bg-surface px-4 py-3 shadow-card transition-colors hover:bg-raised ${
            dragging ? 'border-fg' : 'border-line'
          }`}
        >
          {hiddenInput}
          <FileIcon className="h-5 w-5 shrink-0 text-fg-soft" />
          <div className="min-w-0 flex-1">
            <p className="truncate text-sm font-medium text-fg">{doc.filename ?? 'Document loaded'}</p>
            <p className="text-xs text-fg-soft">
              {doc.pages !== undefined ? `${doc.pages} pages, ` : ''}
              {doc.chunks} chunks
            </p>
          </div>
          <span className="shrink-0 rounded-lg border border-line-strong px-3 py-1.5 text-xs font-medium text-fg">
            Replace
          </span>
        </div>
      ) : (
        // ---------- Large look ----------
        <div
          {...keyProps}
          {...dropProps}
          aria-label="Upload a PDF. Click or drop a file here."
          className={`flex min-h-[160px] flex-col items-center justify-center rounded-xl border border-dashed px-4 py-8 text-center shadow-card transition-colors ${
            uploading
              ? 'cursor-wait border-line-strong bg-surface'
              : dragging
                ? 'cursor-pointer border-fg bg-raised'
                : 'cursor-pointer border-line-strong bg-surface hover:bg-raised'
          }`}
        >
          {hiddenInput}
          {uploading ? (
            <div className="flex flex-col items-center gap-3" role="status">
              <SpinnerIcon className="h-6 w-6 text-fg" />
              <div>
                <p className="text-sm font-medium text-fg">Processing your PDF</p>
                <p className="mt-1 text-xs text-fg-soft">
                  Reading, splitting and indexing the pages. This can take a few seconds.
                </p>
              </div>
            </div>
          ) : (
            <div className="flex flex-col items-center gap-3">
              <span className="flex h-11 w-11 items-center justify-center rounded-full border border-line bg-raised">
                <UploadIcon className="h-5 w-5 text-fg" />
              </span>
              <div>
                <p className="text-sm font-medium text-fg">Drop a PDF here, or click to browse</p>
                <p className="mt-1 text-xs text-fg-soft">One file at a time, up to 5 MB. Text PDFs only.</p>
              </div>
            </div>
          )}
        </div>
      )}

      {error && (
        <div
          role="alert"
          className="mt-3 flex flex-wrap items-center gap-3 rounded-lg border border-line-strong bg-surface px-4 py-3 text-sm text-fg"
        >
          <span className="min-w-0 flex-1">{error}</span>
          {onRetry && (
            <button
              type="button"
              onClick={onRetry}
              className="inline-flex items-center gap-1.5 rounded-lg border border-line-strong px-3 py-1.5 text-xs font-medium text-fg transition-colors hover:bg-raised"
            >
              <RetryIcon className="h-3.5 w-3.5" />
              Try again
            </button>
          )}
        </div>
      )}
    </section>
  );
}
