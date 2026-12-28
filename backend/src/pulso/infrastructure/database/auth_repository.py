"""Store accounts and revocable access sessions."""

from datetime import datetime
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from pulso.domain.exceptions import EmailAlreadyRegistered
from pulso.domain.records import UserData
from pulso.infrastructure.database.models import AuthSession, User


class SqlAuthRepository:
    """Read accounts and manage sessions in the current transaction."""

    def __init__(self, session: Session) -> None:
        """Receive the database session used by this request."""

        self._session = session

    @staticmethod
    def _to_domain(user: User) -> UserData:
        """Return public account data without the password hash."""

        return UserData(id=user.id, email=user.email, display_name=user.display_name)

    def get_user_by_email(self, email: str) -> tuple[UserData, str] | None:
        """Find an account by its normalized email address."""

        statement = select(User).where(User.email == email)
        user = self._session.scalar(statement)
        if user is None:
            return None
        return self._to_domain(user), user.password_hash

    def get_user_by_id(self, user_id: UUID) -> UserData | None:
        """Find an account without returning private password data."""

        user = self._session.get(User, user_id)
        return self._to_domain(user) if user is not None else None

    def create_user(self, *, email: str, password_hash: str) -> UserData:
        """Create an account and handle a concurrent duplicate email."""

        user = User(email=email, password_hash=password_hash)
        self._session.add(user)
        try:
            self._session.flush()
        except IntegrityError as error:
            # A unique database constraint also protects concurrent requests.
            raise EmailAlreadyRegistered(
                "An account with this email already exists"
            ) from error
        return self._to_domain(user)

    def create_session(
        self, *, user_id: UUID, token_hash: str, expires_at: datetime
    ) -> None:
        """Store a token digest instead of the raw bearer token."""

        session = AuthSession(
            user_id=user_id,
            token_hash=token_hash,
            expires_at=expires_at,
        )
        self._session.add(session)
        self._session.flush()

    def get_user_for_session(
        self, *, token_hash: str, now: datetime
    ) -> UserData | None:
        """Find the user for a session that is active and not expired."""

        statement = (
            select(User)
            .join(AuthSession, AuthSession.user_id == User.id)
            .where(
                AuthSession.token_hash == token_hash,
                AuthSession.revoked_at.is_(None),
                AuthSession.expires_at > now,
            )
        )
        user = self._session.scalar(statement)
        return self._to_domain(user) if user is not None else None

    def revoke_session(self, *, token_hash: str, now: datetime) -> None:
        """Set the revocation time for a matching active session."""

        statement = select(AuthSession).where(
            AuthSession.token_hash == token_hash,
            AuthSession.revoked_at.is_(None),
        )
        session = self._session.scalar(statement)
        if session is not None:
            session.revoked_at = now
            self._session.flush()
