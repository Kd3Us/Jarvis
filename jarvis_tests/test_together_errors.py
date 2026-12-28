"""JAR-02: Together errors -> readable Echo errors, messages of the active provider."""

import pytest
from agents import chat
from agents.orchestrator import run_analysis
from analysis_view import (
    AUTH_MESSAGE,
    MISSING_KEY_MESSAGE,
    RATE_LIMIT_MESSAGE,
    TOGETHER_AUTH_MESSAGE,
    TOGETHER_MISSING_KEY_MESSAGE,
    TOGETHER_RATE_LIMIT_MESSAGE,
    auth_message,
    error_message,
    rate_limit_message,
    setup_error_message,
)
from providers.base import LLMProvider
from providers.errors import (
    KIND_CONTEXT_LENGTH,
    KIND_STREAMING_REQUIRED,
    ProviderConnectionError,
    ProviderHTTPError,
    ProviderStreamError,
    ProviderTimeout,
)
from services.error_translator import (
    AuthError,
    CreditExhaustedError,
    EchoError,
    ErrorCode,
    ModelAccessDeniedError,
    ModelNotFoundError,
    ProviderTimeoutError,
    ProviderUnavailableError,
    RateLimitError,
    RequestTooLargeError,
    from_status,
    translate,
)

SECRET = "tgp_v1_should_never_leak_42"


@pytest.mark.unit
@pytest.mark.parametrize(("error", "expected"), [
    (ProviderHTTPError(401), AuthError),
    (ProviderHTTPError(402), CreditExhaustedError),
    (ProviderHTTPError(403), ModelAccessDeniedError),
    (ProviderHTTPError(404), ModelNotFoundError),
    (ProviderHTTPError(400, KIND_STREAMING_REQUIRED), EchoError),
    (ProviderHTTPError(400, KIND_CONTEXT_LENGTH), RequestTooLargeError),
    (ProviderHTTPError(400), EchoError),
    (ProviderHTTPError(413), RequestTooLargeError),
    (ProviderHTTPError(429), RateLimitError),
    (ProviderHTTPError(500), ProviderUnavailableError),
    (ProviderHTTPError(503), ProviderUnavailableError),
    (ProviderHTTPError(529), ProviderUnavailableError),
    (ProviderHTTPError(504), ProviderTimeoutError),
    (ProviderHTTPError(524), ProviderTimeoutError),
    (ProviderTimeout("idle"), ProviderTimeoutError),
    (ProviderTimeout("connect"), ProviderTimeoutError),
    (ProviderStreamError("no_done"), ProviderUnavailableError),
    (ProviderConnectionError("OSError"), ProviderUnavailableError),
])
def test_together_errors_are_translated(error, expected):
    assert type(translate(error)) is expected


@pytest.mark.unit
def test_new_codes_and_readable_messages():
    assert CreditExhaustedError().code == ErrorCode.CREDIT_EXHAUSTED
    assert ModelAccessDeniedError().code == ErrorCode.MODEL_ACCESS_DENIED
    assert ModelNotFoundError().code == ErrorCode.MODEL_NOT_FOUND
    assert "crédit" in CreditExhaustedError().user_message.lower()
    assert "passthrough" in ModelAccessDeniedError().user_message
    # Another model, and not another option of the account (D64). No variable is named: a voice model has its own
    assert ".env" in ModelAccessDeniedError().user_message and "LLM_MODEL" not in ModelAccessDeniedError().user_message
    assert "LLM_MODEL" in ModelNotFoundError().user_message


@pytest.mark.unit
def test_groq_statuses_keep_their_meaning():
    assert type(from_status(403)) is AuthError   # Groq 403: key refused, unchanged


# --- messages of the active provider -----------------------------------------------------------


@pytest.mark.unit
def test_groq_keeps_its_quota_and_key_messages():
    assert rate_limit_message() == RATE_LIMIT_MESSAGE
    assert auth_message() == AUTH_MESSAGE
    assert chat.chat_rate_limit_message() == chat.CHAT_RATE_LIMIT_MESSAGE


@pytest.mark.unit
def test_together_messages_never_talk_about_the_groq_quota(monkeypatch):
    monkeypatch.setenv("LLM_PROVIDER", "together")
    for message in (rate_limit_message(), auth_message(), chat.chat_rate_limit_message()):
        assert "Groq" not in message and "8 000" not in message
    assert rate_limit_message() == TOGETHER_RATE_LIMIT_MESSAGE
    assert auth_message() == TOGETHER_AUTH_MESSAGE
    assert chat.chat_rate_limit_message() == chat.TOGETHER_CHAT_RATE_LIMIT_MESSAGE


@pytest.mark.unit
def test_a_missing_together_key_has_its_own_message():
    error = ValueError("TOGETHER_API_KEY absente : ajoute-la dans le fichier .env")
    assert setup_error_message(error) == TOGETHER_MISSING_KEY_MESSAGE
    assert setup_error_message(ValueError("GROQ_KEY absente")) == MISSING_KEY_MESSAGE


@pytest.mark.unit
def test_the_running_label_mentions_groq_only_on_groq(monkeypatch):
    from app import running_label

    assert "Groq" in running_label()
    monkeypatch.setenv("LLM_PROVIDER", "together")
    assert "Groq" not in running_label()


# --- analysis and chat -------------------------------------------------------------------------


class FailingLLM(LLMProvider):
    def __init__(self, error):
        self.error = error

    def complete(self, messages, params=None, tools=None):
        raise self.error

    def stream(self, messages, params=None):
        raise self.error


@pytest.mark.integration
@pytest.mark.parametrize(("error", "code"), [
    (ProviderHTTPError(402), "CREDIT_EXHAUSTED"),
    (ProviderHTTPError(403), "MODEL_ACCESS_DENIED"),
    (ProviderHTTPError(404), "MODEL_NOT_FOUND"),
    (ProviderStreamError("cut"), "PROVIDER_UNAVAILABLE"),
])
def test_a_together_failure_ends_the_analysis_with_a_readable_message(monkeypatch, error, code):
    monkeypatch.setenv("LLM_PROVIDER", "together")
    result = run_analysis("Analyse", FailingLLM(error))
    assert result.error_code == code
    assert error_message(result) == translate(error).user_message
    assert SECRET not in result.answer


@pytest.mark.integration
@pytest.mark.parametrize(("error", "status", "code"), [
    (ProviderHTTPError(402), 502, "provider_error"),
    (ProviderHTTPError(403), 502, "provider_error"),
    (ProviderHTTPError(404), 502, "provider_error"),
    (ProviderHTTPError(401), 502, "provider_error"),
    (ProviderHTTPError(400, KIND_STREAMING_REQUIRED), 502, "provider_error"),
    (ProviderHTTPError(429), 429, "rate_limited"),
    (ProviderTimeout("idle"), 504, "timeout"),
    (ProviderStreamError("cut"), 503, "provider_unavailable"),
])
def test_a_together_chat_failure_is_a_readable_http_error(monkeypatch, error, status, code):
    import api

    monkeypatch.setenv("LLM_PROVIDER", "together")
    api_error = api.chat_provider_error(error)
    assert (api_error.status, api_error.code) == (status, code)
    assert "Groq" not in api_error.message
