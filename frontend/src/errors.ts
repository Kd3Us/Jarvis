// Readable errors, in product words. The server messages name the provider or the .env file:
// they stay in the server logs and in the API contract, the screen shows these texts instead.

// How the analysis can go on after the error
export type Retry = 'countdown' | 'now' | 'none'

export interface ErrorText {
  title: string
  message: string
  help: string | null
  retry: Retry
  // Offer « Ouvrir une analyse enregistrée » (the demo can go on without the service)
  offerSaved: boolean
}

const ADMIN = 'l’administrateur de Jarvis'

const ANALYSIS_ERRORS: Record<string, ErrorText> = {
  RATE_LIMIT: {
    title: 'Service très sollicité',
    message: 'Le service d’analyse reçoit trop de demandes en ce moment. L’analyse s’est arrêtée et n’est pas '
      + 'relancée automatiquement.',
    help: null,
    retry: 'countdown',
    offerSaved: true,
  },
  CREDIT_EXHAUSTED: {
    title: 'Service d’analyse momentanément indisponible',
    message: 'Le crédit du service d’analyse est épuisé. L’analyse s’est arrêtée.',
    help: `Prévenez ${ADMIN}, puis relancez l’analyse.`,
    retry: 'now',
    offerSaved: true,
  },
  MODEL_ACCESS_DENIED: {
    title: 'Accès au service d’analyse refusé',
    message: 'Le service d’analyse refuse l’accès avec la configuration actuelle.',
    help: `Contactez ${ADMIN} pour vérifier l’abonnement.`,
    retry: 'none',
    offerSaved: true,
  },
  MODEL_NOT_FOUND: {
    title: 'Service d’analyse mal configuré',
    message: 'Le service d’analyse configuré est introuvable.',
    help: `${ADMIN.charAt(0).toUpperCase()}${ADMIN.slice(1)} doit corriger la configuration de Jarvis.`,
    retry: 'none',
    offerSaved: true,
  },
  AUTH_INVALID: {
    title: 'Accès au service d’analyse refusé',
    message: 'Le service d’analyse a refusé l’identification.',
    help: `Contactez ${ADMIN}.`,
    retry: 'none',
    offerSaved: true,
  },
  REQUEST_TOO_LARGE: {
    title: 'Document trop volumineux pour cette analyse',
    message: 'Une étape de l’analyse a dépassé la taille autorisée.',
    help: null,
    retry: 'now',
    offerSaved: false,
  },
  PROVIDER_TIMEOUT: {
    title: 'Service d’analyse injoignable',
    message: 'Le service d’analyse ne répond pas pour le moment.',
    help: null,
    retry: 'now',
    offerSaved: false,
  },
  PROVIDER_UNAVAILABLE: {
    title: 'Service d’analyse injoignable',
    message: 'Le service d’analyse ne répond pas pour le moment.',
    help: null,
    retry: 'now',
    offerSaved: false,
  },
}

// DOCUMENT_REFUSE, UNKNOWN and any other code: the server message names no provider
export function analysisError(code: string, serverMessage: string): ErrorText {
  return ANALYSIS_ERRORS[code] ?? {
    title: 'Analyse arrêtée',
    message: serverMessage,
    help: null,
    retry: 'none',
    offerSaved: false,
  }
}

// --- HTTP errors of the API (chat and actions of the page) ---------------------------------

export const SETUP_ERROR_MESSAGE = `Le service d’analyse n’est pas configuré. Contactez ${ADMIN}.`

export function chatError(code: string, serverMessage: string): { title: string; message: string } {
  if (code === 'rate_limited') {
    return {
      title: 'Service très sollicité',
      message: 'Le service d’analyse reçoit trop de demandes. Réessayez dans une minute.',
    }
  }
  if (code === 'provider_error') {
    return {
      title: 'Question non traitée',
      message: `Le service d’analyse n’a pas pu répondre. Réessayez ; si le problème persiste, contactez ${ADMIN}.`,
    }
  }
  if (code === 'setup_error') return { title: 'Question non traitée', message: SETUP_ERROR_MESSAGE }
  return { title: 'Question non traitée', message: serverMessage }
}
