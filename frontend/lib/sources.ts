// sources.ts
// The three things you can chat with, in one place: names, routes, wording.
// Change a label or the app name here and every page follows.

export type Source = 'pdf' | 'youtube' | 'article';

export const APP_NAME = 'ChatRag';

export interface SourceInfo {
  id: Source;
  label: string; // nav and card title
  href: string; // trailing slash: the static export writes <route>/index.html
  tagline: string; // the one line on the home card
  noun: string; // used in sentences: "the video"
}

export const SOURCES: SourceInfo[] = [
  {
    id: 'pdf',
    label: 'PDF',
    href: '/pdf/',
    tagline: 'Upload a PDF and ask it anything',
    noun: 'PDF',
  },
  {
    id: 'youtube',
    label: 'YouTube',
    href: '/youtube/',
    tagline: 'Paste a video link, get a summary, ask questions',
    noun: 'video',
  },
  {
    id: 'article',
    label: 'Article',
    href: '/article/',
    tagline: 'Paste an article link, get a summary, ask questions',
    noun: 'article',
  },
];

/** Looks up a source's info by id. */
export function sourceInfo(id: Source): SourceInfo {
  return SOURCES.find((s) => s.id === id) as SourceInfo;
}
