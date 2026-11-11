'use client';

// SummaryCard.tsx
// The structured summary of a PDF, video or article. One surface, with thin lines
// between its parts instead of a card inside a card:
//   title and details, TL;DR, overview, key points (each with a chip that says where it
//   comes from), notable details, takeaways, outline, suggested questions, Copy summary
// When it appears, the parts rise in one after another. That reveal is the one
// orchestrated moment of the page.

import { useEffect, useRef, useState } from 'react';
import { AnimatePresence, motion } from 'framer-motion';
import { ArrowUpRightIcon, CheckIcon, ChevronDownIcon, CopyIcon } from './Icons';
import LanguageSelect from './LanguageSelect';
import type { Summary } from '../lib/api';
import type { Language } from '../lib/languages';
import type { Source } from '../lib/sources';
import { track } from '../lib/analytics';
import { timeToSeconds, videoLinkAt } from '../lib/youtube';

interface SummaryCardProps {
  source: Source;
  summary: Summary;
  url: string | null; // the video address (YouTube only)
  askDisabled: boolean;
  onAsk: (question: string) => void;
  onLanguageChange: (language: Language) => void; // rewrites the summary in that language
}

const EASE = [0.22, 1, 0.36, 1] as const;

// The card tells its parts to reveal one after another.
const card = {
  hidden: {},
  show: { transition: { staggerChildren: 0.12, delayChildren: 0.04 } },
};
const part = {
  hidden: { opacity: 0, y: 14 },
  show: { opacity: 1, y: 0, transition: { duration: 0.45, ease: EASE } },
};
// Lists reveal their rows with a quicker stagger of their own.
const list = {
  hidden: {},
  show: { transition: { staggerChildren: 0.05, delayChildren: 0.1 } },
};
const row = {
  hidden: { opacity: 0, y: 8 },
  show: { opacity: 1, y: 0, transition: { duration: 0.3, ease: EASE } },
};

/** The summary as clean Markdown, with every section, for pasting into notes. */
export function summaryToMarkdown(source: Source, s: Summary, url: string | null): string {
  const at = (location: string) =>
    source === 'youtube' && url && timeToSeconds(location) !== null
      ? `[${location}](${videoLinkAt(url, location)})`
      : location;

  const out: string[] = [`# ${s.title}`];
  if (s.meta) out.push(`*${s.meta}*`);
  out.push('', '## TL;DR', s.tldr);
  if (s.overview) out.push('', '## Overview', s.overview);

  out.push('', '## Key points');
  s.key_points.forEach((p) => {
    out.push('', `### ${p.heading}${p.location ? ` (${at(p.location)})` : ''}`, p.detail);
  });

  if (s.notable_details.length > 0) {
    out.push('', '## Notable details');
    s.notable_details.forEach((d) => out.push(`- ${d}`));
  }
  if (s.takeaways.length > 0) {
    out.push('', '## Takeaways');
    s.takeaways.forEach((t, i) => out.push(`${i + 1}. ${t}`));
  }
  if (s.outline.length > 0) {
    out.push('', '## Outline');
    s.outline.forEach((o) => out.push(`- ${at(o.location)}: ${o.label}`));
  }
  if (source === 'youtube' && url) out.push('', `Source: ${url}`);
  return out.join('\n');
}

/** Copies text to the clipboard. Falls back to an old method where the new one is blocked. */
async function copyToClipboard(text: string): Promise<boolean> {
  try {
    await navigator.clipboard.writeText(text);
    return true;
  } catch {
    try {
      const area = document.createElement('textarea');
      area.value = text;
      area.setAttribute('readonly', '');
      area.style.position = 'fixed';
      area.style.opacity = '0';
      document.body.appendChild(area);
      area.select();
      const ok = document.execCommand('copy');
      document.body.removeChild(area);
      return ok;
    } catch {
      return false;
    }
  }
}

function CopyButton({ getText, source }: { getText: () => string; source: Source }) {
  const [state, setState] = useState<'idle' | 'copied' | 'failed'>('idle');
  const timer = useRef<ReturnType<typeof setTimeout>>(undefined);

  useEffect(() => () => clearTimeout(timer.current), []);

  const copy = async () => {
    const ok = await copyToClipboard(getText());
    if (ok) track('summary_copied', { source });
    setState(ok ? 'copied' : 'failed');
    clearTimeout(timer.current);
    timer.current = setTimeout(() => setState('idle'), 2000);
  };

  return (
    <>
      <button
        type="button"
        onClick={copy}
        className="inline-flex h-11 shrink-0 items-center gap-2 rounded-lg border border-line-strong px-4 text-sm font-medium text-fg transition-colors hover:bg-raised"
      >
        <AnimatePresence mode="wait" initial={false}>
          <motion.span
            key={state}
            initial={{ opacity: 0, y: 6 }}
            animate={{ opacity: 1, y: 0 }}
            exit={{ opacity: 0, y: -6 }}
            transition={{ duration: 0.15 }}
            className="inline-flex items-center gap-2"
          >
            {state === 'copied' ? (
              <>
                <CheckIcon className="h-4 w-4" />
                Copied
              </>
            ) : state === 'failed' ? (
              'Could not copy'
            ) : (
              <>
                <CopyIcon className="h-4 w-4" />
                Copy summary
              </>
            )}
          </motion.span>
        </AnimatePresence>
      </button>
      {/* Read out by screen readers when the copy worked. */}
      <span role="status" className="sr-only">
        {state === 'copied' ? 'Summary copied' : ''}
      </span>
    </>
  );
}

