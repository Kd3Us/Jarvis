// Interface texts in French (default) and English. Only the interface: what the backend writes
// (findings, report, « Limites », chat answers, server error messages) stays as the server sent it.
// The English dictionary has the type of the French one: a missing key fails `tsc`.

import type { FindingType } from '../types'

export type Lang = 'fr' | 'en'

export type AnalysisErrorCode =
  | 'RATE_LIMIT'
  | 'CREDIT_EXHAUSTED'
  | 'MODEL_ACCESS_DENIED'
  | 'MODEL_NOT_FOUND'
  | 'AUTH_INVALID'
  | 'REQUEST_TOO_LARGE'
  | 'PROVIDER_TIMEOUT'
  | 'PROVIDER_UNAVAILABLE'

export interface ErrorCopy {
  title: string
  message: string
  help: string | null
}

interface Noun {
  none: string
  one: string
  many: string
}

const FR_ADMIN = 'l’administrateur de Jarvis'

const frAnalysisErrors: Record<AnalysisErrorCode, ErrorCopy> = {
  RATE_LIMIT: {
    title: 'Service très sollicité',
    message: 'Le service d’analyse reçoit trop de demandes en ce moment. L’analyse s’est arrêtée et n’est pas '
      + 'relancée automatiquement.',
    help: null,
  },
  CREDIT_EXHAUSTED: {
    title: 'Service d’analyse momentanément indisponible',
    message: 'Le crédit du service d’analyse est épuisé. L’analyse s’est arrêtée.',
    help: `Prévenez ${FR_ADMIN}, puis relancez l’analyse.`,
  },
  MODEL_ACCESS_DENIED: {
    title: 'Accès au service d’analyse refusé',
    message: 'Le service d’analyse refuse l’accès avec la configuration actuelle.',
    help: `Contactez ${FR_ADMIN} pour vérifier l’abonnement.`,
  },
  MODEL_NOT_FOUND: {
    title: 'Service d’analyse mal configuré',
    message: 'Le service d’analyse configuré est introuvable.',
    help: `${FR_ADMIN.charAt(0).toUpperCase()}${FR_ADMIN.slice(1)} doit corriger la configuration de Jarvis.`,
  },
  AUTH_INVALID: {
    title: 'Accès au service d’analyse refusé',
    message: 'Le service d’analyse a refusé l’identification.',
    help: `Contactez ${FR_ADMIN}.`,
  },
  REQUEST_TOO_LARGE: {
    title: 'Document trop volumineux pour cette analyse',
    message: 'Une étape de l’analyse a dépassé la taille autorisée.',
    help: null,
  },
  PROVIDER_TIMEOUT: {
    title: 'Service d’analyse injoignable',
    message: 'Le service d’analyse ne répond pas pour le moment.',
    help: null,
  },
  PROVIDER_UNAVAILABLE: {
    title: 'Service d’analyse injoignable',
    message: 'Le service d’analyse ne répond pas pour le moment.',
    help: null,
  },
}

const frNouns: Record<FindingType, Noun> = {
  mauvais: { none: 'aucun point de vigilance', one: 'point de vigilance', many: 'points de vigilance' },
  bon: { none: 'aucun point fort', one: 'point fort', many: 'points forts' },
  action: { none: 'aucune action proposée', one: 'action proposée', many: 'actions proposées' },
}

