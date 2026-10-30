// layout.tsx
// The root layout wraps every page. It sets the page title, loads the font
// and applies the base colours. Only one page exists (page.tsx).

import type { Metadata, Viewport } from 'next';
import { GeistSans } from 'geist/font/sans';
import { GeistMono } from 'geist/font/mono';
import './globals.css';

export const metadata: Metadata = {
  title: 'PDF Chat',
  description: 'Ask questions about a PDF and get answers with page citations.',
};

export const viewport: Viewport = {
  width: 'device-width',
  initialScale: 1,
  themeColor: '#262626',
};

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    // The geist package bundles the font files, so nothing is fetched from
    // Google at build or run time. Each .variable adds a CSS variable
    // (--font-geist-sans, --font-geist-mono) that tailwind.config.js reads.
    <html lang="en" className={`${GeistSans.variable} ${GeistMono.variable}`}>
      <body className="font-sans">{children}</body>
    </html>
  );
}
