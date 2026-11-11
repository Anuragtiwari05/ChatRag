// The Article page. Metadata (the browser tab title) must be set from a server component,
// so this file only sets it and hands over to the client component that does the work.

import type { Metadata } from 'next';
import ArticleView from '../../components/ArticleView';

export const metadata: Metadata = { title: 'Article' };

export default function Page() {
  return <ArticleView />;
}
