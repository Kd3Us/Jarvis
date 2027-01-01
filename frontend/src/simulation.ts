// « Et si… ? » (UX-09): what the panel sends to POST /api/simulate and what it gets back. The server computes
// (backend/services/simulation.py): nothing here is a margin. Pure module (tests/unit/simulation.test.ts).

import { DICTIONARIES } from './i18n/dictionary.ts'
import type { Lang } from './i18n/dictionary.ts'
import type { IndicatorId } from './i18n/indicators.ts'
import { numberText } from './report/format.ts'

export const LEVERS = ['selling_price_pct', 'volume_pct', 'purchase_cost_pct', 'other_costs_pct'] as const
export type Lever = (typeof LEVERS)[number]
export type Levers = Record<Lever, number>
export type AmountId = 'revenue' | 'cost_of_goods_sold' | 'gross_profit' | 'other_costs' | 'operating_income'

interface Value { number: number; unit: string }

export interface SimulationResult {
  simulated: true
  levers: Levers
  unavailable_levers: Lever[]
  currency: string | null
  amounts: { id: AmountId; real: number; simulated: number }[]
  indicators: { indicator_id: IndicatorId; real: Value; simulated: Value }[]
}

export const MAX_CHANGE = 30   // the server accepts 50: over 30 %, the assumptions would no longer mean much
export const NO_CHANGE: Levers = { selling_price_pct: 0, volume_pct: 0, purchase_cost_pct: 0, other_costs_pct: 0 }

export const changed = (levers: Levers): boolean => LEVERS.some((lever) => levers[lever] !== 0)

const signed = (value: number, lang: Lang): string =>
  numberText(value, DICTIONARIES[lang].locale, { signDisplay: 'exceptZero' })

export const signedPercent = (value: number, lang: Lang): string => DICTIONARIES[lang].report.units.percent(signed(value, lang))

// « +2,33 points »; null when both margins are the same
export function gapInPoints(real: number, simulated: number, lang: Lang): string | null {
  const gap = Math.round((simulated - real) * 100) / 100
  return gap === 0 ? null : DICTIONARIES[lang].simulation.points(signed(gap, lang), Math.abs(gap))
}