const fr = {
  // Dates and numbers
  locale: 'fr-FR',
  meta: {
    title: 'Jarvis, analyse de bilan',
  },
  // The toggle names the language it switches to, in that language
  toggle: {
    targetLang: 'en' as Lang,
    targetLabel: 'Switch to English',
  },
  common: {
    launch: 'Lancer l’analyse',
  },
  labels: {
    sign: { bon: 'Bon', mauvais: 'Mauvais', action: 'À faire' } as Record<FindingType, string>,
    section: { mauvais: 'Ce qui va mal', bon: 'Ce qui va bien', action: 'Quoi faire' } as Record<FindingType, string>,
  },
  app: {
    unexpected: 'Une erreur inattendue est survenue. Rechargez la page.',
    announceStopped: 'Analyse arrêtée.',
    announceDone: 'Analyse terminée.',
    product: 'Analyse de bilan',
    problemTitle: 'Action impossible',
    refusedTitle: 'Fichier refusé :',
    dropName: 'dépôt',
    previousResults: 'Les résultats affichés restent ceux de l’analyse précédente.',
    connecting: 'Connexion à l’API…',
    footerNote: 'Rien n’est exporté sans votre accord.',
    // Shown in English only, under the summary title and in the chat panel
    contentNotice: '',
  },
  empty: {
    kicker: 'Dossier d’analyse · 01',
    title: 'Votre bilan parle.',
    titleAccent: 'Jarvis vous l’explique.',
    lead: 'Chaque constat est accompagné de sa source, et de son chiffre et sa formule quand ils existent. '
      + 'Vous gardez la main avant l’export du rapport.',
    methodLabel: 'La méthode Jarvis',
    methodQuote: '« Pas de conclusion sans preuve. »',
    methodList: ['Source identifiée', 'Calcul explicité', 'Décision validée'],
    heading: 'Déposer le bilan',
    step: 'ÉTAPE 01',
    stepName: 'Document source',
    grammarTitle: 'La grammaire Jarvis',
    legendLabel: 'Lecture des constats',
    legend: {
      mauvais: 'Ce qui va mal',
      bon: 'Ce qui va bien',
      action: 'Ce qu’il faut faire',
    } as Record<FindingType, string>,
  },
  drop: {
    oneFile: 'Déposez un seul fichier PDF à la fois.',
    kilobytes: (value: number) => `${value} Ko`,
    megabytes: (value: number) => `${value.toFixed(1).replace('.', ',')} Mo`,
    chosen: 'PDF choisi : ',
    compactTitle: 'Un PDF, 5 Mo et 20 pages au plus. Vous pouvez aussi le glisser ici.',
    change: 'Changer de PDF',
    upload: 'Déposer un PDF',
    ready: 'Prêt à être analysé',
    replace: 'Remplacer le fichier',
    dragHere: 'Glissez le PDF de votre bilan ici',
    or: 'ou',
    browse: 'parcourez vos fichiers',
    limits: ['PDF uniquement', '5 Mo max.', '20 pages max.'],
  },
  running: {
    kicker: 'Analyse en cours',
    title: 'Jarvis analyse votre bilan.',
    titleAccent: 'Encore un instant.',
    lead: 'Cela prend en général entre 2 et 3 minutes. Vous pouvez rester sur cette page.',
    elapsed: 'Temps écoulé',
    document: 'Document :',
    step: 'ÉTAPE 02',
    heading: 'Analyse de votre bilan',
    live: 'En direct',
    now: 'En ce moment',
    doneLabel: 'Étapes terminées',
    doneSuffix: ' : terminé',
  },
  narration: {
    start: 'Je prépare l’analyse de votre document…',
    review: 'Je fais le point sur l’analyse…',
    read: 'Je lis votre bilan…',
    compute: 'Je calcule vos ratios financiers…',
    unknown: 'J’analyse votre bilan…',
    // Phrase of a specialist when its tools are not known (yet)
    agentPhrase: {
      bilan: 'Je lis votre bilan et calcule vos ratios financiers…',
      interne: 'Je consulte les données internes…',
      benchmark: 'Je compare avec les entreprises de votre secteur…',
      synthese: 'Je rédige les priorités…',
    } as Record<string, string>,
    // Label of a finished step
    doneLabel: {
      bilan: 'Lecture de votre bilan',
      interne: 'Consultation des données internes',
      benchmark: 'Comparaison avec votre secteur',
      synthese: 'Rédaction des priorités',
    } as Record<string, string>,
  },
  results: {
    pages: (count: number) => `${count} page${count > 1 ? 's' : ''}`,
    savedNoDocument: 'analyse enregistrée, sans document joint',
    noDocument: 'aucun document',
    savedFallback: 'résultat rechargé, ce n’est pas une nouvelle analyse',
    savedTitle: 'Analyse enregistrée',
    savedTail: 'Résultat rechargé tel quel.',
    analysedDocument: 'Document analysé :',
    beforeStop: 'Avant l’arrêt :',
    tocLabel: 'Aller à une section',
    retryIn: (seconds: number) => `Relancer possible dans ${seconds} s`,
    retry: 'Relancer l’analyse',
    dropAgain: 'Redéposez le PDF pour relancer.',
    openSaved: 'Ouvrir une analyse enregistrée',
    partialTitle: 'Analyse partielle',
    partialText: 'Une partie de l’analyse n’a pas pu aller au bout. Les constats affichés restent sourcés ; '
      + 'd’autres peuvent manquer. Vous pouvez relancer l’analyse.',
    synthesis: 'Synthèse et limites',
  },
  findings: {
    fictiveTitle: 'Données fictives : démonstration, pas l\'entreprise analysée',
    fictive: 'Fictif',
    fictiveHidden: ' : données de démonstration, pas l\'entreprise analysée',
    figure: 'Chiffre : ',
    noFigure: 'Sans chiffre',
    source: 'Source',
    formula: 'Formule',
    agent: 'Agent',
    finding: 'constat',
    findings: 'constats',
    action: 'action',
    actions: 'actions',
    none: 'Aucun constat.',
  },
  answer: {
    empty: 'Pas de synthèse.',
  },
  validation: {
    toolLabel: { exporter_rapport: 'Rapport' } as Record<string, string>,
    // The step that asked, kept for traceability
    agentLabel: {
      synthese: 'Synthèse',
      bilan: 'Bilan',
      interne: 'Interne',
      benchmark: 'Benchmark',
      orchestrateur: 'Orchestrateur',
    } as Record<string, string>,
    requestedBy: (step: string) => `Demandé par l’étape ${step}`,
    at: (time: string) => ` à ${time}`,
    pendingTitle: 'Votre accord est requis pour générer le rapport',
    pendingNote: 'Le rapport n’est créé qu’après votre accord.',
    reject: 'Refuser',
    approve: 'Approuver et générer',
    approved: 'Approuvé',
    approvedTitle: (label: string) => `${label} approuvé`,
    download: 'Télécharger le rapport (Markdown)',
    notYet: 'Rapport pas encore disponible.',
    rejected: 'Refusé',
    rejectedTitle: (label: string) => `${label} refusé : aucun rapport n’est créé`,
    heading: 'Votre validation',
  },
  toolbar: {
    label: 'Dossier',
    home: 'Nouveau bilan',
    load: 'Charger une analyse',
    loadTitle: 'Rouvrir une analyse enregistrée (fichier .json)',
    save: 'Enregistrer l’analyse',
    saveTitle: 'Enregistrer cette analyse (fichier JSON)',
  },
  chat: {
    toolLabel: {
      lire_document: 'relecture du PDF',
      calculer: 'calculer',
      rechercher_rag: 'recherche interne (données fictives)',
    } as Record<string, string>,
    suggestions: [
      'Quel est le point le plus préoccupant, et d’où vient son chiffre ?',
      'Que dois-je faire en premier pour redresser ma trésorerie ?',
      'Comment me situe-je par rapport aux entreprises de mon secteur ?',
    ],
    thinking: 'Jarvis réfléchit…',
    ready: 'Réponse prête',
    notHandled: 'Question non traitée',
    liveAnswer: 'Réponse de Jarvis prête : ouvrez « Interroger Jarvis » pour la lire.',
    liveError: 'La question à Jarvis n’a pas été traitée : ouvrez « Interroger Jarvis ».',
    open: 'Interroger Jarvis',
    title: 'Assistant Jarvis',
    subtitle: 'Répond à partir de cette analyse',
    reset: 'Nouvelle conversation',
    close: 'Fermer le panneau (Échap)',
    loading: 'Chargement de la discussion…',
    conversation: 'Conversation',
    intro: 'Jarvis répond à partir de cette analyse et cite ses sources. Il ne peut ni modifier un constat, '
      + 'ni valider, ni exporter : la validation reste un clic, dans la barre du bas.',
    noPdfText: 'Texte du PDF non disponible pour une analyse rechargée : Jarvis répond à partir du compte rendu '
      + 'seulement.',
    suggested: 'Questions suggérées',
    you: 'Vous',
    toolsUsed: 'Outils utilisés : ',
    waitNote: 'La première recherche dans les données internes peut prendre une trentaine de secondes.',
    keptInField: 'Votre question est restée dans le champ.',
    fieldLabel: 'Votre question',
    placeholder: 'Posez une question sur votre bilan…',
    resendIn: (seconds: number) => `Renvoyer possible dans ${seconds} s`,
    send: 'Envoyer',
    help: 'Entrée pour envoyer, Maj + Entrée pour aller à la ligne.',
    characters: ' caractères',
  },
  errors: {
    analysis: frAnalysisErrors,
    stopped: 'Analyse arrêtée',
    setup: `Le service d’analyse n’est pas configuré. Contactez ${FR_ADMIN}.`,
    apiDown: 'L\'API Jarvis ne répond pas. Lancez-la avec « python backend/api.py », puis rechargez la page.',
    chatRateTitle: 'Service très sollicité',
    chatRateMessage: 'Le service d’analyse reçoit trop de demandes. Réessayez dans une minute.',
    chatTitle: 'Question non traitée',
    chatProvider: `Le service d’analyse n’a pas pu répondre. Réessayez ; si le problème persiste, contactez ${FR_ADMIN}.`,
  },
  format: {
    nouns: frNouns,
    and: 'et',
    empty: 'vide',
    noParameters: 'aucun paramètre',
    // French: 0 and 1 are singular
    isPlural: (count: number) => count > 1,
  },
  trace: {
    title: 'Détails techniques',
    step: 'étape',
    steps: 'étapes',
    call: 'appel',
    calls: 'appels',
    toModel: 'au modèle',
    token: 'token',
    tokens: 'tokens',
    errorStep: 'étape en erreur',
    errorSteps: 'étapes en erreur',
    heading: 'Trace des agents et des outils',
    errorsTitle: 'Erreurs dans la trace',
    noSteps: 'Aucune étape enregistrée.',
    note: 'Dans l’ordre. Chaque ligne est écrite à la fin de son appel : un agent apparaît après ses outils.',
    columns: {
      number: 'N°',
      agent: 'Agent',
      tool: 'Outil',
      event: 'Événement',
      parameters: 'Paramètres',
      duration: 'Durée',
    },
  },
}

