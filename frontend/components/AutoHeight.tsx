'use client';

// AutoHeight.tsx
// Wraps content whose height changes (the upload area going from a big drop zone
// to a slim file bar) and animates the height, so whatever sits below glides
// instead of jumping. It measures the content with a ResizeObserver.

import { useEffect, useRef, useState } from 'react';
import { motion, useReducedMotion } from 'framer-motion';

export default function AutoHeight({ children }: { children: React.ReactNode }) {
  const inner = useRef<HTMLDivElement>(null);
  const [height, setHeight] = useState<number | 'auto'>('auto');
  const reduce = useReducedMotion();

  useEffect(() => {
    const el = inner.current;
    if (!el) return;
    const observer = new ResizeObserver(() => setHeight(el.offsetHeight));
    observer.observe(el);
    return () => observer.disconnect();
  }, []);

  // The 4px of padding (and the matching negative margin) keeps the keyboard focus
  // ring of the controls inside from being cut off by overflow-hidden.
  return (
    <motion.div
      initial={false}
      animate={{ height }}
      transition={{ duration: reduce ? 0 : 0.35, ease: [0.22, 1, 0.36, 1] }}
      className="-m-1 overflow-hidden"
    >
      <div ref={inner} className="p-1">
        {children}
      </div>
    </motion.div>
  );
}
