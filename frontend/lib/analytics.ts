// analytics.ts
// Usage tracking with Umami (the script is loaded in app/layout.tsx).
//
// PRIVACY: only the event names and the few simple properties listed in EventMap are
// ever sent. Never a file name, a link, a question or an answer. EventMap is typed on
// purpose: adding anything else to an event is a compile error, so it cannot happen by accident.

import type { Language } from './languages';
import type { Source } from './sources';

/** Every event, and the only data it may carry. `undefined` means: no data at all. */
interface EventMap {
  pdf_uploaded: undefined;
  pdf_summarized: undefined;
  youtube_summarized: undefined;
  article_summarized: undefined;
  question_asked: { source: Source; language: Language };
  suggested_question_clicked: { source: Source };
  summary_copied: { source: Source };
  timestamp_clicked: undefined;
  answer_stopped: undefined;
  summary_language_changed: { language: Language };
}

export type AnalyticsEvent = keyof EventMap;

// What the Umami script puts on window. It does not exist when an ad blocker stops the
// script from loading, or while it is still loading.
declare global {
  interface Window {
    umami?: {
      track: (eventName: string, data?: Record<string, string | number | boolean>) => void;
    };
  }
}

/**
 * Records an event. Does nothing if Umami is not there, and never throws,
 * so a blocked script can never break the app.
 */
export function track<E extends AnalyticsEvent>(
  event: E,
  ...data: EventMap[E] extends undefined ? [] : [data: EventMap[E]]
): void {
  try {
    if (typeof window === 'undefined' || !window.umami) return;
    window.umami.track(event, data[0] as Record<string, string | number | boolean> | undefined);
  } catch {
    /* analytics must never get in the way */
  }
}
