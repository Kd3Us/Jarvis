import type { FindingType } from './types'

// Always shown next to the sign: the state never relies on color alone.
export const SIGN_LABEL: Record<FindingType, string> = {
  bon: 'Bon',
  mauvais: 'Mauvais',
  action: 'À faire',
}

// The three sections of the results, named like the three parts of the synthesis.
export const SECTION_TITLE: Record<FindingType, string> = {
  mauvais: 'Ce qui va mal',
  bon: 'Ce qui va bien',
  action: 'Quoi faire',
}
