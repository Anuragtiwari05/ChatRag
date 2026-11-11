// Markdown.tsx
// Turns the model's answer (Markdown with paragraphs, "- list items", **bold labels**
// and tables) into proper HTML. The styles for it are the .md rules in app/globals.css.
//
// While an answer is still being written, pass `streaming`: a blinking cursor is then
// drawn at the end of the last paragraph or list item (see .md-streaming in globals.css).
//
// Safety: react-markdown builds React elements instead of injecting an HTML
// string, and it does NOT render raw HTML tags unless a plugin is added (we do
// not add one). So a <script> tag in an answer is shown as plain text, never
// run. Link addresses are also filtered by react-markdown's default URL check.
//
// remark-gfm adds GitHub style tables and strikethrough.

import { memo } from 'react';
import ReactMarkdown from 'react-markdown';
import remarkGfm from 'remark-gfm';

const REMARK_PLUGINS = [remarkGfm];

const COMPONENTS = {
  // Open links in a new tab, without giving the new page access to ours.
  a: ({ node: _node, ...props }: React.ComponentProps<'a'> & { node?: unknown }) => (
    <a {...props} target="_blank" rel="noopener noreferrer nofollow" />
  ),
  // A wide table scrolls sideways inside its own box instead of stretching the page.
  table: ({ node: _node, ...props }: React.ComponentProps<'table'> & { node?: unknown }) => (
    <div className="md-table" tabIndex={0} role="region" aria-label="Table">
      <table {...props} />
    </div>
  ),
};

// memo: while streaming, only the answer being written re-renders, not the older messages.
function Markdown({ text, streaming = false }: { text: string; streaming?: boolean }) {
  return (
    <div className={streaming ? 'md md-streaming' : 'md'}>
      <ReactMarkdown remarkPlugins={REMARK_PLUGINS} components={COMPONENTS}>
        {text}
      </ReactMarkdown>
    </div>
  );
}

export default memo(Markdown);