export type Dictionary = typeof fr

const EN_ADMIN = 'the Jarvis administrator'

const en: Dictionary = {
  locale: 'en-GB',
  meta: {
    title: 'Jarvis, balance sheet analysis',
  },
  toggle: {
    targetLang: 'fr',
    targetLabel: 'Passer en français',
  },
  common: {
    launch: 'Start the analysis',
  },
  labels: {
    sign: { bon: 'Good', mauvais: 'Bad', action: 'To do' },
    section: { mauvais: 'What is going wrong', bon: 'What is going well', action: 'What to do' },
  },
  app: {
    unexpected: 'An unexpected error occurred. Reload the page.',
    announceStopped: 'Analysis stopped.',
    announceDone: 'Analysis complete.',
    product: 'Balance sheet analysis',
    problemTitle: 'Action not possible',
    refusedTitle: 'File refused:',
    dropName: 'drop',
    previousResults: 'The results shown are still those of the previous analysis.',
    connecting: 'Connecting to the API…',
    footerNote: 'Nothing is exported without your consent.',
    contentNotice: 'Analysis content is generated in French.',
  },
  empty: {
    kicker: 'Analysis file · 01',
    title: 'Your balance sheet speaks.',
    titleAccent: 'Jarvis explains it.',
    lead: 'Every finding comes with its source, and with its figure and formula when they exist. '
      + 'You stay in control before the report is exported.',
    methodLabel: 'The Jarvis method',
    methodQuote: '“No conclusion without proof.”',
    methodList: ['Source identified', 'Calculation shown', 'Decision approved'],
    heading: 'Upload the balance sheet',
    step: 'STEP 01',
    stepName: 'Source document',
    grammarTitle: 'The Jarvis grammar',
    legendLabel: 'How to read the findings',
    legend: {
      mauvais: 'What is going wrong',
      bon: 'What is going well',
      action: 'What needs to be done',
    },
  },
  drop: {
    oneFile: 'Drop only one PDF file at a time.',
    kilobytes: (value: number) => `${value} KB`,
    megabytes: (value: number) => `${value.toFixed(1)} MB`,
    chosen: 'Chosen PDF: ',
    compactTitle: 'One PDF, 5 MB and 20 pages at most. You can also drag it here.',
    change: 'Change PDF',
    upload: 'Upload a PDF',
    ready: 'Ready to be analysed',
    replace: 'Replace the file',
    dragHere: 'Drag the PDF of your balance sheet here',
    or: 'or',
    browse: 'browse your files',
    limits: ['PDF only', '5 MB max.', '20 pages max.'],
  },
  running: {
    kicker: 'Analysis in progress',
    title: 'Jarvis is analysing your balance sheet.',
    titleAccent: 'Just a moment.',
    lead: 'It usually takes 2 to 3 minutes. You can stay on this page.',
    elapsed: 'Elapsed time',
    document: 'Document:',
    step: 'STEP 02',
    heading: 'Analysis of your balance sheet',
    live: 'Live',
    now: 'Right now',
    doneLabel: 'Completed steps',
    doneSuffix: ': done',
  },
  narration: {
    start: 'I’m preparing the analysis of your document…',
    review: 'I’m reviewing the analysis…',
    read: 'I’m reading your balance sheet…',
    compute: 'I’m calculating your financial ratios…',
    unknown: 'I’m analysing your balance sheet…',
    agentPhrase: {
      bilan: 'I’m reading your balance sheet and calculating your financial ratios…',
      interne: 'I’m checking the internal data…',
      benchmark: 'I’m comparing with companies in your sector…',
      synthese: 'I’m writing the priorities…',
    },
    doneLabel: {
      bilan: 'Reading your balance sheet',
      interne: 'Checking the internal data',
      benchmark: 'Comparison with your sector',
      synthese: 'Writing the priorities',
    },
  },
  results: {
    pages: (count: number) => `${count} page${count === 1 ? '' : 's'}`,
    savedNoDocument: 'saved analysis, no document attached',
    noDocument: 'no document',
    savedFallback: 'reloaded result, not a new analysis',
    savedTitle: 'Saved analysis',
    savedTail: 'Result reloaded as is.',
    analysedDocument: 'Analysed document:',
    beforeStop: 'Before stopping:',
    tocLabel: 'Go to a section',
    retryIn: (seconds: number) => `Retry possible in ${seconds} s`,
    retry: 'Retry the analysis',
    dropAgain: 'Upload the PDF again to retry.',
    openSaved: 'Open a saved analysis',
    partialTitle: 'Partial analysis',
    partialText: 'Part of the analysis could not finish. The findings shown are still sourced; '
      + 'others may be missing. You can retry the analysis.',
    synthesis: 'Summary and limits',
  },
  findings: {
    fictiveTitle: 'Fictitious data: demonstration, not the company analysed',
    fictive: 'Fictitious',
    fictiveHidden: ': demonstration data, not the company analysed',
    figure: 'Figure: ',
    noFigure: 'No figure',
    source: 'Source',
    formula: 'Formula',
    agent: 'Agent',
    finding: 'finding',
    findings: 'findings',
    action: 'action',
    actions: 'actions',
    none: 'No findings.',
  },
  answer: {
    empty: 'No summary.',
  },
  validation: {
    toolLabel: { exporter_rapport: 'Report' },
    agentLabel: {
      synthese: 'Synthesis',
      bilan: 'Balance sheet',
      interne: 'Internal',
      benchmark: 'Benchmark',
      orchestrateur: 'Orchestrator',
    },
    requestedBy: (step: string) => `Requested by the ${step} step`,
    at: (time: string) => ` at ${time}`,
    pendingTitle: 'Your approval is required to generate the report',
    pendingNote: 'The report is only created after your approval.',
    reject: 'Reject',
    approve: 'Approve and generate',
    approved: 'Approved',
    approvedTitle: (label: string) => `${label} approved`,
    download: 'Download the report (Markdown)',
    notYet: 'Report not available yet.',
    rejected: 'Rejected',
    rejectedTitle: (label: string) => `${label} rejected: no report is created`,
    heading: 'Your approval',
  },
  toolbar: {
    label: 'File',
    home: 'New balance sheet',
    load: 'Load an analysis',
    loadTitle: 'Reopen a saved analysis (.json file)',
    save: 'Save the analysis',
    saveTitle: 'Save this analysis (JSON file)',
  },
  chat: {
    toolLabel: {
      lire_document: 'PDF re-reading',
      calculer: 'calculate',
      rechercher_rag: 'internal search (fictitious data)',
    },
    suggestions: [
      'What is the most worrying point, and where does its figure come from?',
      'What should I do first to restore my cash position?',
      'How do I compare with companies in my sector?',
    ],
    thinking: 'Jarvis is thinking…',
    ready: 'Answer ready',
    notHandled: 'Question not processed',
    liveAnswer: 'Jarvis’s answer is ready: open “Ask Jarvis” to read it.',
    liveError: 'Your question to Jarvis was not processed: open “Ask Jarvis”.',
    open: 'Ask Jarvis',
    title: 'Jarvis assistant',
    subtitle: 'Answers from this analysis',
    reset: 'New conversation',
    close: 'Close the panel (Esc)',
    loading: 'Loading the conversation…',
    conversation: 'Conversation',
    intro: 'Jarvis answers from this analysis and cites its sources. It can neither change a finding, '
      + 'nor approve, nor export: approval stays a click, in the bottom bar.',
    noPdfText: 'PDF text not available for a reloaded analysis: Jarvis answers from the report only.',
    suggested: 'Suggested questions',
    you: 'You',
    toolsUsed: 'Tools used: ',
    waitNote: 'The first search in the internal data can take about thirty seconds.',
    keptInField: 'Your question is still in the field.',
    fieldLabel: 'Your question',
    placeholder: 'Ask a question about your balance sheet…',
    resendIn: (seconds: number) => `Resend possible in ${seconds} s`,
    send: 'Send',
    help: 'Enter to send, Shift + Enter for a new line.',
    characters: ' characters',
  },
  errors: {
    analysis: {
      RATE_LIMIT: {
        title: 'Service under heavy load',
        message: 'The analysis service is receiving too many requests right now. The analysis stopped and is '
          + 'not restarted automatically.',
        help: null,
      },
      CREDIT_EXHAUSTED: {
        title: 'Analysis service temporarily unavailable',
        message: 'The analysis service credit is used up. The analysis stopped.',
        help: `Tell ${EN_ADMIN}, then retry the analysis.`,
      },
      MODEL_ACCESS_DENIED: {
        title: 'Access to the analysis service denied',
        message: 'The analysis service denies access with the current configuration.',
        help: `Contact ${EN_ADMIN} to check the subscription.`,
      },
      MODEL_NOT_FOUND: {
        title: 'Analysis service misconfigured',
        message: 'The configured analysis service cannot be found.',
        help: `${EN_ADMIN.charAt(0).toUpperCase()}${EN_ADMIN.slice(1)} must fix the Jarvis configuration.`,
      },
      AUTH_INVALID: {
        title: 'Access to the analysis service denied',
        message: 'The analysis service rejected the authentication.',
        help: `Contact ${EN_ADMIN}.`,
      },
      REQUEST_TOO_LARGE: {
        title: 'Document too large for this analysis',
        message: 'One step of the analysis exceeded the allowed size.',
        help: null,
      },
      PROVIDER_TIMEOUT: {
        title: 'Analysis service unreachable',
        message: 'The analysis service is not responding at the moment.',
        help: null,
      },
      PROVIDER_UNAVAILABLE: {
        title: 'Analysis service unreachable',
        message: 'The analysis service is not responding at the moment.',
        help: null,
      },
    },
    stopped: 'Analysis stopped',
    setup: `The analysis service is not configured. Contact ${EN_ADMIN}.`,
    apiDown: 'The Jarvis API is not responding. Start it with “python backend/api.py”, then reload the page.',
    chatRateTitle: 'Service under heavy load',
    chatRateMessage: 'The analysis service is receiving too many requests. Try again in a minute.',
    chatTitle: 'Question not processed',
    chatProvider: `The analysis service could not answer. Try again; if the problem persists, contact ${EN_ADMIN}.`,
  },
  format: {
    nouns: {
      mauvais: { none: 'no points of concern', one: 'point of concern', many: 'points of concern' },
      bon: { none: 'no strengths', one: 'strength', many: 'strengths' },
      action: { none: 'no proposed actions', one: 'proposed action', many: 'proposed actions' },
    },
    and: 'and',
    empty: 'empty',
    noParameters: 'no parameters',
    // English: only 1 is singular
    isPlural: (count: number) => count !== 1,
  },
  trace: {
    title: 'Technical details',
    step: 'step',
    steps: 'steps',
    call: 'call',
    calls: 'calls',
    toModel: 'to the model',
    token: 'token',
    tokens: 'tokens',
    errorStep: 'step with an error',
    errorSteps: 'steps with an error',
    heading: 'Agent and tool trace',
    errorsTitle: 'Errors in the trace',
    noSteps: 'No steps recorded.',
    note: 'In order. Each line is written at the end of its call: an agent appears after its tools.',
    columns: {
      number: 'No.',
      agent: 'Agent',
      tool: 'Tool',
      event: 'Event',
      parameters: 'Parameters',
      duration: 'Duration',
    },
  },
}

export const DICTIONARIES: Record<Lang, Dictionary> = { fr, en }

export const DEFAULT_LANG: Lang = 'fr'
