// The display model of the report (UX-01). The tabs read only this, built from either:
// - a v2 result (CTR-02), what the screen asks the API for (INT-01);
// - a v1 result (docs/API_CONTRACT.md « Balance sheet analysis API »), what the API sends when an
//   analysis has no figure computed by the code (older saved file, tables that could not be read).
// Pure module: type imports only, run by `npm test` under Node (tests/unit/report-model.test.ts).

import type {
  FindingOrigin,
  FindingType,
  FindingV2,
  InputV2,
  PendingAction,
  PendingStatus,
  Result,
  ResultV2,
  SourceV2,
  TextNumberV2,
  TraceStep,
} from '../types.ts'

export type ReportKind = 'bad' | 'good' | 'action'

// v1, or v2 without value: the figure is server text (« 19,05 % »); v2: a value the screen formats (format.ts)
export type Figure = { kind: 'text'; text: string } | { kind: 'value'; number: number; unit: string }

// v1: the displayed source, server text; v2: a typed source
export type SourceRef = { type: 'text'; text: string } | SourceV2

export interface ReportFinding {
  id: string
  agent: string
  // UX-10: the indicator whose plain texts the card shows; null: none (v1 without the field)
  indicatorId: string | null
  text: string
  figure: Figure | null
  // v1: free text written by the model; v2: raw LaTeX
  formula: string | null
  // UX-03: only a v2 formula is LaTeX (rendered by KaTeX); a v1 one is shown as plain text
  formulaIsLatex: boolean
  sources: SourceRef[]
  fictitious: boolean
  // UX-03, the detail panel. v1 sends none of these: nothing is invented (null origin, empty lists)
  origin: FindingOrigin | null
  inputs: InputV2[]
  assumptions: string[]
  // null: the numbers of the sentence were not checked (v1, or v2 without `text_numbers`)
  textNumbers: TextNumberV2[] | null
}

export interface Report {
  version: 1 | 2
  findings: Record<ReportKind, ReportFinding[]>
  // The answer, without the « Limites » block of the code (v1) — v2 has none in its answer
  synthesis: string
  limits: string[]
  // The one among them about the findings on invented internal data, or null: the paper for the bank leaves these findings
  // out, and this sentence with them (DAT-13)
  fictitiousLimit: string | null
  // In the shape of the decision bar (Validation.tsx): v1 statuses
  pending: PendingAction[]
  reportAvailable: boolean
  canSave: boolean
  trace: TraceStep[]
  traceProblems: string[]
  llmCalls: number
  totalTokens: number
  documents: { name: string; pages: number }[]
  fictitiousAgents: string[]
  // The PDF says itself that its company is invented (limit `fictitious_document`, v2 only)
  fictitiousDocument: boolean
  saved: boolean
  savedNotice: string | null
  error: { code: string; message: string } | null
  incomplete: boolean
}

export type ReportOutcome = { ok: true; report: Report } | { ok: false; code: 'unknown_format' }

// Kinds as named by the existing labels, signs and nouns (dictionary.ts)
export const KIND_TYPE: Record<ReportKind, FindingType> = { bad: 'mauvais', good: 'bon', action: 'action' }
const TYPE_KIND: Record<FindingType, ReportKind> = { mauvais: 'bad', bon: 'good', action: 'action' }

const V2_STATUS: Record<ResultV2['pending_actions'][number]['status'], PendingStatus> = {
  pending: 'en attente',
  approved: 'approuvée',
  rejected: 'rejetée',
}

// --- shape checks: a wrong payload is refused, never half shown ---------------------------------

type Raw = Record<string, unknown>

const isObject = (value: unknown): value is Raw =>
  typeof value === 'object' && value !== null && !Array.isArray(value)

function hasCommonShape(raw: Raw): boolean {
  return typeof raw.answer === 'string' && Array.isArray(raw.trace) && Array.isArray(raw.documents)
}

function isV2(raw: Raw): raw is Raw & ResultV2 {
  return raw.contract_version === '2.0.0' && hasCommonShape(raw) && Array.isArray(raw.findings)
    && Array.isArray(raw.limits) && Array.isArray(raw.pending_actions)
}

function isV1(raw: Raw): raw is Raw & Result {
  return !('contract_version' in raw) && hasCommonShape(raw) && Array.isArray(raw.groups)
    && Array.isArray(raw.pending)
}

// --- v1 « Limites » ----------------------------------------------------------------------------

const LIMITS_TITLE = '## Limites'
// The first words of two sentences written by the code: on the invented data (backend/agents/limits.py, `fictitious_line`) and
// on a document that says that its company is invented (backend/agents/naf_choice.py)
const FICTITIOUS_START = 'Données fictives : '
const FICTITIOUS_DOCUMENT_START = 'Document déclaré fictif : '

// Only the last « ## Limites » block, and only if no other title follows it: that is the block
// the code appends (backend/agents/limits.py). A title written higher up by the model stays in
// the synthesis, so nothing of the answer disappears.
export function splitLimits(answer: string): { synthesis: string; limits: string[] } {
  const lines = answer.split(/\r?\n/)
  let start = -1
  for (let i = lines.length - 1; i >= 0; i--) {
    if (lines[i].trimEnd() === LIMITS_TITLE) {
      start = i
      break
    }
  }
  if (start === -1) return { synthesis: answer, limits: [] }
  const after = lines.slice(start + 1)
  if (after.some((line) => line.startsWith('#'))) return { synthesis: answer, limits: [] }
  const limits = after
    .map((line) => line.trim().replace(/^[-*]\s+/, ''))
    .filter((line) => line.length > 0)
  return { synthesis: lines.slice(0, start).join('\n').trimEnd(), limits }
}

