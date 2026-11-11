'use client';

// UrlForm.tsx
// The big "paste a link" field and the Summarize button, shared by the YouTube and
// Article pages. For YouTube it also shows the video's thumbnail beside the field as
// soon as the pasted link is valid, so you can see you pasted the right video.
//
// It only shows things: checking the link and sending it happen in UrlSourceView.

import { AnimatePresence, motion } from 'framer-motion';
import { AlertIcon, PlayIcon, SpinnerIcon } from './Icons';
import { thumbnailUrl } from '../lib/youtube';

interface UrlFormProps {
  value: string;
  onChange: (value: string) => void;
  onBlur: () => void;
  onSubmit: () => void;
  placeholder: string;
  busy: boolean;
  error: string | null; // what is wrong with the link, shown under the field
  videoId?: string | null; // when set, its thumbnail is shown beside the field
  showThumbnail?: boolean; // reserve the thumbnail slot (YouTube page only)
}

export default function UrlForm({
  value,
  onChange,
  onBlur,
  onSubmit,
  placeholder,
  busy,
  error,
  videoId,
  showThumbnail = false,
}: UrlFormProps) {
  return (
    <div className="flex flex-col gap-4 md:flex-row md:items-start">
      <form
        className="min-w-0 flex-1"
        noValidate
        onSubmit={(e) => {
          e.preventDefault();
          onSubmit();
        }}
      >
        <div className="flex flex-col gap-3 sm:flex-row">
          <label htmlFor="url" className="sr-only">
            {placeholder}
          </label>
          <input
            id="url"
            type="url"
            inputMode="url"
            autoComplete="off"
            spellCheck={false}
            value={value}
            disabled={busy}
            placeholder={placeholder}
            aria-invalid={error ? true : undefined}
            aria-describedby={error ? 'url-error' : undefined}
            onChange={(e) => onChange(e.target.value)}
            onBlur={onBlur}
            className={`h-14 min-w-0 sm:flex-1 rounded-xl border bg-canvas px-4 text-base text-fg placeholder:text-fg-muted focus-visible:border-fg disabled:cursor-not-allowed disabled:opacity-60 ${
              error ? 'border-fg' : 'border-line-strong'
            }`}
          />
          <button
            type="submit"
            disabled={busy}
            className="inline-flex h-14 shrink-0 items-center justify-center gap-2 rounded-xl bg-fg px-7 text-base font-medium text-inverse transition-colors hover:bg-fg/85 disabled:cursor-not-allowed disabled:bg-raised disabled:text-fg-muted"
          >
            {busy && <SpinnerIcon className="h-4 w-4" />}
            Summarize
          </button>
        </div>

        <AnimatePresence initial={false}>
          {error && (
            <motion.p
              id="url-error"
              role="alert"
              initial={{ opacity: 0, height: 0 }}
              animate={{ opacity: 1, height: 'auto' }}
              exit={{ opacity: 0, height: 0 }}
              transition={{ duration: 0.2 }}
              className="overflow-hidden"
            >
              <span className="flex items-start gap-2 pt-3 text-sm text-fg">
                <AlertIcon className="mt-0.5 h-4 w-4 shrink-0 text-fg-soft" />
                {error}
              </span>
            </motion.p>
          )}
        </AnimatePresence>
      </form>

      {showThumbnail && (
        // On wide screens the slot is always there (an empty frame until a link is valid),
        // so the form never changes width. On phones it appears only when there is a video.
        <div
          className={`${videoId ? 'block' : 'hidden md:block'} aspect-video w-full max-w-[240px] shrink-0 overflow-hidden rounded-xl border border-line md:w-[220px]`}
        >
          <AnimatePresence mode="wait" initial={false}>
            {videoId ? (
              <motion.img
                key={videoId}
                src={thumbnailUrl(videoId)}
                alt="Thumbnail of the video you pasted"
                initial={{ opacity: 0, scale: 1.06 }}
                animate={{ opacity: 1, scale: 1 }}
                exit={{ opacity: 0 }}
                transition={{ duration: 0.3 }}
                className="h-full w-full object-cover"
              />
            ) : (
              <motion.div
                key="empty"
                initial={{ opacity: 0 }}
                animate={{ opacity: 1 }}
                exit={{ opacity: 0 }}
                className="flex h-full w-full items-center justify-center bg-surface"
              >
                <PlayIcon className="h-7 w-7 text-line-strong" />
              </motion.div>
            )}
          </AnimatePresence>
        </div>
      )}
    </div>
  );
}
