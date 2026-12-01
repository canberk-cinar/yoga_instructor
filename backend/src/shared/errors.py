"""Domain errors. They know nothing about HTTP: src/routes/errors.py maps them to status codes."""


class DomainError(Exception):
    """Base class; the message is safe to show to the API client."""


class NotFoundError(DomainError):
    pass


class ConflictError(DomainError):
    pass


class ServiceUnavailableError(DomainError):
    """A component (embedding model, LLM, agent) is disabled or not loaded."""
