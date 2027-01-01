// Server-sent events read from pieces of text (UX-08). EventSource cannot send a question (GET only), so the body
// of the POST is read by hand: events end with an empty line, a line that starts with « : » is a comment.

// « 7 200 » can still become « 7 200 000 € »: while the text arrives, a figure is shown once what follows it is there
export function withoutOpenFigure(text: string): string {
  return text.replace(/[-+]?\d[\d\s.,]*$/, '')
}

export interface ServerEvent {
  name: string
  data: string
}

export function eventReader(onEvent: (event: ServerEvent) => void): (piece: string) => void {
  let held = ''
  return (piece) => {
    held += piece
    for (let end = /\r?\n\r?\n/.exec(held); end; end = /\r?\n\r?\n/.exec(held)) {
      const lines = held.slice(0, end.index).split(/\r?\n/)
      held = held.slice(end.index + end[0].length)
      const valueOf = (field: string) =>
        lines.filter((line) => line.startsWith(`${field}:`)).map((line) => line.slice(field.length + 1).replace(/^ /, ''))
      const data = valueOf('data')
      if (data.length > 0) onEvent({ name: valueOf('event')[0] ?? 'message', data: data.join('\n') })
    }
  }
}
