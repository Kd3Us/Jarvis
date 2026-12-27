// The glossary on the screen (UX-10). A technical term found in a text (report/glossary.ts) is a
// button whose text is the term alone: a click, a tap, Enter or Space shows its definition right
// after it; a second activation or Escape hides it, and the focus stays on the term. Nothing opens on
// hover only. Closed, the definition is not in the page, so the text reads as before.
// The 44 px touch target is an absolute ::after (components.css): the lines of a sentence keep
// their spacing.

import { useId, useState, type KeyboardEvent } from 'react'
import type { Lang } from '../i18n/dictionary'
import { useT } from '../i18n/useT'
import { findGlossaryTerms, segmentRange, type GlossaryMatch, type GlossaryTermId } from '../report/glossary'

export function GlossaryTerm({ text, term }: { text: string; term: GlossaryTermId }) {
  const { t, lang } = useT()
  const [open, setOpen] = useState(false)
  const id = useId()
  const entry = t.glossary.terms[term]

  function onKeyDown(event: KeyboardEvent<HTMLButtonElement>) {
    if (event.key !== 'Escape' || !open) return
    // Escape closes this definition only (not a panel or a dialog around it)
    event.preventDefault()
    event.stopPropagation()
    setOpen(false)
  }

  return (
    <>
      <button type="button" className="glossary-term" aria-expanded={open} aria-controls={open ? id : undefined}
        onClick={() => setOpen((current) => !current)} onKeyDown={onKeyDown}>
        {text}
      </button>
      {open && (
        // Interface text, in the current language, even inside a French sentence
        <span id={id} className="glossary-definition" lang={lang}>
          <span className="glossary-definition__term">{entry.term}</span>
          {t.glossary.separator}
          {entry.definition}
        </span>
      )}
    </>
  )
}

// The part [from, to) of `text`, with the glossary terms of `matches` that lie inside it
export function GlossaryRange({ text, matches, from, to }: {
  text: string
  matches: GlossaryMatch[]
  from: number
  to: number
}) {
  return (
    <>
      {segmentRange(text, matches, from, to).map((segment, i) =>
        segment.kind === 'text' ? segment.text : <GlossaryTerm key={i} text={segment.text} term={segment.term} />,
      )}
    </>
  )
}

// A whole text. `formsLang`: the language the text is written in (the backend writes French).
export function GlossaryText({ text, formsLang = 'fr' }: { text: string; formsLang?: Lang }) {
  return <GlossaryRange text={text} matches={findGlossaryTerms(text, formsLang)} from={0} to={text.length} />
}
