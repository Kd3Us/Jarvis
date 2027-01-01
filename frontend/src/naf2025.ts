// BEN-06: a code of the NAF 2025 and what it is in the NAF rév. 2 of the sector ratios. The server has the table of the
// Insee (backend/services/activity_codes.py); the screen only recognises the code and shows the answer.
//
// The activity that the user picks among several is kept with the code it was picked for, « 47.24Y>47.81Z », in the state
// and in X-Echo-Naf: the report names both. The « Code NAF » field only shows the second one, which is compared.

import { cleanNafCode } from './company.ts'

export interface Activity {
  code: string
  label: string   // French, as the Insee writes it
}

export interface NafConversion {
  code: string
  label: string
  equivalents: Activity[]         // empty: the Insee gives none
  compared_class: string | null   // « 46.39 » when they are all in this class: nothing to choose
}

export const PICK_MARK = '>'
// No letter is used by both versions: checked on the whole table by jarvis_tests/test_activity_codes.py
const LETTER_OF_2025 = /[GHJKLY]$/

// « 46.39y » or « 46.39Y>46.39B » -> « 46.39Y »; an incomplete code, or one of the NAF rév. 2 -> null
export function naf2025Code(raw: string): string | null {
  const code = cleanNafCode(raw.split(PICK_MARK)[0])
  return code && LETTER_OF_2025.test(code) ? code : null
}

export const pick = (code2025: string, code: string): string => code2025 + PICK_MARK + code

export const pickedCode = (raw: string): string | null => raw.includes(PICK_MARK) ? shownNaf(raw) : null

export const shownNaf = (raw: string): string => raw.slice(raw.indexOf(PICK_MARK) + 1)
