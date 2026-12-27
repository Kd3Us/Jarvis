// The four tabs of the report (UX-01) and their keyboard moves: WAI-ARIA Tabs pattern, automatic
// activation, horizontal list. Pure module (tests/unit/tabs.test.ts).

export type TabId = 'bad' | 'good' | 'action' | 'report'

// What needs attention first, then what is good, what to do, and the final report
export const TAB_ORDER: TabId[] = ['bad', 'good', 'action', 'report']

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
