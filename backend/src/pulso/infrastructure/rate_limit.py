"""Limit assistant requests without storing message content."""

from collections import defaultdict, deque
from threading import Lock
from time import monotonic
from uuid import UUID

from pulso.domain.exceptions import AssistantRateLimitExceeded


class InMemoryAssistantRateLimiter:
    """Apply a small fixed-window limit per user and business."""

    def __init__(self, *, request_limit: int, window_seconds: int) -> None:
        """Configure the maximum requests allowed inside one time window."""

        self._request_limit = request_limit
        self._window_seconds = window_seconds
        self._requests: dict[tuple[UUID, UUID], deque[float]] = defaultdict(deque)
        self._lock = Lock()

    def check(self, *, user_id: UUID, business_id: UUID) -> None:
        """Reject a request when the account has exhausted its window."""

        now = monotonic()
        oldest_allowed = now - self._window_seconds
        key = (user_id, business_id)
        with self._lock:
            attempts = self._requests[key]
            while attempts and attempts[0] <= oldest_allowed:
                attempts.popleft()
            if len(attempts) >= self._request_limit:
                raise AssistantRateLimitExceeded(
                    "Has enviado demasiadas solicitudes. Espera un momento antes de continuar."
                )
            attempts.append(now)