/** A section heading: sentence case, with the number of items in muted type. */
function Heading({ children, count }: { children: React.ReactNode; count?: number }) {
  return (
    <h3 className="mb-4 flex items-baseline gap-2 text-[15px] font-semibold text-fg">
      {children}
      {count !== undefined && <span className="font-mono text-xs font-normal text-fg-muted">{count}</span>}
    </h3>
  );
}

/**
 * A small chip saying where a point comes from.
 * A video time is a link that opens the video at that moment; anything else is plain text.
 */
function LocationChip({ location, source, url }: { location: string; source: Source; url: string | null }) {
  const base =
    'inline-flex max-w-full items-center gap-1 rounded-full border border-line-strong bg-raised px-2.5 py-1 text-xs font-medium text-fg';

  if (source === 'youtube' && url && timeToSeconds(location) !== null) {
    return (
      <a
        href={videoLinkAt(url, location)}
        onClick={() => track('timestamp_clicked')}
        target="_blank"
        rel="noopener noreferrer"
        aria-label={`Open the video at ${location} (opens in a new tab)`}
        // The ::after widens the tap area to 44px without changing how the chip looks.
        className={`${base} relative font-mono transition-colors after:absolute after:-inset-y-2.5 after:inset-x-0 hover:border-fg hover:bg-header`}
      >
        {location}
        <ArrowUpRightIcon className="h-3 w-3 shrink-0 text-fg-soft" />
      </a>
    );
  }
  return (
    <span title={location} className={`${base} ${source === 'youtube' ? 'font-mono' : ''}`}>
      <span className="truncate">{location}</span>
    </span>
  );
}

/** The outline, collapsed on phones (it can be long) and open on larger screens. */
function Outline({ source, summary, url }: { source: Source; summary: Summary; url: string | null }) {
  const [open, setOpen] = useState(
    () => typeof window !== 'undefined' && window.matchMedia('(min-width: 768px)').matches,
  );

  return (
    <div>
      <button
        type="button"
        onClick={() => setOpen((o) => !o)}
        aria-expanded={open}
        aria-controls="outline-list"
        className="-my-2 flex min-h-11 w-full items-center gap-2 text-left text-[15px] font-semibold text-fg"
      >
        Outline
        <span className="font-mono text-xs font-normal text-fg-muted">{summary.outline.length}</span>
        <ChevronDownIcon
          className={`ml-auto h-4 w-4 text-fg-soft transition-transform duration-200 ${open ? 'rotate-180' : ''}`}
        />
      </button>
      <AnimatePresence initial={false}>
        {open && (
          <motion.ul
            id="outline-list"
            initial={{ height: 0, opacity: 0 }}
            animate={{ height: 'auto', opacity: 1 }}
            exit={{ height: 0, opacity: 0 }}
            transition={{ duration: 0.25, ease: EASE }}
            className="overflow-hidden"
          >
            {summary.outline.map((o, i) => (
              <li key={`${o.location}-${i}`} className="first:mt-3">
                {source === 'youtube' && url && timeToSeconds(o.location) !== null ? (
                  <a
                    href={videoLinkAt(url, o.location)}
                    onClick={() => track('timestamp_clicked')}
                    target="_blank"
                    rel="noopener noreferrer"
                    aria-label={`${o.location} ${o.label} (opens the video in a new tab)`}
                    className="group -mx-2 flex min-h-11 items-baseline gap-4 rounded-lg px-2 py-2.5 transition-colors hover:bg-raised"
                  >
                    <span className="w-14 shrink-0 font-mono text-sm text-fg">{o.location}</span>
                    <span className="min-w-0 flex-1 break-words text-[15px] text-fg-soft transition-colors group-hover:text-fg">
                      {o.label}
                    </span>
                    <ArrowUpRightIcon className="h-4 w-4 shrink-0 translate-y-0.5 text-fg-muted opacity-0 transition-opacity group-hover:opacity-100" />
                  </a>
                ) : (
                  <div className="flex items-baseline gap-4 py-2.5">
                    <span className="w-20 shrink-0 font-mono text-sm text-fg-muted">{o.location}</span>
                    <span className="min-w-0 flex-1 break-words text-[15px] text-fg">{o.label}</span>
                  </div>
                )}
              </li>
            ))}
          </motion.ul>
        )}
      </AnimatePresence>
    </div>
  );
}

