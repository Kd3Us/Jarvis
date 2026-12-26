// The findings of one tab (UX-01). The essential first: the figure, the sentence, the « Fictif »
// badge. The detail panel (UX-03, FindingDetail.tsx) opens on a click, in a native <details>:
// keyboard and screen readers handle it. In the sentence, the numbers the code could not attach to
// a source (DAT-08) are marked, with a text for screen readers; the panel lists them with a reason.

import { useState } from 'react'
import { plural } from '../format'
import { useT } from '../i18n/useT'
import { segmentText } from '../report/detail'
import { formatFigure } from '../report/format'
import { KIND_TYPE } from '../report/model'
import type { ReportFinding, ReportKind } from '../report/model'
import { FindingDetail } from './FindingDetail'

function FictiveBadge() {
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
function Sentence({ finding }: { finding: ReportFinding }) {
  const { t, lang } = useT()
  return (
    <span lang="fr">
      {segmentText(finding.text, finding.textNumbers).map((segment, i) =>
        segment.kind === 'text' ? (
          segment.text
        ) : (
          <mark key={i} className={`finding__unverified finding__unverified--${segment.number.status}`}>
            {segment.text}
            {/* Interface text, in the current language, inside a French sentence */}
            <span className="visually-hidden" lang={lang}> ({t.detail.status[segment.number.status]})</span>
          </mark>
        ),
      )}
    </span>
  )
}

function FindingItem({ finding }: { finding: ReportFinding }) {
  const { t, lang } = useT()
  const figure = finding.figure
  // KaTeX is loaded only once the panel has been opened
  const [open, setOpen] = useState(false)
  return (
    <li className="finding">
      <div className="finding__figure">
        {figure ? (
          <p className="figure">
            <span className="visually-hidden">{t.findings.figure}</span>
            <span lang={figure.kind === 'text' ? 'fr' : undefined}>{formatFigure(figure, lang)}</span>
          </p>
        ) : (
          <p className="figure figure--none">{t.findings.noFigure}</p>
        )}
      </div>
      <div className="finding__body">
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
