"""Agent errors, built on the existing JarvisError hierarchy."""

from services.error_translator import JarvisError


class UnknownToolError(JarvisError):
    user_message = "Outil inconnu."


class ApprovalNotPendingError(JarvisError):
    user_message = "Cette demande de validation n'est plus en attente."
