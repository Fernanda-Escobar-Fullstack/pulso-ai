"""Apply role rules before reading or changing business records."""

from uuid import UUID

from pulso.application.ports import BusinessAccessPort, BusinessRepositoryPort
from pulso.domain.exceptions import InvalidBusinessData
from pulso.domain.records import BusinessData, BusinessMemberData, BusinessRole


class BusinessService:
    """Manage businesses and the users who can access them."""

    def __init__(
        self,
        *,
        access: BusinessAccessPort,
        businesses: BusinessRepositoryPort,
    ) -> None:
        """Receive the access checker and business storage."""

        # Keep the interfaces used for permissions and persistence.
        self._access = access
        self._businesses = businesses

    def create(
        self,
        *,
        user_id: UUID,
        name: str,
        currency: str,
        business_type: str = "food_business",
        preferences: dict[str, object] | None = None,
    ) -> BusinessData:
        """Create a business and make the caller its owner."""

        # The repository creates the business and owner membership together.
        return self._businesses.create_for_owner(
            user_id=user_id,
            name=name.strip(),
            currency=currency.upper(),
            business_type=business_type.strip(),
            preferences=preferences or {},
        )

    def list_for_user(self, *, user_id: UUID) -> list[BusinessData]:
        """List only businesses linked to the current user."""

        return self._businesses.list_for_user(user_id=user_id)

    def get(self, *, user_id: UUID, business_id: UUID) -> BusinessData:
        """Read a business after checking membership."""

        self._access.require_reader(user_id=user_id, business_id=business_id)
        return self._businesses.get_by_id(business_id)

    def update(
        self,
        *,
        user_id: UUID,
        business_id: UUID,
        name: str,
        currency: str,
        business_type: str = "food_business",
        preferences: dict[str, object] | None = None,
    ) -> BusinessData:
        """Change business details only when the caller is the owner."""

        self._access.require_owner(user_id=user_id, business_id=business_id)
        return self._businesses.update(
            business_id=business_id,
            name=name.strip(),
            currency=currency.upper(),
            business_type=business_type.strip(),
            preferences=preferences or {},
        )

    def list_members(
        self, *, user_id: UUID, business_id: UUID
    ) -> list[BusinessMemberData]:
        """List members for a business owner or administrator."""

        self._access.require_editor(user_id=user_id, business_id=business_id)
        return self._businesses.list_members(business_id)

    def add_member(
        self,
        *,
        user_id: UUID,
        business_id: UUID,
        email: str,
        role: BusinessRole,
    ) -> BusinessMemberData:
        """Add an existing user with a limited business role."""

        self._access.require_owner(user_id=user_id, business_id=business_id)
        return self._businesses.add_member(
            business_id=business_id,
            email=email.strip().casefold(),
            role=role,
        )

    def update_member_role(
        self,
        *,
        actor_id: UUID,
        business_id: UUID,
        member_id: UUID,
        role: BusinessRole,
    ) -> BusinessMemberData:
        """Change a member role only when the caller owns the business."""

        self._access.require_owner(user_id=actor_id, business_id=business_id)
        return self._businesses.update_member_role(
            business_id=business_id,
            user_id=member_id,
            role=role,
        )

    def remove_member(
        self, *, actor_id: UUID, business_id: UUID, member_id: UUID
    ) -> None:
        """Remove a member without allowing the owner to remove themselves."""

        self._access.require_owner(user_id=actor_id, business_id=business_id)
        if actor_id == member_id:
            raise InvalidBusinessData("The business owner cannot remove themselves")
        self._businesses.remove_member(business_id=business_id, user_id=member_id)
