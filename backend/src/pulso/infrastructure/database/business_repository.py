"""Store businesses and the users who belong to them."""

from typing import cast
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from pulso.domain.exceptions import (
    InvalidBusinessData,
    MembershipAlreadyExists,
    RecordNotFound,
)
from pulso.domain.records import BusinessData, BusinessMemberData, BusinessRole
from pulso.infrastructure.database.models import Business, Membership, User


class SqlBusinessRepository:
    """Save business data and membership roles in one transaction."""

    def __init__(self, session: Session) -> None:
        """Receive the database session used by this request."""

        self._session = session

    @staticmethod
    def _to_business(business: Business) -> BusinessData:
        """Return the public fields of a business."""

        return BusinessData(
            id=business.id,
            name=business.name,
            currency=business.currency,
            business_type=business.business_type,
            preferences=business.preferences,
        )

    @staticmethod
    def _to_member(user: User, membership: Membership) -> BusinessMemberData:
        """Return a member without exposing account secrets."""

        return BusinessMemberData(
            user_id=user.id,
            email=user.email,
            role=cast(BusinessRole, membership.role),
        )

    def create_for_owner(
        self,
        *,
        user_id: UUID,
        name: str,
        currency: str,
        business_type: str,
        preferences: dict[str, object],
    ) -> BusinessData:
        """Create a business and its owner membership together."""

        business = Business(
            name=name,
            currency=currency,
            business_type=business_type,
            preferences=preferences,
        )
        self._session.add(business)
        self._session.flush()
        membership = Membership(user_id=user_id, business_id=business.id, role="owner")
        self._session.add(membership)
        self._session.flush()
        return self._to_business(business)

    def list_for_user(self, *, user_id: UUID) -> list[BusinessData]:
        """List only businesses linked to the requested user."""

        statement = (
            select(Business)
            .join(Membership, Membership.business_id == Business.id)
            .where(Membership.user_id == user_id)
            .order_by(Business.name)
        )
        return [self._to_business(item) for item in self._session.scalars(statement)]

    def get_by_id(self, business_id: UUID) -> BusinessData:
        """Find a business or return a safe not-found error."""

        business = self._session.get(Business, business_id)
        if business is None:
            raise RecordNotFound("Business not found")
        return self._to_business(business)

    def update(
        self,
        *,
        business_id: UUID,
        name: str,
        currency: str,
        business_type: str,
        preferences: dict[str, object],
    ) -> BusinessData:
        """Update business details after access was checked by the service."""

        business = self._session.get(Business, business_id)
        if business is None:
            raise RecordNotFound("Business not found")
        business.name = name
        business.currency = currency
        business.business_type = business_type
        business.preferences = preferences
        self._session.flush()
        return self._to_business(business)

    def list_members(self, business_id: UUID) -> list[BusinessMemberData]:
        """List the accounts linked to the selected business."""

        statement = (
            select(User, Membership)
            .join(Membership, Membership.user_id == User.id)
            .where(Membership.business_id == business_id)
            .order_by(User.email)
        )
        return [
            self._to_member(user, membership)
            for user, membership in self._session.execute(statement)
        ]

    def add_member(
        self, *, business_id: UUID, email: str, role: BusinessRole
    ) -> BusinessMemberData:
        """Add an existing account to a business."""

        user = self._session.scalar(select(User).where(User.email == email))
        if user is None:
            raise RecordNotFound("Registered user not found")
        existing = self._session.get(Membership, (user.id, business_id))
        if existing is not None:
            raise MembershipAlreadyExists("User already belongs to this business")
        membership = Membership(user_id=user.id, business_id=business_id, role=role)
        self._session.add(membership)
        try:
            self._session.flush()
        except IntegrityError as error:
            # The primary key also prevents duplicate memberships in concurrent requests.
            raise MembershipAlreadyExists(
                "User already belongs to this business"
            ) from error
        return self._to_member(user, membership)

    def update_member_role(
        self, *, business_id: UUID, user_id: UUID, role: BusinessRole
    ) -> BusinessMemberData:
        """Change a member role without changing the business owner."""

        membership = self._session.get(Membership, (user_id, business_id))
        if membership is None:
            raise RecordNotFound("Business member not found")
        if membership.role == "owner":
            raise InvalidBusinessData("The owner role cannot be changed")
        user = self._session.get(User, user_id)
        if user is None:
            raise RecordNotFound("Business member not found")
        membership.role = role
        self._session.flush()
        return self._to_member(user, membership)

    def remove_member(self, *, business_id: UUID, user_id: UUID) -> None:
        """Remove a member but keep the business owner."""

        membership = self._session.get(Membership, (user_id, business_id))
        if membership is None:
            raise RecordNotFound("Business member not found")
        if membership.role == "owner":
            raise InvalidBusinessData("The business owner cannot be removed")
        self._session.delete(membership)
        self._session.flush()
