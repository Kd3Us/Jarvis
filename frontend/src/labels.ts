import type { FindingType } from './types'

// Always shown next to the sign: the state never relies on color alone.
export const SIGN_LABEL: Record<FindingType, string> = {
  bon: 'Bon',
  mauvais: 'Mauvais',
  action: 'À faire',
}
