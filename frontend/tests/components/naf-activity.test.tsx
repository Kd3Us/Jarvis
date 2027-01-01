// BEN-02: under the « Code NAF » field, the label of the code (a typing mistake is seen at once) and the close activities,
// each one with its reason. Written before the implementation (D13).

import { render, screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { useState } from 'react'
import { beforeEach, describe, expect, test, vi } from 'vitest'
import { CompanyFields } from '../../src/components/CompanyFields.tsx'
import { DICTIONARIES } from '../../src/i18n/dictionary.ts'
import type { Lang } from '../../src/i18n/dictionary.ts'
import { LanguageProvider } from '../../src/i18n/LanguageProvider.tsx'
import type { NafProfile } from '../../src/naf.ts'
import { norm } from './helpers.tsx'

const t = DICTIONARIES.fr
const LABEL = 'Commerce de gros (commerce interentreprises) alimentaire non spécialisé'
const PROFILE: NafProfile = {
  code: '46.39B', label: LABEL, compared_class: '46.39',
  close: [
    { code: '46.39A', label: 'Commerce de gros de produits surgelés', level: 'class', reason: 'Même classe 46.39 : Commerce de gros non spécialisé.' },
    { code: '46.38B', label: 'Commerce de gros alimentaire spécialisé divers', level: 'group', reason: 'Même groupe 46.3 : Commerce de gros. Mot commun : alimentaire.' },
  ],
}

let asked: string[]
let reply: (code: string) => Response | Promise<Response>
const json = (body: unknown, status = 200) => new Response(JSON.stringify(body), { status, headers: { 'Content-Type': 'application/json' } })
const refusal = (status: number, code: string, message: string) => json({ error: { code, message } }, status)

beforeEach(() => {
  asked = []
  reply = (code) => json({ ...PROFILE, code })
  vi.spyOn(globalThis, 'fetch').mockImplementation(async (input) => {
    const url = new URL(String(input), 'http://localhost')
    expect(url.pathname).toBe('/api/naf')
    asked.push(url.searchParams.get('code') ?? '')
    return reply(asked[asked.length - 1])
  })
})

function Form() {
  const [naf, setNaf] = useState('')
  return <CompanyFields siren="" naf={naf} disabled={false} onSiren={() => {}} onNaf={setNaf} />
}

function show(lang: Lang = 'fr') {
  window.localStorage.setItem('echo.lang', lang)
  const { container } = render(<LanguageProvider><Form /></LanguageProvider>)
  const field = screen.getByLabelText<HTMLInputElement>(DICTIONARIES[lang].company.nafLabel)
  return { user: userEvent.setup(), field, container }
}

describe('the activity of the typed code', () => {
  test('nothing is asked before the code is complete', async () => {
    const { user, field } = show()
    await user.type(field, '46.39')
    expect(asked).toEqual([])
    await user.type(field, 'b')      // typed in lower case
    expect(await screen.findByText(LABEL, { exact: false })).toBeTruthy()
    expect(asked).toEqual(['46.39B'])
  })

  test('a code of the NAF 2025 is not called wrong: these labels are those of the NAF rév. 2 (BEN-06 converts it)', async () => {
    const { user, field } = show()
    for (const letter of 'ghjkly') {
      await user.clear(field)
      await user.type(field, `46.39${letter}`)
    }
    expect(asked).toEqual([])
    expect(document.querySelector('.company__message, .company__activity')).toBeNull()
    await user.clear(field)
    await user.type(field, '46.39B')
    expect(await screen.findByText(LABEL, { exact: false })).toBeTruthy()
  })

  test('a letter of no version of the NAF is a typing mistake, and it is said', async () => {
    reply = () => refusal(404, 'naf_not_found', 'Le code 46.39M n’existe pas dans la nomenclature NAF rév. 2.')
    const { user, field } = show()
    await user.type(field, '46.39M')
    expect(await screen.findByText('Le code 46.39M n’existe pas dans la nomenclature NAF rév. 2.')).toBeTruthy()
  })

  test('its label, then the close activities behind one click, each one with its reason', async () => {
    const { user, field } = show()
    await user.type(field, '46.39B')
    const text = await screen.findByText(LABEL, { exact: false })
    expect(text.closest('[lang="fr"]')).not.toBeNull()
    await user.click(screen.getByText(t.company.close(2)))
    const items = within(screen.getByRole('list', { name: t.company.close(2) })).getAllByRole('listitem')
    expect(items.map((item) => norm(item.textContent))).toEqual([
      '46.39A — Commerce de gros de produits surgelés Même classe 46.39 : Commerce de gros non spécialisé.',
      '46.38B — Commerce de gros alimentaire spécialisé divers Même groupe 46.3 : Commerce de gros. Mot commun : alimentaire.',
    ])
    expect(norm(document.body.textContent)).toContain(norm(t.company.compared('46.39')))      // what is really compared
  })

  test('an activity without a close one: it is said', async () => {
    reply = () => json({ code: '75.00Z', label: 'Activités vétérinaires', compared_class: '75.00', close: [] })
    const { user, field } = show()
    await user.type(field, '75.00Z')
    await screen.findByText('Activités vétérinaires', { exact: false })
    expect(norm(document.body.textContent)).toContain(norm(t.company.noClose))
    expect(screen.queryByRole('list')).toBeNull()
  })

  test('a code that does not exist: the reason of the server, in French', async () => {
    reply = () => refusal(404, 'naf_not_found', 'Le code 46.99Z n’existe pas dans la nomenclature NAF rév. 2.')
    const { user, field } = show('en')
    await user.type(field, '46.99Z')
    const message = await screen.findByText('Le code 46.99Z n’existe pas dans la nomenclature NAF rév. 2.')
    expect(message.getAttribute('lang')).toBe('fr')
  })

  test('a failure that is not about the code is not shown under the field', async () => {
    reply = () => refusal(500, 'internal_error', 'Une erreur inattendue est survenue. Rechargez la page ; rien n’a été relancé.')
    const { user, field, container } = show()
    await user.type(field, '46.39B')
    await waitFor(() => expect(asked).toHaveLength(1))
    await new Promise((resolve) => setTimeout(resolve, 50))
    expect(container.querySelector('.company__message')).toBeNull()
  })

  test('the class is compared as a whole: nothing says that an activity of the same class is left out', () => {
    for (const lang of ['fr', 'en'] as const) {
      expect(DICTIONARIES[lang].company.compared('46.39')).toMatch(/toute la classe 46\.39|whole class 46\.39/)
    }
  })

  test('the code changes: the label of the old one goes away, and a late answer does not bring it back', async () => {
    let late = () => {}
    reply = (code) => code === '46.39B'
      ? new Promise((resolve) => { late = () => resolve(json(PROFILE)) })
      : json({ ...PROFILE, code, label: 'Restauration traditionnelle' })
    const { user, field } = show()
    await user.type(field, '46.39B')
    await user.clear(field)
    await user.type(field, '56.10A')
    await screen.findByText('Restauration traditionnelle', { exact: false })
    late()
    await new Promise((resolve) => setTimeout(resolve, 50))
    expect(asked).toEqual(['46.39B', '56.10A'])
    expect(screen.queryByText(LABEL, { exact: false })).toBeNull()
    expect(screen.getByText('Restauration traditionnelle', { exact: false })).toBeTruthy()
    await user.clear(field)
    expect(screen.queryByText('Restauration traditionnelle', { exact: false })).toBeNull()
  })

  test('the API is stopped: no message, the field still works', async () => {
    reply = () => { throw new TypeError('Failed to fetch') }
    const { user, field, container } = show()
    await user.type(field, '46.39B')
    await waitFor(() => expect(asked).toHaveLength(1))
    expect(field.value).toBe('46.39B')
    expect(container.querySelector('.company__activity')).toBeNull()
  })
})
