// Markdown.tsx
// Turns the model's answer (which contains Markdown such as **bold** and
// "- list items") into proper HTML.
//
// Safety: react-markdown builds React elements instead of injecting an HTML
// string, and it does NOT render raw HTML tags unless a plugin is added (we do
// not add one). So a <script> tag in an answer is shown as plain text, never
// run. Link addresses are also filtered by react-markdown's default URL check.

import ReactMarkdown from 'react-markdown';

export default function Markdown({ text }: { text: string }) {
  return (
    <div className="md">
      <ReactMarkdown
        components={{
          // Open links in a new tab, without giving the new page access to ours.
          a: ({ node: _node, ...props }) => (
            <a {...props} target="_blank" rel="noopener noreferrer nofollow" />
          ),
        }}
      >
        {text}
      </ReactMarkdown>
    </div>
  );
}
