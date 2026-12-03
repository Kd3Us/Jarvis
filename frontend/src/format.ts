// Display helpers. Nothing here writes a sentence about the data: only counts and labels.

import type { Dictionary } from './i18n/dictionary'
import type { FindingGroup, FindingType } from './types'

// « no strengths », « 1 strength », « 2 strengths » (nouns of the dictionary)
export function countOf(type: FindingType, count: number, t: Dictionary): string {
  const noun = t.format.nouns[type]
  if (count === 0) return noun.none
  return `${count} ${count === 1 ? noun.one : noun.many}`
}

// French: 0 and 1 are singular; English: only 1
export function plural(t: Dictionary, count: number, one: string, many: string): string {
  return `${count} ${t.format.isPlural(count) ? many : one}`
}

// Reading order of the screen: what needs attention first, then what is good, then what to do
export const READING_ORDER: FindingType[] = ['mauvais', 'bon', 'action']

export function inReadingOrder(groups: FindingGroup[]): FindingGroup[] {
  return READING_ORDER.map((type) => groups.find((g) => g.type === type)).filter(
    (g): g is FindingGroup => g !== undefined,
  )
}

// Anchor of a section of findings (the summary of the band links to it)
export const sectionId = (type: FindingType) => `constats-${type}`

// « 3 points of concern, 2 strengths and 2 proposed actions. »
export function headline(groups: FindingGroup[], t: Dictionary): string {
  const parts = READING_ORDER.map((type) =>
    countOf(type, groups.find((g) => g.type === type)?.findings.length ?? 0, t),
  )
  const text = `${parts.slice(0, -1).join(', ')} ${t.format.and} ${parts[parts.length - 1]}.`
  return text[0].toUpperCase() + text.slice(1)
}

// Tool arguments arrive as JSON text, possibly cut with « … ». Shown as « key : value » pairs.
export type Argument = { key: string; value: string }

function valueText(value: unknown, t: Dictionary): string {
  if (typeof value === 'string') return value
  if (value === null || value === undefined) return t.format.empty
  if (typeof value === 'number' || typeof value === 'boolean') return String(value)
  return JSON.stringify(value)
}

export function argumentsOf(text: string, t: Dictionary): Argument[] | string {
  try {
    const parsed: unknown = JSON.parse(text)
    if (parsed && typeof parsed === 'object' && !Array.isArray(parsed)) {
      return Object.entries(parsed as Record<string, unknown>).map(([key, value]) => ({
        key,
        value: valueText(value, t),
      }))
    }
  } catch {
    // Cut by the server (« … » at the end): shown as it is, without the JSON punctuation
  }
  return text.replace(/^\{|\}$/g, '').replace(/"/g, '').replace(/:/g, ' : ')
}

// The arguments on one line, and whether they come from the server (French) or are our own text
export function argumentsLine(text: string, t: Dictionary): { text: string; fromServer: boolean } {
  const args = argumentsOf(text, t)
  if (typeof args === 'string') return { text: args, fromServer: true }
  if (args.length === 0) return { text: t.format.noParameters, fromServer: false }
  return { text: args.map((a) => `${a.key} : ${a.value}`).join(' ; '), fromServer: true }
}
