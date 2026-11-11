'use client';

// UploadZone.tsx
// The PDF upload area. It has four looks, and moves between them with a short animation:
//   idle        a large dashed drop zone (drag a file in, or click to browse)
//   uploading   file name and a progress bar while the file travels to the server
//   processing  the same bar keeps moving while the server reads and indexes the pages
//   ready       a slim bar with the file name, page count and "Replace PDF"
// It only shows things. Checking the file and uploading it happen in PdfView.

import { useRef, useState } from 'react';
import { AnimatePresence, motion } from 'framer-motion';
import AutoHeight from './AutoHeight';
import { CheckIcon, FileIcon, SpinnerIcon, UploadIcon } from './Icons';

export type UploadStage = 'idle' | 'uploading' | 'processing' | 'ready';

interface UploadZoneProps {
  stage: UploadStage;
  progress: number; // 0 to 1, across uploading and processing together
  fileName: string; // the file being sent, or the one that is loaded
  meta: string | null; // for example "12 pages"
  onFile: (file: File | undefined) => void;
  onSummarize?: () => void; // when set, a Summarize button is shown next to Replace PDF
  summarizing?: boolean;
}

const EASE = [0.22, 1, 0.36, 1] as const;

const view = {
  initial: { opacity: 0, y: 8 },
  animate: { opacity: 1, y: 0, transition: { duration: 0.28, ease: EASE } },
  exit: { opacity: 0, transition: { duration: 0.12 } },
};

export default function UploadZone({
  stage,
  progress,
  fileName,
  meta,
  onFile,
  onSummarize,
  summarizing = false,
}: UploadZoneProps) {
  const input = useRef<HTMLInputElement>(null);
  const [dragging, setDragging] = useState(false);
  const busy = stage === 'uploading' || stage === 'processing';

  const browse = () => {
    if (!busy) input.current?.click();
  };

  const percent = Math.round(progress * 100);
  const status =
    stage === 'uploading'
      ? `Uploading ${percent}%`
      : 'Reading and indexing the pages. This can take a few seconds.';

  return (
    <section
      aria-label="PDF upload"
      onDragOver={(e) => {
        e.preventDefault();
        if (!busy) setDragging(true);
      }}
      onDragLeave={(e) => {
        // Ignore the events fired when the pointer moves over a child element.
        if (!e.currentTarget.contains(e.relatedTarget as Node)) setDragging(false);
      }}
      onDrop={(e) => {
        e.preventDefault();
        setDragging(false);
        if (!busy) onFile(e.dataTransfer.files?.[0]);
      }}
    >
      <input
        ref={input}
        type="file"
        accept="application/pdf,.pdf"
        className="sr-only"
        tabIndex={-1}
        aria-hidden="true"
        onChange={(e) => {
          onFile(e.target.files?.[0]);
          e.target.value = ''; // lets the user pick the same file again
        }}
      />

      <AutoHeight>
        <AnimatePresence mode="wait" initial={false}>
          {stage === 'idle' && (
            <motion.button
              key="idle"
              type="button"
              onClick={browse}
              {...view}
              className={`flex min-h-[210px] w-full flex-col items-center justify-center gap-4 rounded-2xl border border-dashed px-4 py-10 text-center transition-colors ${
                dragging ? 'border-fg bg-raised' : 'border-line-strong bg-surface hover:bg-raised'
              }`}
            >
              <motion.span
                animate={{ y: dragging ? -6 : 0, scale: dragging ? 1.1 : 1 }}
                transition={{ type: 'spring', stiffness: 300, damping: 18 }}
                className="flex h-12 w-12 items-center justify-center rounded-full border border-line bg-raised"
              >
                <UploadIcon className="h-5 w-5 text-fg" />
              </motion.span>
              <span>
                <span className="block text-base font-medium text-fg">
                  {dragging ? 'Drop it here' : 'Drop a PDF here, or click to browse'}
                </span>
                <span className="mt-1 block text-sm text-fg-soft">
                  One file, up to 5 MB. Text PDFs only.
                </span>
              </span>
            </motion.button>
          )}

          {busy && (
            <motion.div
              key="busy"
              {...view}
              className="flex min-h-[210px] flex-col justify-center gap-5 rounded-2xl border border-line bg-surface px-5 py-8 sm:px-8"
            >
              <div className="flex items-center gap-3">
                <FileIcon className="h-6 w-6 shrink-0 text-fg-soft" />
                <p className="min-w-0 flex-1 truncate text-base font-medium text-fg">{fileName}</p>
                <p className="font-mono text-sm text-fg-soft" aria-hidden="true">
                  {percent}%
                </p>
              </div>
              <div
                role="progressbar"
                aria-label="Upload progress"
                aria-valuemin={0}
                aria-valuemax={100}
                aria-valuenow={percent}
                className="relative h-1.5 overflow-hidden rounded-full bg-line"
              >
                <motion.div
                  className="relative h-full overflow-hidden rounded-full bg-fg"
                  initial={false}
                  animate={{ width: `${percent}%` }}
                  transition={{ duration: 0.3, ease: 'easeOut' }}
                >
                  {stage === 'processing' && (
                    <span className="absolute inset-0 animate-sweep bg-gradient-to-r from-transparent via-fg-soft/60 to-transparent" />
                  )}
                </motion.div>
              </div>
              <p role="status" className="text-sm text-fg-soft">
                {status}
              </p>
            </motion.div>
          )}

          {stage === 'ready' && (
            <motion.div
              key="ready"
              {...view}
              className={`flex flex-wrap items-center gap-x-4 gap-y-3 rounded-2xl border bg-surface px-4 py-4 sm:px-5 ${
                dragging ? 'border-fg' : 'border-line'
              }`}
            >
              <span className="relative flex h-11 w-11 shrink-0 items-center justify-center rounded-xl bg-raised">
                <FileIcon className="h-5 w-5 text-fg" />
                <motion.span
                  initial={{ scale: 0 }}
                  animate={{ scale: 1 }}
                  transition={{ type: 'spring', stiffness: 500, damping: 16, delay: 0.2 }}
                  className="absolute -bottom-1 -right-1 flex h-5 w-5 items-center justify-center rounded-full bg-fg text-inverse"
                >
                  <CheckIcon className="h-3 w-3" />
                </motion.span>
              </span>
              <div className="min-w-0 flex-1 basis-40">
                <p className="truncate text-base font-medium text-fg">{fileName}</p>
                <p className="text-sm text-fg-soft">{meta ? `${meta} · Ready` : 'Ready'}</p>
              </div>
              <div className="flex shrink-0 gap-2 max-sm:w-full">
                {onSummarize && (
                  <button
                    type="button"
                    onClick={onSummarize}
                    disabled={summarizing}
                    className="inline-flex min-h-11 items-center justify-center gap-2 rounded-lg bg-fg px-4 text-sm font-medium text-inverse transition-colors hover:bg-fg/85 disabled:cursor-not-allowed disabled:bg-raised disabled:text-fg-muted max-sm:flex-1"
                  >
                    {summarizing && <SpinnerIcon className="h-4 w-4" />}
                    Summarize
                  </button>
                )}
                <button
                  type="button"
                  onClick={browse}
                  className="inline-flex min-h-11 items-center justify-center rounded-lg border border-line-strong px-4 text-sm font-medium text-fg transition-colors hover:bg-raised max-sm:flex-1"
                >
                  Replace PDF
                </button>
              </div>
            </motion.div>
          )}
        </AnimatePresence>
      </AutoHeight>
    </section>
  );
}
