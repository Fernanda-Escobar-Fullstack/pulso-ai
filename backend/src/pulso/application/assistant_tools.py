"""Define the only tools that the assistant may request."""

from dataclasses import dataclass
from datetime import date, datetime
from decimal import Decimal
from typing import Annotated
from uuid import UUID

from pydantic import BaseModel, BeforeValidator, ConfigDict, Field

from pulso.domain.exceptions import InvalidBusinessData
from pulso.domain.finance import FinancialCalculator
from pulso.domain.units import UnitCode, normalize_unit

CanonicalUnit = Annotated[
    UnitCode,
    BeforeValidator(normalize_unit),
]


class ToolArguments(BaseModel):
    """Reject unknown arguments in every protected tool request."""

    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


class CreateIngredientArguments(ToolArguments):
    """Validate a new ingredient preview."""

    name: str = Field(min_length=1, max_length=160)
    base_unit: CanonicalUnit


class CreateIngredientWithPriceArguments(ToolArguments):
    """Validate an ingredient and its first purchase together."""

    name: str = Field(min_length=1, max_length=160)
    base_unit: CanonicalUnit
    quantity: Decimal = Field(gt=0, max_digits=18, decimal_places=3)
    unit: CanonicalUnit
    total_price: Decimal = Field(ge=0, max_digits=18, decimal_places=2)
    supplier_note: str | None = Field(default=None, max_length=255)
    purchased_at: datetime


class RecordIngredientPriceArguments(ToolArguments):
    """Validate a new historical price for an existing ingredient."""

    ingredient_id: UUID
    ingredient_name: str = Field(min_length=1, max_length=160)
    quantity: Decimal = Field(gt=0, max_digits=18, decimal_places=3)
    unit: CanonicalUnit
    total_price: Decimal = Field(ge=0, max_digits=18, decimal_places=2)
    supplier_note: str | None = Field(default=None, max_length=255)
    purchased_at: datetime


class CreateProductArguments(ToolArguments):
    """Validate a new product preview."""

    name: str = Field(min_length=1, max_length=160)
    photo_id: UUID | None = None
    sale_price: Decimal | None = Field(
        default=None, ge=0, max_digits=18, decimal_places=2
    )


class SetProductPriceArguments(ToolArguments):
    """Validate a price change before owner confirmation."""

    product_id: UUID
    sale_price: Decimal = Field(ge=0, max_digits=18, decimal_places=2)


class SetProductPhotoArguments(ToolArguments):
    """Prepare linking a private image without changing the product price or recipe."""

    product_id: UUID
    photo_id: UUID
    photo_name: str = ""
    photo_content_type: str = ""


class IngredientLifecycleArguments(ToolArguments):
    """Validate a reversible ingredient availability change."""

    ingredient_id: UUID
    is_active: bool
    ingredient_name: str = ""
    affected_products: list[str] = Field(default_factory=list)
    warning: str = ""


class ProductFinanceArguments(ToolArguments):
    """Read exact product costs and profit from stored records."""

    product_id: UUID


class PricingAdviceArguments(ToolArguments):
    """Read scenarios using the product's actual current recipe cost."""

    product_id: UUID
    target_margin: Decimal | None = Field(default=None, ge=0, lt=100)


class FinancialSummaryArguments(ToolArguments):
    """Read exact results for an explicit accounting period."""

    period_start: date
    period_end: date


class PurchaseItemArguments(ToolArguments):
    """Validate one ingredient included in a purchase preview."""

    ingredient_id: UUID
    ingredient_name: str = Field(min_length=1, max_length=160)
    quantity: Decimal = Field(gt=0, max_digits=18, decimal_places=3)
    unit: CanonicalUnit
    total_price: Decimal = Field(ge=0, max_digits=18, decimal_places=2)


class CreatePurchaseArguments(ToolArguments):
    """Validate a purchase preview."""

    purchased_at: datetime
    supplier_note: str | None = Field(default=None, max_length=255)
    items: list[PurchaseItemArguments] = Field(min_length=1, max_length=100)


class RecipeItemArguments(ToolArguments):
    """Validate one ingredient used by a recipe."""

    ingredient_id: UUID
    quantity: Decimal = Field(gt=0, max_digits=18, decimal_places=3)
    unit: CanonicalUnit


class CreateRecipeArguments(ToolArguments):
    """Validate a versioned recipe preview."""

    product_id: UUID
    yield_units: Decimal = Field(gt=0, max_digits=18, decimal_places=3)
    preparation: str = Field(default="", max_length=12000)
    items: list[RecipeItemArguments] = Field(min_length=1, max_length=100)


