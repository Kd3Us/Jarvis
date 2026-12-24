"""Agent errors, built on the existing EchoError hierarchy."""

from services.error_translator import EchoError


class UnknownToolError(EchoError):
    user_message = "Outil inconnu."


class ApprovalNotPendingError(EchoError):
    user_message = "Cette demande de validation n'est plus en attente."
