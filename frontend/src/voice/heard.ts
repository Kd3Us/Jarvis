// What the microphone hears without being a question (VOI-06): Echo itself in the loudspeakers, « stop », and the sentences that
// the dictation model is known to write when nobody speaks.

// The words alone, as they are said, without case, accents nor punctuation: « L’an dernier, 20 % » -> l, an, dernier, 20, pour, cent
const wordsOf = (text: string): string[] =>
  text.replace(/%/g, ' pour cent ').replace(/€/g, ' euros ').normalize('NFD').replace(/\p{M}/gu, '').toLowerCase()
    .match(/[\p{L}\p{N}]+/gu) ?? []

// How many words to add, remove or change to make `words` a piece of `spoken` (edit distance; the piece starts and ends anywhere)
function mistakes(words: string[], spoken: string[]): number {
  let row = new Array<number>(spoken.length + 1).fill(0)
  words.forEach((word, i) => {
    const next = [i + 1]
    spoken.forEach((other, j) => next.push(Math.min(row[j] + (word === other ? 0 : 1), row[j + 1] + 1, next[j] + 1)))
    row = next
  })
  return Math.min(...row)
}

// Echo comes back as a piece of what it said, with a few mistakes of the dictation. A question made of the same words is not:
// it has other ones, or a question mark
const MISTAKES = 0.25
const ASKING = new Set(['pourquoi', 'comment', 'combien', 'quel', 'quelle', 'quels', 'quelles', 'qui', 'que', 'quoi', 'quand'])

export function isOwnVoice(heard: string, said: string): boolean {
  const [words, spoken] = [wordsOf(heard), wordsOf(said)]
  if (heard.includes('?') && !said.includes('?')) return false
  if (ASKING.has(words[0]) && !spoken.includes(words[0])) return false
  return mistakes(words, spoken) < words.length * MISTAKES
}

// The user wants silence, not an answer: « stop », « ok, attends », « stop, merci ». A few words of Echo can be heard before
const STOP = 'stop|attends?|attendez|arretez?(?: de parler)?|arrete toi|tais toi|taisez vous|chut|silence|une seconde|un instant'
const AROUND = 'ok|oui|non|bon|merci|echo|s il (?:te|vous) plait'
const ONLY_STOP = new RegExp(`(?: (?:${STOP}|${AROUND}))+$`)

export function isStop(heard: string, said: string): boolean {
  if (mistakes(wordsOf(heard), wordsOf(said)) === 0) return false   // « votre banque attend »: one of its own words
  const words = ` ${wordsOf(heard).join(' ')}`
  const asked = ONLY_STOP.exec(words)?.[0] ?? ''
  const before = words.slice(0, words.length - asked.length)
  return new RegExp(` (?:${STOP})(?: |$)`).test(asked) && (before === '' || isOwnVoice(before, said))
}

// Whisper learned from subtitles, and writes these on a silence or a noise
// (https://github.com/openai/whisper/discussions/928, read on 2026-12-29)
const INVENTED = new RegExp(`^(?:${[
  'sous titr.*', '.*\\b(?:amara org|soustitreur com)\\b.*', 'merci d avoir regarde(?: (?:cette|la) video)?',
  'j espere que vous avez apprecie la video', 'je vous remercie de vous abonner', 'thanks for watching',
].join('|')})?$`)

// Also true for a text without any word
export const isInvented = (heard: string): boolean => INVENTED.test(wordsOf(heard).join(' '))
