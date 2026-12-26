// The formula of a v2 finding, rendered by KaTeX when the panel opens (UX-03). Whatever happens
// (invalid LaTeX, a formula too long, KaTeX failing to load or throwing), the panel shows a short
// message and the rest of the screen keeps working: the inputs below stay checkable.

import { Component, useEffect, useRef, useState, type ReactNode } from 'react'
import { useT } from '../i18n/useT'

type State = 'loading' | 'shown' | 'error'

function FormulaError() {
  const { t } = useT()
  return <p className="finding-detail__formula-error">{t.detail.formulaError}</p>
}

function KatexFormula({ latex }: { latex: string }) {
  const { t } = useT()
  const target = useRef<HTMLSpanElement>(null)
  const [state, setState] = useState<State>('loading')

  useEffect(() => {
    let current = true
    import('./katexRender')
      .then(({ renderFormula }) => {
        if (!current || !target.current) return
        renderFormula(latex, target.current)
        setState('shown')
      })
      .catch((error: unknown) => {
        // The cause stays in the console, for the developer; the screen shows the message
        console.error('UX-03 formule :', error)
        if (current) setState('error')
      })
    return () => {
      current = false
    }
  }, [latex])

  return (
    <>
      {state === 'loading' && <span className="finding-detail__formula-loading">{t.detail.formulaLoading}</span>}
      {state === 'error' && <FormulaError />}
      {/* Filled by KaTeX only, never by React: no React child inside */}
      <span ref={target} className="finding-detail__formula" hidden={state !== 'shown'} />
    </>
  )
}

// Second barrier: an error thrown while rendering never takes the screen down
class FormulaBoundary extends Component<{ children: ReactNode }, { failed: boolean }> {
  state = { failed: false }

  static getDerivedStateFromError() {
    return { failed: true }
  }

  componentDidCatch(error: unknown) {
    console.error('UX-03 formule :', error)
  }

  render() {
    return this.state.failed ? <FormulaError /> : this.props.children
  }
}

export function Formula({ latex }: { latex: string }) {
  return (
    <FormulaBoundary>
      {/* A new formula starts again from « loading » */}
      <KatexFormula key={latex} latex={latex} />
    </FormulaBoundary>
  )
}
