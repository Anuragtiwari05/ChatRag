// layout.tsx
// The root layout wraps every page. It loads the font, applies the base colours
// and puts the shared pieces around the page: providers, skip link and nav.

import type { Metadata, Viewport } from 'next';
import Script from 'next/script';
import { GeistSans } from 'geist/font/sans';
import { GeistMono } from 'geist/font/mono';
import './globals.css';
import Providers from '../components/Providers';
import Nav from '../components/Nav';
import { APP_NAME } from '../lib/sources';

export const metadata: Metadata = {
  title: { default: APP_NAME, template: `%s · ${APP_NAME}` },
  description:
    'ChatRag: ask questions about a PDF, a YouTube video or an article. Answers point to the page, time or section they came from.',
};

export const viewport: Viewport = {
  width: 'device-width',
  initialScale: 1,
  viewportFit: 'cover', // lets the chat input respect the iPhone home bar (safe-area-inset-bottom)
  themeColor: '#262626',
};

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    // The geist package bundles the font files, so nothing is fetched from
    // Google at build or run time. Each .variable adds a CSS variable
    // (--font-geist-sans, --font-geist-mono) that tailwind.config.js reads.
    <html lang="en" className={`${GeistSans.variable} ${GeistMono.variable}`}>
      <body className="min-h-[100dvh] font-sans">
        <Providers>
          <a href="#main" className="skip-link">
            Skip to content
          </a>
          <Nav />
          <main id="main">{children}</main>
        </Providers>
        {/* Umami analytics. Loaded after the page is interactive, so it never slows the first
            paint. Events are sent through lib/analytics.ts, which sends no personal data. */}
        <Script
          src="https://cloud.umami.is/script.js"
          data-website-id="c2dd5181-1cd9-4421-94d7-92458cc95428"
          strategy="afterInteractive"
        />
      </body>
    </html>
  );
}
