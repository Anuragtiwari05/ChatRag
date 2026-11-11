'use client';

// LanguageSelect.tsx
// A compact language picker: Auto, English, हिंदी, Hinglish.
// It is a native <select>, on purpose: on a phone it opens the system's own picker, which
// is easy to tap, never overflows the screen, and keeps the text at 16px so iOS does not zoom.
// The same component is used next to the chat box and on the summary card.

import { ChevronDownIcon, GlobeIcon } from './Icons';
import { LANGUAGES, isLanguage, type Language } from '../lib/languages';

interface LanguageSelectProps {
  value: Language;
  onChange: (language: Language) => void;
  label: string; // read out by screen readers, for example "Reply language"
  title?: string; // tooltip on hover
  disabled?: boolean;
  className?: string;
}

export default function LanguageSelect({ value, onChange, label, title, disabled, className = '' }: LanguageSelectProps) {
  return (
    <label title={title} className={`relative inline-flex shrink-0 items-center ${className}`}>
      <span className="sr-only">{label}</span>
      <GlobeIcon className="pointer-events-none absolute left-3 h-4 w-4 text-fg-soft" />
      <select
        value={value}
        disabled={disabled}
        onChange={(e) => {
          if (isLanguage(e.target.value)) onChange(e.target.value);
        }}
        // 44px tall on phones, 16px text (no iOS zoom). Slightly smaller from sm up.
        className="h-11 cursor-pointer appearance-none rounded-lg border border-line-strong bg-canvas pl-9 pr-8 text-base text-fg transition-colors hover:bg-raised disabled:cursor-not-allowed disabled:opacity-60 sm:h-9 sm:text-sm"
      >
        {LANGUAGES.map((l) => (
          <option key={l.id} value={l.id}>
            {l.label}
          </option>
        ))}
      </select>
      <ChevronDownIcon className="pointer-events-none absolute right-2.5 h-4 w-4 text-fg-soft" />
    </label>
  );
}
