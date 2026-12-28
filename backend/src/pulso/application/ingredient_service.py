"""Handle ingredient actions without using FastAPI or SQLAlchemy."""

from decimal import Decimal
from uuid import UUID

from pulso.application.ports import BusinessAccessPort, IngredientRepositoryPort
from pulso.domain.exceptions import InvalidBusinessData
from pulso.domain.records import IngredientData
from pulso.domain.units import normalize_unit


class IngredientService:
    """Apply business rules before reading or changing ingredients."""

    def __init__(
        self, *, access: BusinessAccessPort, ingredients: IngredientRepositoryPort
    ) -> None:
        """Receive the access checker and ingredient storage."""

        # Keep the permission and storage interfaces for each operation.
        self._access = access
        self._ingredients = ingredients

    def create(
        self, *, user_id: UUID, business_id: UUID, name: str, base_unit: str
    ) -> IngredientData:
        """Create an ingredient for a user who can edit the business."""

        # Owners and administrators can change business records.
        self._access.require_editor(user_id=user_id, business_id=business_id)

        # Do not save empty names or unsupported units.
        if not name.strip() or not base_unit.strip():
            raise InvalidBusinessData("El nombre y la unidad base son obligatorios")
        try:
            clean_unit = normalize_unit(base_unit)
        except ValueError:
            raise InvalidBusinessData("La unidad debe ser kg, g, L, mL o unidad")

        return self._ingredients.create(
            business_id=business_id, name=name.strip(), base_unit=clean_unit
        )

    def get(
        self, *, user_id: UUID, business_id: UUID, ingredient_id: UUID
    ) -> IngredientData:
        """Read an ingredient after checking business membership."""

        # Every business member can read business records.
        self._access.require_reader(user_id=user_id, business_id=business_id)
        return self._ingredients.get(
            business_id=business_id, ingredient_id=ingredient_id
        )

    def list_for_business(
        self, *, user_id: UUID, business_id: UUID
    ) -> list[IngredientData]:
        """List only the ingredients in the user's business."""

        # Every business member can read business records.
        self._access.require_reader(user_id=user_id, business_id=business_id)
        return self._ingredients.list_for_business(business_id=business_id)

    def rename(
        self, *, user_id: UUID, business_id: UUID, ingredient_id: UUID, name: str
    ) -> IngredientData:
        """Update an ingredient after checking edit permissions."""

        # Owners and administrators can change business records.
        self._access.require_editor(user_id=user_id, business_id=business_id)

        # An empty name cannot be stored.
        if not name.strip():
            raise InvalidBusinessData("Name is required")
        return self._ingredients.rename(
            business_id=business_id, ingredient_id=ingredient_id, name=name.strip()
        )

    def edit(
        self,
        *,
        user_id: UUID,
        business_id: UUID,
        ingredient_id: UUID,
        name: str,
        base_unit: str | None,
        unit_price: Decimal | None,
    ) -> IngredientData:
        """Apply a reviewed catalog edit within one transaction."""
        self._access.require_editor(user_id=user_id, business_id=business_id)
        if not name.strip():
            raise InvalidBusinessData("El nombre del insumo es obligatorio.")
        return self._ingredients.edit(
            business_id=business_id,
            ingredient_id=ingredient_id,
            name=name.strip(),
            base_unit=base_unit,
            unit_price=unit_price,
        )

    def delete(self, *, user_id: UUID, business_id: UUID, ingredient_id: UUID) -> None:
        """Delete an ingredient after checking edit permissions."""

        # Owners and administrators can change business records.
        self._access.require_editor(user_id=user_id, business_id=business_id)
        self._ingredients.delete(business_id=business_id, ingredient_id=ingredient_id)
