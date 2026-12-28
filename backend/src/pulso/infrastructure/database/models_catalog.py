"""Store ingredients, products, and their recipes."""

from decimal import Decimal
from uuid import UUID

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    ForeignKey,
    ForeignKeyConstraint,
    Index,
    Integer,
    Numeric,
    String,
    Text,
    UniqueConstraint,
    Uuid,
)
from sqlalchemy.orm import Mapped, mapped_column

from pulso.infrastructure.database.base import Base, CreatedAtMixin, IdentifierMixin


class Ingredient(IdentifierMixin, CreatedAtMixin, Base):
    """Store a named ingredient that belongs to one business."""

    __tablename__ = "ingredients"
    __table_args__ = (
        UniqueConstraint("business_id", "id"),
        UniqueConstraint("business_id", "name"),
        Index("ix_ingredients_business_id", "business_id"),
    )

    business_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("businesses.id", ondelete="CASCADE")
    )
    name: Mapped[str] = mapped_column(String(160), nullable=False)
    base_unit: Mapped[str] = mapped_column(String(16), nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)


class Product(IdentifierMixin, CreatedAtMixin, Base):
    """Store a product and an optional photo owned by the same business."""

    __tablename__ = "products"
    __table_args__ = (
        UniqueConstraint("business_id", "id"),
        UniqueConstraint("business_id", "name"),
        ForeignKeyConstraint(
            ["business_id", "photo_id"],
            ["media_assets.business_id", "media_assets.id"],
            name="fk_product_photo_same_business",
        ),
        Index("ix_products_business_id", "business_id"),
        CheckConstraint("sale_price >= 0", name="nonnegative_sale_price"),
    )

    business_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("businesses.id", ondelete="CASCADE")
    )
    name: Mapped[str] = mapped_column(String(160), nullable=False)
    sale_price: Mapped[Decimal | None] = mapped_column(Numeric(18, 2), nullable=True)
    photo_id: Mapped[UUID | None] = mapped_column(Uuid(as_uuid=True), nullable=True)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)


class RecipeVersion(IdentifierMixin, CreatedAtMixin, Base):
    """Save one historical recipe for a product."""

    __tablename__ = "recipe_versions"
    __table_args__ = (
        UniqueConstraint("business_id", "id"),
        UniqueConstraint("business_id", "product_id", "version_number"),
        ForeignKeyConstraint(
            ["business_id", "product_id"],
            ["products.business_id", "products.id"],
            name="fk_recipe_product_same_business",
        ),
        CheckConstraint("yield_units > 0", name="positive_yield"),
        CheckConstraint("version_number > 0", name="positive_version"),
        Index("ix_recipe_versions_business_id", "business_id"),
    )

    business_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("businesses.id", ondelete="CASCADE")
    )
    product_id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), nullable=False)
    version_number: Mapped[int] = mapped_column(Integer, nullable=False)
    yield_units: Mapped[Decimal] = mapped_column(Numeric(18, 3), nullable=False)
    preparation: Mapped[str] = mapped_column(Text, nullable=False)


class RecipeItem(IdentifierMixin, Base):
    """Record one ingredient quantity in a saved recipe."""

    __tablename__ = "recipe_items"
    __table_args__ = (
        UniqueConstraint("business_id", "id"),
        ForeignKeyConstraint(
            ["business_id", "recipe_version_id"],
            ["recipe_versions.business_id", "recipe_versions.id"],
            name="fk_recipe_item_version_same_business",
        ),
        ForeignKeyConstraint(
            ["business_id", "ingredient_id"],
            ["ingredients.business_id", "ingredients.id"],
            name="fk_recipe_item_ingredient_same_business",
        ),
        CheckConstraint("quantity > 0", name="positive_quantity"),
        Index("ix_recipe_items_business_id", "business_id"),
    )

    business_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("businesses.id", ondelete="CASCADE")
    )
    recipe_version_id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), nullable=False)
    ingredient_id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), nullable=False)
    quantity: Mapped[Decimal] = mapped_column(Numeric(18, 3), nullable=False)
    unit: Mapped[str] = mapped_column(String(16), nullable=False)
    ingredient_name_snapshot: Mapped[str | None] = mapped_column(
        String(160), nullable=True
    )
    cost_snapshot: Mapped[Decimal | None] = mapped_column(Numeric(24, 9), nullable=True)
