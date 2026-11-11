'use client';

// SummaryLoader.tsx
// What you see while a video or article is being summarized. That can take
// 30 to 90 seconds, so this keeps moving the whole time:
//   - three steps with a status line that changes every few seconds
//   - a rail where finished steps fill in and the current one sweeps
//   - a running clock
//   - a shimmering outline of the summary card that is about to appear
// The steps are paced by time, not by real progress (the server does not report any).

import { useEffect, useState } from 'react';
import { AnimatePresence, motion } from 'framer-motion';

interface SummaryLoaderProps {
  lines: [string, string, string]; // the status line for each step
  slowText: string; // shown once it has taken longer than usual
}

// When each step starts, in seconds.
const STEP_STARTS = [0, 8, 22];
const SLOW_AFTER_SECONDS = 45;

function Bar({ className }: { className: string }) {
  return <div className={`skeleton ${className}`} />;
}

export default function SummaryLoader({ lines, slowText }: SummaryLoaderProps) {
  const [seconds, setSeconds] = useState(0);

  useEffect(() => {
    const timer = setInterval(() => setSeconds((s) => s + 1), 1000);
    return () => clearInterval(timer);
  }, []);

  const step = seconds >= STEP_STARTS[2] ? 2 : seconds >= STEP_STARTS[1] ? 1 : 0;
  const clock = `${Math.floor(seconds / 60)}:${String(seconds % 60).padStart(2, '0')}`;

  return (
    <div>
      <div className="mb-5 flex items-center gap-4">
        <div className="min-w-0 flex-1">
          {/* The only live region: a screen reader hears each new status line once. */}
          <div role="status" aria-live="polite" className="flex h-7 items-center overflow-hidden">
            <AnimatePresence mode="wait" initial={false}>
              <motion.p
                key={step}
                initial={{ opacity: 0, y: 14 }}
                animate={{ opacity: 1, y: 0 }}
                exit={{ opacity: 0, y: -14 }}
                transition={{ duration: 0.25 }}
                className="flex items-baseline text-lg font-medium text-fg"
              >
                {lines[step]}
                <span aria-hidden="true" className="ml-1 inline-flex gap-0.5">
                  {[0, 1, 2].map((i) => (
                    <span
                      key={i}
                      className="animate-dot"
                      style={{ animationDelay: `${i * 0.2}s` }}
                    >
                      .
                    </span>
                  ))}
                </span>
              </motion.p>
            </AnimatePresence>
          </div>
        </div>
        <p aria-hidden="true" className="font-mono text-sm text-fg-muted">
          {clock}
        </p>
      </div>

      {/* The rail: done steps are solid, the current one has a band sweeping through it. */}
      <div aria-hidden="true" className="grid grid-cols-3 gap-2">
        {[0, 1, 2].map((i) => (
          <div key={i} className="relative h-1 overflow-hidden rounded-full bg-line">
            {i < step && <div className="absolute inset-0 rounded-full bg-fg" />}
            {i === step && (
              <div className="absolute inset-0 animate-sweep bg-gradient-to-r from-transparent via-fg to-transparent" />
            )}
          </div>
        ))}
      </div>

      <p className="mt-3 h-5 text-sm text-fg-muted">
        {seconds >= SLOW_AFTER_SECONDS ? slowText : ''}
      </p>

      {/* An outline of the summary card, so the page does not jump when it arrives. */}
      <div
        aria-hidden="true"
        className="mt-4 divide-y divide-line rounded-2xl border border-line bg-surface px-6 sm:px-8"
      >
        <div className="space-y-3 py-6">
          <Bar className="h-8 w-3/4" />
          <Bar className="h-4 w-1/3" />
        </div>
        <div className="space-y-2.5 py-6">
          <Bar className="h-4 w-16" />
          <Bar className="h-5 w-full" />
          <Bar className="h-5 w-11/12" />
          <Bar className="h-5 w-2/3" />
        </div>
        <div className="space-y-3 py-6">
          <Bar className="h-4 w-24" />
          {[0, 1, 2, 3, 4].map((i) => (
            <div key={i} className="flex items-center gap-3">
              <Bar className="h-9 w-9 shrink-0 rounded-lg" />
              <Bar className="h-4 flex-1" />
            </div>
          ))}
        </div>
        <div className="flex flex-wrap gap-2 py-6">
          <Bar className="h-9 w-48 rounded-full" />
          <Bar className="h-9 w-40 rounded-full" />
          <Bar className="h-9 w-56 rounded-full" />
        </div>
      </div>
    </div>
  );
}
