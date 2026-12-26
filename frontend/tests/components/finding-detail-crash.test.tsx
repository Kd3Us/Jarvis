// UX-03: whatever KaTeX does with a formula (a ParseError or any other exception), the screen
// keeps working: the panel says the formula cannot be read, the inputs and the other cards stay.
// KaTeX is replaced here by a module that always throws something else than a ParseError.

import { waitFor, within } from '@testing-library/react'
import { describe, expect, test, vi } from 'vitest'
import { card, fixture, norm, open, show } from './helpers.tsx'

vi.mock('katex', () => {
  const boom = () => {
    throw new TypeError('KaTeX interne : panne simulée')
  }
  return { default: { render: boom, renderToString: boom }, render: boom, renderToString: boom }
})

describe('KaTeX throws an unexpected error', () => {
  test('the panel shows the message, the inputs and the rest of the tab stay', async () => {
    const { container, user } = show(fixture(), 'bad')
    const item = card(container, 'Les créances clients représentent 79 jours')
    const panel = await open(user, item)
    await waitFor(() => expect(within(panel).getByText(/Formule illisible/)).toBeTruthy())
    expect(within(panel).getByRole('table', { name: 'Données utilisées' })).toBeTruthy()
    // The other cards of the tab are still there
    expect(norm(card(container, 'Les disponibilités').textContent)).toContain('12 000')
    expect(norm(card(container, 'de plus que la médiane du secteur').textContent)).toContain('20')
  })
})
