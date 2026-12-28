"""Provide password hashing and opaque access token tools."""

import base64
import hashlib
import hmac
import secrets
from datetime import UTC, datetime, timedelta


class ScryptPasswordHasher:
    """Hash passwords with the memory-hard scrypt algorithm."""

    _COST = 2**14
    _BLOCK_SIZE = 8
    _PARALLELISM = 1
    _SALT_SIZE = 16
    _KEY_SIZE = 64

    def hash_password(self, password: str) -> str:
        """Return a salted password hash with its safe parameters."""

        # Generate a different random salt for every password.
        salt = secrets.token_bytes(self._SALT_SIZE)
        digest = hashlib.scrypt(
            password.encode("utf-8"),
            salt=salt,
            n=self._COST,
            r=self._BLOCK_SIZE,
            p=self._PARALLELISM,
            dklen=self._KEY_SIZE,
            maxmem=64 * 1024 * 1024,
        )
        salt_text = base64.b64encode(salt).decode("ascii")
        digest_text = base64.b64encode(digest).decode("ascii")
        return f"scrypt${self._COST}${self._BLOCK_SIZE}${self._PARALLELISM}${salt_text}${digest_text}"

    def verify_password(self, password: str, password_hash: str) -> bool:
        """Compare a password with a stored scrypt hash."""

        # Reject malformed hashes before using their parameters.
        parts = password_hash.split("$")
        if len(parts) != 6 or parts[0] != "scrypt":
            return False
        try:
            cost, block_size, parallelism = map(int, parts[1:4])
            salt = base64.b64decode(parts[4], validate=True)
            expected = base64.b64decode(parts[5], validate=True)
        except (ValueError, TypeError):
            return False
        if (
            cost != self._COST
            or block_size != self._BLOCK_SIZE
            or parallelism != self._PARALLELISM
            or len(salt) != self._SALT_SIZE
            or len(expected) != self._KEY_SIZE
        ):
            return False

        # Use a constant-time comparison to check the derived value.
        actual = hashlib.scrypt(
            password.encode("utf-8"),
            salt=salt,
            n=cost,
            r=block_size,
            p=parallelism,
            dklen=len(expected),
            maxmem=64 * 1024 * 1024,
        )
        return hmac.compare_digest(actual, expected)


class OpaqueSessionTokenIssuer:
    """Create random bearer tokens that expire and can be revoked."""

    def __init__(self, ttl_minutes: int = 60) -> None:
        """Set the lifetime for new access tokens."""

        # Keep the token lifetime within a safe and useful range.
        if not 5 <= ttl_minutes <= 1440:
            raise ValueError("Access token lifetime must be between 5 and 1440 minutes")
        self._ttl = timedelta(minutes=ttl_minutes)

    def issue(self) -> tuple[str, str, datetime]:
        """Create a random token and return only its digest for storage."""

        # Generate enough random data to make guessing impractical.
        token = secrets.token_urlsafe(32)
        return token, self.digest(token), datetime.now(UTC) + self._ttl

    @staticmethod
    def digest(token: str) -> str:
        """Return a SHA-256 digest of a bearer token."""

        return hashlib.sha256(token.encode("utf-8")).hexdigest()
