'use client';

// SourceArt.tsx
// The three large illustrations on the home cards. They are drawn in SVG with the
// app's own colour tokens (Tailwind fill-* and stroke-* classes), so they follow the
// palette. Each one hints at the answer it will give: a page citation on the PDF,
// a timestamp on the video, a section marker on the article.
//
// `active` is true while the card is hovered or focused. Parts of the drawing move
// with a spring, so the icon reacts to the pointer.

import { useId } from 'react';
import { motion } from 'framer-motion';

interface ArtProps {
  active: boolean;
}

const SPRING = { type: 'spring', stiffness: 260, damping: 16 } as const;

// Lets a part of an SVG rotate or scale around its own centre.
const AROUND_CENTRE = { transformBox: 'fill-box', transformOrigin: 'center' } as const;

const svgProps = {
  viewBox: '0 0 240 150',
  fill: 'none',
  role: 'presentation',
  'aria-hidden': true,
  className: 'h-auto w-full max-w-[250px] overflow-visible',
} as const;

export function PdfArt({ active }: ArtProps) {
  return (
    <svg {...svgProps}>
      {/* the sheet behind */}
      <motion.rect
        x="56" y="14" width="96" height="124" rx="10"
        className="fill-header stroke-line" strokeWidth="1.5"
        style={AROUND_CENTRE}
        animate={{ rotate: active ? 14 : 8, x: active ? 6 : 0 }}
        initial={false}
        transition={SPRING}
      />
      {/* the sheet in front */}
      <motion.g
        style={AROUND_CENTRE}
        animate={{ rotate: active ? -4 : 0, y: active ? -4 : 0 }}
        initial={false}
        transition={SPRING}
      >
        <g transform="translate(70 10)">
          <path
            d="M10 0 H70 L96 26 V118 A10 10 0 0 1 86 128 H10 A10 10 0 0 1 0 118 V10 A10 10 0 0 1 10 0 Z"
            className="fill-raised stroke-line-strong" strokeWidth="1.5"
          />
          <path d="M70 0 V16 A10 10 0 0 0 80 26 H96" className="fill-header stroke-line-strong" strokeWidth="1.5" />
          <rect x="14" y="16" width="34" height="16" rx="4" className="fill-fg" />
          <text x="31" y="27.5" textAnchor="middle" className="fill-inverse font-mono" fontSize="9" fontWeight="700">
            PDF
          </text>
          {/* lines of text, with the cited one highlighted */}
          <rect x="14" y="46" width="68" height="5" rx="2.5" className="fill-line-strong" />
          <rect x="14" y="57" width="58" height="5" rx="2.5" className="fill-line-strong" />
          <rect x="9" y="68" width="78" height="14" rx="4" className="fill-fg" opacity="0.16" />
          <rect x="14" y="73" width="62" height="5" rx="2.5" className="fill-fg-soft" />
          <rect x="14" y="90" width="66" height="5" rx="2.5" className="fill-line-strong" />
          <rect x="14" y="101" width="46" height="5" rx="2.5" className="fill-line-strong" />
        </g>
        {/* the page citation pill, sticking out of the edge */}
        <motion.g
          animate={{ x: active ? 6 : 0, scale: active ? 1.08 : 1 }}
          initial={false}
          transition={SPRING}
          style={AROUND_CENTRE}
        >
          <rect x="130" y="74" width="46" height="20" rx="10" className="fill-fg" />
          <text x="153" y="87.5" textAnchor="middle" className="fill-inverse font-mono" fontSize="10" fontWeight="700">
            p. 4
          </text>
        </motion.g>
      </motion.g>
    </svg>
  );
}

export function YoutubeArt({ active }: ArtProps) {
  return (
    <svg {...svgProps}>
      <rect x="30" y="10" width="180" height="112" rx="14" className="fill-raised stroke-line-strong" strokeWidth="1.5" />
      <motion.g
        style={AROUND_CENTRE}
        animate={{ scale: active ? 1.12 : 1 }}
        initial={false}
        transition={SPRING}
      >
        <circle cx="120" cy="52" r="23" className="fill-fg" />
        <path d="M113 40.5 V63.5 L133 52 Z" className="fill-inverse" strokeLinejoin="round" />
      </motion.g>
      {/* the scrub bar: the timestamp chip rides along it */}
      <rect x="46" y="106" width="148" height="4" rx="2" className="fill-line" />
      <motion.rect
        x="46" y="106" height="4" rx="2" className="fill-fg-soft"
        initial={false}
        animate={{ width: active ? 104 : 78 }}
        transition={SPRING}
      />
      <motion.g initial={false} animate={{ x: active ? 26 : 0 }} transition={SPRING}>
        <circle cx="124" cy="108" r="6" className="fill-fg" />
        <rect x="102" y="82" width="44" height="18" rx="9" className="fill-fg" />
        <text x="124" y="94.5" textAnchor="middle" className="fill-inverse font-mono" fontSize="10" fontWeight="700">
          12:30
        </text>
      </motion.g>
    </svg>
  );
}

export function ArticleArt({ active }: ArtProps) {
  const clip = useId();
  const rows = [0, 1, 2];
  return (
    <svg {...svgProps}>
      <defs>
        <clipPath id={clip}>
          <rect x="72" y="58" width="96" height="32" rx="5" />
        </clipPath>
      </defs>
      <motion.g
        style={AROUND_CENTRE}
        animate={{ rotate: active ? -2.5 : 0, y: active ? -3 : 0 }}
        initial={false}
        transition={SPRING}
      >
        <rect x="56" y="8" width="128" height="134" rx="10" className="fill-raised stroke-line-strong" strokeWidth="1.5" />
        <rect x="72" y="24" width="96" height="9" rx="4.5" className="fill-fg" />
        <rect x="72" y="39" width="62" height="9" rx="4.5" className="fill-fg" />
        <rect x="72" y="58" width="96" height="32" rx="5" className="fill-header" />
        <g clipPath={`url(#${clip})`}>
          <path d="M60 92 L92 66 L112 82 L134 62 L176 92 Z" className="fill-line-strong" opacity="0.7" />
          <circle cx="150" cy="70" r="5" className="fill-fg-soft" />
        </g>
        {/* two columns of text; the lines lengthen on hover */}
        {rows.map((i) => (
          <g key={i}>
            <motion.rect
              x="72" y={101 + i * 10} height="4" rx="2" className="fill-line-strong"
              initial={false}
              animate={{ width: active ? 44 : 36 - i * 3 }}
              transition={{ ...SPRING, delay: i * 0.03 }}
            />
            <motion.rect
              x="124" y={101 + i * 10} height="4" rx="2" className="fill-line-strong"
              initial={false}
              animate={{ width: active ? 44 : 40 - i * 4 }}
              transition={{ ...SPRING, delay: i * 0.03 }}
            />
          </g>
        ))}
      </motion.g>
      {/* the section marker, sticking out of the page */}
      <motion.g initial={false} animate={{ y: active ? -5 : 0 }} transition={SPRING}>
        <rect x="150" y="114" width="56" height="20" rx="10" className="fill-fg" />
        <text x="178" y="127.5" textAnchor="middle" className="fill-inverse font-mono" fontSize="10" fontWeight="700">
          § 3
        </text>
      </motion.g>
    </svg>
  );
}
