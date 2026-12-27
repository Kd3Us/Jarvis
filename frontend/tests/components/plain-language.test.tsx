// UX-10: plain language and glossary on the screen.
// - Card of a finding on a registry indicator, in this order: the figure, the plain label
//   (.finding__label), the explanation (.finding__explanation), the sentence of the analysis
//   (.finding__text), then the UX-03 panel. Label and explanation are interface texts, in the
//   current language, with no button: they add no Tab stop.
// - The `detail` of the indicator is in the panel only.
// - A glossary term found in a text from the backend (sentence, assumptions, detail, limits,
//   summary) is a <button class="glossary-term" aria-expanded aria-controls> whose text is the
//   term alone. Click, tap, Enter or Space shows its definition right after; a second activation or
//   Escape hides it and keeps the focus on the term. Closed, the definition is not in the page.
// Written before the implementation (D13).

import { render, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import type { ReactNode } from 'react'
import { describe, expect, test } from 'vitest'
import { Answer } from '../../src/components/Answer.tsx'
import { Limits } from '../../src/components/Limits.tsx'
import { DICTIONARIES } from '../../src/i18n/dictionary.ts'
import type { Lang } from '../../src/i18n/dictionary.ts'
import { LanguageProvider } from '../../src/i18n/LanguageProvider.tsx'
import { card, fixture, norm, open, panelOf, show, summaryOf, v1Finding, v1Result } from './helpers.tsx'

const RECEIVABLES = 'efficiency.receivables_days'
const F5_TEXT = 'Les créances clients représentent 79 jours'

interface Texts {
  label: string
  explanation: string
  detail: string
}

function texts(lang: Lang, indicatorId: string): Texts {
  return (DICTIONARIES[lang].indicators as Record<string, Texts>)[indicatorId]
}

function definitionOf(lang: Lang, term: string): { term: string; definition: string } {
  return (DICTIONARIES[lang].glossary.terms as Record<string, { term: string; definition: string }>)[term]
}

// The card without its panel: what is seen before any click
function cardOutsidePanel(item: HTMLElement): HTMLElement {
  const copy = item.cloneNode(true) as HTMLElement
  copy.querySelector('details')?.remove()
  return copy
}

function glossaryButton(root: HTMLElement, text: string): HTMLButtonElement {
  const found = Array.from(root.querySelectorAll('button.glossary-term'))
    .find((button) => norm(button.textContent) === text)
  if (!found) throw new Error(`aucun terme de glossaire « ${text} »`)
  return found as HTMLButtonElement
}

function renderInProvider(node: ReactNode, lang: Lang = 'fr') {
  window.localStorage.setItem('echo.lang', lang)
  const user = userEvent.setup()
  return { user, ...render(<LanguageProvider>{node}</LanguageProvider>) }
}

// --- the card ------------------------------------------------------------------------------------

describe('card of a registry indicator: the essential first', () => {
  test('figure, label, explanation, sentence, panel: in this order', () => {
    const { container } = show(fixture(), 'bad')
    const item = card(container, F5_TEXT)
    const parts = ['.finding__figure', '.finding__label', '.finding__explanation', '.finding__text', 'details']
      .map((selector) => {
        const element = item.querySelector(selector)
        if (!element) throw new Error(`${selector} absent de la carte`)
        return element
      })
    for (let i = 1; i < parts.length; i++) {
      expect(parts[i - 1].compareDocumentPosition(parts[i]) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy()
    }
  })

  test('the label and the explanation of the dictionary, in French', () => {
    const { container } = show(fixture(), 'bad')
    const item = card(container, F5_TEXT)
    const { label, explanation } = texts('fr', RECEIVABLES)
    expect(norm(item.querySelector('.finding__label')?.textContent)).toBe(norm(label))
    expect(norm(item.querySelector('.finding__explanation')?.textContent)).toBe(norm(explanation))
  })

  test('in English: English label and explanation, the sentence of the analysis stays French', () => {
    const { container } = show(fixture(), 'bad', 'en')
    const item = card(container, F5_TEXT)
    const { label, explanation } = texts('en', RECEIVABLES)
    const labelElement = item.querySelector('.finding__label') as HTMLElement
    expect(norm(labelElement.textContent)).toBe(norm(label))
    expect(norm(item.querySelector('.finding__explanation')?.textContent)).toBe(norm(explanation))
    expect(labelElement.closest('[lang="fr"]')).toBeNull()
    expect(item.querySelector('.finding__text [lang="fr"]')).not.toBeNull()
  })

  test('label and explanation hold no button and no Tab stop', () => {
    const { container } = show(fixture(), 'bad')
    const item = card(container, F5_TEXT)
    for (const selector of ['.finding__label', '.finding__explanation']) {
      expect(item.querySelector(selector)?.querySelector('button, a, [tabindex]')).toBeNull()
    }
  })

  test('the detail is in the panel only', async () => {
    const { container, user } = show(fixture(), 'bad')
    const item = card(container, F5_TEXT)
    const { detail } = texts('fr', RECEIVABLES)
    expect(norm(cardOutsidePanel(item).textContent)).not.toContain(norm(detail))
    const panel = await open(user, item)
    expect(norm(panel.textContent)).toContain(norm(detail))
  })

  test('no label for an id outside the registry, nor for a finding without indicator', () => {
    const { container } = show(fixture(), 'bad')
    // F1: a CTR-01 line; F6: a benchmark gap; F8: no indicator
    for (const fragment of ['Les disponibilités', 'que la médiane du secteur', 'Le client principal demande']) {
      const item = card(container, fragment)
      expect(item.querySelector('.finding__label')).toBeNull()
      expect(item.querySelector('.finding__explanation')).toBeNull()
    }
  })

  test('v1 with indicator_id: the label shows; v1 without: the card is as before', () => {
    const result = v1Result([{ type: 'mauvais', title: 'Mauvais', findings: [
      { ...v1Finding('Liquidité générale à 0,98.', { chiffre: '0,98' }), indicator_id: 'liquidity.current_ratio' },
      v1Finding('La trésorerie baisse.'),
    ] }])
    const { container } = show(result, 'bad')
    const withId = card(container, 'Liquidité générale')
    expect(norm(withId.querySelector('.finding__label')?.textContent)).toBe(norm(texts('fr', 'liquidity.current_ratio').label))
    expect(card(container, 'La trésorerie baisse').querySelector('.finding__label')).toBeNull()
  })
})

// --- the glossary --------------------------------------------------------------------------------

describe('glossary term in the sentence of a finding', () => {
  test('the term is a button with the term alone as text, closed at first', () => {
    const { container } = show(fixture(), 'bad')
    const button = glossaryButton(card(container, F5_TEXT), 'créances clients')
    expect(button.getAttribute('type')).toBe('button')
    expect(button.getAttribute('aria-expanded')).toBe('false')
    expect(norm(button.textContent)).toBe('créances clients')
  })

  test('a click (or a tap) shows the definition, a second one hides it', async () => {
    const { container, user } = show(fixture(), 'bad')
    const item = card(container, F5_TEXT)
    const button = glossaryButton(item, 'créances clients')
    const { definition } = definitionOf('fr', 'receivables')
    expect(norm(item.textContent)).not.toContain(norm(definition))

    await user.click(button)
    expect(button.getAttribute('aria-expanded')).toBe('true')
    const shown = document.getElementById(button.getAttribute('aria-controls') ?? '')
    expect(shown).not.toBeNull()
    expect(norm(shown?.textContent)).toContain(norm(definition))

    await user.click(button)
    expect(button.getAttribute('aria-expanded')).toBe('false')
    expect(norm(item.textContent)).not.toContain(norm(definition))
  })

  test('keyboard: Enter opens, Space closes, the focus stays on the term', async () => {
    const { container, user } = show(fixture(), 'bad')
    const button = glossaryButton(card(container, F5_TEXT), 'créances clients')
    button.focus()
    await user.keyboard('{Enter}')
    expect(button.getAttribute('aria-expanded')).toBe('true')
    await user.keyboard(' ')
    expect(button.getAttribute('aria-expanded')).toBe('false')
    expect(document.activeElement).toBe(button)
  })

  test('Escape hides the definition and keeps the focus on the term', async () => {
    const { container, user } = show(fixture(), 'bad')
    const item = card(container, F5_TEXT)
    const button = glossaryButton(item, 'créances clients')
    await user.click(button)
    await user.keyboard('{Escape}')
    expect(button.getAttribute('aria-expanded')).toBe('false')
    expect(norm(item.textContent)).not.toContain(norm(definitionOf('fr', 'receivables').definition))
    expect(document.activeElement).toBe(button)
  })

  test('opening a term does not open the panel of the card', async () => {
    const { container, user } = show(fixture(), 'bad')
    const item = card(container, F5_TEXT)
    await user.click(glossaryButton(item, 'créances clients'))
    expect(panelOf(item).open).toBe(false)
  })

  test('in English: the definition is in English, the term stays as written', async () => {
    const { container, user } = show(fixture(), 'bad', 'en')
    const button = glossaryButton(card(container, F5_TEXT), 'créances clients')
    await user.click(button)
    const shown = document.getElementById(button.getAttribute('aria-controls') ?? '') as HTMLElement
    const { term, definition } = definitionOf('en', 'receivables')
    expect(norm(shown.textContent)).toContain(norm(term))
    expect(norm(shown.textContent)).toContain(norm(definition))
    expect(shown.closest('[lang]')?.getAttribute('lang')).toBe('en')
  })

  test('N-1 and N are terms too', () => {
    const { container } = show(fixture(), 'good')
    const item = card(container, 'Le chiffre d\'affaires progresse')
    glossaryButton(item, 'N-1')
    glossaryButton(item, 'N')
  })
})

describe('glossary terms in the panel', () => {
  test('in the assumptions and in the detail of the indicator', async () => {
    const { container, user } = show(fixture(), 'bad')
    const panel = await open(user, card(container, F5_TEXT))
    const assumptions = within(panel).getByRole('list', { name: DICTIONARIES.fr.detail.assumptions })
    glossaryButton(assumptions, 'TTC')
    const { detail } = texts('fr', RECEIVABLES)
    const detailBlock = Array.from(panel.querySelectorAll('p, li, div'))
      .find((element) => norm(element.textContent) === norm(detail)) as HTMLElement | undefined
    expect(detailBlock).toBeDefined()
    expect(detailBlock?.querySelector('button.glossary-term')).not.toBeNull()
  })

  test('the panel label stays a native <summary> without any button', () => {
    const { container } = show(fixture(), 'bad')
    expect(summaryOf(card(container, F5_TEXT)).querySelector('button')).toBeNull()
  })
})

describe('glossary terms in the limits and in the summary', () => {
  test('a limit', async () => {
    const { container, user } = renderInProvider(
      <Limits limits={['Ratios sectoriels de l\'exercice 2021 (le plus récent retenu dans la source).']} />)
    const button = glossaryButton(container, 'exercice')
    await user.click(button)
    expect(button.getAttribute('aria-expanded')).toBe('true')
  })

  test('a paragraph and a list item of the summary, not a title', () => {
    const { container } = renderInProvider(
      <Answer text={'## Ce qui va bien\n\nLe chiffre d\'affaires progresse.\n\n## Quoi faire\n\n- Relancer les créances clients.'} />)
    glossaryButton(container, 'chiffre d\'affaires')
    glossaryButton(container, 'créances clients')
    for (const title of Array.from(container.querySelectorAll('h3'))) {
      expect(title.querySelector('button')).toBeNull()
    }
  })
})
