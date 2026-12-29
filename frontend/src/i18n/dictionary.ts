// Interface texts in French (default) and English. Only the interface: what the backend writes
// (findings, report, « Limites », chat answers, server error messages) stays as the server sent it.
// The English dictionary has the type of the French one: a missing key fails `tsc`.

import type { ReportKind } from '../report/model.ts'
import type { TabId } from '../report/tabs.ts'
import type { ChartId, PartKey, RowKey } from '../report/dashboard.ts'
import type { FindingType } from '../types.ts'
import type { AmountId, Lever } from '../simulation.ts'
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
  // QUA-05: what happens to the data, told before the upload (docs/PRIVACY.md)
  privacy: {
    title: 'Vos données',
    kept: (hours: string) => `Votre PDF n’est jamais enregistré sur le disque. Echo garde le PDF, son texte et l’analyse en mémoire `
      + `${hours} au plus, puis les efface.`,
    hours: (n: number) => `${n.toLocaleString('fr-FR')} ${n >= 2 ? 'heures' : 'heure'}`,
    sent: (service: string) => `Pour l’analyser, Echo envoie ce texte à ${service} et, selon le modèle, à l’entreprise qui le `
      + 'fait tourner. Leurs règles s’appliquent alors.',
    anyService: 'un service d’IA extérieur',
    policy: (service: string) => `Règles de ${service} (en anglais)`,
    more: 'Ce qui est gardé, ce qui est envoyé',
    points: (hours: string, service: string, voice: string) => [
      `Gardés dans la mémoire de cet ordinateur : le PDF et son texte, l’analyse et la discussion. Effacés au bout de ${hours}, `
        + 'à la prochaine analyse ou à l’arrêt d’Echo.',
      `Envoyés à ${service} : le texte et le nom du PDF, les chiffres calculés et vos questions.`,
      `Envoyée aussi à ${service}, si vous en joignez une à une question : la photo, réduite et sans son lieu ni sa date.`,
      `Envoyés à ${voice} si vous utilisez la voix : votre enregistrement, et les réponses à lire.`,
      'Envoyés à deux services publics (recherche-entreprises.api.gouv.fr, data.economie.gouv.fr) : le numéro SIREN, saisi '
        + 'ou lu dans le PDF, et le code d’activité, pour comparer au secteur.',
      'Les fichiers que vous téléchargez sont à vous : Echo n’en garde pas de copie.',
    ],
    advice: 'Echo est un projet étudiant : utilisez un bilan fictif.',
    expiredTitle: 'Analyse effacée',
    expired: (hours: string) => `Echo garde vos données ${hours} au plus. Déposez de nouveau le PDF, ou chargez une analyse `
      + 'que vous avez enregistrée.',
  },
  // UX-06: the warning one hour before the deletion, and the file that keeps the analysis
  expiry: {
    label: 'Avant l’effacement',
    title: (hour: string, left: string) => `Cette analyse sera effacée à ${hour}, dans ${left}`,
    left: (minutes: number) => minutes < 1 ? 'moins d’une minute' : `${minutes} ${minutes >= 2 ? 'minutes' : 'minute'}`,
    deleted: 'Echo effacera sa copie du PDF, son texte, l’analyse et la discussion.',
    deletedSaved: 'Echo effacera l’analyse et la discussion.',
    kept: 'Vos fichiers restent sur votre ordinateur : votre PDF et ce que vous avez téléchargé.',
    partial: 'L’analyse n’est pas complète : Echo ne peut pas l’enregistrer.',
    partialReport: 'Son rapport se télécharge une fois approuvé.',
    understood: 'J’ai compris',
    announce: (hour: string) => `Cette analyse sera effacée à ${hour}.`,
  },
  project: {
    title: 'Enregistrer l’analyse',
    intro: 'Echo prépare un fichier. Vous pourrez le rouvrir plus tard avec « Charger une analyse ».',
    inside: 'Dans le fichier',
    insidePoints: [
      'Les montants de votre bilan, quand Echo les a.',
      'L’analyse : les constats, leurs sources et les actions proposées.',
      'Votre discussion avec Echo : les 10 dernières questions et leurs réponses.',
    ],
    outside: 'Pas dans le fichier',
    outsidePoints: [
      'Le PDF et son texte : gardez votre PDF, il faudra le redonner pour une nouvelle analyse.',
      'Votre décision sur le rapport : il faudra l’approuver de nouveau.',
      'Vos questions sur une image.',
    ],
    answering: 'Echo répond encore à votre question : cette réponse ne sera pas dans le fichier.',
    unprotected: 'Ce fichier n’a pas de mot de passe : il contient le nom, le SIREN et les chiffres de votre entreprise. Rangez-le '
      + 'en lieu sûr.',
    download: 'Télécharger le fichier',
    preparing: 'Préparation…',
    done: (name: string) => `Le fichier est prêt : cherchez ${name} dans vos téléchargements.`,
    close: 'Fermer',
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
    notTransmitted: 'code absent des deux nomenclatures, non transmis à l’analyse',
    // BEN-06
    converted: (code: string, naf: string) => `${code} est un code de la nouvelle nomenclature (NAF 2025). Echo compare votre `
      + `entreprise à la classe ${naf} de l’ancienne, d’après la table de l’Insee.`,
    several: (code: string, count: number) => `${code} est un code de la nouvelle nomenclature (NAF 2025). Dans l’ancienne, celle `
      + `des chiffres des secteurs, il correspond à ${count} activités d’après la table de l’Insee. Choisissez la plus proche de la vôtre.`,
    yourActivity: 'Votre activité',
    noChoice: 'Sans choix, l’agent choisit parmi elles d’après l’activité écrite dans votre bilan.',
    noEquivalent: (code: string) => `${code} est un code de la nouvelle nomenclature (NAF 2025). L’Insee ne lui donne pas d’équivalent `
      + 'dans l’ancienne, celle des chiffres des secteurs. Saisissez un code de l’ancienne ; sinon, Echo en propose un d’après votre bilan.',
    ceased: 'Entreprise cessée selon Sirene',
    source: (date: string) => `Répertoire Sirene, consulté le ${date}`,
    unknown: 'non renseigné',
    // BEN-02
    close: (count: number) => count > 1 ? `${count} activités proches` : '1 activité proche',
    compared: (naf: string) => `L’analyse compare votre entreprise à toute la classe ${naf}. Pour une autre comparaison, saisissez `
      + 'le code d’une activité d’une autre classe.',
    noClose: 'Echo n’a pas trouvé d’activité proche.',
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
  // UX-04: the page of the PDF a figure comes from
  viewer: {
    open: 'Voir dans le PDF :',
    title: (document: string, page: number) => `${document}, page ${page}`,
    loading: 'Ouverture de la page…',
    highlighted: {
      value: (label: string) => `La ligne « ${label} » est surlignée, avec le montant utilisé.`,
      line: (label: string) => `La ligne « ${label} » est surlignée.`,
      none: (label: string) => `Cherchez la ligne « ${label} » dans cette page : Echo n’a pas pu la surligner.`,
    },
    copy: 'Le surlignage est fait dans une copie : votre fichier ne change pas.',
    newTab: 'Nouvel onglet',
    close: 'Fermer',
    noViewer: 'Ce navigateur n’affiche pas les PDF dans la page.',
    openPdf: 'Ouvrir le PDF',
    unavailable: (page: number, label: string) =>
      `Echo n’a plus ce PDF en mémoire. Ouvrez votre fichier à la page ${page} et cherchez la ligne « ${label} ».`,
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
  // UX-09: « Et si… ? », the simulation panel (components/Simulation.tsx)
  simulation: {
    open: 'Et si… ? Simuler un changement',
    subtitle: 'Un prix, une quantité ou un coût qui change : ce que deviendrait la marge.',
    loading: 'Lecture des montants du bilan…',
    intro: 'Déplacez un curseur. Echo refait le calcul avec les montants de votre bilan, sans intelligence artificielle. '
      + 'Votre bilan et votre rapport ne changent pas.',
    levers: {
      selling_price_pct: { name: 'Prix de vente', help: 'Pour les mêmes quantités vendues.' },
      volume_pct: { name: 'Quantités vendues', help: 'Les ventes et le coût des marchandises bougent ensemble.' },
      purchase_cost_pct: { name: 'Coût d’achat des marchandises', help: 'Ce que vos fournisseurs vous demandent, pour les mêmes quantités.' },
      other_costs_pct: { name: 'Frais extérieurs et salaires', help: 'Loyers, transports, honoraires, salaires et charges sociales.' },
    } as Record<Lever, { name: string; help: string }>,
    leverMissing: 'Les frais extérieurs et les salaires ne peuvent pas être simulés : des lignes du bilan manquent ou ne sont pas '
      + 'cohérentes.',
    onlyGross: 'Seule la première marge peut être simulée : le résultat de l’activité courante manque dans le bilan, ou n’est '
      + 'pas cohérent.',
    reset: 'Revenir à mon bilan',
    margins: 'Les deux marges, dans votre bilan et dans la simulation',
    real: 'Votre bilan',
    simulated: 'Simulation',
    points: (text: string, size: number) => `${text} ${size >= 2 ? 'points' : 'point'}`,
    noChange: 'Aucun changement pour l’instant : la simulation est égale à votre bilan.',
    table: 'Le détail, sur la dernière année comptable',
    line: 'Montant',
    amounts: {
      revenue: 'Ventes',
      cost_of_goods_sold: 'Coût des marchandises',
      gross_profit: 'Reste après le coût des marchandises',
      other_costs: 'Frais extérieurs et salaires',
      operating_income: 'Résultat de l’activité courante',
    } as Record<AmountId, string>,
    assumptions: [
      'C’est un calcul sur votre dernière année comptable, pas une prévision : vos clients peuvent réagir à un prix.',
      'Les frais extérieurs et les salaires ne suivent pas les quantités vendues. Les autres lignes du bilan ne bougent pas.',
      'L’impôt n’est pas refait : le bénéfice final n’est donc pas simulé.',
    ],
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
      dashboard: 'Tableau de bord',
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
  // UX-02: the dashboard. Its figures are those of the findings: none is estimated here
  dashboard: {
    cards: 'Chiffres clés',
    from: 'D’où vient ce chiffre ?',
    hidden: (count: number) =>
      count === 1 ? '1 autre chiffre est dans les onglets précédents.' : `${count} autres chiffres sont dans les onglets précédents.`,
    chartsTitle: 'En graphiques',
    charts: {
      revenue: {
        title: 'Les ventes, sur deux ans',
        note: (text, value) => (value > 0 ? `En hausse de ${text} sur un an.` : value < 0 ? `En baisse de ${text} sur un an.` : 'Stables sur un an.'),
      },
      margins: {
        title: 'Ce qui reste des ventes, étape par étape',
        note: () => 'En part des ventes : 20 % veut dire 20 gardés pour 100 vendus.',
      },
      shortTerm: {
        title: 'À court terme : ce que l’entreprise possède, ce qu’elle doit',
        note: (text) => `Elle possède ${text} pour 1 qu’elle doit.`,
      },
      days: {
        title: 'Clients, stock et fournisseurs, en jours',
        note: () => 'Des soldes en fin d’année comptable, pas les délais réels de paiement.',
      },
    } as Record<ChartId, { title: string; note: (text: string, value: number) => string }>,
    rows: {
      previousYear: 'Année précédente',
      currentYear: 'Cette année',
      grossMargin: 'Une fois déduit le coût des marchandises',
      operatingMargin: 'Une fois déduits tous les frais de l’activité courante',
      netMargin: 'Au final (bénéfice, ou perte si négatif)',
      owned: 'Possédé : stocks, factures des clients, banque…',
      owed: 'Dû à court terme',
      customers: 'Dû par les clients, en jours de ventes',
      stocks: 'En stock, en jours d’achats',
      suppliers: 'Dû aux fournisseurs, en jours d’achats',
    } as Record<RowKey, string>,
    parts: {
      overdraft: 'Banque (découvert)',
      suppliers: 'Fournisseurs',
      taxes: 'Impôts et cotisations',
      other: 'Autres dettes',
    } as Partial<Record<PartKey, string>>,
    source: (lines: string) => `Source : ${lines}`,
    asPrinted: 'Montants tels qu’ils sont écrits dans le bilan (en euros, en milliers d’euros…).',
    missing: 'Seuls les chiffres donnés par l’analyse sont dessinés : un graphique ou une barre peut manquer.',
    empty: 'Pas de tableau de bord : aucun chiffre de cette année n’a été calculé par le code. Ceux que citent les constats ne sont pas repris ici.',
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
  // UX-11: the report to print, or to save as a PDF, for the bank
  bank: {
    print: 'Imprimer ou enregistrer en PDF',
    printHelp: 'Un rapport simple, à montrer à votre banque. Pour un fichier PDF, choisissez « Enregistrer au format PDF » '
      + 'dans la fenêtre d’impression. Echo n’envoie ce rapport à personne.',
    why: {
      waiting: 'Pour votre banque. Approuvez d’abord le rapport, dans la barre « Votre accord est requis ».',
      rejected: 'Vous avez refusé le rapport : il ne peut pas être imprimé d’ici.',
      none: 'Cette analyse n’a pas demandé votre accord pour un rapport : il ne peut pas être imprimé d’ici.',
    },
    status: {
      approved: 'Approuvé par l’utilisateur',
      waiting: 'Non approuvé',
      rejected: 'Refusé par l’utilisateur',
      none: 'Sans approbation',
    },
    empty: 'Ce document est vide : le rapport n’est imprimé qu’une fois approuvé.',
    fictitious: 'Contient des données fictives (démonstration)',
    title: 'Rapport d’analyse du bilan',
    document: (names: string) => `Document analysé : ${names}`,
    printedOn: (date: string) => `Imprimé avec Echo le ${date}`,
    figures: 'Chiffres clés',
    columns: { name: 'Indicateur', value: 'Dernier exercice', source: 'Page du bilan' },
    sector: 'Comparaison avec le secteur',
    leftOut: 'Les constats tirés des données internes ne sont pas repris dans ce document.',
    methodFigures: 'Les chiffres clés sont calculés par un programme, sur les lignes du bilan repérées par une intelligence '
      + 'artificielle : vérifiez-les à la page indiquée.',
    method: 'Les phrases, et les chiffres qu’elles citent, sont écrits par une intelligence artificielle : un '
      + 'expert-comptable doit les relire avant toute décision.',
    fileName: 'Rapport Echo',
  },
  toolbar: {
    label: 'Dossier',
    home: 'Nouveau bilan',
    load: 'Charger une analyse',
    loadTitle: 'Rouvrir une analyse enregistrée (fichier .json)',
    save: 'Enregistrer l’analyse',
    saveTitle: 'Garder cette analyse dans un fichier, pour la rouvrir plus tard',
  },
  // Question about an image, in the chat panel (REV-02)
  image: {
    attach: 'Joindre une image',
    subtitle: 'Répond à partir de l’image jointe',
    preparing: 'Préparation de l’image…',
    attached: (name: string) => `Image jointe : ${name}`,
    scope: 'Vos questions portent sur cette image, et non sur l’analyse.',
    note: 'Elle est envoyée à un service d’IA extérieur.',
    remove: 'Retirer',
    placeholder: 'Posez une question sur l’image…',
    problems: {
      too_heavy: 'Cette image dépasse 30 Mo : choisissez-en une plus légère.',
      unreadable: 'Votre navigateur ne peut pas ouvrir cette image. Enregistrez-la en JPEG ou en PNG, puis joignez-la de nouveau.',
    },
    refused: 'Le modèle n’a pas pu lire cette image. Essayez avec une autre photo, plus nette ou moins grande.',
  },
  chat: {
    toolLabel: {
      lire_document: 'relecture du PDF',
      calculer: 'calculer',
      rechercher_rag: 'recherche interne (données fictives)',
      image: 'lecture d’une image',
    } as Record<string, string>,
    thinking: 'Echo réfléchit…',
    working: 'En cours : ',
    reconnecting: 'Connexion coupée : Echo termine sa réponse…',
    cut: 'La connexion a été coupée avant la fin de la réponse. Rien n’a été gardé : renvoyez la question.',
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
    restored: 'Les messages en gris viennent du fichier que vous avez chargé. Echo ne s’en souvient pas : redites-lui ce qui compte '
      + 'pour votre question.',
    fromFile: '(fichier chargé)',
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
  // Dictation in the chat panel (VOI-02)
  dictation: {
    start: 'Dicter la question',
    stop: 'Arrêter et écrire le texte',
    cancel: 'Annuler',
    asking: 'Si le navigateur le demande, autorisez le micro.',
    recording: 'Enregistrement en cours : parlez.',
    time: (seconds: number, max: number) => `${seconds} s sur ${max}.`,
    recordingNote: 'À l’arrêt, votre voix est envoyée à un service de dictée externe. Echo ne la garde pas.',
    transcribing: 'Echo écrit ce que vous avez dit…',
    added: 'Texte ajouté. Relisez-le avant de l’envoyer, surtout les chiffres et les noms.',
    stub: 'Mode de démonstration : ce texte est factice, la vraie dictée n’est pas branchée.',
    problems: {
      denied: 'Le micro est bloqué. Autorisez-le avec l’icône à gauche de l’adresse de la page, puis réessayez. Vous '
        + 'pouvez aussi écrire votre question.',
      noMicrophone: 'Aucun micro trouvé. Branchez-en un, puis réessayez. Vous pouvez aussi écrire votre question.',
      busyMicrophone: 'Le micro est déjà utilisé, ou ne répond pas. Fermez l’autre application, puis réessayez.',
      unsupported: 'La dictée n’est pas possible dans ce navigateur. Écrivez votre question.',
      silent: 'Echo n’a rien entendu. Rapprochez-vous du micro, puis réessayez.',
      tooLong: 'Enregistrement trop long : une minute au plus.',
      notAvailable: 'La dictée n’est pas disponible sur cette installation. Écrivez votre question.',
      rateLimited: 'Le service de dictée est très demandé. Réessayez dans un instant.',
      timeout: 'Le service de dictée met trop de temps à répondre. Réessayez.',
      apiDown: 'Echo ne répond plus. Vérifiez qu’il est bien lancé, puis réessayez.',
      failed: 'La dictée n’a pas fonctionné. Réessayez, ou écrivez votre question.',
    },
  },
  errors: {
    analysis: frAnalysisErrors,
    stopped: 'Analyse arrêtée',
    setup: `Le service d’analyse n’est pas configuré. Contactez ${FR_ADMIN}.`,
    fixtureInvalid: 'La fixture v2 de développement n’a pas pu être chargée (jarvis_tests/fixtures).',
    unknownFormat: 'Le résultat envoyé par l’API a un format inconnu : il ne peut pas être affiché.',
    notSaved: 'Echo ne peut pas lire ce fichier. Choisissez celui que vous avez téléchargé avec « Enregistrer l’analyse » (.json).',
    apiDown: 'L\'API Echo ne répond pas. Lancez-la avec « python backend/api.py », puis rechargez la page.',
    chatRateTitle: 'Service très sollicité',
    chatRateMessage: 'Le service d’analyse reçoit trop de demandes. Réessayez dans une minute.',
    chatTitle: 'Question non traitée',
    chatProvider: `Le service d’analyse n’a pas pu répondre. Réessayez ; si le problème persiste, contactez ${FR_ADMIN}.`,
  },
  // The answers read aloud (VOI-05)
  readAloud: {
    toggle: 'Réponses vocales',
    toggleNote: 'Si activé, chaque nouvelle réponse est lue à voix haute.',
    listen: 'Écouter la réponse',
    listenShort: 'Écouter',
    stop: 'Arrêter la lecture',
    stopShort: 'Arrêter',
    preparing: 'Préparation de la voix…',
    speaking: 'Echo lit la réponse.',
    stub: 'Mode de démonstration : ce son est factice, la vraie voix n’est pas branchée.',
    problems: {
      notAvailable: 'La voix n’est pas disponible sur cette installation. La réponse reste écrite ci-dessus.',
      rateLimited: 'Le service vocal est très demandé. Réessayez dans un instant.',
      timeout: 'Le service vocal met trop de temps à répondre. Réessayez.',
      apiDown: 'Echo ne répond plus. Vérifiez qu’il est bien lancé, puis réessayez.',
      blocked: 'Le navigateur a bloqué le son. Cliquez sur « Écouter », sous la réponse.',
      failed: 'La lecture n’a pas fonctionné. Réessayez, ou lisez la réponse ci-dessus.',
    },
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
  privacy: {
    title: 'Your data',
    kept: (hours: string) => `Your PDF is never written to the disk. Echo keeps the PDF, its text and the analysis in memory for `
      + `${hours} at most, then deletes them.`,
    hours: (n: number) => `${n.toLocaleString('en-GB')} ${n === 1 ? 'hour' : 'hours'}`,
    sent: (service: string) => `To analyse it, Echo sends this text to ${service} and, depending on the model, to the company `
      + 'that runs it. Their rules then apply.',
    anyService: 'an outside AI service',
    policy: (service: string) => `Rules of ${service}`,
    more: 'What is kept, what is sent',
    points: (hours: string, service: string, voice: string) => [
      `Kept in the memory of this computer: the PDF and its text, the analysis and the conversation. Deleted after ${hours}, `
        + 'at the next analysis, or when Echo stops.',
      `Sent to ${service}: the text and the name of the PDF, the computed figures and your questions.`,
      `Also sent to ${service}, if you attach one to a question: the photo, made smaller and without its place and date.`,
      `Sent to ${voice} if you use the voice: your recording, and the answers to read aloud.`,
      'Sent to two French public services (recherche-entreprises.api.gouv.fr, data.economie.gouv.fr): the SIREN number, '
        + 'typed or read in the PDF, and the activity code, to compare with the sector.',
      'The files you download are yours: Echo keeps no copy.',
    ],
    advice: 'Echo is a student project: use a fictitious balance sheet.',
    expiredTitle: 'Analysis deleted',
    expired: (hours: string) => `Echo keeps your data for ${hours} at most. Upload the PDF again, or load an analysis you saved.`,
  },
  expiry: {
    label: 'Before the deletion',
    title: (hour, left) => `This analysis will be deleted at ${hour}, in ${left}`,
    left: (minutes) => minutes < 1 ? 'less than a minute' : `${minutes} ${minutes >= 2 ? 'minutes' : 'minute'}`,
    deleted: 'Echo will delete its copy of the PDF, its text, the analysis and the conversation.',
    deletedSaved: 'Echo will delete the analysis and the conversation.',
    kept: 'Your files stay on your computer: your PDF and what you have downloaded.',
    partial: 'The analysis is not complete: Echo cannot save it.',
    partialReport: 'Its report can be downloaded once approved.',
    understood: 'I understand',
    announce: (hour) => `This analysis will be deleted at ${hour}.`,
  },
  project: {
    title: 'Save the analysis',
    intro: 'Echo prepares a file. You can open it again later with “Load an analysis”.',
    inside: 'In the file',
    insidePoints: [
      'The amounts of your balance sheet, when Echo has them.',
      'The analysis: the findings, their sources and the proposed actions.',
      'Your conversation with Echo: the last 10 questions and their answers.',
    ],
    outside: 'Not in the file',
    outsidePoints: [
      'The PDF and its text: keep your PDF, you will have to give it again for a new analysis.',
      'Your decision on the report: you will have to approve it again.',
      'Your questions about an image.',
    ],
    answering: 'Echo is still answering your question: this answer will not be in the file.',
    unprotected: 'This file has no password: it holds the name, the SIREN and the figures of your company. Keep it in a safe place.',
    download: 'Download the file',
    preparing: 'Preparing…',
    done: (name: string) => `The file is ready: look for ${name} in your downloads.`,
    close: 'Close',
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
    notTransmitted: 'code in neither classification, not passed to the analysis',
    converted: (code: string, naf: string) => `${code} is a code of the new classification (NAF 2025). Echo compares your company `
      + `with the class ${naf} of the old one, according to the table of the Insee.`,
    several: (code: string, count: number) => `${code} is a code of the new classification (NAF 2025). In the old one, used by the `
      + `figures of the sectors, it corresponds to ${count} activities according to the table of the Insee. Choose the closest to yours.`,
    yourActivity: 'Your activity',
    noChoice: 'If you choose none, the agent chooses among them from the activity written in your balance sheet.',
    noEquivalent: (code: string) => `${code} is a code of the new classification (NAF 2025). The Insee gives it no equivalent in the `
      + 'old one, used by the figures of the sectors. Type a code of the old one; otherwise Echo proposes one from your balance sheet.',
    ceased: 'Company ceased according to Sirene',
    source: (date: string) => `Sirene register, consulted on ${date}`,
    unknown: 'not given',
    close: (count: number) => count > 1 ? `${count} close activities` : '1 close activity',
    compared: (naf: string) => `The analysis compares your company with the whole class ${naf}. For another comparison, type `
      + 'the code of an activity of another class.',
    noClose: 'Echo found no close activity.',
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
  viewer: {
    open: 'Show in the PDF:',
    title: (document: string, page: number) => `${document}, page ${page}`,
    loading: 'Opening the page…',
    highlighted: {
      value: (label: string) => `The line “${label}” is highlighted, with the amount used.`,
      line: (label: string) => `The line “${label}” is highlighted.`,
      none: (label: string) => `Look for the line “${label}” on this page: Echo could not highlight it.`,
    },
    copy: 'The highlight is made in a copy: your file does not change.',
    newTab: 'New tab',
    close: 'Close',
    noViewer: 'This browser does not show PDF files in the page.',
    openPdf: 'Open the PDF',
    unavailable: (page: number, label: string) =>
      `Echo no longer has this PDF in memory. Open your file at page ${page} and look for the line “${label}”.`,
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
  simulation: {
    open: 'What if…? Simulate a change',
    subtitle: 'A price, a quantity or a cost that changes: what the margin would become.',
    loading: 'Reading the amounts of the balance sheet…',
    intro: 'Move a slider. Echo computes again with the amounts of your balance sheet, without artificial intelligence. '
      + 'Your balance sheet and your report do not change.',
    levers: {
      selling_price_pct: { name: 'Selling price', help: 'For the same quantities sold.' },
      volume_pct: { name: 'Quantities sold', help: 'The sales and the cost of goods move together.' },
      purchase_cost_pct: { name: 'Purchase cost of goods', help: 'What your suppliers ask, for the same quantities.' },
      other_costs_pct: { name: 'Outside costs and wages', help: 'Rent, transport, fees, wages and social contributions.' },
    },
    leverMissing: 'Outside costs and wages cannot be simulated: some lines of the balance sheet are missing or not consistent.',
    onlyGross: 'Only the first margin can be simulated: the result of the current activity is missing in the balance sheet, or not '
      + 'consistent.',
    reset: 'Back to my balance sheet',
    margins: 'The two margins, in your balance sheet and in the simulation',
    real: 'Your balance sheet',
    simulated: 'Simulation',
    points: (text, size) => `${text} ${size === 1 ? 'point' : 'points'}`,
    noChange: 'No change yet: the simulation is equal to your balance sheet.',
    table: 'The details, on the latest financial year',
    line: 'Amount',
    amounts: {
      revenue: 'Sales',
      cost_of_goods_sold: 'Cost of goods',
      gross_profit: 'Left after the cost of goods',
      other_costs: 'Outside costs and wages',
      operating_income: 'Result of day-to-day business',
    },
    assumptions: [
      'It is a computation on your latest financial year, not a forecast: your customers may react to a price.',
      'Outside costs and wages do not follow the quantities sold. The other lines of the balance sheet do not move.',
      'The tax is not computed again, so the final profit is not simulated.',
    ],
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
      dashboard: 'Dashboard',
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
  dashboard: {
    cards: 'Key figures',
    from: 'Where does this figure come from?',
    hidden: (count: number) => (count === 1 ? '1 other figure is in the previous tabs.' : `${count} other figures are in the previous tabs.`),
    chartsTitle: 'In charts',
    charts: {
      revenue: {
        title: 'Sales, over two years',
        note: (text, value) => (value > 0 ? `Up ${text} in one year.` : value < 0 ? `Down ${text} in one year.` : 'Stable over one year.'),
      },
      margins: {
        title: 'What is left of the sales, step by step',
        note: () => 'As a share of sales: 20% means 20 kept for 100 sold.',
      },
      shortTerm: {
        title: 'Short term: what the company owns, what it owes',
        note: (text) => `It owns ${text} for every 1 it owes.`,
      },
      days: {
        title: 'Customers, stock and suppliers, in days',
        note: () => 'Balances at the end of the accounting year, not the real payment times.',
      },
    },
    rows: {
      previousYear: 'Previous year',
      currentYear: 'This year',
      grossMargin: 'Once the cost of goods is deducted',
      operatingMargin: 'Once all the costs of day-to-day business are deducted',
      netMargin: 'In the end (profit, or loss if negative)',
      owned: 'Owned: inventory, customer invoices, bank…',
      owed: 'Owed in the short term',
      customers: 'Owed by customers, in days of sales',
      stocks: 'In stock, in days of purchases',
      suppliers: 'Owed to suppliers, in days of purchases',
    },
    parts: {
      overdraft: 'Bank (overdraft)',
      suppliers: 'Suppliers',
      taxes: 'Taxes and social contributions',
      other: 'Other debts',
    },
    source: (lines: string) => `Source: ${lines}`,
    asPrinted: 'Amounts as written in the balance sheet (in euros, in thousands of euros…).',
    missing: 'Only the figures given by the analysis are drawn: a chart or a bar may be missing.',
    empty: 'No dashboard: no figure of this year was computed by the code. Those written in the findings are not repeated here.',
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
  bank: {
    print: 'Print or save as PDF',
    printHelp: 'A simple report to show to your bank. For a PDF file, choose “Save as PDF” in the print window. Echo sends '
      + 'this report to nobody.',
    why: {
      waiting: 'For your bank. Approve the report first, in the bar “Your approval is required”.',
      rejected: 'You rejected the report: it cannot be printed from here.',
      none: 'This analysis did not ask for your approval of a report: it cannot be printed from here.',
    },
    status: {
      approved: 'Approved by the user',
      waiting: 'Not approved',
      rejected: 'Rejected by the user',
      none: 'Without approval',
    },
    empty: 'This document is empty: the report is printed only once it is approved.',
    fictitious: 'Contains fictitious data (demo)',
    title: 'Balance sheet analysis report',
    document: (names: string) => `Document analysed: ${names}`,
    printedOn: (date: string) => `Printed with Echo on ${date}`,
    figures: 'Key figures',
    columns: { name: 'Indicator', value: 'Latest financial year', source: 'Page of the balance sheet' },
    sector: 'Comparison with the sector',
    leftOut: 'The findings on the internal data are not in this document.',
    methodFigures: 'The key figures are computed by a program, on the lines of the balance sheet found by an artificial '
      + 'intelligence: check them on the page given.',
    method: 'The sentences, and the figures they give, are written by an artificial intelligence: an accountant must '
      + 'check them before any decision.',
    fileName: 'Echo report',
  },
  toolbar: {
    label: 'File',
    home: 'New balance sheet',
    load: 'Load an analysis',
    loadTitle: 'Reopen a saved analysis (.json file)',
    save: 'Save the analysis',
    saveTitle: 'Keep this analysis in a file, to open it again later',
  },
  image: {
    attach: 'Attach an image',
    subtitle: 'Answers from the attached image',
    preparing: 'Preparing the image…',
    attached: (name: string) => `Attached image: ${name}`,
    scope: 'Your questions are about this image, not about the analysis.',
    note: 'It is sent to an outside AI service.',
    remove: 'Remove',
    placeholder: 'Ask a question about the image…',
    problems: {
      too_heavy: 'This image is over 30 MB: choose a lighter one.',
      unreadable: 'Your browser cannot open this image. Save it as a JPEG or a PNG, then attach it again.',
    },
    refused: 'The model could not read this image. Try another photo, sharper or smaller.',
  },
  chat: {
    toolLabel: {
      lire_document: 'PDF re-reading',
      calculer: 'calculate',
      rechercher_rag: 'internal search (fictitious data)',
      image: 'reading of an image',
    },
    thinking: 'Echo is thinking…',
    working: 'In progress: ',
    reconnecting: 'Connection lost: Echo is finishing its answer…',
    cut: 'The connection was cut before the end of the answer. Nothing was kept: send the question again.',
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
    restored: 'The messages in grey come from the file you loaded. Echo does not remember them: tell it again what matters for your '
      + 'question.',
    fromFile: '(loaded file)',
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
  dictation: {
    start: 'Dictate the question, in French',
    stop: 'Stop and write the text',
    cancel: 'Cancel',
    asking: 'If the browser asks, allow the microphone.',
    recording: 'Recording: speak French.',
    time: (seconds: number, max: number) => `${seconds} s of ${max}.`,
    recordingNote: 'When you stop, your voice is sent to an outside dictation service. Echo does not keep it.',
    transcribing: 'Echo is writing what you said…',
    added: 'Text added. Read it before you send it, above all the figures and the names.',
    stub: 'Demonstration mode: this text is fictitious, the real dictation is not plugged in.',
    problems: {
      denied: 'The microphone is blocked. Allow it with the icon on the left of the page address, then try again. You '
        + 'can also type your question.',
      noMicrophone: 'No microphone found. Plug one in, then try again. You can also type your question.',
      busyMicrophone: 'The microphone is already in use, or does not answer. Close the other application, then try again.',
      unsupported: 'Dictation is not possible in this browser. Type your question.',
      silent: 'Echo heard nothing. Move closer to the microphone, then try again.',
      tooLong: 'Recording too long: one minute at most.',
      notAvailable: 'Dictation is not available on this installation. Type your question.',
      rateLimited: 'The dictation service is under heavy load. Try again in a moment.',
      timeout: 'The dictation service takes too long to answer. Try again.',
      apiDown: 'Echo no longer answers. Check that it is running, then try again.',
      failed: 'Dictation did not work. Try again, or type your question.',
    },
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
    notSaved: 'Echo cannot read this file. Choose the one you downloaded with “Save the analysis” (.json).',
    apiDown: 'The Echo API is not responding. Start it with “python backend/api.py”, then reload the page.',
    chatRateTitle: 'Service under heavy load',
    chatRateMessage: 'The analysis service is receiving too many requests. Try again in a minute.',
    chatTitle: 'Question not processed',
    chatProvider: `The analysis service could not answer. Try again; if the problem persists, contact ${EN_ADMIN}.`,
  },
  readAloud: {
    toggle: 'Voice answers',
    toggleNote: 'When on, each new answer is read aloud, in French.',
    listen: 'Listen to the answer',
    listenShort: 'Listen',
    stop: 'Stop the voice',
    stopShort: 'Stop',
    preparing: 'Preparing the voice…',
    speaking: 'Echo is reading the answer.',
    stub: 'Demonstration mode: this sound is fictitious, the real voice is not plugged in.',
    problems: {
      notAvailable: 'The voice is not available on this installation. The answer stays written above.',
      rateLimited: 'The voice service is under heavy load. Try again in a moment.',
      timeout: 'The voice service takes too long to answer. Try again.',
      apiDown: 'Echo no longer answers. Check that it is running, then try again.',
      blocked: 'The browser blocked the sound. Click “Listen”, below the answer.',
      failed: 'The voice did not work. Try again, or read the answer above.',
    },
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
