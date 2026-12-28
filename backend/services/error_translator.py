from enum import Enum

import groq
from providers.errors import (
    KIND_CONTEXT_LENGTH,
    ProviderConnectionError,
    ProviderHTTPError,
    ProviderStreamError,
    ProviderTimeout,
)


# ---------- Error codes (sent to the frontend) ----------
class ErrorCode(str, Enum):
    UNKNOWN = "UNKNOWN"
    AUTH_INVALID = "AUTH_INVALID"
    RATE_LIMIT = "RATE_LIMIT"
    PROVIDER_TIMEOUT = "PROVIDER_TIMEOUT"
    PROVIDER_UNAVAILABLE = "PROVIDER_UNAVAILABLE"
    REQUEST_TOO_LARGE = "REQUEST_TOO_LARGE"
    # Together (JAR-02)
    CREDIT_EXHAUSTED = "CREDIT_EXHAUSTED"
    MODEL_ACCESS_DENIED = "MODEL_ACCESS_DENIED"
    MODEL_NOT_FOUND = "MODEL_NOT_FOUND"


# ---------- Echo errors ----------
class EchoError(Exception):
    """Base of the Echo errors: a stable code + a fixed message for the user."""
    code: ErrorCode = ErrorCode.UNKNOWN
    user_message: str = "Une erreur est survenue, réessayez plus tard."

    def __init__(self) -> None:
        super().__init__(self.user_message)


class AuthError(EchoError):
    code = ErrorCode.AUTH_INVALID
    user_message = "Clé API invalide ou accès refusé."


class RateLimitError(EchoError):
    code = ErrorCode.RATE_LIMIT
    user_message = "Trop de requêtes, réessayez dans quelques instants."


class ProviderTimeoutError(EchoError):
    code = ErrorCode.PROVIDER_TIMEOUT
    user_message = "Le service met trop de temps à répondre, réessayez."


class ProviderUnavailableError(EchoError):
    code = ErrorCode.PROVIDER_UNAVAILABLE
    user_message = "Le service est injoignable, vérifiez votre connexion."


class RequestTooLargeError(EchoError):
    """HTTP 413: a single request exceeds, on its own, the model's tokens-per-minute limit."""
    code = ErrorCode.REQUEST_TOO_LARGE
    user_message = "Requête trop volumineuse pour la limite de tokens du modèle : relancez l'analyse."


class CreditExhaustedError(EchoError):
    """Together HTTP 402: the organization's balance is exhausted."""
    code = ErrorCode.CREDIT_EXHAUSTED
    user_message = ("Crédit Together épuisé : ajoutez des crédits (jusqu'à 5 minutes de délai après "
                    "un paiement), puis relancez.")


class ModelAccessDeniedError(EchoError):
    """Together HTTP 403: model outside the plan, passthrough models disabled, account blocked."""
    code = ErrorCode.MODEL_ACCESS_DENIED
    user_message = ("Accès refusé au modèle : ce compte Together ne peut pas l'utiliser (plan, ou modèles passthrough "
                    "désactivés). Choisissez-en un autre avec les variables LLM_MODEL du fichier .env.")


class ModelNotFoundError(EchoError):
    """Together HTTP 404: unknown model name."""
    code = ErrorCode.MODEL_NOT_FOUND
    user_message = "Modèle introuvable : vérifiez les variables LLM_MODEL du fichier .env."


# ---------- Translation of the provider errors ----------
AUTH_STATUS: frozenset[int] = frozenset({401, 403})
RATE_LIMIT_STATUS: int = 429
REQUEST_TOO_LARGE_STATUS: int = 413
TIMEOUT_STATUS: frozenset[int] = frozenset({408, 504})


