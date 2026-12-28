"""Check that business rules work without a database or web framework."""

from decimal import Decimal
from uuid import UUID, uuid4

import pytest

from pulso.application.ingredient_service import IngredientService
from pulso.domain.exceptions import BusinessAccessDenied, InvalidBusinessData
from pulso.domain.records import IngredientData


class FakeAccess:
    """Allow only one owner to use one business in these tests."""

    def __init__(self, *, owner: UUID, business: UUID) -> None:
        """Save the owner and business accepted by this fake."""
        self.owner = owner
        self.business = business

    def require_reader(self, *, user_id: UUID, business_id: UUID) -> None:
        """Allow the configured owner to read the fake business."""

        self.require_owner(user_id=user_id, business_id=business_id)

    def require_editor(self, *, user_id: UUID, business_id: UUID) -> None:
        """Allow the configured owner to edit the fake business."""

        self.require_owner(user_id=user_id, business_id=business_id)

    def require_owner(self, *, user_id: UUID, business_id: UUID) -> None:
        """Reject any request that does not match the fake owner."""

        # Both the owner and business must match.
        if user_id != self.owner or business_id != self.business:
            raise BusinessAccessDenied("Business access denied")


class FakeIngredients:
    """Keep ingredient records in memory for quick unit tests."""

    def __init__(self) -> None:
        """Start with an empty set of ingredient records."""
        self.items: dict[UUID, IngredientData] = {}

    def create(self, *, business_id: UUID, name: str, base_unit: str) -> IngredientData:
        """Create a fake ingredient for the requested business."""
        data = IngredientData(
            id=uuid4(), business_id=business_id, name=name, base_unit=base_unit
        )
        self.items[data.id] = data
        return data

    def get(self, *, business_id: UUID, ingredient_id: UUID) -> IngredientData:
        """Return the saved ingredient for this business."""
        data = self.items[ingredient_id]
        # A fake repository must also respect business boundaries.
        if data.business_id != business_id:
            raise KeyError(ingredient_id)
        return data

    def list_for_business(self, *, business_id: UUID) -> list[IngredientData]:
        """Return only the ingredients in the requested business."""
        # Keep only records that belong to the selected business.
        return [item for item in self.items.values() if item.business_id == business_id]

    def rename(
        self, *, business_id: UUID, ingredient_id: UUID, name: str
    ) -> IngredientData:
        """Replace the name of a matching ingredient."""
        previous = self.get(business_id=business_id, ingredient_id=ingredient_id)
        updated = IngredientData(
            id=previous.id,
            business_id=previous.business_id,
            name=name,
            base_unit=previous.base_unit,
        )
        self.items[ingredient_id] = updated
        return updated

    def edit(
        self,
        *,
        business_id: UUID,
        ingredient_id: UUID,
        name: str,
        base_unit: str | None,
        unit_price: Decimal | None,
    ) -> IngredientData:
        return self.rename(
            business_id=business_id, ingredient_id=ingredient_id, name=name
        )

    def delete(self, *, business_id: UUID, ingredient_id: UUID) -> None:
        """Remove an ingredient that belongs to the fake business."""

        self.get(business_id=business_id, ingredient_id=ingredient_id)
        del self.items[ingredient_id]


def test_service_works_without_database() -> None:
    """Use fake interfaces to create, list, and change a record."""
    owner, business = uuid4(), uuid4()
    service = IngredientService(
        access=FakeAccess(owner=owner, business=business),
        ingredients=FakeIngredients(),
    )
    added = service.create(
        user_id=owner, business_id=business, name="  Flour  ", base_unit=" kg "
    )
    assert added.name == "Flour"
    assert added.base_unit == "kg"
    assert len(service.list_for_business(user_id=owner, business_id=business)) == 1
    assert (
        service.rename(
            user_id=owner, business_id=business, ingredient_id=added.id, name="Rice"
        ).name
        == "Rice"
    )


def test_service_blocks_other_owners_without_database() -> None:
    """Prevent an unauthorized user from creating a business record."""
    owner, business = uuid4(), uuid4()
    service = IngredientService(
        access=FakeAccess(owner=owner, business=business),
        ingredients=FakeIngredients(),
    )
    with pytest.raises(BusinessAccessDenied):
        service.create(
            user_id=uuid4(), business_id=business, name="Flour", base_unit="kg"
        )


def test_service_rejects_empty_names_without_database() -> None:
    """Reject invalid ingredient data before calling a repository."""
    owner, business = uuid4(), uuid4()
    service = IngredientService(
        access=FakeAccess(owner=owner, business=business),
        ingredients=FakeIngredients(),
    )
    with pytest.raises(InvalidBusinessData):
        service.create(user_id=owner, business_id=business, name=" ", base_unit="kg")
