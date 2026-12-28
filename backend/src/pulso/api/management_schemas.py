"""Validate manual management and financial API data."""

from dataclasses import asdict
from datetime import date, datetime
from decimal import Decimal
from typing import Annotated
from uuid import UUID

from pydantic import BaseModel, BeforeValidator, Field

from pulso.application.management_models import (
    CostImpactData,
    FinancialSummaryData,
    PricePointData,
    ProductData,
    PurchaseData,
    RecipeData,
    SaleData,
)
from pulso.domain.units import UnitCode, normalize_unit

CanonicalUnit = Annotated[UnitCode, BeforeValidator(normalize_unit)]


class PurchaseLineRequest(BaseModel):
    ingredient_id: UUID
    quantity: Decimal = Field(gt=0)
    unit: CanonicalUnit
    total_price: Decimal = Field(ge=0, decimal_places=2)


class PurchaseRequest(BaseModel):
    purchased_at: datetime
    supplier_note: str | None = Field(default=None, max_length=255)
    lines: list[PurchaseLineRequest] = Field(min_length=1)


class IngredientRegistrationRequest(BaseModel):
    """Validate an ingredient and its first price."""

    name: str = Field(min_length=1, max_length=160)
    base_unit: CanonicalUnit
    quantity: Decimal = Field(gt=0)
    unit: CanonicalUnit
    total_price: Decimal = Field(ge=0, decimal_places=2)
    supplier_note: str | None = Field(default=None, max_length=255)
    purchased_at: datetime | None = None


class IngredientPriceRequest(BaseModel):
    """Validate a new price for an existing ingredient."""

    quantity: Decimal = Field(gt=0)
    unit: CanonicalUnit
    total_price: Decimal = Field(ge=0, decimal_places=2)
    supplier_note: str | None = Field(default=None, max_length=255)
    purchased_at: datetime | None = None


class PurchaseLineResponse(BaseModel):
    id: UUID
    ingredient_id: UUID
    ingredient_name: str
    quantity: Decimal
    unit: str
    total_price: Decimal
    unit_price: Decimal
    base_unit: str


class PurchaseResponse(BaseModel):
    total_amount: Decimal
    id: UUID
    business_id: UUID
    purchased_at: datetime
    supplier_note: str | None
    lines: list[PurchaseLineResponse]

    @classmethod
    def from_record(cls, item: PurchaseData) -> "PurchaseResponse":
        return cls(
            total_amount=sum((line.total_price for line in item.lines), Decimal("0")),
            id=item.id,
            business_id=item.business_id,
            purchased_at=item.purchased_at,
            supplier_note=item.supplier_note,
            lines=[PurchaseLineResponse(**asdict(line)) for line in item.lines],
        )


class ProductRequest(BaseModel):
    name: str = Field(min_length=1, max_length=160)
    photo_id: UUID | None = None
    sale_price: Decimal | None = Field(
        default=None, ge=0, max_digits=18, decimal_places=2
    )


class RecipeItemRequest(BaseModel):
    ingredient_id: UUID
    quantity: Decimal = Field(gt=0)
    unit: CanonicalUnit


class RecipeRequest(BaseModel):
    yield_units: Decimal = Field(gt=0)
    preparation: str = ""
    items: list[RecipeItemRequest] = Field(min_length=1)


class RecipeItemResponse(BaseModel):
    ingredient_id: UUID
    ingredient_name: str
    quantity: Decimal
    unit: str
    cost: Decimal | None
    unit_price: Decimal | None = None
    base_unit: str | None = None


class RecipeResponse(BaseModel):
    id: UUID
    version_number: int
    yield_units: Decimal
    preparation: str
    items: list[RecipeItemResponse]
    total_cost: Decimal | None
    unit_cost: Decimal | None
    missing_prices: list[str]

    @classmethod
    def from_record(cls, item: RecipeData) -> "RecipeResponse":
        return cls(
            id=item.id,
            version_number=item.version_number,
            yield_units=item.yield_units,
            preparation=item.preparation,
            items=[RecipeItemResponse(**asdict(line)) for line in item.items],
            total_cost=item.total_cost,
            unit_cost=item.unit_cost,
            missing_prices=list(item.missing_prices),
        )


class ProductResponse(BaseModel):
    id: UUID
    business_id: UUID
    name: str
    photo_id: UUID | None
    recipe: RecipeResponse | None
    sale_price: Decimal | None
    gross_profit: Decimal | None
    gross_margin_percent: Decimal | None

    @classmethod
    def from_record(cls, item: ProductData) -> "ProductResponse":
        return cls(
            id=item.id,
            business_id=item.business_id,
            name=item.name,
            photo_id=item.photo_id,
            sale_price=item.sale_price,
            gross_profit=item.gross_profit,
            gross_margin_percent=item.gross_margin_percent,
            recipe=(
                None if item.recipe is None else RecipeResponse.from_record(item.recipe)
            ),
        )