export default function SummaryCard({
  source,
  summary,
  url,
  askDisabled,
  onAsk,
  onLanguageChange,
}: SummaryCardProps) {
  return (
    <motion.article
      initial="hidden"
      animate="show"
      variants={card}
      aria-label="Summary"
      className="divide-y divide-line rounded-2xl border border-line bg-surface px-4 sm:px-8"
    >
      {/* 1. Title and details */}
      <motion.header
        variants={part}
        className="flex flex-col gap-4 py-6 sm:flex-row sm:items-start sm:justify-between"
      >
        <div className="min-w-0">
          <h2 className="text-title break-words">{summary.title}</h2>
          {summary.meta && <p className="mt-1.5 break-words text-sm text-fg-soft">{summary.meta}</p>}
        </div>
        {/* Picking another language rewrites the whole summary (the loading animation shows). */}
        <LanguageSelect
          value={summary.language ?? 'auto'}
          onChange={onLanguageChange}
          label="Summary language"
          title="Rewrite this summary in another language"
          className="self-start"
        />
      </motion.header>

      {/* 2. TL;DR: the largest text in the card */}
      <motion.section variants={part} className="py-6">
        <Heading>TL;DR</Heading>
        <p className="border-l-2 border-fg pl-4 text-lead text-fg">{summary.tldr}</p>
      </motion.section>

      {/* 3. Overview */}
      {summary.overview && (
        <motion.section variants={part} className="py-6">
          <Heading>Overview</Heading>
          <p className="text-[15px] leading-7 text-fg-soft">{summary.overview}</p>
        </motion.section>
      )}

      {/* 4. Key points: heading, detail, and a chip for where it comes from */}
      <motion.section variants={part} className="py-6">
        <Heading count={summary.key_points.length}>Key points</Heading>
        <motion.ul variants={list} className="space-y-6">
          {summary.key_points.map((p, i) => (
            <motion.li key={i} variants={row} className="flex flex-col gap-2 sm:flex-row sm:gap-4">
              {/* Above the text on phones, beside it from the sm breakpoint up. */}
              <div className="min-w-0 sm:w-32 sm:shrink-0 sm:pt-0.5">
                {p.location && <LocationChip location={p.location} source={source} url={url} />}
              </div>
              <div className="min-w-0 flex-1">
                <h4 className="break-words text-[15px] font-semibold leading-6 text-fg">{p.heading}</h4>
                <p className="mt-1 break-words text-[15px] leading-7 text-fg-soft">{p.detail}</p>
              </div>
            </motion.li>
          ))}
        </motion.ul>
      </motion.section>

      {/* 5. Notable details */}
      {summary.notable_details.length > 0 && (
        <motion.section variants={part} className="py-6">
          <Heading count={summary.notable_details.length}>Notable details</Heading>
          <motion.ul variants={list} className="list-disc space-y-2 pl-5 marker:text-fg-muted">
            {summary.notable_details.map((d, i) => (
              <motion.li key={i} variants={row} className="break-words text-[15px] leading-6 text-fg">
                {d}
              </motion.li>
            ))}
          </motion.ul>
        </motion.section>
      )}

      {/* 6. Takeaways */}
      {summary.takeaways.length > 0 && (
        <motion.section variants={part} className="py-6">
          <Heading count={summary.takeaways.length}>Takeaways</Heading>
          <motion.ol variants={list} className="space-y-3">
            {summary.takeaways.map((t, i) => (
              <motion.li key={i} variants={row} className="flex items-baseline gap-4">
                <span className="w-5 shrink-0 font-mono text-sm text-fg-muted">{i + 1}</span>
                <span className="min-w-0 break-words text-[15px] leading-6 text-fg">{t}</span>
              </motion.li>
            ))}
          </motion.ol>
        </motion.section>
      )}

      {/* 7. Outline: timestamps, sections or pages. Collapsed by default on phones. */}
      {summary.outline.length > 0 && (
        <motion.section variants={part} className="py-6">
          <Outline source={source} summary={summary} url={url} />
        </motion.section>
      )}

      {/* 8. Suggested questions: a click sends the question to the chat below */}
      {summary.suggested_questions.length > 0 && (
        <motion.section variants={part} className="py-6">
          <Heading>Ask next</Heading>
          <motion.ul variants={list} className="flex flex-wrap gap-2">
            {summary.suggested_questions.map((q) => (
              <motion.li key={q} className="max-w-full" variants={row}>
                <button
                  type="button"
                  disabled={askDisabled}
                  onClick={() => onAsk(q)}
                  className="min-h-11 max-w-full rounded-2xl border border-line-strong px-4 py-2.5 text-left text-sm text-fg transition-colors hover:border-fg hover:bg-raised disabled:cursor-not-allowed disabled:opacity-50"
                >
                  {q}
                </button>
              </motion.li>
            ))}
          </motion.ul>
        </motion.section>
      )}

      {/* 9. Copy */}
      <motion.footer variants={part} className="py-5">
        <CopyButton source={source} getText={() => summaryToMarkdown(source, summary, url)} />
      </motion.footer>
    </motion.article>
  );
}
