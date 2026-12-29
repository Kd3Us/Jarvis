// BEN-06: from January 2027 a company has a code of the NAF 2025. Under « Code NAF » the screen says what it is in the NAF
// rév. 2 of the sector ratios; with several activities, the user picks his own. Written before the implementation (D13).

import { render, screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { useEffect, useState } from 'react'
import { beforeEach, describe, expect, test, vi } from 'vitest'
import type { CompanyProfile } from '../../src/company.ts'
import { CompanyFields } from '../../src/components/CompanyFields.tsx'
import { DICTIONARIES } from '../../src/i18n/dictionary.ts'
import type { Lang } from '../../src/i18n/dictionary.ts'
import { LanguageProvider } from '../../src/i18n/LanguageProvider.tsx'
import type { NafConversion } from '../../src/naf2025.ts'

const t = DICTIONARIES.fr.company
const SIREN = '356000000'
const WHOLESALE: NafConversion = {
  code: '46.39Y', label: 'Commerce de gros non spécialisé de denrées', compared_class: '46.39',
  equivalents: [{ code: '46.39A', label: 'Commerce de gros de produits surgelés' }, { code: '46.39B', label: 'Commerce de gros alimentaire' }],
}
const BAKERY: NafConversion = {
  code: '47.24Y', label: 'Commerce de détail de pain', compared_class: null,
  equivalents: [{ code: '10.71B', label: 'Cuisson de produits de boulangerie' }, { code: '47.24Z', label: 'Pain en magasin spécialisé' },
    { code: '47.81Z', label: 'Pain sur les marchés' }],
}
const NONE: NafConversion = { code: '46.89Y', label: 'Autre commerce de gros', compared_class: null, equivalents: [] }
const PROFILE: CompanyProfile = {
  siren: SIREN, code_naf: '53.10Z', nomenclature: 'rév. 2', naf_transmis: true, conversion: null,
  forme_juridique: { code: '5710', libelle: 'SAS' }, effectif: { code: '12', libelle: '20 à 49', annee: '2024' },
  region: { code: '84', libelle: 'Auvergne-Rhône-Alpes' }, active: true, consulte_le: '2027-01-06',
}

let asked: string[]
let kept: string      // the state of the form: what is sent
let table: Record<string, NafConversion>
let company: CompanyProfile
const json = (body: unknown, status = 200) => new Response(JSON.stringify(body), { status, headers: { 'Content-Type': 'application/json' } })

beforeEach(() => {
  asked = []
  table = { '46.39Y': WHOLESALE, '47.24Y': BAKERY, '46.89Y': NONE }
  company = PROFILE
  vi.spyOn(globalThis, 'fetch').mockImplementation(async (input) => {
    const url = new URL(String(input), 'http://localhost')
    if (url.pathname === '/api/company') return json({ company })
    if (url.pathname !== '/api/naf-2025') return json({ error: { code: 'not_found', message: 'autre adresse' } }, 404)
    const code = url.searchParams.get('code') ?? ''
    asked.push(code)
    return table[code] ? json(table[code]) : json({ error: { code: 'naf_not_found', message: 'Ce code n’est pas dans la nomenclature NAF 2025.' } }, 404)
  })
})

function Form() {
  const [naf, setNaf] = useState('')
  const [siren, setSiren] = useState('')
  useEffect(() => { kept = naf }, [naf])
  return <CompanyFields siren={siren} naf={naf} disabled={false} onSiren={setSiren} onNaf={setNaf} />
}

function show(lang: Lang = 'fr') {
  window.localStorage.setItem('echo.lang', lang)
  render(<LanguageProvider><Form /></LanguageProvider>)
  const words = DICTIONARIES[lang].company
  const user = userEvent.setup()
  const field = screen.getByLabelText<HTMLInputElement>(words.nafLabel)
  const lookUp = async () => {
    await user.type(screen.getByLabelText(words.sirenLabel), SIREN)
    await user.click(screen.getByRole('button', { name: words.search }))
    await screen.findByText(words.legalForm)
  }
  return { user, field, lookUp }
}

const activities = () => screen.queryAllByRole<HTMLInputElement>('radio').map((radio) => [radio.closest('label')?.textContent, radio.checked])

describe('a typed code of the NAF 2025', () => {
  test('one class: the screen says what is compared, and asks nothing', async () => {
    const { user, field } = show()
    await user.type(field, '46.39')
    expect(asked).toEqual([])
    await user.type(field, 'y')      // typed in lower case
    expect((await screen.findByText(t.converted('46.39Y', '46.39'))).closest('[role="status"]')).not.toBeNull()
    expect(asked).toEqual(['46.39Y'])
    expect(activities()).toEqual([])
  })

  test('several activities: the user picks his own, and can change his mind', async () => {
    const { user, field } = show()
    await user.type(field, '47.24Y')
    expect((await screen.findByText(t.several('47.24Y', 3))).closest('[role="status"]')).not.toBeNull()
    const group = screen.getByRole('group', { name: t.yourActivity })
    expect(activities()).toEqual([
      ['10.71B Cuisson de produits de boulangerie', false], ['47.24Z Pain en magasin spécialisé', false], ['47.81Z Pain sur les marchés', false]])
    expect(within(group).getByText(t.noChoice)).toBeTruthy()

    await user.click(screen.getByRole('radio', { name: /47\.24Z/ }))
    expect([field.value, kept]).toEqual(['47.24Z', '47.24Y>47.24Z'])      // the report will name both
    expect(activities().map(([, checked]) => checked)).toEqual([false, true, false])      // the list stays: a change of mind
    expect(screen.queryByText(t.noChoice)).toBeNull()
    await user.keyboard('{ArrowDown}')
    expect([field.value, kept]).toEqual(['47.81Z', '47.24Y>47.81Z'])
    expect(asked).toEqual(['47.24Y'])
  })

  test('an old code typed instead has nothing to do with the new one any more', async () => {
    const { user, field } = show()
    await user.type(field, '46.39Y')
    await screen.findByText(t.converted('46.39Y', '46.39'))
    await user.clear(field)
    await user.type(field, '46.39B')
    expect(screen.queryByText(t.converted('46.39Y', '46.39'))).toBeNull()
    expect(kept).toBe('46.39B')
  })

  test('another code takes the list away', async () => {
    const { user, field } = show()
    await user.type(field, '47.24Y')
    await screen.findByRole('group', { name: t.yourActivity })
    await user.clear(field)
    expect(activities()).toEqual([])
    await user.type(field, '62.01Z')
    expect(activities()).toEqual([])
    expect(asked).toEqual(['47.24Y'])      // nothing is asked for a code of the NAF rév. 2
  })

  test('no equivalent: it is said', async () => {
    const { user, field } = show()
    await user.type(field, '46.89Y')
    expect(await screen.findByText(t.noEquivalent('46.89Y'))).toBeTruthy()
    expect(activities()).toEqual([])
  })

  test('a code that does not exist: the message of the server, in French', async () => {
    const { user, field } = show('en')
    await user.type(field, '99.99Y')
    expect((await screen.findByText(/pas dans la nomenclature NAF 2025/)).getAttribute('lang')).toBe('fr')
  })

  test('only the answer about the last code is shown', async () => {
    const late: (() => void)[] = []
    vi.mocked(globalThis.fetch).mockImplementationOnce(() => new Promise((resolve) => { late.push(() => resolve(json(BAKERY))) }))
    const { user, field } = show()
    await user.type(field, '47.24Y')
    await user.clear(field)
    await user.type(field, '46.39Y')
    await screen.findByText(t.converted('46.39Y', '46.39'))
    late[0]()
    await waitFor(() => expect(activities()).toEqual([]))
    expect(screen.getByText(t.converted('46.39Y', '46.39'))).toBeTruthy()
  })

  test('the API does not answer: nothing is shown, the field works', async () => {
    vi.mocked(globalThis.fetch).mockRejectedValue(new TypeError('network'))
    const { user, field } = show()
    await user.type(field, '46.39Y')
    await waitFor(() => expect(globalThis.fetch).toHaveBeenCalled())
    expect(field.value).toBe('46.39Y')
    expect(document.querySelector('.naf-2025')?.textContent ?? '').toBe('')
  })
})

describe('the code of the directory', () => {
  test('one class: shown with its label and what is compared; the field stays empty', async () => {
    company = { ...PROFILE, code_naf: '46.39Y', nomenclature: '2025', conversion: WHOLESALE }
    const { field, lookUp } = show()
    await lookUp()
    expect(screen.getByText(/46\.39Y \(2025\)/).textContent).toBe('46.39Y (2025) : Commerce de gros non spécialisé de denrées')
    expect(screen.getByText(t.converted('46.39Y', '46.39'))).toBeTruthy()
    expect(field.value).toBe('')      // the report then says that the code was read in Sirene
    expect(asked).toEqual([])         // the answer of the lookup already has it
  })

  test('the activities stay those of the company, even after another code was typed', async () => {
    // 47.99A is in several lists: the one of the bakery, typed before, must not come back
    company = { ...PROFILE, code_naf: '47.22Y', nomenclature: '2025', naf_transmis: false,
      conversion: { code: '47.22Y', label: 'Commerce de détail de viande', compared_class: null,
        equivalents: [{ code: '47.22Z', label: 'Viande en magasin' }, { code: '47.81Z', label: 'Viande sur les marchés' }] } }
    const { user, field, lookUp } = show()
    await user.type(field, '47.24Y')
    await screen.findByText(t.several('47.24Y', 3))
    await user.clear(field)
    await lookUp()
    await user.click(screen.getByRole('radio', { name: /47\.81Z/ }))
    expect(screen.getByText(t.several('47.22Y', 2))).toBeTruthy()
    expect(activities()).toHaveLength(2)
    expect(kept).toBe('47.22Y>47.81Z')
  })

  test.each([['picked', BAKERY], ['filled by the lookup', null]])(
    'the code %s for a company does not stay for the next one', async (_way, conversion) => {
      company = { ...PROFILE, code_naf: conversion?.code ?? '53.10Z', nomenclature: conversion ? '2025' : 'rév. 2', conversion }
      const { user, field, lookUp } = show()
      await lookUp()
      if (conversion) await user.click(screen.getByRole('radio', { name: /47\.81Z/ }))
      expect(field.value).not.toBe('')
      await user.type(screen.getByLabelText(t.sirenLabel), '1')      // another number
      expect(field.value).toBe('')
      expect(kept).toBe('')
    })

  test('a code typed by the user stays when the number changes', async () => {
    const { user, field, lookUp } = show()
    await user.type(field, '62.01Z')
    await lookUp()
    await user.type(screen.getByLabelText(t.sirenLabel), '1')
    expect(field.value).toBe('62.01Z')
  })

  test.each([['the number changes', ''], ['a code is typed', '62.01Z']])(
    'the answer is late and %s meanwhile: nothing of it is used', async (_what, typed) => {
      let answer = () => {}
      vi.mocked(globalThis.fetch).mockImplementationOnce(() => new Promise((resolve) => { answer = () => resolve(json({ company })) }))
      const { user, field } = show()
      await user.type(screen.getByLabelText(t.sirenLabel), SIREN)
      await user.click(screen.getByRole('button', { name: t.search }))
      if (typed) await user.type(field, typed)
      else await user.type(screen.getByLabelText(t.sirenLabel), '1')
      answer()
      if (typed) await screen.findByText(t.legalForm)
      else await new Promise((resolve) => setTimeout(resolve, 50))
      expect(field.value).toBe(typed)      // not the code of the directory
      expect(screen.queryByText(t.legalForm) !== null).toBe(typed !== '')
      expect(screen.getByRole('button', { name: t.search })).toBeTruthy()      // ready for another search
    })

  test('several activities: the choice fills the field, another code takes the list away', async () => {
    company = { ...PROFILE, code_naf: '47.24Y', nomenclature: '2025', naf_transmis: false, conversion: BAKERY }
    const { user, field, lookUp } = show()
    await lookUp()
    expect(screen.queryByText(new RegExp(t.notTransmitted))).toBeNull()
    await user.click(screen.getByRole('radio', { name: /47\.81Z/ }))
    expect(field.value).toBe('47.81Z')
    expect(activities().map(([, checked]) => checked)).toEqual([false, false, true])
    await user.clear(field)
    expect(activities()).toHaveLength(3)      // nothing typed: the code of the directory is used again
    await user.type(field, '62.01Z')
    expect(activities()).toEqual([])
  })

  test('a code of the NAF rév. 2 still fills the field', async () => {
    const { field, lookUp } = show()
    await lookUp()
    expect(field.value).toBe('53.10Z')
    expect(screen.getByText(/53\.10Z \(rév\. 2\)/).textContent).toBe('53.10Z (rév. 2)')
  })

  test('a code of no known version is said not to be used', async () => {
    company = { ...PROFILE, code_naf: '00.00Z', nomenclature: 'inconnue', naf_transmis: false }
    const { field, lookUp } = show()
    await lookUp()
    expect(screen.getByText(/00\.00Z \(inconnue\)/).textContent).toContain(t.notTransmitted)
    expect(field.value).toBe('')
  })
})

test('in English the sentences are translated, the labels of the Insee stay in French', async () => {
  const { user, field } = show('en')
  await user.type(field, '47.24Y')
  expect(await screen.findByText(DICTIONARIES.en.company.several('47.24Y', 3))).toBeTruthy()
  expect(screen.getByText('Pain en magasin spécialisé', { exact: false }).closest('[lang="fr"]')).not.toBeNull()
})

test('while the analysis runs, nothing can be chosen', async () => {
  window.localStorage.setItem('echo.lang', 'fr')
  const fields = (disabled: boolean) => (
    <LanguageProvider><CompanyFields siren="" naf="47.24Y" disabled={disabled} onSiren={() => {}} onNaf={() => {}} /></LanguageProvider>)
  const { rerender } = render(fields(false))
  await screen.findByRole('group', { name: t.yourActivity })
  rerender(fields(true))
  expect(screen.getAllByRole<HTMLInputElement>('radio').every((radio) => radio.matches(':disabled'))).toBe(true)
})
