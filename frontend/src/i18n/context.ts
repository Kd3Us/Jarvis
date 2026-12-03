import { createContext } from 'react'
import type { Dictionary, Lang } from './dictionary'

export interface LanguageValue {
  lang: Lang
  t: Dictionary
  toggle: () => void
}

// Null outside LanguageProvider: useT() then fails loudly instead of showing a wrong language
export const LanguageContext = createContext<LanguageValue | null>(null)
