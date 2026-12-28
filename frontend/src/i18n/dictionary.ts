// Interface texts in French (default) and English. Only the interface: what the backend writes
// (findings, report, « Limites », chat answers, server error messages) stays as the server sent it.
// The English dictionary has the type of the French one: a missing key fails `tsc`.

import type { ReportKind } from '../report/model.ts'
import type { TabId } from '../report/tabs.ts'
import type { FindingType } from '../types.ts'
import { EN_GLOSSARY, FR_GLOSSARY } from './glossary.ts'
import { EN_INDICATORS, FR_INDICATORS } from './indicators.ts'
import type { IndicatorId } from './indicators.ts'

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

const FR_ADMIN = 'l’administrateur d’Echo'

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
    help: `${FR_ADMIN.charAt(0).toUpperCase()}${FR_ADMIN.slice(1)} doit corriger la configuration d’Echo.`,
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
    title: 'Echo, analyse de bilan',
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
    // Development only (npm run dev, ?fixture=v2): never shown by a production build
    fixtureTitle: 'Mode fixture (développement)',
    fixtureText: 'Exemple d’analyse au format v2, affiché sans l’API. Validation, enregistrement et chat '
      + 'sont désactivés.',
  },
  empty: {
    kicker: 'Dossier d’analyse · 01',
    title: 'Votre bilan parle.',
    titleAccent: 'Echo vous l’explique.',
    lead: 'Chaque constat est accompagné de sa source, et de son chiffre et sa formule quand ils existent. '
      + 'Vous gardez la main avant l’export du rapport.',
    methodLabel: 'La méthode Echo',
    methodQuote: '« Pas de conclusion sans preuve. »',
    methodList: ['Source identifiée', 'Calcul explicité', 'Décision validée'],
    heading: 'Déposer le bilan',
    step: 'ÉTAPE 01',
    stepName: 'Document source',
    grammarTitle: 'La grammaire Echo',
    legendLabel: 'Lecture des constats',
    legend: {
      mauvais: 'Ce qui va mal',
      bon: 'Ce qui va bien',
      action: 'Ce qu’il faut faire',
    } as Record<FindingType, string>,
  },
  // BEN-01: optional company input of the upload screen
  company: {
    legend: 'Entreprise (facultatif)',
    hint: 'Le code NAF sert à la comparaison sectorielle. Sans saisie, Echo le propose d’après l’activité du bilan.',
    sirenLabel: 'SIREN ou SIRET',
    search: 'Rechercher',
    searching: 'Recherche…',
    invalidId: 'Saisissez un SIREN (9 chiffres) ou un SIRET (14 chiffres) valide.',
    nafLabel: 'Code NAF (format 00.00A)',
    naf: 'Code NAF',
    legalForm: 'Forme juridique',
    headcount: 'Effectif',
    region: 'Région',
    notTransmitted: 'nomenclature non garantie en NAF rév. 2, non transmis à l’analyse',
    ceased: 'Entreprise cessée selon Sirene',
    source: (date: string) => `Répertoire Sirene, consulté le ${date}`,
    unknown: 'non renseigné',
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
    title: 'Echo analyse votre bilan.',
    titleAccent: 'Encore un instant.',
    lead: 'Cela prend en général moins de deux minutes. Vous pouvez rester sur cette page.',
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
      extraction: 'Je relève les montants de votre bilan…',
      bilan: 'Je lis votre bilan et calcule vos ratios financiers…',
      interne: 'Je consulte les données internes…',
      benchmark: 'Je compare avec les entreprises de votre secteur…',
      synthese: 'Je rédige les priorités…',
    } as Record<string, string>,
    // Label of a finished step
    doneLabel: {
      extraction: 'Relevé des montants de votre bilan',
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
    synthesis: 'Synthèse',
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
  // UX-03: the detail panel of a finding, in the <details> of its card
  detail: {
    // Label of the panel when the finding has a figure (else report.details, « Voir le détail »)
    check: 'Vérifier ce chiffre',
    origin: {
      extracted: 'Extrait',
      computed: 'Calculé',
      ai: 'IA',
      unknown: 'Origine non précisée',
    } as Record<'extracted' | 'computed' | 'ai' | 'unknown', string>,
    originHelp: {
      extracted: 'Chiffre lu tel quel dans un document, sans calcul.',
      computed: 'Chiffre calculé par le code à partir des données utilisées.',
      ai: 'Pas de chiffre structuré : la phrase a été écrite par le modèle (IA).',
      unknown: 'Constat de l’ancien format : l’origine du chiffre n’est pas transmise.',
    } as Record<'extracted' | 'computed' | 'ai' | 'unknown', string>,
    formulaError: 'Formule illisible : elle ne peut pas être affichée.',
    formulaLoading: 'Affichage de la formule…',
    inputsCaption: 'Données utilisées',
    inputsHeaders: { label: 'Donnée', period: 'Période', value: 'Valeur', source: 'Source' },
    periodN: 'N',
    periodN1: 'N-1',
    assumptions: 'Hypothèses',
    sources: 'Sources',
    // INT-01: a figure read in many lines of a file; always several others
    moreSources: (count: number) => `Voir les ${count} autres sources`,
    unverified: 'Chiffres non vérifiés',
    status: { no_source: 'sans source', ambiguous: 'ambigu' },
    notChecked: 'Contrôle des chiffres non disponible pour cette analyse',
    agent: 'Agent',
  },
  // UX-10: plain label, explanation (card) and detail (panel) of each DAT-04 indicator
  indicators: FR_INDICATORS,
  // UX-10: the definitions shown when a technical term is activated
  glossary: {
    terms: FR_GLOSSARY,
    separator: ' : ',
  },
  answer: {
    empty: 'Pas de synthèse.',
  },
  // UX-01: the tabs of the report, the limits, the formatting of v2 values and sources
  report: {
    tabsLabel: 'Sections du rapport',
    tab: {
      bad: 'Ce qui va mal',
      good: 'Ce qui va bien',
      action: 'Quoi faire',
      report: 'Rapport final',
    } as Record<TabId, string>,
    empty: {
      bad: 'Aucun point de vigilance relevé par l’analyse.',
      good: 'Aucun point fort relevé par l’analyse.',
      action: 'Aucune action proposée par l’analyse.',
    } as Record<ReportKind, string>,
    details: 'Voir le détail',
    noSynthesis: 'L’analyse s’est arrêtée avant la synthèse : pas de rapport final.',
    limitsTitle: 'Limites',
    limitsNote: 'Ce que l’analyse n’a pas pu couvrir. Toujours affiché, quel que soit l’onglet.',
    // Number already formatted for the language; `many`: plural form
    units: {
      percent: (n: string) => `${n} %`,
      days: (n: string, many: boolean) => `${n} ${many ? 'jours' : 'jour'}`,
      // « mois » does not change in the plural; the type is the one of the English entry
      months: ((n: string) => `${n} mois`) as (n: string, many: boolean) => string,
    },
    // French: below 2 is singular (1,5 jour)
    isPluralValue: (n: number) => Math.abs(n) >= 2,
    source: {
      page: (page: number) => `p. ${page}`,
      dates: (data: string, read: string) => `données ${data}, lues le ${read}`,
      finding: (id: string) => `Constat ${id}`,
      none: (reason: string) => `Aucune source : ${reason}`,
    },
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
    thinking: 'Echo réfléchit…',
    ready: 'Réponse prête',
    notHandled: 'Question non traitée',
    liveAnswer: 'Réponse d’Echo prête : ouvrez « Interroger Echo » pour la lire.',
    liveError: 'La question à Echo n’a pas été traitée : ouvrez « Interroger Echo ».',
    open: 'Interroger Echo',
    title: 'Assistant Echo',
    subtitle: 'Répond à partir de cette analyse',
    reset: 'Nouvelle conversation',
    close: 'Fermer le panneau (Échap)',
    loading: 'Chargement de la discussion…',
    conversation: 'Conversation',
    intro: 'Echo répond à partir de cette analyse et cite ses sources. Il ne peut ni modifier un constat, '
      + 'ni valider, ni exporter : la validation reste un clic, dans la barre du bas.',
    noPdfText: 'Texte du PDF non disponible pour une analyse rechargée : Echo répond à partir du compte rendu '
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
    fixtureInvalid: 'La fixture v2 de développement n’a pas pu être chargée (jarvis_tests/fixtures).',
    unknownFormat: 'Le résultat envoyé par l’API a un format inconnu : il ne peut pas être affiché.',
    apiDown: 'L\'API Echo ne répond pas. Lancez-la avec « python backend/api.py », puis rechargez la page.',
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
  // UX-07: the questions suggested in the chat (report/questions.ts), in the words of the director
  questions: {
    salesUpMarginBad: (figure: string) => `Mes ventes augmentent de ${figure}, mais ma marge va mal : pourquoi ?`,
    indicator: {
      'growth.revenue_yoy_pct': (figure) => `Mes ventes évoluent de ${figure} sur un an : qu’est-ce que cela change ?`,
      'profitability.gross_margin_pct': (figure) => `Il me reste ${figure} des ventes après le coût des marchandises : est-ce inquiétant ?`,
      'profitability.operating_margin_pct': (figure) => `Mon activité courante rapporte ${figure} des ventes : est-ce suffisant ?`,
      'profitability.net_margin_pct': (figure) => `Mon bénéfice final est de ${figure} des ventes : est-ce inquiétant ?`,
      'liquidity.current_ratio': (figure) => `À court terme, je possède ${figure} pour 1 que je dois : est-ce risqué ?`,
      'liquidity.quick_ratio': (figure) => `À court terme et sans mon stock, je possède ${figure} pour 1 que je dois : est-ce risqué ?`,
      'liquidity.working_capital': (figure) => `Ma réserve de financement à long terme est de ${figure} : que veut dire ce chiffre ?`,
      'solvency.financial_debt_to_equity': (figure) => `Je dois à la banque ${figure} pour 1 des propriétaires : l’entreprise est-elle trop endettée ?`,
      'solvency.equity_ratio_pct': (figure) => `Les propriétaires financent ${figure} de l’entreprise : est-ce trop peu ?`,
      'efficiency.receivables_days': (figure) => `Mes clients me doivent ${figure} de ventes : combien d’argent est bloqué, et que faire ?`,
      'efficiency.payables_days': (figure) => `Je dois à mes fournisseurs ${figure} d’achats : est-ce un risque ?`,
      'efficiency.inventory_days': (figure) => `J’ai ${figure} d’achats en stock : est-ce trop ?`,
    } as Record<IndicatorId, (figure: string) => string>,
    // The same indicators under zero: a loss « earns » nothing
    loss: {
      'profitability.gross_margin_pct': (figure) => `Mes ventes ne couvrent pas le coût des marchandises (${figure} des ventes) : pourquoi ?`,
      'profitability.operating_margin_pct': (figure) => `Mon activité courante perd de l’argent (${figure} des ventes) : que faire ?`,
      'profitability.net_margin_pct': (figure) => `Mon entreprise perd de l’argent au final (${figure} des ventes) : que faire ?`,
      'solvency.equity_ratio_pct': (figure) => `L’argent des propriétaires est passé sous zéro (${figure}) : est-ce grave ?`,
    } as Partial<Record<IndicatorId, (figure: string) => string>>,
    sectorWorse: 'Pourquoi mon entreprise fait-elle moins bien que son secteur ?',
    sectorBetter: 'Sur quoi mon entreprise fait-elle mieux que son secteur ?',
    sectorMixed: 'Où mon entreprise fait-elle mieux, et moins bien, que son secteur ?',
    firstAction: 'Par quelle action commencer, et pourquoi ?',
    oneAction: 'Pourquoi l’action proposée est-elle utile ?',
    strongPoint: 'Quel est mon principal point fort, et d’où vient son chiffre ?',
    explain: (text: string) => `Explique-moi ce constat : « ${text} »`,
    notChecked: 'Qu’est-ce que cette analyse n’a pas pu vérifier ?',
    summary: 'Peux-tu résumer cette analyse en trois phrases ?',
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
      attempt: 'Tentative',
      errorCode: 'Code erreur',
      duration: 'Durée',
    },
  },
}

