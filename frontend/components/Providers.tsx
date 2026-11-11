'use client';

// Providers.tsx
// Wraps the whole app in the two things every page needs:
//   MotionConfig    reducedMotion="user" turns movement and layout animation off for
//                   people whose system asks for reduced motion. Opacity fades stay,
//                   which is exactly "replace movement with a simple fade".
//   SourcesProvider what each source has loaded, plus the chat (see that file)

import { MotionConfig } from 'framer-motion';
import { SourcesProvider } from './SourcesProvider';

export default function Providers({ children }: { children: React.ReactNode }) {
  return (
    <MotionConfig reducedMotion="user">
      <SourcesProvider>{children}</SourcesProvider>
    </MotionConfig>
  );
}
