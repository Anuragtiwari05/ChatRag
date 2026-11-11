'use client';

// Nav.tsx
// The slim bar on every page: the app name (links home) and the three sources.
// The marker for the active page is ONE element that slides from item to item
// (Framer Motion's layoutId), instead of each link drawing its own.
//   phones         a compact pill-shaped segmented control, beside the name
//   sm and larger  plain links with a sliding underline
// The bar is sticky, so it stays on screen without covering content: it takes up its
// own space at the top of the page.

import Link from 'next/link';
import { usePathname } from 'next/navigation';
import { motion } from 'framer-motion';
import { APP_NAME, SOURCES } from '../lib/sources';

export default function Nav() {
  // The static export uses trailing slashes ("/pdf/"), so compare without them.
  const path = (usePathname() || '/').replace(/\/$/, '') || '/';
  const isActive = (href: string) => path === href.replace(/\/$/, '');

  return (
    <header className="sticky top-0 z-40 border-b border-line bg-header">
      <div className="mx-auto flex h-14 w-full max-w-5xl items-center justify-between gap-3 px-4 sm:px-6">
        <Link
          href="/"
          className="-mx-2 flex min-h-11 items-center rounded-md px-2 text-base font-semibold tracking-tight text-fg"
        >
          {APP_NAME}
        </Link>

        <nav aria-label="Main">
          {/* Phones: segmented control. */}
          <ul className="flex items-center rounded-full border border-line bg-canvas p-0.5 sm:hidden">
            {SOURCES.map((s) => (
              <li key={s.id} className="relative">
                <Link
                  href={s.href}
                  aria-current={isActive(s.href) ? 'page' : undefined}
                  className={`relative z-10 flex h-11 items-center rounded-full px-3.5 text-sm font-medium transition-colors ${
                    isActive(s.href) ? 'text-inverse' : 'text-fg-soft'
                  }`}
                >
                  {s.label}
                </Link>
                {isActive(s.href) && (
                  <motion.span
                    layoutId="nav-pill"
                    aria-hidden="true"
                    className="absolute inset-0 rounded-full bg-fg"
                    transition={{ type: 'spring', stiffness: 520, damping: 40 }}
                  />
                )}
              </li>
            ))}
          </ul>

          {/* sm and up: links with a sliding underline. */}
          <ul className="hidden h-14 items-stretch sm:flex">
            {SOURCES.map((s) => (
              <li key={s.id} className="relative">
                <Link
                  href={s.href}
                  aria-current={isActive(s.href) ? 'page' : undefined}
                  className={`flex h-full items-center px-3 text-sm font-medium transition-colors ${
                    isActive(s.href) ? 'text-fg' : 'text-fg-soft hover:text-fg'
                  }`}
                >
                  {s.label}
                </Link>
                {isActive(s.href) && (
                  <motion.span
                    layoutId="nav-active"
                    aria-hidden="true"
                    className="absolute inset-x-3 bottom-0 h-0.5 rounded-full bg-fg"
                    transition={{ type: 'spring', stiffness: 520, damping: 40 }}
                  />
                )}
              </li>
            ))}
          </ul>
        </nav>
      </div>
    </header>
  );
}
