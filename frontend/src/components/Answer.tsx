// The final answer of the orchestrator, shown as plain text.
// Only our own structure is read: « ## » titles and « - » list items.
// Nothing becomes a link, an image or HTML: React renders every string as text.
// UX-10: the technical terms of a paragraph or a list item open the glossary (not the titles).

import { useT } from '../i18n/useT'
import { GlossaryText } from './Glossary'

type Block =
  | { kind: 'title'; text: string }
  | { kind: 'list'; items: string[] }
  | { kind: 'paragraph'; text: string }

function parse(answer: string): Block[] {
  const blocks: Block[] = []
  for (const raw of answer.split(/\r?\n/)) {
    const line = raw.trimEnd()
    const last = blocks[blocks.length - 1]
    if (line.startsWith('## ')) {
      blocks.push({ kind: 'title', text: line.slice(3) })
    } else if (/^[-*] /.test(line)) {
      if (last?.kind === 'list') last.items.push(line.slice(2))
      else blocks.push({ kind: 'list', items: [line.slice(2)] })
    } else if (line.trim()) {
      blocks.push({ kind: 'paragraph', text: line })
    }
  }
  return blocks
}

// The text comes from the backend (agents, fixed « Limites » sentences), in French: lang="fr".
// `plain`: without the glossary, for the paper (UX-11)
export function Answer({ text, plain = false }: { text: string; plain?: boolean }) {
  const { t } = useT()
  const words = (part: string) => (plain ? part : <GlossaryText text={part} />)
  const blocks = parse(text)
  if (blocks.length === 0) return <p className="muted">{t.answer.empty}</p>
  return (
    <div className="answer" lang="fr">
      {blocks.map((block, i) => {
        if (block.kind === 'title') return <h3 key={i}>{block.text}</h3>
        if (block.kind === 'list')
          return (
            <ul key={i}>
              {block.items.map((item, j) => (
                <li key={j}>{words(item)}</li>
              ))}
            </ul>
          )
        return <p key={i}>{words(block.text)}</p>
      })}
    </div>
  )
}