class CreateExpenseArguments(ToolArguments):
    """Validate an expense preview."""

    category: str = Field(min_length=1, max_length=80)
    cost_type: str = Field(default="fixed", pattern="^(fixed|variable)$")
    periodicity: str = Field(
        default="monthly", pattern="^(one_time|weekly|monthly|yearly)$"
    )
    amount: Decimal = Field(ge=0, max_digits=18, decimal_places=2)
    period_start: date
    period_end: date


class SaleItemArguments(ToolArguments):
    """Validate one product line in a sale preview."""

    product_id: UUID
    units: Decimal = Field(gt=0, max_digits=18, decimal_places=3)
    unit_price: Decimal | None = Field(
        default=None, ge=0, max_digits=18, decimal_places=2
    )


class CreateSaleArguments(ToolArguments):
    """Validate a sale preview with an explicitly supplied date."""

    sold_at: datetime

    items: list[SaleItemArguments] = Field(min_length=1, max_length=100)


class ProductRecipeArguments(CreateProductArguments):
    """Save a complete product draft and its first recipe in one transaction."""

    unit_cost: Decimal | None = None
    total_cost: Decimal | None = None
    missing_prices: list[str] = Field(default_factory=list)

    yield_units: Decimal = Field(gt=0, max_digits=18, decimal_places=3)
    preparation: str = Field(default="", max_length=12000)
    items: list[RecipeItemArguments] = Field(min_length=1, max_length=100)


class RecipeQuoteArguments(ToolArguments):
    """Calculate an unsaved recipe using only scoped ingredient prices."""

    yield_units: Decimal = Field(gt=0, max_digits=18, decimal_places=3)
    items: list[RecipeItemArguments] = Field(min_length=1, max_length=100)


class RenameIngredientArguments(ToolArguments):
    ingredient_id: UUID
    name: str = Field(min_length=1, max_length=160)


class RenameProductArguments(ToolArguments):
    product_id: UUID
    name: str = Field(min_length=1, max_length=160)


class UpdateExpenseArguments(CreateExpenseArguments):
    expense_id: UUID


class UnitCostArguments(ToolArguments):
    """Validate a unit-cost calculation."""

    total_cost: Decimal = Field(ge=0)
    units: Decimal = Field(gt=0)


class ContributionArguments(ToolArguments):
    """Validate a contribution calculation."""

    sale_price: Decimal = Field(ge=0)
    variable_cost: Decimal = Field(ge=0)


class BreakEvenArguments(ToolArguments):
    """Validate a break-even calculation."""

    fixed_costs: Decimal = Field(ge=0)
    sale_price: Decimal = Field(ge=0)
    variable_cost: Decimal = Field(ge=0)


class ProfitArguments(ToolArguments):
    """Validate a profit calculation."""

    revenue: Decimal = Field(ge=0)
    variable_costs: Decimal = Field(ge=0)
    fixed_costs: Decimal = Field(ge=0)


@dataclass(frozen=True, slots=True)
class ToolDefinition:
    """Describe one approved tool and its validation schema."""

    name: str
    description: str
    arguments_model: type[ToolArguments]
    requires_confirmation: bool


@dataclass(frozen=True, slots=True)
class ValidatedToolCall:
    """Hold normalized arguments for an approved tool request."""

    name: str
    arguments: dict[str, object]
    requires_confirmation: bool


