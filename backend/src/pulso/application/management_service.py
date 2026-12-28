"""Validate manual records and financial operations."""

from datetime import date, datetime
from decimal import Decimal
from typing import Protocol
from uuid import UUID

from pulso.application.management_models import (
    CostImpactData,
    FinancialSummaryData,
    PricePointData,
    ProductData,
    PurchaseData,
    PurchaseLineInput,
    RecipeData,
    RecipeItemInput,
    SaleData,
    SaleLineInput,
)
from pulso.application.ports import BusinessAccessPort
from pulso.domain.exceptions import InvalidBusinessData

SUPPORTED_UNITS = {"kg", "g", "l", "ml", "unit"}


class ManagementRepositoryPort(Protocol):
    """Describe storage and calculations for manual business records."""

    def create_purchase(
        self,
        *,
        business_id: UUID,
        purchased_at: datetime,
        supplier_note: str | None,
        lines: tuple[PurchaseLineInput, ...],
        record_type: str = "daily",
    ) -> PurchaseData: ...

    def list_purchases(self, *, business_id: UUID) -> list[PurchaseData]: ...
    def get_purchase(self, *, business_id: UUID, purchase_id: UUID) -> PurchaseData: ...

    def update_purchase(
        self,
        *,
        business_id: UUID,
        purchase_id: UUID,
        purchased_at: datetime,
        supplier_note: str | None,
        lines: tuple[PurchaseLineInput, ...],
    ) -> PurchaseData: ...

    def delete_purchase(self, *, business_id: UUID, purchase_id: UUID) -> None: ...

    def create_product(
        self,
        *,
        business_id: UUID,
        name: str,
        photo_id: UUID | None,
        sale_price: Decimal | None = None,
    ) -> ProductData: ...

    def list_products(self, *, business_id: UUID) -> list[ProductData]: ...
    def get_product(self, *, business_id: UUID, product_id: UUID) -> ProductData: ...

    def update_product(
        self,
        *,
        business_id: UUID,
        product_id: UUID,
        name: str,
        photo_id: UUID | None,
        sale_price: Decimal | None = None,
    ) -> ProductData: ...

    def delete_product(self, *, business_id: UUID, product_id: UUID) -> None: ...

    def create_recipe(
        self,
        *,
        business_id: UUID,
        product_id: UUID,
        yield_units: Decimal,
        preparation: str,
        items: tuple[RecipeItemInput, ...],
    ) -> RecipeData: ...

    def list_recipes(
        self, *, business_id: UUID, product_id: UUID
    ) -> list[RecipeData]: ...

    def get_recipe(
        self, *, business_id: UUID, product_id: UUID, recipe_id: UUID
    ) -> RecipeData: ...

    def delete_recipe(
        self, *, business_id: UUID, product_id: UUID, recipe_id: UUID
    ) -> None: ...

    def create_sale(
        self,
        *,
        business_id: UUID,
        sold_at: datetime,
        lines: tuple[SaleLineInput, ...],
    ) -> SaleData: ...

    def list_sales(
        self, *, business_id: UUID, period_start: date | None, period_end: date | None
    ) -> list[SaleData]: ...

    def get_sale(self, *, business_id: UUID, sale_id: UUID) -> SaleData: ...

    def update_sale(
        self,
        *,
        business_id: UUID,
        sale_id: UUID,
        sold_at: datetime,
        lines: tuple[SaleLineInput, ...],
    ) -> SaleData: ...

    def cancel_sale(self, *, business_id: UUID, sale_id: UUID) -> SaleData: ...

    def price_history(
        self, *, business_id: UUID, ingredient_id: UUID
    ) -> list[PricePointData]: ...

    def cost_impacts(
        self, *, business_id: UUID, ingredient_id: UUID
    ) -> list[CostImpactData]: ...

    def financial_summary(
        self, *, business_id: UUID, period_start: date, period_end: date
    ) -> FinancialSummaryData: ...


