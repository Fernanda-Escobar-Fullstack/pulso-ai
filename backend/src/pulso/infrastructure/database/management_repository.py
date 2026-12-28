"""Store manual business records and calculate their financial values."""

from datetime import date, datetime, time, timezone
from decimal import Decimal
from uuid import UUID

from sqlalchemy import delete, func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from pulso.application.management_models import (
    CostImpactData,
    FinancialSummaryData,
    PricePointData,
    ProductData,
    PurchaseData,
    PurchaseLineData,
    PurchaseLineInput,
    RecipeData,
    RecipeItemData,
    RecipeItemInput,
    SaleData,
    SaleLineData,
    SaleLineInput,
)
from pulso.domain.exceptions import (
    InvalidBusinessData,
    RecordNotFound,
    ResourceConflict,
)
from pulso.domain.units import convert_quantity, normalize_unit
from pulso.infrastructure.database.ingredient_prices import current_price
from pulso.infrastructure.database.models import (
    Expense,
    Ingredient,
    MediaAsset,
    Product,
    Purchase,
    PurchaseLine,
    RecipeItem,
    RecipeVersion,
    Sale,
    SaleLine,
)

MONEY = Decimal("0.01")
PERCENT = Decimal("0.01")


class SqlManagementRepository:
    """Implement manual CRUD with business filters on every query."""

    def __init__(self, session: Session) -> None:
        self._session = session

    @staticmethod
    def _convert(quantity: Decimal, source: str, target: str) -> Decimal:
        return convert_quantity(quantity, source, target)

    def _ingredient(self, business_id: UUID, ingredient_id: UUID) -> Ingredient:
        item = self._session.scalar(
            select(Ingredient).where(
                Ingredient.business_id == business_id,
                Ingredient.id == ingredient_id,
                Ingredient.is_active.is_(True),
            )
        )
        if item is None:
            raise RecordNotFound("Insumo no encontrado")
        return item

    def _purchase(self, business_id: UUID, purchase_id: UUID) -> Purchase:
        item = self._session.scalar(
            select(Purchase).where(
                Purchase.business_id == business_id, Purchase.id == purchase_id
            )
        )
        if item is None:
            raise RecordNotFound("Compra no encontrada")
        return item

    def _product(self, business_id: UUID, product_id: UUID) -> Product:
        item = self._session.scalar(
            select(Product).where(
                Product.business_id == business_id,
                Product.id == product_id,
                Product.is_active.is_(True),
            )
        )
        if item is None:
            raise RecordNotFound("Producto no encontrado")
        return item

    def _sale(self, business_id: UUID, sale_id: UUID) -> Sale:
        item = self._session.scalar(
            select(Sale).where(Sale.business_id == business_id, Sale.id == sale_id)
        )
        if item is None:
            raise RecordNotFound("Venta no encontrada")
        return item

    def _check_photo(self, business_id: UUID, photo_id: UUID | None) -> None:
        if photo_id is None:
            return
        photo = self._session.scalar(
            select(MediaAsset).where(
                MediaAsset.business_id == business_id,
                MediaAsset.id == photo_id,
                MediaAsset.is_deleted.is_(False),
                MediaAsset.type.like("image/%"),
            )
        )
        if photo is None:
            raise InvalidBusinessData("La foto del producto no es válida")

    def _purchase_data(self, purchase: Purchase) -> PurchaseData:
        statement = (
            select(PurchaseLine, Ingredient)
            .join(Ingredient, Ingredient.id == PurchaseLine.ingredient_id)
            .where(
                PurchaseLine.business_id == purchase.business_id,
                PurchaseLine.purchase_id == purchase.id,
            )
            .order_by(Ingredient.name)
        )
        lines = []
        for line, ingredient in self._session.execute(statement):
            historical_unit = line.base_unit_snapshot or ingredient.base_unit
            normalized = self._convert(line.quantity, line.unit, historical_unit)
            lines.append(
                PurchaseLineData(
                    id=line.id,
                    ingredient_id=ingredient.id,
                    ingredient_name=line.ingredient_name_snapshot or ingredient.name,
                    quantity=line.quantity,
                    unit=normalize_unit(line.unit),
                    total_price=line.total_price,
                    unit_price=(line.total_price / normalized).quantize(
                        Decimal("0.0001")
                    ),
                    base_unit=normalize_unit(historical_unit),
                )
            )
        return PurchaseData(
            id=purchase.id,
            business_id=purchase.business_id,
            purchased_at=purchase.purchased_at,
            supplier_note=purchase.supplier_note,
            lines=tuple(lines),
        )

    def _replace_purchase_lines(
        self, purchase: Purchase, lines: tuple[PurchaseLineInput, ...]
    ) -> None:
        self._session.execute(
            delete(PurchaseLine).where(
                PurchaseLine.business_id == purchase.business_id,
                PurchaseLine.purchase_id == purchase.id,
            )
        )
        seen: set[UUID] = set()
        for line in lines:
            if line.ingredient_id in seen:
                raise InvalidBusinessData(
                    "Un insumo no puede repetirse en la misma compra"
                )
            seen.add(line.ingredient_id)
            ingredient = self._ingredient(purchase.business_id, line.ingredient_id)
            self._convert(line.quantity, line.unit, ingredient.base_unit)
            self._session.add(
                PurchaseLine(
                    business_id=purchase.business_id,
                    purchase_id=purchase.id,
                    ingredient_id=line.ingredient_id,
                    ingredient_name_snapshot=ingredient.name,
                    base_unit_snapshot=ingredient.base_unit,
                    quantity=line.quantity,
                    unit=normalize_unit(line.unit),
                    total_price=line.total_price,
                )
            )
        self._session.flush()

    def create_purchase(
        self,
        *,
        business_id: UUID,
        purchased_at: datetime,
        supplier_note: str | None,
        lines: tuple[PurchaseLineInput, ...],
        record_type: str = "daily",
    ) -> PurchaseData:
        if record_type not in {"reference", "daily"}:
            raise InvalidBusinessData("El tipo de registro de compra no es válido")
        purchase = Purchase(
            business_id=business_id,
            purchased_at=purchased_at,
            supplier_note=supplier_note,
            record_type=record_type,
        )
        self._session.add(purchase)
        self._session.flush()
        self._replace_purchase_lines(purchase, lines)
        return self._purchase_data(purchase)

    def list_purchases(self, *, business_id: UUID) -> list[PurchaseData]:
        items = self._session.scalars(
            select(Purchase)
            .where(Purchase.business_id == business_id, Purchase.record_type == "daily")
            .order_by(Purchase.purchased_at.desc())
        )
        return [self._purchase_data(item) for item in items]

    def get_purchase(self, *, business_id: UUID, purchase_id: UUID) -> PurchaseData:
        return self._purchase_data(self._purchase(business_id, purchase_id))

    def update_purchase(
        self,
        *,
        business_id: UUID,
        purchase_id: UUID,
        purchased_at: datetime,
        supplier_note: str | None,
        lines: tuple[PurchaseLineInput, ...],
    ) -> PurchaseData:
        purchase = self._purchase(business_id, purchase_id)
        purchase.purchased_at = purchased_at
        purchase.supplier_note = supplier_note
        self._replace_purchase_lines(purchase, lines)
        return self._purchase_data(purchase)

    def delete_purchase(self, *, business_id: UUID, purchase_id: UUID) -> None:
        purchase = self._purchase(business_id, purchase_id)
        self._session.delete(purchase)
        self._session.flush()

    def create_product(
        self,
        *,
        business_id: UUID,
        name: str,
        photo_id: UUID | None,
        sale_price: Decimal | None = None,
    ) -> ProductData:
        self._check_photo(business_id, photo_id)
        product = Product(
            business_id=business_id, name=name, photo_id=photo_id, sale_price=sale_price
        )
        self._session.add(product)
        try:
            self._session.flush()
        except IntegrityError as error:
            raise ResourceConflict("Ya existe un producto con ese nombre") from error
        return self._product_data(product)

    def list_products(self, *, business_id: UUID) -> list[ProductData]:
        items = self._session.scalars(
            select(Product)
            .where(Product.business_id == business_id, Product.is_active.is_(True))
            .order_by(Product.name)
        )
        return [self._product_data(item) for item in items]

    def get_product(self, *, business_id: UUID, product_id: UUID) -> ProductData:
        return self._product_data(self._product(business_id, product_id))

    def update_product(
        self,
        *,
        business_id: UUID,
        product_id: UUID,
        name: str,
        photo_id: UUID | None,
        sale_price: Decimal | None = None,
    ) -> ProductData:
        self._check_photo(business_id, photo_id)
        product = self._product(business_id, product_id)
        product.name = name
        product.photo_id = photo_id
        product.sale_price = sale_price
        try:
            self._session.flush()
        except IntegrityError as error:
            raise ResourceConflict("Ya existe un producto con ese nombre") from error
        return self._product_data(product)

    def delete_product(self, *, business_id: UUID, product_id: UUID) -> None:
        product = self._product(business_id, product_id)
        product.is_active = False
        self._session.flush()

    def _latest_recipe(
        self, business_id: UUID, product_id: UUID
    ) -> RecipeVersion | None:
        return self._session.scalar(
            select(RecipeVersion)
            .where(
                RecipeVersion.business_id == business_id,
                RecipeVersion.product_id == product_id,
            )
            .order_by(RecipeVersion.version_number.desc())
            .limit(1)
        )

    def _latest_price(
        self, business_id: UUID, ingredient: Ingredient
    ) -> Decimal | None:
        return current_price(self._session, business_id, ingredient)

    def _recipe_data(
        self, recipe: RecipeVersion, *, historical: bool = False
    ) -> RecipeData:
        statement = (
            select(RecipeItem, Ingredient)
            .join(Ingredient, Ingredient.id == RecipeItem.ingredient_id)
            .where(
                RecipeItem.business_id == recipe.business_id,
                RecipeItem.recipe_version_id == recipe.id,
            )
            .order_by(Ingredient.name)
        )
        items = []
        missing = []
        total = Decimal("0")
        for item, ingredient in self._session.execute(statement):
            price = (
                self._latest_price(recipe.business_id, ingredient)
                if ingredient.is_active
                else None
            )
            normalized = self._convert(item.quantity, item.unit, ingredient.base_unit)
            cost = (
                item.cost_snapshot
                if historical
                else (None if price is None else price * normalized)
            )
            if cost is None:
                missing.append(ingredient.name)
            else:
                total += cost
            items.append(
                RecipeItemData(
                    ingredient_id=ingredient.id,
                    ingredient_name=(
                        (item.ingredient_name_snapshot or ingredient.name)
                        if historical
                        else ingredient.name
                    ),
                    quantity=item.quantity,
                    unit=normalize_unit(item.unit),
                    cost=cost,
                    unit_price=None if historical else price,
                    base_unit=None if historical else ingredient.base_unit,
                )
            )
        complete_total = None if missing else total.quantize(MONEY)
        unit_cost = (
            None
            if complete_total is None
            else (total / recipe.yield_units).quantize(MONEY)
        )
        return RecipeData(
            id=recipe.id,
            version_number=recipe.version_number,
            yield_units=recipe.yield_units,
            preparation=recipe.preparation,
            items=tuple(items),
            total_cost=complete_total,
            unit_cost=unit_cost,
            missing_prices=tuple(missing),
        )

    def _product_data(self, product: Product) -> ProductData:
        recipe = self._latest_recipe(product.business_id, product.id)
        recipe_data = None if recipe is None else self._recipe_data(recipe)
        cost = None if recipe_data is None else recipe_data.unit_cost
        profit = (
            None
            if cost is None or product.sale_price is None
            else product.sale_price - cost
        )
        margin = (
            None
            if profit is None or not product.sale_price
            else (profit / product.sale_price * 100).quantize(PERCENT)
        )
        return ProductData(
            id=product.id,
            business_id=product.business_id,
            name=product.name,
            photo_id=product.photo_id,
            recipe=recipe_data,
            sale_price=product.sale_price,
            gross_profit=profit,
            gross_margin_percent=margin,
        )

    def quote_recipe(
        self,
        *,
        business_id: UUID,
        yield_units: Decimal,
        items: tuple[RecipeItemInput, ...],
    ) -> dict[str, object]:
        """Quote a draft without creating a product or changing any price."""
        total = Decimal("0")
        missing: list[str] = []
        seen: set[UUID] = set()
        for item in items:
            if item.ingredient_id in seen:
                raise InvalidBusinessData("Un insumo no puede repetirse en la receta")
            seen.add(item.ingredient_id)
            ingredient = self._ingredient(business_id, item.ingredient_id)
            price = self._latest_price(business_id, ingredient)
            normalized = self._convert(item.quantity, item.unit, ingredient.base_unit)
            if price is None:
                missing.append(ingredient.name)
            else:
                total += price * normalized
        return {
            "total_cost": None if missing else str(total.quantize(MONEY)),
            "unit_cost": (
                None if missing else str((total / yield_units).quantize(MONEY))
            ),
            "missing_prices": missing,
            "yield_units": str(yield_units),
        }

    def _line_cost(
        self, ingredient: Ingredient, quantity: Decimal, unit: str
    ) -> Decimal | None:
        """Retain full line precision until the recipe total is rounded."""
        price = self._latest_price(ingredient.business_id, ingredient)
        return (
            None
            if price is None
            else price * self._convert(quantity, unit, ingredient.base_unit)
        )

    def create_recipe(
        self,
        *,
        business_id: UUID,
        product_id: UUID,
        yield_units: Decimal,
        preparation: str,
        items: tuple[RecipeItemInput, ...],
    ) -> RecipeData:
        self._product(business_id, product_id)
        latest = self._latest_recipe(business_id, product_id)
        version = 1 if latest is None else latest.version_number + 1
        recipe = RecipeVersion(
            business_id=business_id,
            product_id=product_id,
            version_number=version,
            yield_units=yield_units,
            preparation=preparation,
        )
        self._session.add(recipe)
        self._session.flush()
        seen: set[UUID] = set()
        for item in items:
            if item.ingredient_id in seen:
                raise InvalidBusinessData("Un insumo no puede repetirse en la receta")
            seen.add(item.ingredient_id)
            ingredient = self._ingredient(business_id, item.ingredient_id)
            self._convert(item.quantity, item.unit, ingredient.base_unit)
            self._session.add(
                RecipeItem(
                    business_id=business_id,
                    recipe_version_id=recipe.id,
                    ingredient_id=item.ingredient_id,
                    ingredient_name_snapshot=ingredient.name,
                    cost_snapshot=self._line_cost(ingredient, item.quantity, item.unit),
                    quantity=item.quantity,
                    unit=normalize_unit(item.unit),
                )
            )
        self._session.flush()
        return self._recipe_data(recipe)

    def list_recipes(self, *, business_id: UUID, product_id: UUID) -> list[RecipeData]:
        self._product(business_id, product_id)
        items = self._session.scalars(
            select(RecipeVersion)
            .where(
                RecipeVersion.business_id == business_id,
                RecipeVersion.product_id == product_id,
            )
            .order_by(RecipeVersion.version_number.desc())
        )
        latest = self._latest_recipe(business_id, product_id)
        return [
            self._recipe_data(item, historical=latest is None or item.id != latest.id)
            for item in items
        ]

    def get_recipe(
        self, *, business_id: UUID, product_id: UUID, recipe_id: UUID
    ) -> RecipeData:
        recipe = self._session.scalar(
            select(RecipeVersion).where(
                RecipeVersion.business_id == business_id,
                RecipeVersion.product_id == product_id,
                RecipeVersion.id == recipe_id,
            )
        )
        if recipe is None:
            raise RecordNotFound("Receta no encontrada")
        latest = self._latest_recipe(business_id, product_id)
        return self._recipe_data(
            recipe, historical=latest is None or recipe.id != latest.id
        )

    def delete_recipe(
        self, *, business_id: UUID, product_id: UUID, recipe_id: UUID
    ) -> None:
        self.get_recipe(
            business_id=business_id, product_id=product_id, recipe_id=recipe_id
        )
        recipe = self._session.get(RecipeVersion, recipe_id)
        if recipe is not None:
            self._session.delete(recipe)
            self._session.flush()

    def _recipe_unit_cost(self, business_id: UUID, product_id: UUID) -> Decimal:
        recipe = self._latest_recipe(business_id, product_id)
        if recipe is None:
            raise InvalidBusinessData("El producto no tiene una receta")
        data = self._recipe_data(recipe)
        if data.unit_cost is None:
            names = ", ".join(data.missing_prices)
            raise InvalidBusinessData(f"Faltan precios para calcular el costo: {names}")
        return data.unit_cost

    def recipe_unit_cost(self, *, business_id: UUID, product_id: UUID) -> Decimal:
        """Return the current exact unit cost for assistant-confirmed sales."""

        return self._recipe_unit_cost(business_id, product_id)

    def _sale_data(self, sale: Sale) -> SaleData:
        statement = (
            select(SaleLine, Product)
            .join(Product, Product.id == SaleLine.product_id)
            .where(
                SaleLine.business_id == sale.business_id, SaleLine.sale_id == sale.id
            )
            .order_by(Product.name)
        )
        lines = []
        total = Decimal("0")
        for line, product in self._session.execute(statement):
            revenue = (line.units * line.unit_price).quantize(MONEY)
            total += revenue
            lines.append(
                SaleLineData(
                    id=line.id,
                    product_id=product.id,
                    product_name=product.name,
                    units=line.units,
                    unit_price=line.unit_price,
                    unit_cost=line.unit_cost_snapshot,
                    revenue=revenue,
                )
            )
        return SaleData(
            id=sale.id,
            business_id=sale.business_id,
            sold_at=sale.sold_at,
            status=sale.status,
            total_income=total.quantize(MONEY),
            lines=tuple(lines),
        )

    def _replace_sale_lines(self, sale: Sale, lines: tuple[SaleLineInput, ...]) -> None:
        old_lines = {
            item.product_id: item
            for item in self._session.scalars(
                select(SaleLine).where(
                    SaleLine.business_id == sale.business_id,
                    SaleLine.sale_id == sale.id,
                )
            )
        }
        self._session.execute(
            delete(SaleLine).where(
                SaleLine.business_id == sale.business_id, SaleLine.sale_id == sale.id
            )
        )
        seen: set[UUID] = set()
        for line in lines:
            if line.product_id in seen:
                raise InvalidBusinessData(
                    "Un producto no puede repetirse en la misma venta"
                )
            seen.add(line.product_id)
            product = self._product(sale.business_id, line.product_id)
            old = old_lines.get(line.product_id)
            price = (
                line.unit_price
                if line.unit_price is not None
                else (old.unit_price if old else product.sale_price)
            )
            if price is None:
                raise InvalidBusinessData(
                    "Configura un precio de venta para este producto o indica el precio cobrado"
                )
            self._session.add(
                SaleLine(
                    business_id=sale.business_id,
                    sale_id=sale.id,
                    product_id=line.product_id,
                    units=line.units,
                    unit_price=price,
                    unit_cost_snapshot=(
                        old.unit_cost_snapshot
                        if old
                        else self._recipe_unit_cost(sale.business_id, line.product_id)
                    ),
                )
            )
        self._session.flush()

    def create_sale(
        self, *, business_id: UUID, sold_at: datetime, lines: tuple[SaleLineInput, ...]
    ) -> SaleData:
        sale = Sale(business_id=business_id, sold_at=sold_at, status="active")
        self._session.add(sale)
        self._session.flush()
        self._replace_sale_lines(sale, lines)
        return self._sale_data(sale)

    def list_sales(
        self, *, business_id: UUID, period_start: date | None, period_end: date | None
    ) -> list[SaleData]:
        statement = select(Sale).where(Sale.business_id == business_id)
        if period_start is not None:
            statement = statement.where(
                Sale.sold_at
                >= datetime.combine(period_start, time.min, tzinfo=timezone.utc)
            )
        if period_end is not None:
            statement = statement.where(
                Sale.sold_at
                <= datetime.combine(period_end, time.max, tzinfo=timezone.utc)
            )
        items = self._session.scalars(statement.order_by(Sale.sold_at.desc()))
        return [self._sale_data(item) for item in items]

    def get_sale(self, *, business_id: UUID, sale_id: UUID) -> SaleData:
        return self._sale_data(self._sale(business_id, sale_id))

    def update_sale(
        self,
        *,
        business_id: UUID,
        sale_id: UUID,
        sold_at: datetime,
        lines: tuple[SaleLineInput, ...],
    ) -> SaleData:
        sale = self._sale(business_id, sale_id)
        if sale.status == "cancelled":
            raise ResourceConflict("Una venta anulada no puede modificarse")
        sale.sold_at = sold_at
        self._replace_sale_lines(sale, lines)
        return self._sale_data(sale)

    def cancel_sale(self, *, business_id: UUID, sale_id: UUID) -> SaleData:
        sale = self._sale(business_id, sale_id)
        sale.status = "cancelled"
        sale.cancelled_at = datetime.now(timezone.utc)
        self._session.flush()
        return self._sale_data(sale)

    def price_history(
        self, *, business_id: UUID, ingredient_id: UUID
    ) -> list[PricePointData]:
        ingredient = self._ingredient(business_id, ingredient_id)
        rows = self._session.execute(
            select(Purchase, PurchaseLine)
            .join(PurchaseLine, PurchaseLine.purchase_id == Purchase.id)
            .where(
                Purchase.business_id == business_id,
                Purchase.record_type == "reference",
                PurchaseLine.ingredient_id == ingredient_id,
            )
            .order_by(Purchase.purchased_at)
        )
        output = []
        previous: Decimal | None = None
        previous_unit: str | None = None
        for purchase, line in rows:
            historical_unit = normalize_unit(
                line.base_unit_snapshot or ingredient.base_unit
            )
            normalized = self._convert(line.quantity, line.unit, historical_unit)
            price = (line.total_price / normalized).quantize(Decimal("0.0001"))
            variation = None
            if (
                previous is not None
                and previous != Decimal("0")
                and previous_unit == historical_unit
            ):
                variation = ((price - previous) / previous * 100).quantize(PERCENT)
            output.append(
                PricePointData(
                    purchase_id=purchase.id,
                    purchased_at=purchase.purchased_at,
                    unit_price=price,
                    base_unit=historical_unit,
                    variation_percent=variation,
                )
            )
            previous = price
            previous_unit = historical_unit
        return output

    def cost_impacts(
        self, *, business_id: UUID, ingredient_id: UUID
    ) -> list[CostImpactData]:
        history = self.price_history(
            business_id=business_id, ingredient_id=ingredient_id
        )
        if len(history) < 2:
            return []
        ingredient = self._ingredient(business_id, ingredient_id)
        previous_price = history[-2].unit_price / self._convert(
            Decimal("1"), history[-2].base_unit, ingredient.base_unit
        )
        current_price = history[-1].unit_price / self._convert(
            Decimal("1"), history[-1].base_unit, ingredient.base_unit
        )
        latest_versions = (
            select(
                RecipeVersion.product_id,
                func.max(RecipeVersion.version_number).label("version"),
            )
            .where(RecipeVersion.business_id == business_id)
            .group_by(RecipeVersion.product_id)
            .subquery()
        )
        rows = self._session.execute(
            select(Product, RecipeVersion, RecipeItem)
            .join(RecipeVersion, RecipeVersion.product_id == Product.id)
            .join(
                latest_versions,
                (latest_versions.c.product_id == RecipeVersion.product_id)
                & (latest_versions.c.version == RecipeVersion.version_number),
            )
            .join(RecipeItem, RecipeItem.recipe_version_id == RecipeVersion.id)
            .where(
                Product.business_id == business_id,
                RecipeItem.ingredient_id == ingredient_id,
            )
        )
        output = []
        for product, recipe, item in rows:
            normalized = self._convert(item.quantity, item.unit, ingredient.base_unit)
            difference = (
                (current_price - previous_price) * normalized / recipe.yield_units
            ).quantize(MONEY)
            current_cost = self._recipe_data(recipe).unit_cost
            if current_cost is None:
                continue
            old_cost = (current_cost - difference).quantize(MONEY)
            variation = (
                None
                if old_cost == 0
                else (difference / old_cost * 100).quantize(PERCENT)
            )
            output.append(
                CostImpactData(
                    product_id=product.id,
                    product_name=product.name,
                    previous_unit_cost=old_cost,
                    current_unit_cost=current_cost,
                    difference=difference,
                    variation_percent=variation,
                    sale_price=product.sale_price,
                    previous_gross_profit=(
                        None
                        if product.sale_price is None
                        else product.sale_price - old_cost
                    ),
                    current_gross_profit=(
                        None
                        if product.sale_price is None
                        else product.sale_price - current_cost
                    ),
                    current_margin_percent=(
                        None
                        if not product.sale_price
                        else (
                            (product.sale_price - current_cost)
                            / product.sale_price
                            * 100
                        ).quantize(PERCENT)
                    ),
                )
            )
        return output

    def financial_summary(
        self, *, business_id: UUID, period_start: date, period_end: date
    ) -> FinancialSummaryData:
        sales = self.list_sales(
            business_id=business_id, period_start=period_start, period_end=period_end
        )
        active_sales = [sale for sale in sales if sale.status == "active"]
        income = sum((sale.total_income for sale in active_sales), Decimal("0"))
        sale_costs = sum(
            (
                line.units * line.unit_cost
                for sale in active_sales
                for line in sale.lines
            ),
            Decimal("0"),
        )
        expenses = self._session.scalars(
            select(Expense).where(
                Expense.business_id == business_id,
                Expense.period_start <= period_end,
                Expense.period_end >= period_start,
            )
        )
        fixed = Decimal("0")
        variable = sale_costs
        for expense in expenses:
            if expense.cost_type == "fixed":
                fixed += expense.amount
            else:
                variable += expense.amount
        return FinancialSummaryData(
            period_start=period_start,
            period_end=period_end,
            income=income.quantize(MONEY),
            variable_costs=variable.quantize(MONEY),
            fixed_costs=fixed.quantize(MONEY),
            profit=(income - variable - fixed).quantize(MONEY),
        )