READ_DEFINITIONS = (
    ToolDefinition(
        "get_financial_summary",
        "Read historical revenue, sale cost snapshots, operating expenses and net profit for a date range. Never count ingredient purchases twice.",
        FinancialSummaryArguments,
        False,
    ),
)
TOOL_DEFINITIONS = (
    ToolDefinition(
        "set_product_photo",
        "Prepare adding or replacing an existing product photo using its private uploaded media ID.",
        SetProductPhotoArguments,
        True,
    ),
    ToolDefinition(
        "quote_recipe",
        "Calculate the cost of an unsaved recipe from actual prices. Never saves records.",
        RecipeQuoteArguments,
        False,
    ),
    ToolDefinition(
        "create_product_with_recipe",
        "Prepare a complete new product, optional chosen price and first recipe together.",
        ProductRecipeArguments,
        True,
    ),
    ToolDefinition(
        "rename_ingredient",
        "Prepare a change to an ingredient name.",
        RenameIngredientArguments,
        True,
    ),
    ToolDefinition(
        "rename_product",
        "Prepare a change to a product name.",
        RenameProductArguments,
        True,
    ),
    ToolDefinition(
        "update_expense",
        "Prepare an expense correction using all its fields.",
        UpdateExpenseArguments,
        True,
    ),
    ToolDefinition(
        "recommend_product_price",
        "Calculate possible selling prices from actual recipe cost and optional target gross margin. Does not save anything.",
        PricingAdviceArguments,
        False,
    ),
    ToolDefinition(
        "set_ingredient_active",
        "Prepare ingredient deactivation or reactivation with affected recipes.",
        IngredientLifecycleArguments,
        True,
    ),
    ToolDefinition(
        "set_product_price",
        "Prepare a change to the usual selling price. Never change old sales.",
        SetProductPriceArguments,
        True,
    ),
    ToolDefinition(
        "get_product_finances",
        "Read stored product cost, usual price, gross profit and margin.",
        ProductFinanceArguments,
        False,
    ),
    ToolDefinition(
        "create_ingredient",
        "Prepare a new business ingredient.",
        CreateIngredientArguments,
        True,
    ),
    ToolDefinition(
        "create_ingredient_with_price",
        "Prepare a new ingredient and its first purchase in one action.",
        CreateIngredientWithPriceArguments,
        True,
    ),
    ToolDefinition(
        "record_ingredient_price",
        "Prepare a new price record for an existing ingredient without replacing history.",
        RecordIngredientPriceArguments,
        True,
    ),
    ToolDefinition(
        "create_product",
        "Prepare a new food product.",
        CreateProductArguments,
        True,
    ),
    ToolDefinition(
        "create_purchase",
        "Prepare a new ingredient purchase.",
        CreatePurchaseArguments,
        True,
    ),
    ToolDefinition(
        "create_recipe",
        "Prepare a versioned product recipe.",
        CreateRecipeArguments,
        True,
    ),
    ToolDefinition(
        "create_expense",
        "Prepare a business expense.",
        CreateExpenseArguments,
        True,
    ),
    ToolDefinition(
        "create_sale", "Prepare a completed sale.", CreateSaleArguments, True
    ),
    ToolDefinition(
        "calculate_unit_cost",
        "Calculate exact cost per unit.",
        UnitCostArguments,
        False,
    ),
    ToolDefinition(
        "calculate_contribution",
        "Calculate exact contribution per sold unit.",
        ContributionArguments,
        False,
    ),
    ToolDefinition(
        "calculate_break_even",
        "Calculate exact break-even units.",
        BreakEvenArguments,
        False,
    ),
    ToolDefinition(
        "calculate_profit",
        "Calculate exact business profit.",
        ProfitArguments,
        False,
    ),
)


class AssistantToolRegistry:
    """Allow only named business tools with typed arguments."""

    def __init__(self) -> None:
        """Register write tools and exact financial calculations."""

        self._definitions = {
            definition.name: definition
            for definition in (*READ_DEFINITIONS, *TOOL_DEFINITIONS)
        }

    def definitions(self) -> tuple[ToolDefinition, ...]:
        """Return immutable descriptions for the model adapter."""

        return tuple(self._definitions.values())

    def validate(self, name: str, arguments: dict[str, object]) -> ValidatedToolCall:
        """Reject unknown tools and normalize their arguments."""

        definition = self._definitions.get(name)
        if definition is None:
            raise InvalidBusinessData("The model requested an unsupported tool")
        validated = definition.arguments_model.model_validate(arguments)
        return ValidatedToolCall(
            name=name,
            arguments=validated.model_dump(mode="json"),
            requires_confirmation=definition.requires_confirmation,
        )

    def calculate(self, call: ValidatedToolCall) -> tuple[str, dict[str, object]]:
        """Run an approved calculation without asking the model to do math."""

        values = call.arguments
        if call.name == "calculate_unit_cost":
            result: Decimal | int = FinancialCalculator.unit_cost(
                Decimal(str(values["total_cost"])), Decimal(str(values["units"]))
            )
        elif call.name == "calculate_contribution":
            result = FinancialCalculator.contribution(
                Decimal(str(values["sale_price"])),
                Decimal(str(values["variable_cost"])),
            )
        elif call.name == "calculate_break_even":
            result = FinancialCalculator.break_even_units(
                Decimal(str(values["fixed_costs"])),
                Decimal(str(values["sale_price"])),
                Decimal(str(values["variable_cost"])),
            )
        elif call.name == "calculate_profit":
            result = FinancialCalculator.profit(
                Decimal(str(values["revenue"])),
                Decimal(str(values["variable_costs"])),
                Decimal(str(values["fixed_costs"])),
            )
        else:
            raise InvalidBusinessData("This tool requires human confirmation")

        result_text = str(result) if isinstance(result, int) else format(result, ".2f")
        return f"El resultado calculado es {result_text}.", {
            "result": result_text,
            "tool": call.name,
        }
