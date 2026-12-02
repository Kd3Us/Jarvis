// What the « analyse en cours » screen says, built only from the real progress events of the API
// (agent of each model call, and the tools it asked for once the model answered). Nothing here
// announces a step before it happens, and no figure is shown: none is known while it runs.

import type { View } from './types'

type Step = View['progress'][number]

const ORCHESTRATOR = 'orchestrateur'
const AGENT_TOOL_PREFIX = 'agent_'

const READ_TOOLS = new Set(['lister_documents', 'lire_document'])

const PHRASE = {
  start: 'Je prépare l’analyse de votre document…',
  review: 'Je fais le point sur l’analyse…',
  read: 'Je lis votre bilan…',
  compute: 'Je calcule vos ratios financiers…',
  unknown: 'J’analyse votre bilan…',
}

// Phrase of a specialist when its tools are not known (yet)
const AGENT_PHRASE: Record<string, string> = {
  bilan: 'Je lis votre bilan et calcule vos ratios financiers…',
  interne: 'Je consulte les données internes…',
  benchmark: 'Je compare avec les entreprises de votre secteur…',
  synthese: 'Je rédige les priorités…',
}

// Phrase of a specialist just handed the work by the orchestrator: what it does first
const START_PHRASE: Record<string, string> = { ...AGENT_PHRASE, bilan: PHRASE.read }

// Label of a finished step, in the order the specialists ran
const DONE_LABEL: Record<string, string> = {
  bilan: 'Lecture de votre bilan',
  interne: 'Consultation des données internes',
  benchmark: 'Comparaison avec votre secteur',
  synthese: 'Rédaction des priorités',
}

const isSpecialist = (agent: string) => agent in DONE_LABEL

// « agent_interne » requested by the orchestrator → « interne »
function delegatedTo(step: Step): string | null {
  const tool = (step.tools ?? []).find((t) => t.startsWith(AGENT_TOOL_PREFIX))
  if (!tool) return null
  const agent = tool.slice(AGENT_TOOL_PREFIX.length)
  return isSpecialist(agent) ? agent : null
}

// The specialist at work now, or null (orchestrator thinking, or nothing yet)
function currentSpecialist(progress: Step[]): string | null {
  const last = progress[progress.length - 1]
  if (!last) return null
  if (last.agent === ORCHESTRATOR) return delegatedTo(last)
  return isSpecialist(last.agent) ? last.agent : null
}

export function currentPhrase(progress: Step[]): string {
  const last = progress[progress.length - 1]
  if (!last) return PHRASE.start
  const tools = last.tools ?? []

  if (last.agent === ORCHESTRATOR) {
    const next = delegatedTo(last)
    if (next) return START_PHRASE[next]
    return progress.some((s) => isSpecialist(s.agent)) ? PHRASE.review : PHRASE.start
  }
  if (last.agent === 'bilan') {
    if (tools.includes('calculer')) return PHRASE.compute
    if (tools.some((t) => READ_TOOLS.has(t))) return PHRASE.read
  }
  return AGENT_PHRASE[last.agent] ?? PHRASE.unknown
}

// The specialists that ran and handed over, in order of first appearance. « Done » means the
// step ended, not that it succeeded: an incomplete analysis is said on the results screen.
export function finishedSteps(progress: Step[]): string[] {
  const current = currentSpecialist(progress)
  const seen: string[] = []
  for (const step of progress) {
    if (isSpecialist(step.agent) && !seen.includes(step.agent)) seen.push(step.agent)
  }
  return seen.filter((agent) => agent !== current).map((agent) => DONE_LABEL[agent])
}
