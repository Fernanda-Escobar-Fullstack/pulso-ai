"""Build grounded assistant context without handling confirmed actions."""

import json
from uuid import UUID

from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from pulso.infrastructure.database.management_repository import SqlManagementRepository
from pulso.infrastructure.database.models import (
    ChatMessage,
    ChatThread,
    Expense,
    Ingredient,
    MediaAsset,
    Product,
    RecipeVersion,
    Sale,
)


class SqlAssistantContext:
    """Read public business data used to ground model answers."""

    def __init__(self, session: Session) -> None:
        """Reuse the current request transaction."""

        self._session = session

    def build(
        self, *, business_id: UUID, user_id: UUID, thread_id: UUID, query: str
    ) -> str:
        """Return scoped records without secrets or private filesystem paths."""

        context = {
            "query_terms": query[:300],
            "ingredients": self._ingredient_details(business_id),
            "archived_ingredients": [
                {"id": str(row.id), "name": row.name}
                for row in self._session.scalars(
                    select(Ingredient)
                    .where(
                        Ingredient.business_id == business_id,
                        Ingredient.is_active.is_(False),
                    )
                    .limit(50)
                )
            ],
            "products": self._product_details(business_id),
            "expenses": [
                {
                    "id": str(item.id),
                    "category": item.category,
                    "amount": str(item.amount),
                    "period_start": item.period_start.isoformat(),
                    "period_end": item.period_end.isoformat(),
                }
                for item in self._expenses(business_id)
            ],
            "recipe_versions": [
                {
                    "id": str(item.id),
                    "product_id": str(item.product_id),
                    "version": item.version_number,
                    "yield_units": str(item.yield_units),
                }
                for item in self._recipes(business_id)
            ],
            "sales": [
                {"id": str(item.id), "sold_at": item.sold_at.isoformat()}
                for item in self._sales(business_id)
            ],
            "documents": [
                {"id": str(item.id), "type": item.type}
                for item in self._documents(business_id, user_id, thread_id)
            ],
            "conversation_matches": [
                {
                    "role": item.role,
                    "text": item.text[:1000],
                    "created_at": item.created_at.isoformat(),
                }
                for item in self._conversation_matches(
                    business_id, user_id, thread_id, query
                )
            ],
        }
        return json.dumps(context, ensure_ascii=False, separators=(",", ":"))

    def _ingredients(self, business_id: UUID) -> list[Ingredient]:
        """Read only records inside this business."""

        ingredients = list(
            self._session.scalars(
                select(Ingredient)
                .where(
                    Ingredient.business_id == business_id,
                    Ingredient.is_active.is_(True),
                )
                .order_by(Ingredient.name)
                .limit(50)
            )
        )
        return ingredients

    def _products(self, business_id: UUID) -> list[Product]:
        """Read only records inside this business."""

        products = list(
            self._session.scalars(
                select(Product)
                .where(Product.business_id == business_id, Product.is_active.is_(True))
                .order_by(Product.name)
                .limit(50)
            )
        )
        return products

    def _expenses(self, business_id: UUID) -> list[Expense]:
        """Read only records inside this business."""

        expenses = list(
            self._session.scalars(
                select(Expense)
                .where(Expense.business_id == business_id)
                .order_by(Expense.period_start.desc())
                .limit(50)
            )
        )
        return expenses

    def _recipes(self, business_id: UUID) -> list[RecipeVersion]:
        """Read only records inside this business."""

        recipes = list(
            self._session.scalars(
                select(RecipeVersion)
                .where(RecipeVersion.business_id == business_id)
                .order_by(RecipeVersion.created_at.desc())
                .limit(25)
            )
        )
        return recipes

    def _sales(self, business_id: UUID) -> list[Sale]:
        """Read only records inside this business."""

        sales = list(
            self._session.scalars(
                select(Sale)
                .where(Sale.business_id == business_id)
                .order_by(Sale.sold_at.desc())
                .limit(25)
            )
        )
        return sales

    def _documents(
        self, business_id: UUID, user_id: UUID, thread_id: UUID
    ) -> list[MediaAsset]:
        """Read only records inside this business."""

        documents = list(
            self._session.scalars(
                select(MediaAsset)
                .where(
                    MediaAsset.business_id == business_id,
                    MediaAsset.uploaded_by == user_id,
                    MediaAsset.thread_id == thread_id,
                    MediaAsset.is_deleted.is_(False),
                )
                .order_by(MediaAsset.created_at.desc())
                .limit(25)
            )
        )
        return documents

    def _conversation_matches(
        self, business_id: UUID, user_id: UUID, thread_id: UUID, query: str
    ) -> list[ChatMessage]:
        """Search past text without crossing business boundaries."""

        search_terms = [
            word.strip(".,;:!?¿¡()[]{}\"'")
            for word in query.casefold().split()
            if len(word.strip(".,;:!?¿¡()[]{}\"'")) >= 4
        ][:6]
        conversation_matches: list[ChatMessage] = []
        if search_terms:
            conversation_matches = list(
                self._session.scalars(
                    select(ChatMessage)
                    .join(ChatThread, ChatThread.id == ChatMessage.thread_id)
                    .where(
                        ChatThread.user_id == user_id,
                        ChatThread.business_id == business_id,
                        ChatMessage.thread_id == thread_id,
                        ChatMessage.business_id == business_id,
                        or_(
                            *(
                                ChatMessage.text.ilike(f"%{term}%")
                                for term in search_terms
                            )
                        ),
                    )
                    .order_by(ChatMessage.created_at.desc())
                    .limit(10)
                )
            )
        return conversation_matches

    def _ingredient_details(self, business_id: UUID) -> list[dict[str, object]]:
        """Include exact price changes and profit impacts."""

        ingredients = self._ingredients(business_id)
        management = SqlManagementRepository(self._session)
        ingredient_details: list[dict[str, object]] = []
        for ingredient in ingredients:
            history = management.price_history(
                business_id=business_id, ingredient_id=ingredient.id
            )
            impacts = management.cost_impacts(
                business_id=business_id, ingredient_id=ingredient.id
            )
            ingredient_details.append(
                {
                    "id": str(ingredient.id),
                    "name": ingredient.name,
                    "unit": ingredient.base_unit,
                    "latest_unit_price": (
                        str(history[-1].unit_price) if history else None
                    ),
                    "latest_price_date": (
                        history[-1].purchased_at.isoformat() if history else None
                    ),
                    "latest_cost_impacts": [
                        {
                            "product": impact.product_name,
                            "previous_unit_cost": str(impact.previous_unit_cost),
                            "current_unit_cost": str(impact.current_unit_cost),
                            "difference": str(impact.difference),
                            "sale_price": (
                                None
                                if impact.sale_price is None
                                else str(impact.sale_price)
                            ),
                            "previous_gross_profit": (
                                None
                                if impact.previous_gross_profit is None
                                else str(impact.previous_gross_profit)
                            ),
                            "current_gross_profit": (
                                None
                                if impact.current_gross_profit is None
                                else str(impact.current_gross_profit)
                            ),
                            "variation_percent": (
                                str(impact.variation_percent)
                                if impact.variation_percent is not None
                                else None
                            ),
                        }
                        for impact in impacts
                    ],
                }
            )
        return ingredient_details

    def _product_details(self, business_id: UUID) -> list[dict[str, object]]:
        """Include backend product costs, prices, and margins."""

        products = self._products(business_id)
        management = SqlManagementRepository(self._session)
        product_details: list[dict[str, object]] = []
        for product_row in products:
            product = management.get_product(
                business_id=business_id, product_id=product_row.id
            )
            recipe = product.recipe
            product_details.append(
                {
                    "id": str(product.id),
                    "name": product.name,
                    "sale_price": (
                        None if product.sale_price is None else str(product.sale_price)
                    ),
                    "gross_profit": (
                        None
                        if product.gross_profit is None
                        else str(product.gross_profit)
                    ),
                    "gross_margin_percent": (
                        None
                        if product.gross_margin_percent is None
                        else str(product.gross_margin_percent)
                    ),
                    "recipe": (
                        None
                        if recipe is None
                        else {
                            "yield_units": str(recipe.yield_units),
                            "total_cost": (
                                str(recipe.total_cost)
                                if recipe.total_cost is not None
                                else None
                            ),
                            "unit_cost": (
                                str(recipe.unit_cost)
                                if recipe.unit_cost is not None
                                else None
                            ),
                            "missing_prices": list(recipe.missing_prices),
                            "items": [
                                {
                                    "ingredient": line.ingredient_name,
                                    "quantity": str(line.quantity),
                                    "unit": line.unit,
                                    "cost": (
                                        str(line.cost)
                                        if line.cost is not None
                                        else None
                                    ),
                                }
                                for line in recipe.items
                            ],
                        }
                    ),
                }
            )
        return product_details
