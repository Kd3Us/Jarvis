import type { Dictionary } from './i18n/dictionary'
import type { FindingType } from './types'

// Always shown next to the sign: the state never relies on color alone.
export function signLabel(t: Dictionary, type: FindingType): string {
  return t.labels.sign[type]
}

// The three sections of the results, named like the three parts of the synthesis.
export function sectionTitle(t: Dictionary, type: FindingType): string {
  return t.labels.section[type]
}