def from_status(status_code: int) -> EchoError:
    """Translate an HTTP status code of the provider into a Echo error.

    >>> type(from_status(401)).__name__
    'AuthError'
    >>> type(from_status(403)).__name__
    'AuthError'
    >>> type(from_status(429)).__name__
    'RateLimitError'
    >>> type(from_status(408)).__name__
    'ProviderTimeoutError'
    >>> type(from_status(504)).__name__
    'ProviderTimeoutError'
    >>> type(from_status(503)).__name__
    'ProviderUnavailableError'
    >>> type(from_status(413)).__name__
    'RequestTooLargeError'
    """
    if status_code in AUTH_STATUS:
        return AuthError()
    if status_code == RATE_LIMIT_STATUS:
        return RateLimitError()
    if status_code == REQUEST_TOO_LARGE_STATUS:
        return RequestTooLargeError()
    if status_code in TIMEOUT_STATUS:
        return ProviderTimeoutError()
    if status_code >= 500:
        return ProviderUnavailableError()
    return EchoError()


# Together: 403 = access to the model (not the key), 404 = unknown model, 524 = Cloudflare timeout
TOGETHER_TIMEOUT_STATUS: frozenset[int] = frozenset({408, 504, 524})


def from_provider_status(status_code: int, kind: str = "") -> EchoError:
    """Translate a Together HTTP status code (``ProviderHTTPError``) into a Echo error.

    >>> [type(from_provider_status(s)).__name__ for s in (401, 402, 403, 404)]
    ['AuthError', 'CreditExhaustedError', 'ModelAccessDeniedError', 'ModelNotFoundError']
    >>> type(from_provider_status(400, "context_length_exceeded")).__name__
    'RequestTooLargeError'
    >>> [type(from_provider_status(s)).__name__ for s in (429, 524, 529)]
    ['RateLimitError', 'ProviderTimeoutError', 'ProviderUnavailableError']
    """
    if status_code == 401:
        return AuthError()
    if status_code == 402:
        return CreditExhaustedError()
    if status_code == 403:
        return ModelAccessDeniedError()
    if status_code == 404:
        return ModelNotFoundError()
    if status_code == REQUEST_TOO_LARGE_STATUS or kind == KIND_CONTEXT_LENGTH:
        return RequestTooLargeError()
    if status_code == RATE_LIMIT_STATUS:
        return RateLimitError()
    if status_code in TOGETHER_TIMEOUT_STATUS:
        return ProviderTimeoutError()
    if status_code >= 500:
        return ProviderUnavailableError()
    return EchoError()


def translate(exc: BaseException) -> EchoError:
    """Translate an error of the Groq SDK or of the Together provider into a Echo error.

    The raw text of the original exception is never reused.
    At the call site, keep the real cause for the server logs:
    ``raise translate(exc) from exc``.

    >>> import httpx
    >>> req = httpx.Request("POST", "https://api.groq.com")
    >>> type(translate(groq.APITimeoutError(request=req))).__name__
    'ProviderTimeoutError'
    >>> type(translate(groq.APIConnectionError(request=req))).__name__
    'ProviderUnavailableError'
    >>> erreur = translate(RuntimeError("invalid api key gsk_abc123"))
    >>> "gsk_abc123" in erreur.user_message
    False
    >>> erreur.code.value
    'UNKNOWN'
    """
    if isinstance(exc, EchoError):
        return exc
    # Order matters: the timeout is a special case of the network error
    if isinstance(exc, groq.APITimeoutError):
        return ProviderTimeoutError()
    if isinstance(exc, groq.APIConnectionError):
        return ProviderUnavailableError()
    if isinstance(exc, groq.APIStatusError):
        return from_status(exc.status_code)
    # Together (providers/errors.py): a cut stream is treated as an unavailable service
    if isinstance(exc, ProviderTimeout):
        return ProviderTimeoutError()
    if isinstance(exc, (ProviderConnectionError, ProviderStreamError)):
        return ProviderUnavailableError()
    if isinstance(exc, ProviderHTTPError):
        return from_provider_status(exc.status, exc.kind)
    return EchoError()
