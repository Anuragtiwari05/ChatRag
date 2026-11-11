'use client';

// PdfView.tsx
// The PDF page: upload area on top, chat below. There is no summary on this page.
//
// Upload flow: check the file in the browser -> send it (progress bar) -> the server
// reads, chunks and embeds it (the bar keeps creeping) -> ready, chat unlocks.

import { useCallback, useEffect, useState } from 'react';
import { AnimatePresence, motion } from 'framer-motion';
import { ApiError, getStatus, summarizeLoaded, uploadPdf } from '../lib/api';
import { track } from '../lib/analytics';
import type { Language } from '../lib/languages';
import { useSource } from './SourcesProvider';
import UploadZone, { type UploadStage } from './UploadZone';
import ChatPanel from './ChatPanel';
import SummaryCard from './SummaryCard';
import SummaryLoader from './SummaryLoader';
import Alert from './Alert';

const MAX_BYTES = 5 * 1024 * 1024; // must match MAX_UPLOAD_BYTES in app/main.py

// The upload fills 40% of the bar, the server's work fills up to 95%, the last
// 5% arrives when the server answers.
const UPLOAD_SHARE = 0.4;
const PROCESS_CEILING = 0.95;

export default function PdfView() {
  const pdf = useSource('pdf');
  const { markLoaded, markEmpty, setSummary } = pdf;

  const [stage, setStage] = useState<'idle' | 'uploading' | 'processing'>('idle');
  const [sent, setSent] = useState(0); // 0 to 1, how much of the file has reached the server
  const [crept, setCrept] = useState(0); // 0 to 1, the made-up progress while the server works
  const [done, setDone] = useState(false);
  const [name, setName] = useState('');
  const [error, setError] = useState<string | null>(null);
  const [retryFile, setRetryFile] = useState<File | null>(null);
  const [summarizing, setSummarizing] = useState(false);
  const [summaryError, setSummaryError] = useState<string | null>(null);

  const busy = stage !== 'idle';

  // While the server works we cannot know how far along it is, so the bar creeps towards
  // the ceiling, slower and slower, and never finishes by itself.
  useEffect(() => {
    if (stage !== 'processing') return;
    const timer = setInterval(() => setCrept((c) => c + (1 - c) * 0.05), 250);
    return () => clearInterval(timer);
  }, [stage]);

  const progress = done
    ? 1
    : stage === 'uploading'
      ? sent * UPLOAD_SHARE
      : UPLOAD_SHARE + crept * (PROCESS_CEILING - UPLOAD_SHARE);

  const handleFile = useCallback(
    async (file: File | undefined) => {
      if (!file) return;
      setError(null);
      setRetryFile(null);

      // Check the file in the browser first, for instant feedback.
      if (!file.name.toLowerCase().endsWith('.pdf')) {
        setError('That is not a PDF. Choose a file that ends in .pdf.');
        return;
      }
      if (file.size === 0) {
        setError('That file is empty. Choose a different PDF.');
        return;
      }
      if (file.size > MAX_BYTES) {
        setError('That file is over the 5 MB limit. Choose a smaller PDF.');
        return;
      }

      setName(file.name);
      setSent(0);
      setCrept(0);
      setDone(false);
      setStage('uploading');
      try {
        const res = await uploadPdf(file, (fraction) => {
          setSent(fraction);
          if (fraction >= 1) setStage('processing');
        });
        setDone(true);
        await new Promise((r) => setTimeout(r, 400)); // let the bar reach the end
        markLoaded({ title: res.filename, meta: `${res.pages} ${res.pages === 1 ? 'page' : 'pages'}` });
        track('pdf_uploaded'); // no file name or size, just the fact
      } catch (e) {
        setError(e instanceof ApiError ? e.message : 'Upload failed. Try again.');
        // Offer "Try again" only for problems that may be temporary.
        if (!(e instanceof ApiError) || e.kind !== 'http' || e.status >= 500) setRetryFile(file);
        // A failed upload may have cleared the old document on the server. Ask, and match it.
        getStatus('pdf')
          .then((s) => {
            if (!s.has_document) markEmpty();
          })
          .catch(() => {});
      } finally {
        setStage('idle');
        setDone(false);
      }
    },
    [markLoaded, markEmpty],
  );

  // The summary is optional: chat works without it. It is written from the loaded PDF.
  // Also used to rewrite an existing summary when its language is changed on the card.
  const summarize = useCallback(
    async (language: Language): Promise<boolean> => {
      setSummaryError(null);
      setSummarizing(true);
      try {
        setSummary(await summarizeLoaded('pdf', language));
        return true;
      } catch (e) {
        setSummaryError(e instanceof ApiError ? e.message : 'Something went wrong. Try again.');
        return false;
      } finally {
        setSummarizing(false);
      }
    },
    [setSummary],
  );

  // The language picked on the summary card also becomes the chat's reply language.
  const changeSummaryLanguage = (next: Language) => {
    if (summarizing) return;
    track('summary_language_changed', { language: next });
    pdf.setLanguage(next);
    summarize(next);
  };

  const askFromChip = (question: string) => {
    track('suggested_question_clicked', { source: 'pdf' });
    pdf.send(question);
    document.getElementById('chat')?.scrollIntoView({
      behavior: window.matchMedia('(prefers-reduced-motion: reduce)').matches ? 'auto' : 'smooth',
      block: 'center',
    });
  };

  const zoneStage: UploadStage = busy ? stage : pdf.loaded ? 'ready' : 'idle';
  const shownError = error ?? (!pdf.loaded && !busy ? pdf.notice : null);

  return (
    <div className="mx-auto w-full max-w-3xl px-4 pb-16 pt-10 sm:px-6 md:pt-14">
      <h1 className="text-title sm:text-[2rem]">Ask your PDF</h1>
      <p className="mt-2 text-lead text-fg-soft">Upload a PDF, then ask it anything.</p>

      <div className="mt-8">
        <UploadZone
          stage={zoneStage}
          progress={progress}
          fileName={busy ? name : pdf.title}
          meta={pdf.meta}
          onFile={handleFile}
          onSummarize={
            pdf.loaded && !pdf.summary && !busy
              ? () => summarize(pdf.language).then((ok) => ok && track('pdf_summarized'))
              : undefined
          }
          summarizing={summarizing}
        />
        <AnimatePresence>
          {shownError && (
            <motion.div
              initial={{ opacity: 0, height: 0 }}
              animate={{ opacity: 1, height: 'auto' }}
              exit={{ opacity: 0, height: 0 }}
              className="overflow-hidden"
            >
              <Alert
                className="mt-3"
                onRetry={retryFile && !busy ? () => handleFile(retryFile) : undefined}
              >
                {shownError}
              </Alert>
            </motion.div>
          )}
        </AnimatePresence>
      </div>

      {/* The loader and the summary swap places. Nothing shows until Summarize is pressed. */}
      <div className={summarizing || pdf.summary || summaryError ? 'mt-8' : ''}>
        {summaryError && !summarizing && <Alert onRetry={() => summarize(pdf.summary?.language ?? pdf.language)}>{summaryError}</Alert>}
        <AnimatePresence mode="wait" initial={false}>
          {summarizing ? (
            <motion.div
              key="loading"
              initial={{ opacity: 0 }}
              animate={{ opacity: 1 }}
              exit={{ opacity: 0, transition: { duration: 0.15 } }}
            >
              <SummaryLoader
                lines={['Reading the document', 'Picking out the key points', 'Writing your summary']}
                slowText="Taking longer than usual. Long documents can need up to a minute."
              />
            </motion.div>
          ) : pdf.summary && pdf.loaded ? (
            <motion.div key="summary" exit={{ opacity: 0, transition: { duration: 0.15 } }}>
              <SummaryCard
                source="pdf"
                summary={pdf.summary}
                url={null}
                askDisabled={pdf.asking}
                onAsk={askFromChip}
                onLanguageChange={changeSummaryLanguage}
              />
            </motion.div>
          ) : null}
        </AnimatePresence>
      </div>

      <motion.div layout="position" className="mt-8">
        <ChatPanel
          source="pdf"
          enabled={pdf.loaded && !busy}
          disabledHint="Upload a PDF to start asking questions."
          placeholder="Ask about your PDF"
          emptyTitle={pdf.loaded ? 'Ask your PDF anything' : 'Upload a PDF to begin'}
          emptyText={
            pdf.loaded
              ? 'Each answer shows the page it came from. If the answer is not in the PDF, you will be told.'
              : 'Add a document above, then ask anything about it.'
          }
        />
      </motion.div>
    </div>
  );
}