class SaleLineRequest(BaseModel):
    product_id: UUID
    units: Decimal = Field(gt=0)
    unit_price: Decimal | None = Field(
        default=None, ge=0, max_digits=18, decimal_places=2
    )


class SaleRequest(BaseModel):
    sold_at: datetime
    lines: list[SaleLineRequest] = Field(min_length=1)


class SaleQuoteResponse(BaseModel):
    """Show the exact total before the owner saves a sale."""

    total_income: Decimal


class SaleLineResponse(BaseModel):
    id: UUID
    product_id: UUID
    product_name: str
    units: Decimal
    unit_price: Decimal
    unit_cost: Decimal
    revenue: Decimal


class SaleResponse(BaseModel):
    id: UUID
    business_id: UUID
    sold_at: datetime
    status: str
    total_income: Decimal
    lines: list[SaleLineResponse]

    @classmethod
    def from_record(cls, item: SaleData) -> "SaleResponse":
        return cls(
            id=item.id,
            business_id=item.business_id,
            sold_at=item.sold_at,
            status=item.status,
            total_income=item.total_income,
            lines=[SaleLineResponse(**asdict(line)) for line in item.lines],
        )


class MediaResponse(BaseModel):
    id: UUID
    content_type: str


class PricePointResponse(BaseModel):
    purchase_id: UUID
    purchased_at: datetime
    unit_price: Decimal
    base_unit: str
    variation_percent: Decimal | None

    @classmethod
    def from_record(cls, item: PricePointData) -> "PricePointResponse":
        return cls(**asdict(item))


class CostImpactResponse(BaseModel):
    sale_price: Decimal | None
    previous_gross_profit: Decimal | None
    current_gross_profit: Decimal | None
    current_margin_percent: Decimal | None
    product_id: UUID
    product_name: str
    previous_unit_cost: Decimal
    current_unit_cost: Decimal
    difference: Decimal
    variation_percent: Decimal | None

    @classmethod
    def from_record(cls, item: CostImpactData) -> "CostImpactResponse":
        return cls(**asdict(item))


class FinancialSummaryResponse(BaseModel):
    period_start: date
    period_end: date
    income: Decimal
    variable_costs: Decimal
    fixed_costs: Decimal
    profit: Decimal

    @classmethod
    def from_record(cls, item: FinancialSummaryData) -> "FinancialSummaryResponse":
        return cls(**asdict(item))


class MarginRequest(BaseModel):
    unit_cost: Decimal = Field(ge=0)
    sale_price: Decimal = Field(gt=0)
    target_margin_percent: Decimal = Field(default=Decimal("30"), gt=0, lt=100)


class MarginResponse(BaseModel):
    contribution: Decimal
    margin_percent: Decimal
    markup_percent: Decimal | None
    suggested_price: Decimal


class BreakEvenRequest(BaseModel):
    fixed_costs: Decimal = Field(ge=0)
    sale_price: Decimal = Field(gt=0)
    variable_cost: Decimal = Field(ge=0)
    actual_sales: Decimal | None = Field(default=None, ge=0)


class BreakEvenResponse(BaseModel):
    units: int
    sales_amount: Decimal
    actual_difference: Decimal | None = None
    reached: bool | None = None


class ProductMixRequest(BaseModel):
    name: str = Field(min_length=1, max_length=160)
    sale_price: Decimal = Field(gt=0)
    variable_cost: Decimal = Field(ge=0)
    sales_mix_percent: Decimal = Field(gt=0, le=100)


class MultiProductBreakEvenRequest(BaseModel):
    fixed_costs: Decimal = Field(ge=0)
    products: list[ProductMixRequest] = Field(min_length=1)


class ProductBreakEvenResponse(BaseModel):
    name: str
    units: int


class MultiProductBreakEvenResponse(BaseModel):
    total_units: int
    weighted_contribution: Decimal
    products: list[ProductBreakEvenResponse]


class SimulationRequest(BaseModel):
    units: Decimal = Field(ge=0)
    sale_price: Decimal = Field(ge=0)
    variable_cost: Decimal = Field(ge=0)
    fixed_costs: Decimal = Field(ge=0)


class SimulationResponse(BaseModel):
    income: Decimal
    total_costs: Decimal
    profit: Decimal


class FinancialAnalysisResponse(BaseModel):
    summary: FinancialSummaryResponse
    alerts: list[str]
    recommendations: list[str]
