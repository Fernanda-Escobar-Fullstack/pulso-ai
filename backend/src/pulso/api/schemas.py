"""Define validated request and response data for the HTTP API."""

from datetime import date, datetime
from decimal import Decimal
from typing import Annotated, Literal
from uuid import UUID

from pydantic import (
    BaseModel,
    BeforeValidator,
    EmailStr,
    Field,
    SecretStr,
    field_validator,
)

from pulso.domain.records import (
    AccessTokenData,
    BusinessData,
    BusinessMemberData,
    ExpenseData,
    IngredientData,
    UserData,
)
from pulso.domain.units import UnitCode, normalize_unit

CanonicalUnit = Annotated[UnitCode, BeforeValidator(normalize_unit)]


class UserResponse(BaseModel):
    """Return public account information."""

    id: UUID
    email: EmailStr
    display_name: str | None = None

    @classmethod
    def from_record(cls, user: UserData) -> "UserResponse":
        """Convert an account record to an API response."""

        return cls(id=user.id, email=user.email, display_name=user.display_name)


class RegisterRequest(BaseModel):
    """Validate a new account registration."""

    display_name: str | None = Field(default=None, min_length=1, max_length=120)
    email: EmailStr
    password: SecretStr = Field(min_length=12, max_length=128)


class LoginRequest(BaseModel):
    """Validate an account login request."""

    email: EmailStr
    password: SecretStr = Field(min_length=12, max_length=128)


class TokenResponse(BaseModel):
    """Return a bearer token and its expiration time."""

    access_token: str
    token_type: Literal["bearer"] = "bearer"
    expires_at: datetime
    user: UserResponse

    @classmethod
    def from_record(cls, token: AccessTokenData) -> "TokenResponse":
        """Convert an issued session to an API response."""

        return cls(
            access_token=token.access_token,
            expires_at=token.expires_at,
            user=UserResponse.from_record(token.user),
        )


class BusinessCreateRequest(BaseModel):
    """Validate a new business."""

    name: str = Field(min_length=2, max_length=160)
    business_type: str = Field(default="food_business", min_length=2, max_length=80)
    currency: str = Field(default="BOB", pattern=r"^[A-Z]{3}$")
    preferences: dict[str, object] = Field(default_factory=dict)

    @field_validator("name", mode="before")
    @classmethod
    def clean_name(cls, value: str) -> str:
        """Remove extra spaces before checking a business name."""

        return value.strip()


class BusinessUpdateRequest(BaseModel):
    """Validate updated business details."""

    name: str = Field(min_length=2, max_length=160)
    business_type: str = Field(default="food_business", min_length=2, max_length=80)
    currency: str = Field(pattern=r"^[A-Z]{3}$")
    preferences: dict[str, object] = Field(default_factory=dict)

    @field_validator("name", mode="before")
    @classmethod
    def clean_name(cls, value: str) -> str:
        """Remove extra spaces before checking a business name."""

        return value.strip()


class BusinessResponse(BaseModel):
    """Return public business information."""

    id: UUID
    name: str
    business_type: str
    currency: str
    preferences: dict[str, object]

    @classmethod
    def from_record(cls, business: BusinessData) -> "BusinessResponse":
        """Convert a business record to an API response."""

        return cls(
            id=business.id,
            name=business.name,
            business_type=business.business_type,
            currency=business.currency,
            preferences=business.preferences,
        )


class BusinessMemberCreateRequest(BaseModel):
    """Validate a new business membership."""

    email: EmailStr
    role: Literal["admin", "member"]


class BusinessMemberRoleRequest(BaseModel):
    """Validate a member role change."""

    role: Literal["admin", "member"]


class BusinessMemberResponse(BaseModel):
    """Return a user's role in a business."""

    user_id: UUID
    email: EmailStr
    role: Literal["owner", "admin", "member"]

    @classmethod
    def from_record(cls, member: BusinessMemberData) -> "BusinessMemberResponse":
        """Convert a membership record to an API response."""

        return cls(user_id=member.user_id, email=member.email, role=member.role)


class IngredientCreateRequest(BaseModel):
    """Validate a new ingredient."""

    name: str = Field(min_length=1, max_length=160)
    base_unit: CanonicalUnit
    unit_price: Decimal | None = Field(
        default=None, ge=0, max_digits=18, decimal_places=6
    )


class IngredientUpdateRequest(BaseModel):
    """Validate current ingredient facts without changing historical transactions."""

    name: str = Field(min_length=1, max_length=160)
    base_unit: CanonicalUnit | None = None
    unit_price: Decimal | None = Field(
        default=None, ge=0, max_digits=18, decimal_places=6
    )


class IngredientResponse(BaseModel):
    """Return an ingredient and its business identifier."""

    id: UUID
    business_id: UUID
    name: str
    base_unit: str
    current_unit_price: Decimal | None = None

    @classmethod
    def from_record(cls, ingredient: IngredientData) -> "IngredientResponse":
        """Convert an ingredient record to an API response."""

        return cls(
            id=ingredient.id,
            business_id=ingredient.business_id,
            name=ingredient.name,
            base_unit=normalize_unit(ingredient.base_unit),
            current_unit_price=ingredient.current_unit_price,
        )


class ExpenseCreateRequest(BaseModel):
    """Validate a new expense."""

    category: str = Field(min_length=1, max_length=80)
    cost_type: Literal["fixed", "variable"] = "fixed"
    periodicity: Literal["one_time", "weekly", "monthly", "yearly"] = "monthly"
    amount: Decimal = Field(ge=0, max_digits=18, decimal_places=2)
    period_start: date
    period_end: date


class ExpenseUpdateRequest(BaseModel):
    """Validate the supplied expense changes."""

    category: str | None = Field(default=None, min_length=1, max_length=80)
    cost_type: Literal["fixed", "variable"] | None = None
    periodicity: Literal["one_time", "weekly", "monthly", "yearly"] | None = None
    amount: Decimal | None = Field(default=None, ge=0, max_digits=18, decimal_places=2)
    period_start: date | None = None
    period_end: date | None = None


class ExpenseResponse(BaseModel):
    """Return an expense and its accounting period."""

    id: UUID
    business_id: UUID
    category: str
    cost_type: str
    periodicity: str
    amount: Decimal
    period_start: date
    period_end: date

    @classmethod
    def from_record(cls, expense: ExpenseData) -> "ExpenseResponse":
        """Convert an expense record to an API response."""

        return cls(
            id=expense.id,
            business_id=expense.business_id,
            category=expense.category,
            cost_type=expense.cost_type,
            periodicity=expense.periodicity,
            amount=expense.amount,
            period_start=expense.period_start,
            period_end=expense.period_end,
        )


class ErrorDetail(BaseModel):
    """Describe an API error without exposing internal data."""

    code: str
    message: str
    details: list[dict[str, str]] | None = None


class ErrorResponse(BaseModel):
    """Wrap API errors in one response structure."""

    error: ErrorDetail
