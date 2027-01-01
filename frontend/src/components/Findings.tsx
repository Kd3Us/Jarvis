// The findings of one tab (UX-01). The essential first: the figure, the sentence, the « Fictif »
// badge. The detail panel (UX-03, FindingDetail.tsx) opens on a click, in a native <details>:
// keyboard and screen readers handle it. In the sentence, the numbers the code could not attach to
// a source (DAT-08) are marked, with a text for screen readers; the panel lists them with a reason.
// UX-10: a finding on a DAT-04 indicator first shows its plain label and explanation (interface
// texts, no button), then the sentence of the analysis, whose technical terms open the glossary.

import { useState } from 'react'
import { plural } from '../format'
import { indicatorTexts } from '../i18n/indicators'
import { useT } from '../i18n/useT'
import { segmentText } from '../report/detail'
import { findGlossaryTerms } from '../report/glossary'
import { formatFigure, splitComparison } from '../report/format'
import { KIND_TYPE } from '../report/model'
import type { ReportFinding, ReportKind } from '../report/model'
import { findingId } from '../report/tabs'
import { FindingDetail } from './FindingDetail'
import { GlossaryRange } from './Glossary'

export function FictiveBadge() {
  const { t } = useT()
  return (
    <span className="badge-fictive" title={t.findings.fictiveTitle}>
      {t.findings.fictive}
      <span className="visually-hidden">{t.findings.fictiveHidden}</span>
    </span>
  )
}

// v1 figures and sources, and every text of a finding, come from the backend in French: lang="fr".
// v2 values are formatted by the screen, in the current language.
// The glossary terms are found on the whole sentence, then shown in its text parts: a term is
// never cut by a mark, and only its first occurrence is a button.
function Sentence({ finding }: { finding: ReportFinding }) {
  const { t, lang } = useT()
  const matches = findGlossaryTerms(finding.text, 'fr')
  const segments = segmentText(finding.text, finding.textNumbers)
  // Where each segment starts in the sentence (the segments follow each other, nothing left out)
  const starts = segments.map((_, i) => segments.slice(0, i).reduce((sum, previous) => sum + previous.text.length, 0))
  return (
    <span lang="fr">
      {segments.map((segment, i) => {
        const from = starts[i]
        return segment.kind === 'text' ? (
          <GlossaryRange key={i} text={finding.text} matches={matches} from={from} to={from + segment.text.length} />
        ) : (
          <mark key={i} className={`finding__unverified finding__unverified--${segment.number.status}`}>
            {segment.text}
            {/* Interface text, in the current language, inside a French sentence */}
            <span className="visually-hidden" lang={lang}> ({t.detail.status[segment.number.status]})</span>
          </mark>
        )
      })}
    </span>
  )
}

// UX-14: in a comparison, only the value has the large letters of a figure. What it is compared with is under it, where a
// line never ends between a number and its unit (no-break space).
function FigureText({ text }: { text: string }) {
  const [value, compared] = splitComparison(text)
  return (
    <>
      {value}
      {compared && <span className="figure__compared">{compared.replace(/(\d) /g, '$1\u00a0')}</span>}
    </>
  )
}

function FindingItem({ finding }: { finding: ReportFinding }) {
  const { t, lang } = useT()
  const figure = finding.figure
  // KaTeX is loaded only once the panel has been opened
  const [open, setOpen] = useState(false)
  const plain = indicatorTexts(finding.indicatorId, lang)
  return (
    <li id={findingId(finding.id)} className="finding">
      <div className="finding__figure">
        {figure ? (
          <p className="figure">
            <span className="visually-hidden">{t.findings.figure}</span>
            <span lang={figure.kind === 'text' ? 'fr' : undefined}><FigureText text={formatFigure(figure, lang)} /></span>
          </p>
        ) : (
          <p className="figure figure--none">{t.findings.noFigure}</p>
        )}
      </div>
      <div className="finding__body">
        {plain && (
          <>
            <p className="finding__label">{plain.label}</p>
            <p className="finding__explanation">{plain.explanation}</p>
          </>
        )}
        <p className="finding__text">
          {finding.fictitious && <FictiveBadge />}
          <Sentence finding={finding} />
        </p>
        <details className="finding__details" onToggle={(event) => setOpen(event.currentTarget.open)}>
          <summary>{figure ? t.detail.check : t.report.details}</summary>
          <FindingDetail finding={finding} open={open} />
        </details>
      </div>
    </li>
  )
}

export function Findings({ kind, findings }: { kind: ReportKind; findings: ReportFinding[] }) {
  const { t } = useT()
  const count = findings.length
  return (
    <div className={`section section--${KIND_TYPE[kind]}`}>
      <p className="section__count section__count--tab">
        {kind === 'action'
          ? plural(t, count, t.findings.action, t.findings.actions)
          : plural(t, count, t.findings.finding, t.findings.findings)}
      </p>
      {count === 0 ? (
        <p className="section__empty">{t.report.empty[kind]}</p>
      ) : (
        <ul className="findings">
          {findings.map((finding) => (
            <FindingItem key={finding.id} finding={finding} />
          ))}
        </ul>
      )}
    </div>
  )
}
