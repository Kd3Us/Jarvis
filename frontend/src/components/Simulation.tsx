// « Et si… ? » (UX-09): the user moves a price, a quantity or a cost and sees what the margins would be. Every move is
// computed by the server, without a model. The figures of the balance sheet stay beside the simulated ones, under
// their own name, and nothing here changes the analysis, the report or what is printed.

import { useEffect, useId, useRef, useState } from 'react'
import { ApiError, simulate } from '../api'
import { indicatorTexts } from '../i18n/indicators'
import { useT } from '../i18n/useT'
import { formatFigure } from '../report/format'
import { LEVERS, MAX_CHANGE, NO_CHANGE, changed, gapInPoints, signedPercent } from '../simulation'
import type { Lever, Levers, SimulationResult } from '../simulation'
import '../styles/simulation.css'

const WAIT_MS = 150   // a slider sends one request when it stops, not one per step

export function Simulation() {
  const { t } = useT()
  const [open, setOpen] = useState(false)
  return (
    <details className="simulation" onToggle={(event) => setOpen(event.currentTarget.open)}>
      <summary>
        <span className="section-title">{t.simulation.open}</span>
        <span className="muted small">{t.simulation.subtitle}</span>
      </summary>
      {open && <Panel />}
    </details>
  )
}

function Panel() {
  const { t } = useT()
  const [levers, setLevers] = useState<Levers>(NO_CHANGE)
  const [result, setResult] = useState<SimulationResult | null>(null)
  const [problem, setProblem] = useState<{ message: string; fromServer: boolean } | null>(null)

  useEffect(() => {
    let outdated = false
    const timer = window.setTimeout(() => {
      simulate(levers).then((next) => {
        if (outdated) return
        setResult(next)
        setProblem(null)
      }).catch((error: unknown) => {
        if (outdated) return
        const refused = error instanceof ApiError && error.status > 0
        setProblem({ message: refused ? error.message : t.errors.apiDown, fromServer: refused })
      })
    }, WAIT_MS)
    return () => {
      outdated = true
      window.clearTimeout(timer)
    }
  }, [levers, t])

  const reason = problem && (
    <p className="simulation__reason" role="status" lang={problem.fromServer ? 'fr' : undefined}>{problem.message}</p>
  )
  if (!result) return reason ?? <p className="muted" role="status">{t.simulation.loading}</p>
  const missing = result.unavailable_levers
  return (
    <div className="simulation__panel">
      <p>{t.simulation.intro}</p>
      <div className="simulation__columns">
        <div className="simulation__levers">
          {LEVERS.filter((lever) => !missing.includes(lever)).map((lever) => (
            <LeverRow key={lever} lever={lever} value={levers[lever]}
              onChange={(value) => setLevers((all) => ({ ...all, [lever]: value }))} />
          ))}
          {missing.length > 0 && (
            <p className="muted small">{result.indicators.length < 2 ? t.simulation.onlyGross : t.simulation.leverMissing}</p>
          )}
          {/* Never disabled: the focus would leave it just after the click */}
          <button type="button" className="button" onClick={() => setLevers(NO_CHANGE)}>
            {t.simulation.reset}
          </button>
        </div>
        {reason ?? <Outcome result={result} />}
      </div>
      <ul className="simulation__assumptions muted small">
        {t.simulation.assumptions.map((text) => <li key={text}>{text}</li>)}
      </ul>
    </div>
  )
}

function LeverRow({ lever, value, onChange }: { lever: Lever; value: number; onChange: (value: number) => void }) {
  const { t, lang } = useT()
  const id = useId()
  const words = t.simulation.levers[lever]
  const written = signedPercent(value, lang)
  // A finger that scrolls the page over a slider moves it first; the browser then cancels the pointer
  const start = useRef(value)
  return (
    <div className="lever">
      <label htmlFor={id}>{words.name}</label>
      {/* The slider says its value itself (aria-valuetext) */}
      <output htmlFor={id} aria-live="off">{written}</output>
      <input id={id} type="range" min={-MAX_CHANGE} max={MAX_CHANGE} step={1} value={value} aria-valuetext={written}
        aria-describedby={`${id}-help`} onPointerDown={() => { start.current = value }}
        onPointerCancel={() => onChange(start.current)} onChange={(event) => onChange(Number(event.target.value))} />
      <p id={`${id}-help`} className="muted small">{words.help}</p>
    </div>
  )
}

function Outcome({ result }: { result: SimulationResult }) {
  const { t, lang } = useT()
  const words = t.simulation
  const amount = (number: number) => formatFigure({ kind: 'value', number, unit: result.currency ?? 'count' }, lang)
  return (
    <div className="simulation__outcome">
      <ul className="margins" aria-label={words.margins}>
        {result.indicators.map(({ indicator_id: id, real, simulated }) => {
          const gap = gapInPoints(real.number, simulated.number, lang)
          return (
            <li key={id}>
              <p className="margins__name">{indicatorTexts(id, lang)?.label}</p>
              <dl>
                <div>
                  <dt>{words.real}</dt>
                  <dd>{formatFigure({ kind: 'value', ...real }, lang)}</dd>
                </div>
                <div className="simulated">
                  <dt>{words.simulated}</dt>
                  <dd>{formatFigure({ kind: 'value', ...simulated }, lang)}</dd>
                </div>
              </dl>
              {gap && <p className="small">{gap}</p>}
            </li>
          )
        })}
      </ul>
      <p className="visually-hidden" role="status">
        {changed(result.levers) && result.indicators.map(({ indicator_id: id, simulated }) =>
          `${indicatorTexts(id, lang)?.label} : ${formatFigure({ kind: 'value', ...simulated }, lang)} (${words.simulated}).`).join(' ')}
      </p>
      {!changed(result.levers) && <p className="muted small">{words.noChange}</p>}
      <table>
        <caption>{words.table}</caption>
        <thead>
          <tr>
            <th scope="col">{words.line}</th>
            <th scope="col">{words.real}</th>
            <th scope="col" className="simulated">{words.simulated}</th>
          </tr>
        </thead>
        <tbody>
          {result.amounts.map(({ id, real, simulated }) => (
            <tr key={id}>
              <th scope="row">{words.amounts[id]}</th>{' '}
              <td>{amount(real)}</td>{' '}
              <td className="simulated">{amount(simulated)}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  )
}
