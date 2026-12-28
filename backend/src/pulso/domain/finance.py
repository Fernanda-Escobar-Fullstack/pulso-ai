"""Calculate money values without using HTTP, databases, or AI."""

from decimal import ROUND_CEILING, Decimal

from pulso.domain.exceptions import InvalidBusinessData


class FinancialCalculator:
    """Provide deterministic financial calculations with Decimal values."""

    @staticmethod
    def unit_cost(total_cost: Decimal, units: Decimal) -> Decimal:
        """Return the cost of one unit."""

        # A batch must contain at least one positive unit.
        if total_cost < 0 or units <= 0:
            raise InvalidBusinessData(
                "Cost cannot be negative and units must be positive"
            )
        return total_cost / units

    @staticmethod
    def contribution(sale_price: Decimal, variable_cost: Decimal) -> Decimal:
        """Return the amount available to cover fixed costs."""

        # Prices and costs cannot be negative.
        if sale_price < 0 or variable_cost < 0:
            raise InvalidBusinessData("Prices and costs cannot be negative")
        return sale_price - variable_cost

    @classmethod
    def break_even_units(
        cls,
        fixed_costs: Decimal,
        sale_price: Decimal,
        variable_cost: Decimal,
    ) -> int:
        """Return the whole units needed to cover fixed costs."""

        # Break-even needs a positive contribution for every sold unit.
        if fixed_costs < 0:
            raise InvalidBusinessData("Fixed costs cannot be negative")
        contribution = cls.contribution(sale_price, variable_cost)
        if contribution <= 0:
            raise InvalidBusinessData("Contribution must be positive")
        return int(
            (fixed_costs / contribution).to_integral_value(rounding=ROUND_CEILING)
        )

    @staticmethod
    def profit(
        revenue: Decimal, variable_costs: Decimal, fixed_costs: Decimal
    ) -> Decimal:
        """Return revenue after variable and fixed costs."""

        # Negative stored amounts indicate invalid business data.
        if revenue < 0 or variable_costs < 0 or fixed_costs < 0:
            raise InvalidBusinessData("Financial amounts cannot be negative")
        return revenue - variable_costs - fixed_costs
