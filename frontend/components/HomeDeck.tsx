'use client';

// HomeDeck.tsx
// The three source cards on the home page, and the one big moment of the app.
//
// THE ENTRANCE (desktop, once per browser session, about 1.4 seconds):
//   1. the PDF card flies in from the left, YouTube from below, Article from the right,
//      each tilted and scaled down, and they land stacked in the centre like a shuffled deck
//   2. a short pause
//   3. they spring apart into their row
// On a phone the cards simply rise in one after another. With reduced motion they fade in.
// Coming back to the page later in the same session shows the cards straight away.
//
// The sequence is run by hand with animation controls, because each card needs its own
// start position, worked out from where it really sits on this screen.

import { useEffect, useRef, useState } from 'react';
import Link from 'next/link';
import { useRouter } from 'next/navigation';
import { motion, useAnimationControls } from 'framer-motion';
import { ArrowRightIcon } from './Icons';
import { ArticleArt, PdfArt, YoutubeArt } from './SourceArt';
import { SOURCES, type Source } from '../lib/sources';

const PLAYED_KEY = 'deck-played';
const EASE = [0.22, 1, 0.36, 1] as const;

// sessionStorage can throw (private windows, blocked storage), so every use is wrapped.
function alreadyPlayed(): boolean {
  try {
    return sessionStorage.getItem(PLAYED_KEY) === '1';
  } catch {
    return false;
  }
}
function markPlayed(): void {
  try {
    sessionStorage.setItem(PLAYED_KEY, '1');
  } catch {
    /* storage is blocked: the entrance will simply play again next time */
  }
}

const wait = (ms: number) => new Promise<void>((resolve) => setTimeout(resolve, ms));

const ART = { pdf: PdfArt, youtube: YoutubeArt, article: ArticleArt } as const;

