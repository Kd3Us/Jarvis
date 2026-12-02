// Display helpers. Nothing here writes a sentence about the data: only counts and labels.

import type { FindingGroup, FindingType } from './types'

// « aucun point fort », « 1 point fort », « 2 points forts »
interface Noun {
  none: string
  one: string
  many: string
}

const NOUNS: Record<FindingType, Noun> = {
  mauvais: { none: 'aucun point de vigilance', one: 'point de vigilance', many: 'points de vigilance' },
  bon: { none: 'aucun point fort', one: 'point fort', many: 'points forts' },
  action: { none: 'aucune action proposée', one: 'action proposée', many: 'actions proposées' },
}

export function countOf(type: FindingType, count: number): string {
  const noun = NOUNS[type]
  if (count === 0) return noun.none
  return `${count} ${count === 1 ? noun.one : noun.many}`
}

export function plural(count: number, one: string, many: string): string {
  return `${count} ${count > 1 ? many : one}`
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

// « 3 points de vigilance, 2 points forts et 2 actions proposées. »
export function headline(groups: FindingGroup[]): string {
  const parts = READING_ORDER.map((type) =>
    countOf(type, groups.find((g) => g.type === type)?.findings.length ?? 0),
  )
  const text = `${parts.slice(0, -1).join(', ')} et ${parts[parts.length - 1]}.`
  return text[0].toUpperCase() + text.slice(1)
}

// Tool arguments arrive as JSON text, possibly cut with « … ». Shown as « key : value » pairs.
export type Argument = { key: string; value: string }

function valueText(value: unknown): string {
  if (typeof value === 'string') return value
  if (value === null || value === undefined) return 'vide'
  if (typeof value === 'number' || typeof value === 'boolean') return String(value)
  return JSON.stringify(value)
}

export function argumentsOf(text: string): Argument[] | string {
  try {
    const parsed: unknown = JSON.parse(text)
    if (parsed && typeof parsed === 'object' && !Array.isArray(parsed)) {
      return Object.entries(parsed as Record<string, unknown>).map(([key, value]) => ({
        key,
        value: valueText(value),
      }))
    }
  } catch {
    // Cut by the server (« … » at the end): shown as it is, without the JSON punctuation
  }
  return text.replace(/^\{|\}$/g, '').replace(/"/g, '').replace(/:/g, ' : ')
}

export function argumentsLine(text: string): string {
  const args = argumentsOf(text)
  if (typeof args === 'string') return args
  if (args.length === 0) return 'aucun paramètre'
  return args.map((a) => `${a.key} : ${a.value}`).join(' ; ')
}
