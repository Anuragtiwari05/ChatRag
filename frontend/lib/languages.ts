// languages.ts
// The languages the app can reply and summarize in.
//   auto      reply in the language the user wrote in (summaries: the source's own language)
//   english   English
//   hindi     Hindi in Devanagari script
//   hinglish  Hindi written in Roman letters, the way people text in India

export type Language = 'auto' | 'english' | 'hindi' | 'hinglish';

export const LANGUAGES: { id: Language; label: string }[] = [
  { id: 'auto', label: 'Auto' },
  { id: 'english', label: 'English' },
  { id: 'hindi', label: 'हिंदी' },
  { id: 'hinglish', label: 'Hinglish' },
];

const STORAGE_KEY = 'chatrag-language';

export function isLanguage(value: unknown): value is Language {
  return LANGUAGES.some((l) => l.id === value);
}

/** The choice remembered for this browser session. sessionStorage can throw, so it is wrapped. */
export function readSavedLanguage(): Language {
  try {
    const saved = sessionStorage.getItem(STORAGE_KEY);
    return isLanguage(saved) ? saved : 'auto';
  } catch {
    return 'auto';
  }
}

export function saveLanguage(language: Language): void {
  try {
    sessionStorage.setItem(STORAGE_KEY, language);
  } catch {
    /* storage is blocked: the choice just is not remembered */
  }
}
