"""Describe errors that are independent of the web framework."""


class BusinessAccessDenied(Exception):
    """Report that a user cannot access a business."""


class RecordNotFound(Exception):
    """Report that a record does not belong to the requested business."""


class InvalidBusinessData(Exception):
    """Report invalid data before it reaches the database."""


class EmailAlreadyRegistered(Exception):
    """Report that an email address already has an account."""


class InvalidCredentials(Exception):
    """Report invalid or expired authentication credentials."""


class MembershipAlreadyExists(Exception):
    """Report that a user already belongs to the business."""


class ResourceConflict(Exception):
    """Report a database conflict that prevents a requested change."""


class ModelRateLimitExceeded(Exception):
    """Report that the configured model quota is temporarily unavailable."""

    def __init__(self, message: str, *, retry_after_seconds: int | None = None) -> None:
        super().__init__(message)
        self.retry_after_seconds = retry_after_seconds


class AssistantRateLimitExceeded(Exception):
    """Report too many assistant requests from one account and business."""


class ModelProviderUnavailable(Exception):
    """Report a safe model-provider failure without exposing credentials."""