class ManagementService:
    """Coordinate manual CRUD without calling an AI provider."""

    def __init__(
        self, *, access: BusinessAccessPort, repository: ManagementRepositoryPort
    ) -> None:
        """Receive access checks and persistent storage."""

        self._access = access
        self._repository = repository

    def check_reader(self, *, user_id: UUID, business_id: UUID) -> None:
        """Check read access for calculations that do not save data."""

        self._access.require_reader(user_id=user_id, business_id=business_id)

    def create_purchase(
        self,
        *,
        user_id: UUID,
        business_id: UUID,
        purchased_at: datetime,
        supplier_note: str | None,
        lines: tuple[PurchaseLineInput, ...],
        record_type: str = "daily",
    ) -> PurchaseData:
        """Create a validated purchase without using the chatbot."""

        self._access.require_editor(user_id=user_id, business_id=business_id)
        self._validate_purchase_lines(lines)
        return self._repository.create_purchase(
            business_id=business_id,
            purchased_at=purchased_at,
            supplier_note=self._clean_note(supplier_note),
            lines=lines,
            record_type=record_type,
        )

    def record_reference_price(
        self,
        *,
        user_id: UUID,
        business_id: UUID,
        purchased_at: datetime,
        supplier_note: str | None,
        line: PurchaseLineInput,
    ) -> PurchaseData:
        """Save an investigated ingredient price without creating a daily purchase."""

        return self.create_purchase(
            user_id=user_id,
            business_id=business_id,
            purchased_at=purchased_at,
            supplier_note=supplier_note,
            lines=(line,),
            record_type="reference",
        )

    def list_purchases(self, *, user_id: UUID, business_id: UUID) -> list[PurchaseData]:
        self._access.require_reader(user_id=user_id, business_id=business_id)
        return self._repository.list_purchases(business_id=business_id)

    def get_purchase(
        self, *, user_id: UUID, business_id: UUID, purchase_id: UUID
    ) -> PurchaseData:
        self._access.require_reader(user_id=user_id, business_id=business_id)
        return self._repository.get_purchase(
            business_id=business_id, purchase_id=purchase_id
        )

    def update_purchase(
        self,
        *,
        user_id: UUID,
        business_id: UUID,
        purchase_id: UUID,
        purchased_at: datetime,
        supplier_note: str | None,
        lines: tuple[PurchaseLineInput, ...],
    ) -> PurchaseData:
        self._access.require_editor(user_id=user_id, business_id=business_id)
        self._validate_purchase_lines(lines)
        return self._repository.update_purchase(
            business_id=business_id,
            purchase_id=purchase_id,
            purchased_at=purchased_at,
            supplier_note=self._clean_note(supplier_note),
            lines=lines,
        )

    def delete_purchase(
        self, *, user_id: UUID, business_id: UUID, purchase_id: UUID
    ) -> None:
        self._access.require_editor(user_id=user_id, business_id=business_id)
        self._repository.delete_purchase(
            business_id=business_id, purchase_id=purchase_id
        )

    def create_product(
        self,
        *,
        user_id: UUID,
        business_id: UUID,
        name: str,
        photo_id: UUID | None,
        sale_price: Decimal | None = None,
    ) -> ProductData:
        self._access.require_editor(user_id=user_id, business_id=business_id)
        self._validate_price(sale_price)
        return self._repository.create_product(
            business_id=business_id,
            name=self._required_text(name, "El nombre del producto es obligatorio"),
            photo_id=photo_id,
            sale_price=sale_price,
        )

    def list_products(self, *, user_id: UUID, business_id: UUID) -> list[ProductData]:
        self._access.require_reader(user_id=user_id, business_id=business_id)
        return self._repository.list_products(business_id=business_id)

    def get_product(
        self, *, user_id: UUID, business_id: UUID, product_id: UUID
    ) -> ProductData:
        self._access.require_reader(user_id=user_id, business_id=business_id)
        return self._repository.get_product(
            business_id=business_id, product_id=product_id
        )

    def update_product(
        self,
        *,
        user_id: UUID,
        business_id: UUID,
        product_id: UUID,
        name: str,
        photo_id: UUID | None,
        sale_price: Decimal | None = None,
        keep_sale_price: bool = False,
    ) -> ProductData:
        self._access.require_editor(user_id=user_id, business_id=business_id)
        if keep_sale_price:
            sale_price = self._repository.get_product(
                business_id=business_id, product_id=product_id
            ).sale_price
        self._validate_price(sale_price)
        return self._repository.update_product(
            business_id=business_id,
            product_id=product_id,
            name=self._required_text(name, "El nombre del producto es obligatorio"),
            photo_id=photo_id,
            sale_price=sale_price,
        )

    def delete_product(
        self, *, user_id: UUID, business_id: UUID, product_id: UUID
    ) -> None:
        self._access.require_editor(user_id=user_id, business_id=business_id)
        self._repository.delete_product(business_id=business_id, product_id=product_id)

    def create_recipe(
        self,
        *,
        user_id: UUID,
        business_id: UUID,
        product_id: UUID,
        yield_units: Decimal,
        preparation: str,
        items: tuple[RecipeItemInput, ...],
    ) -> RecipeData:
        self._access.require_editor(user_id=user_id, business_id=business_id)
        if yield_units <= 0 or not yield_units.is_finite():
            raise InvalidBusinessData("El rendimiento debe ser mayor que cero")
        if not items:
            raise InvalidBusinessData("La receta necesita al menos un ingrediente")
        for item in items:
            self._validate_quantity(item.quantity)
            self._validate_unit(item.unit)
        return self._repository.create_recipe(
            business_id=business_id,
            product_id=product_id,
            yield_units=yield_units,
            preparation=preparation.strip(),
            items=items,
        )

    def list_recipes(
        self, *, user_id: UUID, business_id: UUID, product_id: UUID
    ) -> list[RecipeData]:
        self._access.require_reader(user_id=user_id, business_id=business_id)
        return self._repository.list_recipes(
            business_id=business_id, product_id=product_id
        )

    def get_recipe(
        self, *, user_id: UUID, business_id: UUID, product_id: UUID, recipe_id: UUID
    ) -> RecipeData:
        self._access.require_reader(user_id=user_id, business_id=business_id)
        return self._repository.get_recipe(
            business_id=business_id,
            product_id=product_id,
            recipe_id=recipe_id,
        )

    def delete_recipe(
        self, *, user_id: UUID, business_id: UUID, product_id: UUID, recipe_id: UUID
    ) -> None:
        self._access.require_editor(user_id=user_id, business_id=business_id)
        self._repository.delete_recipe(
            business_id=business_id,
            product_id=product_id,
            recipe_id=recipe_id,
        )

    def create_sale(
        self,
        *,
        user_id: UUID,
        business_id: UUID,
        sold_at: datetime,
        lines: tuple[SaleLineInput, ...],
    ) -> SaleData:
        self._access.require_editor(user_id=user_id, business_id=business_id)
        self._validate_sale_lines(lines)
        return self._repository.create_sale(
            business_id=business_id, sold_at=sold_at, lines=lines
        )

    def quote_sale(
        self, *, user_id: UUID, business_id: UUID, lines: tuple[SaleLineInput, ...]
    ) -> Decimal:
        """Calculate a form total without saving a sale or changing prices."""

        self._access.require_reader(user_id=user_id, business_id=business_id)
        self._validate_sale_lines(lines)
        total = Decimal("0")
        seen: set[UUID] = set()
        for line in lines:
            if line.product_id in seen:
                raise InvalidBusinessData(
                    "Un producto no puede repetirse en la misma venta"
                )
            seen.add(line.product_id)
            product = self._repository.get_product(
                business_id=business_id, product_id=line.product_id
            )
            price = product.sale_price if line.unit_price is None else line.unit_price
            if price is None:
                raise InvalidBusinessData(
                    f"Indica el precio de venta de {product.name}"
                )
            total += (price * line.units).quantize(Decimal("0.01"))
        return total.quantize(Decimal("0.01"))

    def list_sales(
        self,
        *,
        user_id: UUID,
        business_id: UUID,
        period_start: date | None,
        period_end: date | None,
    ) -> list[SaleData]:
        self._access.require_reader(user_id=user_id, business_id=business_id)
        return self._repository.list_sales(
            business_id=business_id,
            period_start=period_start,
            period_end=period_end,
        )

    def get_sale(self, *, user_id: UUID, business_id: UUID, sale_id: UUID) -> SaleData:
        self._access.require_reader(user_id=user_id, business_id=business_id)
        return self._repository.get_sale(business_id=business_id, sale_id=sale_id)

    def update_sale(
        self,
        *,
        user_id: UUID,
        business_id: UUID,
        sale_id: UUID,
        sold_at: datetime,
        lines: tuple[SaleLineInput, ...],
    ) -> SaleData:
        self._access.require_editor(user_id=user_id, business_id=business_id)
        self._validate_sale_lines(lines)
        return self._repository.update_sale(
            business_id=business_id,
            sale_id=sale_id,
            sold_at=sold_at,
            lines=lines,
        )

    def cancel_sale(
        self, *, user_id: UUID, business_id: UUID, sale_id: UUID
    ) -> SaleData:
        self._access.require_editor(user_id=user_id, business_id=business_id)
        return self._repository.cancel_sale(business_id=business_id, sale_id=sale_id)

    def price_history(
        self, *, user_id: UUID, business_id: UUID, ingredient_id: UUID
    ) -> list[PricePointData]:
        self._access.require_reader(user_id=user_id, business_id=business_id)
        return self._repository.price_history(
            business_id=business_id, ingredient_id=ingredient_id
        )

    def cost_impacts(
        self, *, user_id: UUID, business_id: UUID, ingredient_id: UUID
    ) -> list[CostImpactData]:
        self._access.require_reader(user_id=user_id, business_id=business_id)
        return self._repository.cost_impacts(
            business_id=business_id, ingredient_id=ingredient_id
        )

    def financial_summary(
        self, *, user_id: UUID, business_id: UUID, period_start: date, period_end: date
    ) -> FinancialSummaryData:
        self._access.require_reader(user_id=user_id, business_id=business_id)
        if period_end < period_start:
            raise InvalidBusinessData(
                "La fecha final debe ser posterior a la fecha inicial"
            )
        return self._repository.financial_summary(
            business_id=business_id,
            period_start=period_start,
            period_end=period_end,
        )

    @classmethod
    def _validate_purchase_lines(cls, lines: tuple[PurchaseLineInput, ...]) -> None:
        if not lines:
            raise InvalidBusinessData("La compra necesita al menos un insumo")
        for line in lines:
            cls._validate_quantity(line.quantity)
            cls._validate_unit(line.unit)
            if line.total_price < 0 or not line.total_price.is_finite():
                raise InvalidBusinessData(
                    "El precio debe ser un número válido y no negativo"
                )

    @classmethod
    def _validate_sale_lines(cls, lines: tuple[SaleLineInput, ...]) -> None:
        if not lines:
            raise InvalidBusinessData("La venta necesita al menos un producto")
        for line in lines:
            cls._validate_quantity(line.units)
            if line.unit_price is not None and (
                line.unit_price < 0 or not line.unit_price.is_finite()
            ):
                raise InvalidBusinessData("El precio de venta no puede ser negativo")

    @staticmethod
    def _validate_price(value: Decimal | None) -> None:
        """Check optional prices without inventing missing values."""

        if value is not None and (not value.is_finite() or value < 0):
            raise InvalidBusinessData("El precio debe ser válido y no negativo")

    @staticmethod
    def _validate_quantity(value: Decimal) -> None:
        if value <= 0 or not value.is_finite():
            raise InvalidBusinessData("La cantidad debe ser mayor que cero")

    @staticmethod
    def _validate_unit(value: str) -> None:
        from pulso.domain.units import normalize_unit

        try:
            normalize_unit(value)
        except ValueError as error:
            raise InvalidBusinessData(
                "La unidad debe ser kg, g, L, mL o unidad"
            ) from error

    @staticmethod
    def _required_text(value: str, message: str) -> str:
        clean = value.strip()
        if not clean:
            raise InvalidBusinessData(message)
        return clean

    @staticmethod
    def _clean_note(value: str | None) -> str | None:
        if value is None:
            return None
        clean = value.strip()
        return clean or None
