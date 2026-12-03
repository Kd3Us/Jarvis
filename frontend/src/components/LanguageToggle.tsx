import { useT } from '../i18n/useT'

// « FR / EN » in the top bar: the active language in bold. A native button, so Tab, Enter and
// Space work. Its accessible name starts with the visible « FR / EN » (voice control), then says
// the language it switches to, in that language.
export function LanguageToggle() {
  const { lang, t, toggle } = useT()
  return (
    <button type="button" className="tool" onClick={toggle}>
      <span>
        {lang === 'fr' ? <b>FR</b> : 'FR'}
        {' / '}
        {lang === 'en' ? <b>EN</b> : 'EN'}
      </span>
      <span className="visually-hidden" lang={t.toggle.targetLang}>{` ${t.toggle.targetLabel}`}</span>
    </button>
  )
}
