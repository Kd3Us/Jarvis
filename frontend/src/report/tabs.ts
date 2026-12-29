// The five tabs of the report (UX-01, UX-02) and their keyboard moves: WAI-ARIA Tabs pattern, automatic
// activation, horizontal list. Pure module (tests/unit/tabs.test.ts).

import type { ReportKind } from './model.ts'

export type TabId = ReportKind | 'dashboard' | 'report'

// What needs attention first, then what is good, what to do, the figures at a glance, and the final report
export const TAB_ORDER: TabId[] = ['bad', 'good', 'action', 'dashboard', 'report']

// A tab of findings, else the dashboard or the final report
export const isKind = (tab: TabId): tab is ReportKind => tab !== 'dashboard' && tab !== 'report'

export const DEFAULT_TAB: TabId = 'bad'

// The tab a key moves to, or null when the key does not move (Tab leaves the list)
export function nextTab(current: TabId, key: string): TabId | null {
  const index = TAB_ORDER.indexOf(current)
  const last = TAB_ORDER.length - 1
  if (key === 'ArrowRight') return TAB_ORDER[index === last ? 0 : index + 1]
  if (key === 'ArrowLeft') return TAB_ORDER[index === 0 ? last : index - 1]
  if (key === 'Home') return TAB_ORDER[0]
  if (key === 'End') return TAB_ORDER[last]
  return null
}

export const tabId = (tab: TabId) => `report-tab-${tab}`
export const panelId = (tab: TabId) => `report-panel-${tab}`
// The card of a finding, to go to it from the dashboard
export const findingId = (id: string) => `finding-${id}`