// --- builders ----------------------------------------------------------------------------------

const emptyFindings = (): Record<ReportKind, ReportFinding[]> => ({ bad: [], good: [], action: [] })

// A non-empty text, else null (absent, null, or a wrong type from an older or broken payload)
const indicatorIdOf = (value: unknown): string | null => (typeof value === 'string' && value !== '' ? value : null)

function common(raw: Result | ResultV2) {
  return {
    reportAvailable: raw.report_available === true,
    canSave: raw.can_save === true,
    trace: raw.trace,
    traceProblems: raw.trace_problems ?? [],
    llmCalls: raw.llm_calls ?? 0,
    totalTokens: raw.total_tokens ?? 0,
    documents: raw.documents,
    fictitiousAgents: raw.fictitious_agents ?? [],
    saved: raw.saved === true,
    savedNotice: raw.saved_notice ?? null,
    error: raw.error ?? null,
    incomplete: raw.incomplete === true,
  }
}

function fromV1(raw: Result): Report {
  const findings = emptyFindings()
  for (const group of raw.groups) {
    const kind = TYPE_KIND[group.type]
    if (!kind) continue
    group.findings.forEach((finding, i) => {
      findings[kind].push({
        id: `${kind}-${i + 1}`,
        agent: finding.agent,
        indicatorId: indicatorIdOf(finding.indicator_id),
        text: finding.texte,
        figure: finding.chiffre ? { kind: 'text', text: finding.chiffre } : null,
        formula: finding.formule,
        formulaIsLatex: false,
        sources: [{ type: 'text', text: finding.source_affichee }],
        fictitious: finding.fictive,
        origin: null,
        inputs: [],
        assumptions: [],
        textNumbers: null,
      })
    })
  }
  const { synthesis, limits } = splitLimits(raw.answer)
  const fictitiousLimit = limits.find((limit) => limit.startsWith(FICTITIOUS_START)) ?? null
  const fictitiousDocument = limits.some((limit) => limit.startsWith(FICTITIOUS_DOCUMENT_START))
  return { version: 1, findings, synthesis, limits, fictitiousLimit, pending: raw.pending, fictitiousDocument, ...common(raw) }
}

const NUMBER_STATUSES: readonly unknown[] = ['sourced', 'no_source', 'ambiguous']

function isTextNumber(raw: unknown): raw is TextNumberV2 {
  if (!isObject(raw)) return false
  return typeof raw.text === 'string' && Number.isInteger(raw.start) && Number.isInteger(raw.end)
    && typeof raw.value === 'number' && (raw.unit === null || typeof raw.unit === 'string')
    && NUMBER_STATUSES.includes(raw.status) && Array.isArray(raw.source_refs)
    && (raw.reason === null || typeof raw.reason === 'string')
}

// UX-03: absent, or one malformed entry, and the numbers count as not checked (null): the panel
// then says the check is not available. A number is never dropped alone, silently.
function textNumbersOf(finding: FindingV2): TextNumberV2[] | null {
  const raw = finding.text_numbers
  if (!Array.isArray(raw) || !raw.every(isTextNumber)) return null
  return raw
}

// INT-01: the value the screen formats; without one, the text of the server; a blank or a wrong type is no figure
function figureOfV2(finding: FindingV2): Figure | null {
  if (finding.value) return { kind: 'value', number: finding.value.number, unit: finding.value.unit }
  const text: unknown = finding.figure_text
  return typeof text === 'string' && text.trim() !== '' ? { kind: 'text', text } : null
}

function findingOfV2(finding: FindingV2): ReportFinding {
  return {
    id: finding.id,
    agent: finding.agent,
    indicatorId: indicatorIdOf(finding.indicator_id),
    text: finding.text,
    figure: figureOfV2(finding),
    formula: finding.formula_latex,
    formulaIsLatex: finding.formula_latex !== null,
    sources: finding.sources,
    fictitious: finding.fictitious,
    origin: finding.origin,
    inputs: Array.isArray(finding.inputs) ? finding.inputs : [],
    assumptions: Array.isArray(finding.assumptions) ? finding.assumptions : [],
    textNumbers: textNumbersOf(finding),
  }
}

function fromV2(raw: ResultV2): Report {
  const findings = emptyFindings()
  for (const finding of raw.findings) {
    if (finding.kind in findings) findings[finding.kind].push(findingOfV2(finding))
  }
  const pending: PendingAction[] = raw.pending_actions.map((action) => ({
    index: action.index,
    agent: action.agent,
    tool: action.tool,
    arguments: action.arguments,
    status: V2_STATUS[action.status],
  }))
  return {
    version: 2,
    findings,
    synthesis: raw.answer,
    limits: raw.limits.map((limit) => limit.text),
    fictitiousLimit: raw.limits.find((limit) => limit.code === 'fictitious_data')?.text ?? null,
    fictitiousDocument: raw.limits.some((limit) => limit.code === 'fictitious_document'),
    pending,
    ...common(raw),
  }
}

export function toReport(raw: unknown): ReportOutcome {
  if (!isObject(raw)) return { ok: false, code: 'unknown_format' }
  if (isV2(raw)) return { ok: true, report: fromV2(raw) }
  if (isV1(raw)) return { ok: true, report: fromV1(raw) }
  return { ok: false, code: 'unknown_format' }
}

export function findingCount(report: Report): number {
  return report.findings.bad.length + report.findings.good.length + report.findings.action.length
}
