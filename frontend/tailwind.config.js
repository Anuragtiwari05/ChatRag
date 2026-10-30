// tailwind.config.js
// Connects Tailwind class names (bg-surface, text-fg-muted, ...) to the CSS
// variables defined in app/globals.css. The real colour values live ONLY in
// globals.css, so to re-theme the app you edit that one file and nothing here.
//
// "rgb(var(--x) / <alpha-value>)" lets Tailwind still support opacity
// modifiers such as bg-surface/60.

const token = (name) => `rgb(var(--${name}) / <alpha-value>)`;

/** @type {import('tailwindcss').Config} */
module.exports = {
  // Tailwind only generates CSS for classes it finds in these files.
  content: ['./app/**/*.{ts,tsx}', './components/**/*.{ts,tsx}', './lib/**/*.ts'],
  theme: {
    extend: {
      colors: {
        canvas: token('color-canvas'),          // page background
        surface: token('color-surface'),        // cards and panels
        raised: token('color-raised'),          // elements sitting on a card
        header: token('color-header'),          // top bar
        line: token('color-line'),              // subtle dividers and card borders
        'line-strong': token('color-line-strong'), // borders of interactive controls
        fg: token('color-fg'),                  // primary text
        'fg-soft': token('color-fg-soft'),      // secondary text
        'fg-muted': token('color-fg-muted'),    // tertiary text and hints
        inverse: token('color-inverse'),        // text on a white button
      },
      fontFamily: {
        // --font-geist-sans is injected by the geist package in layout.tsx.
        sans: ['var(--font-geist-sans)', 'ui-sans-serif', 'system-ui', 'sans-serif'],
        mono: ['var(--font-geist-mono)', 'ui-monospace', 'monospace'],
      },
      boxShadow: {
        card: '0 1px 0 rgba(255, 255, 255, 0.03) inset, 0 8px 24px rgba(0, 0, 0, 0.35)',
      },
      keyframes: {
        rise: {
          from: { opacity: '0', transform: 'translateY(6px)' },
          to: { opacity: '1', transform: 'translateY(0)' },
        },
        dot: {
          '0%, 80%, 100%': { opacity: '0.25' },
          '40%': { opacity: '1' },
        },
      },
      animation: {
        rise: 'rise 180ms ease-out both',
        dot: 'dot 1.2s infinite ease-in-out',
      },
    },
  },
  plugins: [],
};
