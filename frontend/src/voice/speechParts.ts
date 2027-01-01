// Read aloud (VOI-05), pure part: an answer cut into parts for POST /api/voice/speak, and what each failure means.
// The server cleans the text (Markdown, figures, symbols): the parts are the text of the answer, as it is.

import type { Dictionary } from '../i18n/dictionary.ts'

export type SpeechProblem = keyof Dictionary['readAloud']['problems']

export const MAX_SPEAK_CHARS = 5000   // limit of the route (docs/API_CONTRACT.md)
// A short first part: the sound starts early. The next ones are asked while the previous one speaks.
export const FIRST_PART_CHARS = 240
export const PART_CHARS = 900

const HAS_WORDS = /[\p{L}\p{N}]/u
// After the end of a sentence, not after « 2. » (item of a list), « p. 2 » or « M. Girard »
const AFTER_SENTENCE = /(?<=[.!?…])(?<!^\s*\d{1,3}\.)(?<!\bM\.)\s+(?![\p{Ll}\d])/u
const isTable = (line: string) => line.trimStart().startsWith('|')

// What is never cut when it fits in a part: a sentence, or a whole table (the server reads its headers with each row)
interface Unit {
  text: string
  startsLine: boolean
  limit: number
}

function units(text: string): Unit[] {
  const found: Unit[] = []
  let table = false
  for (const line of text.split(/\r?\n/)) {
    if (isTable(line) && table) found[found.length - 1].text += `\n${line}`
    else if (isTable(line)) found.push({ text: line, startsLine: true, limit: MAX_SPEAK_CHARS })
    else line.split(AFTER_SENTENCE).forEach((sentence, i) => {
      if (sentence) found.push({ text: sentence, startsLine: i === 0, limit: PART_CHARS })
    })
    table = isTable(line)
  }
  return found
}

// Longer than its limit: cut before a line or a word, else anywhere
function pieces({ text, limit }: Unit): string[] {
  const found: string[] = []
  let rest = text
  while (rest.length > limit) {
    const head = rest.slice(0, limit)
    const space = Math.max(head.lastIndexOf('\n'), head.lastIndexOf(' '))
    const cut = space > limit / 2 ? space : limit
    found.push(rest.slice(0, cut))
    rest = rest.slice(cut).trimStart()
  }
  return [...found, rest]
}

export function speechParts(text: string): string[] {
  const parts: string[] = []
  for (const unit of units(text)) {
    const joiner = unit.startsLine ? '\n' : ' '
    for (const piece of pieces(unit)) {
      const last = parts.length - 1
      const room = last === 0 ? FIRST_PART_CHARS : PART_CHARS
      if (last >= 0 && parts[last].length + 1 + piece.length <= room) parts[last] += joiner + piece
      else parts.push(piece)
    }
  }
  return parts.filter((part) => HAS_WORDS.test(part))
}

// VOI-06: the sentences of an answer that is still being written. The last one waits for the first letter of the next: the
// end of « voir p. » is not known before it. `whole`: the answer is complete, the last sentence too.
export function completeSentences(text: string, whole: boolean): string[] {
  const sentences = text.trimEnd().split(/\r?\n/).flatMap((line) => line.split(AFTER_SENTENCE))
  return (whole ? sentences : sentences.slice(0, -1)).map((sentence) => sentence.trim()).filter((s) => HAS_WORDS.test(s))
}

const BY_CODE: Record<string, SpeechProblem> = {
  not_implemented: 'notAvailable',
  setup_error: 'notAvailable',
  rate_limited: 'rateLimited',
  timeout: 'timeout',
  api_down: 'apiDown',
}

export function speechProblem(code: string): SpeechProblem {
  return Object.hasOwn(BY_CODE, code) ? BY_CODE[code] : 'failed'
}
