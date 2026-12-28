"""Apply account and session rules without using a web framework."""

from datetime import UTC, datetime

from pulso.application.ports import (
    AuthRepositoryPort,
    PasswordHasherPort,
    SessionTokenPort,
)
from pulso.domain.exceptions import EmailAlreadyRegistered, InvalidCredentials
from pulso.domain.records import AccessTokenData, UserData


class AuthService:
    """Register accounts and manage their access sessions."""

    def __init__(
        self,
        *,
        accounts: AuthRepositoryPort,
        passwords: PasswordHasherPort,
        tokens: SessionTokenPort,
    ) -> None:
        """Receive account storage and security tools."""

        # Keep the interfaces used for account and session operations.
        self._accounts = accounts
        self._passwords = passwords
        self._tokens = tokens

    def register(self, *, email: str, password: str) -> UserData:
        """Create an account after checking its email address."""

        # Use one email format for lookups and unique checks.
        normalized_email = email.strip().casefold()

        # Do not create a second account with the same email.
        if self._accounts.get_user_by_email(normalized_email) is not None:
            raise EmailAlreadyRegistered("An account with this email already exists")

        # Save only a password hash, never the original password.
        password_hash = self._passwords.hash_password(password)
        return self._accounts.create_user(
            email=normalized_email,
            password_hash=password_hash,
        )

    def login(self, *, email: str, password: str) -> AccessTokenData:
        """Check a password and create a new access session."""

        # Find the account using the normalized email address.
        account = self._accounts.get_user_by_email(email.strip().casefold())

        # Use the same error for unknown emails and incorrect passwords.
        if account is None or not self._passwords.verify_password(password, account[1]):
            raise InvalidCredentials("Email or password is incorrect")

        # Create a random token and store only its digest.
        raw_token, token_hash, expires_at = self._tokens.issue()
        self._accounts.create_session(
            user_id=account[0].id,
            token_hash=token_hash,
            expires_at=expires_at,
        )
        return AccessTokenData(
            access_token=raw_token,
            expires_at=expires_at,
            user=account[0],
        )

    def authenticate(self, token: str) -> UserData:
        """Return the account linked to an active access token."""

        # Reject missing, expired, or revoked sessions.
        user = self._accounts.get_user_for_session(
            token_hash=self._tokens.digest(token),
            now=datetime.now(UTC),
        )
        if user is None:
            raise InvalidCredentials("Access token is invalid or expired")
        return user

    def logout(self, token: str) -> None:
        """Revoke the access token used by the current request."""

        # A revoked token cannot be used for another request.
        self._accounts.revoke_session(
            token_hash=self._tokens.digest(token),
            now=datetime.now(UTC),
        )
