'use client';

// HomeView.tsx
// The home page: a short headline, one line of explanation, and the three cards.

import HomeDeck from './HomeDeck';

export default function HomeView() {
  // overflow-clip: the cards start off screen during the entrance, and this stops
  // them from briefly adding a scrollbar to the page.
  return (
    <div className="overflow-clip">
      <div className="mx-auto w-full max-w-5xl px-4 pb-28 pt-12 sm:px-6 md:pt-20">
        <h1 className="max-w-2xl text-display text-fg">ChatRag</h1>
        <p className="mt-5 max-w-xl text-lead text-fg-soft">
          Ask a PDF, a YouTube video or an article. Get a summary, then ask questions. Every
          answer shows the page, time or section it came from.
        </p>
        <div className="mt-10 md:mt-14">
          <HomeDeck />
        </div>
      </div>
    </div>
  );
}
