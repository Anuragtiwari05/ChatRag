// The YouTube page. Metadata (the browser tab title) must be set from a server component,
// so this file only sets it and hands over to the client component that does the work.

import type { Metadata } from 'next';
import YouTubeView from '../../components/YouTubeView';

export const metadata: Metadata = { title: 'YouTube' };

export default function Page() {
  return <YouTubeView />;
}
