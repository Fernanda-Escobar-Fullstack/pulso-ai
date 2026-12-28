"""Define typed records for manual business management."""

from dataclasses import dataclass
from datetime import date, datetime
from decimal import Decimal
from uuid import UUID


@dataclass(frozen=True, slots=True)
class PurchaseLineInput:
    """Hold one ingredient included in a purchase request."""

    ingredient_id: UUID
    quantity: Decimal
    unit: str
    total_price: Decimal


@dataclass(frozen=True, slots=True)
class PurchaseLineData:
    """Return one saved purchase line and its normalized price."""

    id: UUID
    ingredient_id: UUID
    ingredient_name: str
    quantity: Decimal
    unit: str
    total_price: Decimal
    unit_price: Decimal
    base_unit: str


@dataclass(frozen=True, slots=True)
class PurchaseData:
    """Return a purchase with all ingredient lines."""

    id: UUID
    business_id: UUID
    purchased_at: datetime
    supplier_note: str | None
    lines: tuple[PurchaseLineData, ...]


@dataclass(frozen=True, slots=True)
class RecipeItemInput:
    """Hold one ingredient requested for a recipe."""

    ingredient_id: UUID
    quantity: Decimal
    unit: str


@dataclass(frozen=True, slots=True)
class RecipeItemData:
    """Return an ingredient and its calculated recipe cost."""

    ingredient_id: UUID
    ingredient_name: str
    quantity: Decimal
    unit: str
    cost: Decimal | None
    unit_price: Decimal | None = None
    base_unit: str | None = None


@dataclass(frozen=True, slots=True)
class RecipeData:
    """Return one immutable recipe version with calculated costs."""

    id: UUID
    version_number: int
    yield_units: Decimal
    preparation: str
    items: tuple[RecipeItemData, ...]
    total_cost: Decimal | None
    unit_cost: Decimal | None
    missing_prices: tuple[str, ...]


@dataclass(frozen=True, slots=True)
class ProductData:
    """Return a product and its latest recipe."""

    id: UUID
    business_id: UUID
    name: str
    photo_id: UUID | None
    recipe: RecipeData | None
    sale_price: Decimal | None = None
    gross_profit: Decimal | None = None
    gross_margin_percent: Decimal | None = None


@dataclass(frozen=True, slots=True)
class SaleLineInput:
    """Hold one product and sale price requested for a sale."""

    product_id: UUID
    units: Decimal
    unit_price: Decimal | None = None


@dataclass(frozen=True, slots=True)
class SaleLineData:
    """Return one sale line with its historical cost snapshot."""

    id: UUID
    product_id: UUID
    product_name: str
    units: Decimal
    unit_price: Decimal
    unit_cost: Decimal
    revenue: Decimal


@dataclass(frozen=True, slots=True)
class SaleData:
    """Return one sale and its calculated income."""

    id: UUID
    business_id: UUID
    sold_at: datetime
    status: str
    total_income: Decimal
    lines: tuple[SaleLineData, ...]


@dataclass(frozen=True, slots=True)
class PricePointData:
    """Return one historical normalized ingredient price."""

    purchase_id: UUID
    purchased_at: datetime
    unit_price: Decimal
    base_unit: str
    variation_percent: Decimal | None


@dataclass(frozen=True, slots=True)
class CostImpactData:
    """Describe how an ingredient price change affects one product."""

    product_id: UUID
    product_name: str
    previous_unit_cost: Decimal
    current_unit_cost: Decimal
    difference: Decimal
    variation_percent: Decimal | None
    sale_price: Decimal | None = None
    previous_gross_profit: Decimal | None = None
    current_gross_profit: Decimal | None = None
    current_margin_percent: Decimal | None = None


@dataclass(frozen=True, slots=True)
class FinancialSummaryData:
    """Return exact stored results for one requested period."""

    period_start: date
    period_end: date
    income: Decimal
    variable_costs: Decimal
    fixed_costs: Decimal
    profit: Decimal