export default function HomeDeck() {
  const router = useRouter();
  const [hovered, setHovered] = useState<Source | null>(null);
  const [leaving, setLeaving] = useState<Source | null>(null);

  // One set of controls per card. Hooks cannot run in a loop, so they are listed out.
  const pdf = useAnimationControls();
  const youtube = useAnimationControls();
  const article = useAnimationControls();
  const controls = useRef([pdf, youtube, article]).current;
  const cardEls = useRef<(HTMLDivElement | null)[]>([null, null, null]);

  // ---------- The entrance ----------
  useEffect(() => {
    let cancelled = false;

    async function play() {
      const reduce = window.matchMedia('(prefers-reduced-motion: reduce)').matches;
      const wide = window.matchMedia('(min-width: 768px)').matches;

      // Back on the home page in the same session: no big entrance, just a quick fade.
      if (alreadyPlayed()) {
        controls.forEach((c) => c.start({ opacity: 1 }, { duration: 0.25 }));
        return;
      }

      if (reduce) {
        await Promise.all(
          controls.map((c, i) => c.start({ opacity: 1 }, { duration: 0.35, delay: i * 0.1 })),
        );
      } else if (!wide) {
        controls.forEach((c) => c.set({ opacity: 0, y: 32 }));
        await Promise.all(
          controls.map((c, i) =>
            c.start({ opacity: 1, y: 0 }, { duration: 0.5, delay: i * 0.1, ease: EASE }),
          ),
        );
      } else {
        const els = cardEls.current as HTMLDivElement[];
        const rects = els.map((el) => el.getBoundingClientRect());
        const centre = rects[1].left + rects[1].width / 2;
        // How far each card must travel to sit in the middle of the row.
        const toCentre = rects.map((r) => centre - (r.left + r.width / 2));

        // Where each card starts: just off the screen, from its own direction.
        const from = [
          { x: -(rects[0].right + 80), y: 50, rotate: -22 },
          { x: 0, y: window.innerHeight - rects[1].top + 80, rotate: 10 },
          { x: window.innerWidth - rects[2].left + 80, y: 50, rotate: 20 },
        ];
        // Where they land: stacked, each a little crooked, the last to arrive on top.
        const stack = [
          { x: toCentre[0] - 18, y: 10, rotate: -8, scale: 0.92 },
          { x: toCentre[1], y: -6, rotate: 3, scale: 0.95 },
          { x: toCentre[2] + 18, y: 14, rotate: 8, scale: 0.92 },
        ];

        controls.forEach((c, i) => c.set({ ...from[i], scale: 0.7, opacity: 0, zIndex: i + 1 }));

        // 1. fly in and stack
        await Promise.all(
          controls.map((c, i) =>
            c.start(
              { ...stack[i], opacity: 1 },
              {
                duration: 0.5,
                delay: i * 0.09,
                ease: EASE,
                opacity: { duration: 0.18, delay: i * 0.09 },
              },
            ),
          ),
        );
        if (cancelled) return;

        // 2. a beat
        await wait(160);
        if (cancelled) return;

        // 3. spread out with a spring: the middle card first, the outer two just after
        await Promise.all(
          controls.map((c, i) =>
            c.start(
              { x: 0, y: 0, rotate: 0, scale: 1 },
              { type: 'spring', stiffness: 200, damping: 20, delay: i === 1 ? 0 : 0.04 },
            ),
          ),
        );
        controls.forEach((c) => c.set({ zIndex: 0 }));
      }

      if (!cancelled) markPlayed();
    }

    play();
    return () => {
      cancelled = true;
      controls.forEach((c) => c.stop());
    };
  }, [controls]);

  // ---------- Click: the chosen card grows, the others step back, then the page changes ----------
  useEffect(() => {
    if (!leaving) return;
    SOURCES.forEach((s, i) => {
      controls[i].start(
        s.id === leaving
          ? { scale: 1.06, y: -6, transition: { duration: 0.24, ease: EASE } }
          : { opacity: 0, scale: 0.95, y: 10, transition: { duration: 0.2 } },
      );
    });
  }, [leaving, controls]);

  const open = (e: React.MouseEvent, href: string, id: Source) => {
    // Let "open in new tab" clicks behave normally.
    if (e.defaultPrevented || e.button !== 0 || e.metaKey || e.ctrlKey || e.shiftKey || e.altKey) return;
    e.preventDefault();
    if (leaving) return;
    setLeaving(id);
    const reduce = window.matchMedia('(prefers-reduced-motion: reduce)').matches;
    window.setTimeout(() => router.push(href), reduce ? 80 : 240);
  };

  return (
    <ul className="grid grid-cols-1 gap-5 md:grid-cols-3">
      {SOURCES.map((s, i) => {
        const Art = ART[s.id];
        const active = hovered === s.id || leaving === s.id;
        return (
          <motion.li
            key={s.id}
            ref={(el) => {
              cardEls.current[i] = el as HTMLDivElement | null;
            }}
            initial={{ opacity: 0 }}
            animate={controls[i]}
            whileHover={leaving ? undefined : { y: -8, transition: { type: 'spring', stiffness: 320, damping: 22 } }}
            whileTap={leaving ? undefined : { scale: 0.985 }}
            onHoverStart={() => setHovered(s.id)}
            onHoverEnd={() => setHovered((h) => (h === s.id ? null : h))}
            className="group relative list-none"
          >
            <Link
              href={s.href}
              onClick={(e) => open(e, s.href, s.id)}
              onFocus={() => setHovered(s.id)}
              onBlur={() => setHovered((h) => (h === s.id ? null : h))}
              className="flex h-full flex-col overflow-hidden rounded-3xl border border-line bg-surface shadow-card transition-[border-color,box-shadow] duration-200 hover:border-line-strong hover:shadow-lift focus-visible:border-line-strong"
            >
              <div className="flex items-center justify-center border-b border-line bg-canvas px-6 pb-6 pt-8">
                <Art active={active} />
              </div>
              <div className="flex flex-1 flex-col gap-2 p-6">
                <div className="flex items-center justify-between gap-3">
                  <h2 className="text-title">{s.label}</h2>
                  <ArrowRightIcon className="h-5 w-5 text-fg-muted transition-transform duration-200 group-hover:translate-x-1 group-hover:text-fg" />
                </div>
                <p className="text-[15px] leading-6 text-fg-soft">{s.tagline}</p>
              </div>
            </Link>
          </motion.li>
        );
      })}
    </ul>
  );
}
