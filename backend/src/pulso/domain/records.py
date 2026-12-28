"""Represent business records without importing a database library."""

from dataclasses import dataclass
from datetime import date, datetime
from decimal import Decimal
from typing import Literal
from uuid import UUID


@dataclass(frozen=True, slots=True)
class IngredientData:
    """Hold the ingredient fields used by business services."""

    id: UUID
    business_id: UUID
    name: str
    base_unit: str
    current_unit_price: Decimal | None = None


@dataclass(frozen=True, slots=True)
class ExpenseData:
    """Hold a business expense and its accounting period."""

    id: UUID
    business_id: UUID
    category: str
    cost_type: str
    periodicity: str
    amount: Decimal
    period_start: date
    period_end: date


@dataclass(frozen=True, slots=True)
class UserData:
    """Hold public account information without a password hash."""

    id: UUID
    email: str
    display_name: str | None = None


@dataclass(frozen=True, slots=True)
class BusinessData:
    """Hold the public fields of a business."""

    id: UUID
    name: str
    currency: str
    business_type: str
    preferences: dict[str, object]


BusinessRole = Literal["owner", "admin", "member"]


@dataclass(frozen=True, slots=True)
class BusinessMemberData:
    """Hold a user's role in one business."""

    user_id: UUID
    email: str
    role: BusinessRole


@dataclass(frozen=True, slots=True)
class AccessTokenData:
    """Hold a new access token and its expiration time."""

    access_token: str
    expires_at: datetime
    user: UserData
