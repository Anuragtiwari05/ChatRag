'use client';

// template.tsx
// Unlike layout.tsx, a template is created fresh on every navigation, so the
// short fade and slide below plays each time you change page.
// (Reduced motion: MotionConfig drops the slide and keeps the fade.)

import { motion } from 'framer-motion';

export default function Template({ children }: { children: React.ReactNode }) {
  return (
    <motion.div
      initial={{ opacity: 0, y: 10 }}
      animate={{ opacity: 1, y: 0 }}
      transition={{ duration: 0.28, ease: [0.22, 1, 0.36, 1] }}
    >
      {children}
    </motion.div>
  );
}
