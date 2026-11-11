// Markdown.tsx
// Turns the model's answer (Markdown with paragraphs, "- list items", **bold labels**
// and tables) into proper HTML. The styles for it are the .md rules in app/globals.css.
//
// Safety: react-markdown builds React elements instead of injecting an HTML
// string, and it does NOT render raw HTML tags unless a plugin is added (we do
// not add one). So a <script> tag in an answer is shown as plain text, never
// run. Link addresses are also filtered by react-markdown's default URL check.
//
// remark-gfm adds GitHub style tables and strikethrough.

import ReactMarkdown from 'react-markdown';
import remarkGfm from 'remark-gfm';

export default function Markdown({ text }: { text: string }) {
  return (
    <div className="md">
      <ReactMarkdown
        remarkPlugins={[remarkGfm]}
        components={{
          // Open links in a new tab, without giving the new page access to ours.
          a: ({ node: _node, ...props }) => (
            <a {...props} target="_blank" rel="noopener noreferrer nofollow" />
          ),
          // A wide table scrolls sideways inside its own box instead of stretching the page.
          table: ({ node: _node, ...props }) => (
            <div className="md-table" tabIndex={0} role="region" aria-label="Table">
              <table {...props} />
            </div>
          ),
        }}
      >
        {text}
      </ReactMarkdown>
    </div>
  );
}
