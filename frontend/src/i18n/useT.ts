import { useContext } from 'react'
import { LanguageContext, type LanguageValue } from './context'

// The current language, its texts and the switch. Only inside LanguageProvider (main.tsx).
export function useT(): LanguageValue {
  const value = useContext(LanguageContext)
  if (value === null) throw new Error('useT() must be called inside LanguageProvider')
  return value
}