export type Dictionary = typeof fr

const EN_ADMIN = 'the Echo administrator'

const en: Dictionary = {
  locale: 'en-GB',
  meta: {
    title: 'Echo, balance sheet analysis',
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
    fixtureTitle: 'Fixture mode (development)',
    fixtureText: 'Sample analysis in the v2 format, shown without the API. Validation, saving and chat '
      + 'are disabled.',
  },
  empty: {
    kicker: 'Analysis file · 01',
    title: 'Your balance sheet speaks.',
    titleAccent: 'Echo explains it.',
    lead: 'Every finding comes with its source, and with its figure and formula when they exist. '
      + 'You stay in control before the report is exported.',
    methodLabel: 'The Echo method',
    methodQuote: '“No conclusion without proof.”',
    methodList: ['Source identified', 'Calculation shown', 'Decision approved'],
    heading: 'Upload the balance sheet',
    step: 'STEP 01',
    stepName: 'Source document',
    grammarTitle: 'The Echo grammar',
    legendLabel: 'How to read the findings',
    legend: {
      mauvais: 'What is going wrong',
      bon: 'What is going well',
      action: 'What needs to be done',
    },
  },
  company: {
    legend: 'Company (optional)',
    hint: 'The NAF code is used for the sector comparison. If left empty, Echo proposes one from the activity in the balance sheet.',
    sirenLabel: 'SIREN or SIRET',
    search: 'Look up',
    searching: 'Looking up…',
    invalidId: 'Enter a valid SIREN (9 digits) or SIRET (14 digits).',
    nafLabel: 'NAF code (format 00.00A)',
    naf: 'NAF code',
    legalForm: 'Legal form',
    headcount: 'Headcount',
    region: 'Region',
    notTransmitted: 'nomenclature not guaranteed as NAF rev. 2, not passed to the analysis',
    ceased: 'Company ceased according to Sirene',
    source: (date: string) => `Sirene register, consulted on ${date}`,
    unknown: 'not given',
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
    title: 'Echo is analysing your balance sheet.',
    titleAccent: 'Just a moment.',
    lead: 'It usually takes less than two minutes. You can stay on this page.',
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
      extraction: 'I’m collecting the amounts in your balance sheet…',
      bilan: 'I’m reading your balance sheet and calculating your financial ratios…',
      interne: 'I’m checking the internal data…',
      benchmark: 'I’m comparing with companies in your sector…',
      synthese: 'I’m writing the priorities…',
    },
    doneLabel: {
      extraction: 'Collecting the amounts in your balance sheet',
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
    synthesis: 'Summary',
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
  detail: {
    check: 'Check this figure',
    origin: {
      extracted: 'Extracted',
      computed: 'Computed',
      ai: 'AI',
      unknown: 'Origin not specified',
    },
    originHelp: {
      extracted: 'Figure read as is in a document, without calculation.',
      computed: 'Figure computed by the code from the inputs used.',
      ai: 'No structured figure: the sentence was written by the model (AI).',
      unknown: 'Finding in the former format: the origin of the figure is not sent.',
    },
    formulaError: 'Formula could not be read: it cannot be displayed.',
    formulaLoading: 'Displaying the formula…',
    inputsCaption: 'Inputs used',
    inputsHeaders: { label: 'Item', period: 'Period', value: 'Value', source: 'Source' },
    periodN: 'N',
    periodN1: 'N-1',
    assumptions: 'Assumptions',
    sources: 'Sources',
    moreSources: (count: number) => `Show the ${count} other sources`,
    unverified: 'Unverified figures',
    status: { no_source: 'no source', ambiguous: 'ambiguous' },
    notChecked: 'Figure check not available for this analysis',
    agent: 'Agent',
  },
  indicators: EN_INDICATORS,
  glossary: {
    terms: EN_GLOSSARY,
    separator: ': ',
  },
  answer: {
    empty: 'No summary.',
  },
  report: {
    tabsLabel: 'Report sections',
    tab: {
      bad: 'What goes wrong',
      good: 'What goes well',
      action: 'What to do',
      report: 'Final report',
    } as Record<TabId, string>,
    empty: {
      bad: 'The analysis found no point of concern.',
      good: 'The analysis found no strength.',
      action: 'The analysis proposed no action.',
    } as Record<ReportKind, string>,
    details: 'Show details',
    noSynthesis: 'The analysis stopped before the summary: no final report.',
    limitsTitle: 'Limits',
    limitsNote: 'What the analysis could not cover. Always shown, whatever the tab.',
    units: {
      percent: (n: string) => `${n}%`,
      days: (n: string, many: boolean) => `${n} ${many ? 'days' : 'day'}`,
      months: (n: string, many: boolean) => `${n} ${many ? 'months' : 'month'}`,
    },
    isPluralValue: (n: number) => Math.abs(n) !== 1,
    source: {
      page: (page: number) => `p. ${page}`,
      dates: (data: string, read: string) => `data ${data}, retrieved ${read}`,
      finding: (id: string) => `Finding ${id}`,
      none: (reason: string) => `No source: ${reason}`,
    },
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
    thinking: 'Echo is thinking…',
    ready: 'Answer ready',
    notHandled: 'Question not processed',
    liveAnswer: 'Echo’s answer is ready: open “Ask Echo” to read it.',
    liveError: 'Your question to Echo was not processed: open “Ask Echo”.',
    open: 'Ask Echo',
    title: 'Echo assistant',
    subtitle: 'Answers from this analysis',
    reset: 'New conversation',
    close: 'Close the panel (Esc)',
    loading: 'Loading the conversation…',
    conversation: 'Conversation',
    intro: 'Echo answers from this analysis and cites its sources. It can neither change a finding, '
      + 'nor approve, nor export: approval stays a click, in the bottom bar.',
    noPdfText: 'PDF text not available for a reloaded analysis: Echo answers from the report only.',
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
        help: `${EN_ADMIN.charAt(0).toUpperCase()}${EN_ADMIN.slice(1)} must fix the Echo configuration.`,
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
    fixtureInvalid: 'The v2 development fixture could not be loaded (jarvis_tests/fixtures).',
    unknownFormat: 'The result sent by the API has an unknown format: it cannot be shown.',
    apiDown: 'The Echo API is not responding. Start it with “python backend/api.py”, then reload the page.',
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
  questions: {
    salesUpMarginBad: (figure) => `My sales are up ${figure}, but my margin is in trouble: why?`,
    indicator: {
      'growth.revenue_yoy_pct': (figure) => `My sales changed by ${figure} in one year: what does it change?`,
      'profitability.gross_margin_pct': (figure) => `I keep ${figure} of sales after the cost of goods: is it worrying?`,
      'profitability.operating_margin_pct': (figure) => `My day-to-day business earns ${figure} of sales: is it enough?`,
      'profitability.net_margin_pct': (figure) => `My final profit is ${figure} of sales: is it worrying?`,
      'liquidity.current_ratio': (figure) => `In the short term, I own ${figure} for every 1 I owe: is it risky?`,
      'liquidity.quick_ratio': (figure) => `In the short term and without my inventory, I own ${figure} for every 1 I owe: is it risky?`,
      'liquidity.working_capital': (figure) => `My long-term funding reserve is ${figure}: what does this figure mean?`,
      'solvency.financial_debt_to_equity': (figure) => `I owe the bank ${figure} for every 1 of the owners: does the company have too much debt?`,
      'solvency.equity_ratio_pct': (figure) => `The owners fund ${figure} of the company: is it too little?`,
      'efficiency.receivables_days': (figure) => `My customers owe me ${figure} of sales: how much money is stuck, and what should I do?`,
      'efficiency.payables_days': (figure) => `I owe my suppliers ${figure} of purchases: is it a risk?`,
      'efficiency.inventory_days': (figure) => `I have ${figure} of purchases in stock: is it too much?`,
    },
    loss: {
      'profitability.gross_margin_pct': (figure) => `My sales do not cover the cost of goods (${figure} of sales): why?`,
      'profitability.operating_margin_pct': (figure) => `My day-to-day business is losing money (${figure} of sales): what should I do?`,
      'profitability.net_margin_pct': (figure) => `My company is losing money in the end (${figure} of sales): what should I do?`,
      'solvency.equity_ratio_pct': (figure) => `The owners’ money has gone below zero (${figure}): is it serious?`,
    },
    sectorWorse: 'Why does my company do worse than its sector?',
    sectorBetter: 'Where does my company do better than its sector?',
    sectorMixed: 'Where does my company do better, and worse, than its sector?',
    firstAction: 'Which action should I start with, and why?',
    oneAction: 'Why is the action suggested useful?',
    strongPoint: 'What is my main strong point, and where does its figure come from?',
    explain: (text) => `Explain this finding to me: “${text}”`,
    notChecked: 'What could this analysis not check?',
    summary: 'Can you sum up this analysis in three sentences?',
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
      attempt: 'Attempt',
      errorCode: 'Error code',
      duration: 'Duration',
    },
  },
}

export const DICTIONARIES: Record<Lang, Dictionary> = { fr, en }

export const DEFAULT_LANG: Lang = 'fr'
