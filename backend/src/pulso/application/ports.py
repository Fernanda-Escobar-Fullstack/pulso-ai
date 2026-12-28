"""Define the interfaces used by business logic."""

from datetime import date, datetime
from decimal import Decimal
from typing import Protocol
from uuid import UUID

from pulso.domain.records import (
    BusinessData,
    BusinessMemberData,
    BusinessRole,
    ExpenseData,
    IngredientData,
    UserData,
)


class BusinessAccessPort(Protocol):
    """Check whether a user can access a business."""

    def require_reader(self, *, user_id: UUID, business_id: UUID) -> None:
        """Raise an error when the user cannot read the business."""
        ...

    def require_editor(self, *, user_id: UUID, business_id: UUID) -> None:
        """Raise an error when the user cannot change business data."""
        ...

    def require_owner(self, *, user_id: UUID, business_id: UUID) -> None:
        """Raise an error when the user is not the business owner."""
        ...


class IngredientRepositoryPort(Protocol):
    """Read and save ingredients within one business."""

    def create(self, *, business_id: UUID, name: str, base_unit: str) -> IngredientData:
        """Save a new ingredient for the business."""
        ...

    def get(self, *, business_id: UUID, ingredient_id: UUID) -> IngredientData:
        """Load an ingredient only from the given business."""
        ...

    def list_for_business(self, *, business_id: UUID) -> list[IngredientData]:
        """List only the ingredients owned by this business."""
        ...

    def rename(
        self, *, business_id: UUID, ingredient_id: UUID, name: str
    ) -> IngredientData:
        """Change the name of a matching ingredient."""
        ...

    def edit(
        self,
        *,
        business_id: UUID,
        ingredient_id: UUID,
        name: str,
        base_unit: str | None,
        unit_price: Decimal | None,
    ) -> IngredientData:
        """Edit current facts and append a price without rewriting history."""
        ...

    def delete(self, *, business_id: UUID, ingredient_id: UUID) -> None:
        """Delete an ingredient that belongs to the business."""
        ...


class ExpenseRepositoryPort(Protocol):
    """Read and save expenses for one business."""

    def create(
        self,
        *,
        business_id: UUID,
        category: str,
        cost_type: str,
        periodicity: str,
        amount: Decimal,
        period_start: date,
        period_end: date,
    ) -> ExpenseData:
        """Save an expense for the requested accounting period."""
        ...

    def get(self, *, business_id: UUID, expense_id: UUID) -> ExpenseData:
        """Load only an expense in the given business."""
        ...

    def list_for_business(self, *, business_id: UUID) -> list[ExpenseData]:
        """List only the expenses owned by this business."""
        ...

    def update(
        self,
        *,
        business_id: UUID,
        expense_id: UUID,
        category: str,
        cost_type: str,
        periodicity: str,
        amount: Decimal,
        period_start: date,
        period_end: date,
    ) -> ExpenseData:
        """Update an expense within the same business."""
        ...

    def delete(self, *, business_id: UUID, expense_id: UUID) -> None:
        """Delete an expense that belongs to the business."""
        ...


class AuthRepositoryPort(Protocol):
    """Read accounts and manage stored access sessions."""

    def get_user_by_email(self, email: str) -> tuple[UserData, str] | None:
        """Find an account and return its password hash."""
        ...

    def get_user_by_id(self, user_id: UUID) -> UserData | None:
        """Find an account by its identifier."""
        ...

    def create_user(self, *, email: str, password_hash: str) -> UserData:
        """Create an account with a password hash."""
        ...

    def create_session(
        self, *, user_id: UUID, token_hash: str, expires_at: datetime
    ) -> None:
        """Store a hashed access token."""
        ...

    def get_user_for_session(
        self, *, token_hash: str, now: datetime
    ) -> UserData | None:
        """Find the user for a valid and active session."""
        ...

    def revoke_session(self, *, token_hash: str, now: datetime) -> None:
        """Revoke an active session."""
        ...


class BusinessRepositoryPort(Protocol):
    """Store businesses and their user memberships."""

    def create_for_owner(
        self,
        *,
        user_id: UUID,
        name: str,
        currency: str,
        business_type: str,
        preferences: dict[str, object],
    ) -> BusinessData:
        """Create a business and its first owner membership."""
        ...

    def list_for_user(self, *, user_id: UUID) -> list[BusinessData]:
        """List only businesses linked to the user."""
        ...

    def get_by_id(self, business_id: UUID) -> BusinessData:
        """Find a business by its identifier."""
        ...

    def update(
        self,
        *,
        business_id: UUID,
        name: str,
        currency: str,
        business_type: str,
        preferences: dict[str, object],
    ) -> BusinessData:
        """Update the public business details."""
        ...

    def list_members(self, business_id: UUID) -> list[BusinessMemberData]:
        """List the users who belong to a business."""
        ...

    def add_member(
        self, *, business_id: UUID, email: str, role: BusinessRole
    ) -> BusinessMemberData:
        """Add an existing account to a business."""
        ...

    def update_member_role(
        self, *, business_id: UUID, user_id: UUID, role: BusinessRole
    ) -> BusinessMemberData:
        """Change a member's role without changing the owner."""
        ...

    def remove_member(self, *, business_id: UUID, user_id: UUID) -> None:
        """Remove a member who is not the business owner."""
        ...


class PasswordHasherPort(Protocol):
    """Hash passwords and check submitted credentials."""

    def hash_password(self, password: str) -> str:
        """Return a secure password hash."""
        ...

    def verify_password(self, password: str, password_hash: str) -> bool:
        """Check a password against its saved hash."""
        ...


class SessionTokenPort(Protocol):
    """Create and hash opaque access tokens."""

    def issue(self) -> tuple[str, str, datetime]:
        """Return a raw token, its hash, and its expiration time."""
        ...

    def digest(self, token: str) -> str:
        """Return a one-way digest of an access token."""
        ...
