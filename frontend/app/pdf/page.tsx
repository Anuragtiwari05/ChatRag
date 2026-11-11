// The PDF page. Metadata (the browser tab title) must be set from a server component,
// so this file only sets it and hands over to the client component that does the work.

import type { Metadata } from 'next';
import PdfView from '../../components/PdfView';

export const metadata: Metadata = { title: 'PDF' };

export default function Page() {
  return <PdfView />;
}
