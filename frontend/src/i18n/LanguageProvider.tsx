import { useEffect, useMemo, useState, type ReactNode } from 'react'
import { LanguageContext, type LanguageValue } from './context'
import { DEFAULT_LANG, DICTIONARIES, type Lang } from './dictionary'

const STORAGE_KEY = 'jarvis.lang'

// Storage can be missing or refused (private mode, blocked cookies): French then, no error
function readStoredLang(): Lang {
  try {
    const stored = window.localStorage.getItem(STORAGE_KEY)
    return stored === 'fr' || stored === 'en' ? stored : DEFAULT_LANG
  } catch {
    return DEFAULT_LANG
  }
}

function storeLang(lang: Lang): void {
  try {
    window.localStorage.setItem(STORAGE_KEY, lang)
  } catch {
    // Not kept after a reload: the switch still works for this visit
  }
}

export function LanguageProvider({ children }: { children: ReactNode }) {
  const [lang, setLang] = useState<Lang>(readStoredLang)

  // <html lang> and the tab title follow the choice (screen readers read the page in that language)
  useEffect(() => {
    document.documentElement.lang = lang
    document.title = DICTIONARIES[lang].meta.title
    storeLang(lang)
  }, [lang])

  const value = useMemo<LanguageValue>(() => ({
    lang,
    t: DICTIONARIES[lang],
    toggle: () => setLang((current) => (current === 'fr' ? 'en' : 'fr')),
  }), [lang])

  return <LanguageContext.Provider value={value}>{children}</LanguageContext.Provider>
}
