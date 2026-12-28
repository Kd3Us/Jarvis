// The report in four tabs (UX-01), WAI-ARIA Tabs pattern: one tab in the Tab order (the selected
// one), ←/→ move and wrap, Home/End go to the ends, a tab is shown as soon as it is focused.
// Every panel stays in the page (`hidden` when not selected), so each tab's aria-controls exists.

import { useEffect, useRef } from 'react'
import type { KeyboardEvent } from 'react'
import { useT } from '../i18n/useT'
import { KIND_TYPE } from '../report/model'
import type { Report, ReportKind } from '../report/model'
import { TAB_ORDER, nextTab, panelId, tabId } from '../report/tabs'
import type { TabId } from '../report/tabs'
import { Answer } from './Answer'
import { Findings } from './Findings'
import { Sign } from './Sign'
import { PrintButton } from './BankReport'

interface Props {
  report: Report
  tab: TabId
  onTab: (tab: TabId) => void
}

const isKind = (tab: TabId): tab is ReportKind => tab !== 'report'

export function ReportTabs({ report, tab, onTab }: Props) {
  const { t } = useT()
  const buttons = useRef<Partial<Record<TabId, HTMLButtonElement | null>>>({})

  // On a narrow screen the list scrolls: keep the selected tab in view (also after a click on
  // the band). « nearest »: no jump of the page when it is already visible.
  useEffect(() => {
    buttons.current[tab]?.scrollIntoView?.({ block: 'nearest', inline: 'nearest' })
  }, [tab])

  function onKeyDown(event: KeyboardEvent<HTMLDivElement>) {
    const next = nextTab(tab, event.key)
    if (next === null) return
    event.preventDefault()
    onTab(next)
    buttons.current[next]?.focus()
  }

  return (
    <div className="report">
      <div className="tabs" role="tablist" aria-label={t.report.tabsLabel} onKeyDown={onKeyDown}>
        {TAB_ORDER.map((id) => {
          const selected = id === tab
          return (
            <button key={id} ref={(node) => { buttons.current[id] = node }} type="button" role="tab"
              id={tabId(id)} aria-controls={panelId(id)} aria-selected={selected} tabIndex={selected ? 0 : -1}
              className={`tab tab--${isKind(id) ? KIND_TYPE[id] : 'report'}`} onClick={() => onTab(id)}>
              {isKind(id) && <Sign type={KIND_TYPE[id]} />}
              <span className="tab__label">{t.report.tab[id]}</span>
              {isKind(id) && <span className="tab__count">{report.findings[id].length}</span>}
            </button>
          )
        })}
      </div>

      {TAB_ORDER.map((id) => (
        <div key={id} role="tabpanel" id={panelId(id)} aria-labelledby={tabId(id)} tabIndex={0}
          hidden={id !== tab} className="tabpanel">
          {isKind(id) ? (
            <Findings kind={id} findings={report.findings[id]} />
          ) : (
            <FinalReport report={report} />
          )}
        </div>
      ))}
    </div>
  )
}

// « Final report »: the summary of the agents. On an error, the answer is the error itself,
// already shown above: no summary then.
function FinalReport({ report }: { report: Report }) {
  const { t } = useT()
  if (report.error) return <p className="section__empty">{t.report.noSynthesis}</p>
  return (
    <div className="synthesis">
      <PrintButton report={report} />
      <h2 className="section-title">{t.results.synthesis}</h2>
      {/* English only: the summary below is written by the agents, in French */}
      {t.app.contentNotice && <p className="muted small">{t.app.contentNotice}</p>}
      <Answer text={report.synthesis} />
    </div>
  )
}
