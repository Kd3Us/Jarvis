// The findings of one tab (UX-01). The essential first: the figure, the sentence, the « Fictif »
// badge. The details of v1 (source, formula, agent) open on a click, in a native <details>:
// keyboard and screen readers handle it. The rich detail panel is UX-03.

import { plural } from '../format'
import { useT } from '../i18n/useT'
import { formatFigure, sourceLine } from '../report/format'
import { KIND_TYPE } from '../report/model'
import type { ReportFinding, ReportKind } from '../report/model'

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
function FindingItem({ finding }: { finding: ReportFinding }) {
  const { t, lang } = useT()
  const figure = finding.figure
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
          <span lang="fr">{finding.text}</span>
        </p>
        <details className="finding__details">
          <summary>{t.report.details}</summary>
          <dl className="finding__meta">
            <div>
              <dt>{t.findings.source}</dt>
              <dd>
                {finding.sources.map((source, i) => (
                  <span key={i} className="finding__source" lang="fr">{sourceLine(source, lang)}</span>
                ))}
              </dd>
            </div>
            {finding.formula && (
              <div>
                <dt>{t.findings.formula}</dt>
                <dd className="finding__formula" lang="fr">{finding.formula}</dd>
              </div>
            )}
            <div>
              <dt>{t.findings.agent}</dt>
              <dd lang="fr">{finding.agent}</dd>
            </div>
          </dl>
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
