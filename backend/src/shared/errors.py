"""Domain errors. They know nothing about HTTP: src/routes/errors.py maps them to status codes."""


class DomainError(Exception):
    """Base class; the message is safe to show to the API client."""


class NotFoundError(DomainError):
    pass


class ConflictError(DomainError):
    pass


class ServiceUnavailableError(DomainError):
    """A component (embedding model, LLM, agent) is disabled or not loaded."""


class AuthError(DomainError):
    """Bad credentials or an invalid / expired / revoked token (401)."""


class ForbiddenError(DomainError):
    """Authenticated, but not allowed (403)."""


class QuotaExceededError(DomainError):
    """A per-user usage limit is reached (429)."""


class InvalidRequestError(DomainError):
    """A well-formed request whose combination of values is not allowed (422)."""
