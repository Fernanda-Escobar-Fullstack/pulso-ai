"""Store purchases, expenses, sales, and immutable price snapshots."""

from datetime import date, datetime
from decimal import Decimal
from uuid import UUID

from sqlalchemy import (
    CheckConstraint,
    Date,
    DateTime,
    ForeignKey,
    ForeignKeyConstraint,
    Index,
    Numeric,
    String,
    UniqueConstraint,
    Uuid,
    func,
)
from sqlalchemy.orm import Mapped, mapped_column

from pulso.infrastructure.database.base import Base, CreatedAtMixin, IdentifierMixin


class Purchase(IdentifierMixin, CreatedAtMixin, Base):
    """Store a purchase header without treating it as a sale cost."""

    __tablename__ = "purchases"
    __table_args__ = (
        UniqueConstraint("business_id", "id"),
        CheckConstraint(
            "record_type IN ('reference', 'daily')",
            name="supported_purchase_record_type",
        ),
        Index("ix_purchases_business_date", "business_id", "purchased_at"),
    )

    business_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("businesses.id", ondelete="CASCADE")
    )
    purchased_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
    supplier_note: Mapped[str | None] = mapped_column(String(255), nullable=True)
    record_type: Mapped[str] = mapped_column(
        String(16), default="daily", nullable=False
    )


class PurchaseLine(IdentifierMixin, Base):
    """Save a quantity and the price paid at purchase time."""

    __tablename__ = "purchase_lines"
    __table_args__ = (
        UniqueConstraint("business_id", "id"),
        ForeignKeyConstraint(
            ["business_id", "purchase_id"],
            ["purchases.business_id", "purchases.id"],
            name="fk_purchase_line_purchase_same_business",
        ),
        ForeignKeyConstraint(
            ["business_id", "ingredient_id"],
            ["ingredients.business_id", "ingredients.id"],
            name="fk_purchase_line_ingredient_same_business",
        ),
        CheckConstraint("quantity > 0", name="positive_quantity"),
        CheckConstraint("total_price >= 0", name="nonnegative_total"),
        Index("ix_purchase_lines_business_id", "business_id"),
    )

    business_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("businesses.id", ondelete="CASCADE")
    )
    purchase_id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), nullable=False)
    ingredient_id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), nullable=False)
    quantity: Mapped[Decimal] = mapped_column(Numeric(18, 3), nullable=False)
    unit: Mapped[str] = mapped_column(String(16), nullable=False)
    total_price: Mapped[Decimal] = mapped_column(Numeric(18, 2), nullable=False)
    ingredient_name_snapshot: Mapped[str | None] = mapped_column(
        String(160), nullable=True
    )
    base_unit_snapshot: Mapped[str | None] = mapped_column(String(16), nullable=True)


class Expense(IdentifierMixin, CreatedAtMixin, Base):
    """Store one business cost for an explicit accounting period."""

    __tablename__ = "expenses"
    __table_args__ = (
        UniqueConstraint("business_id", "id"),
        CheckConstraint("amount >= 0", name="nonnegative_amount"),
        CheckConstraint("period_end >= period_start", name="valid_period"),
        CheckConstraint(
            "cost_type IN ('fixed', 'variable')", name="supported_cost_type"
        ),
        CheckConstraint(
            "periodicity IN ('one_time', 'weekly', 'monthly', 'yearly')",
            name="supported_periodicity",
        ),
        Index("ix_expenses_business_period", "business_id", "period_start"),
    )

    business_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("businesses.id", ondelete="CASCADE")
    )
    category: Mapped[str] = mapped_column(String(80), nullable=False)
    cost_type: Mapped[str] = mapped_column(String(16), default="fixed", nullable=False)
    periodicity: Mapped[str] = mapped_column(
        String(20), default="monthly", nullable=False
    )
    amount: Mapped[Decimal] = mapped_column(Numeric(18, 2), nullable=False)
    period_start: Mapped[date] = mapped_column(Date, nullable=False)
    period_end: Mapped[date] = mapped_column(Date, nullable=False)


class Sale(IdentifierMixin, CreatedAtMixin, Base):
    """Store one completed business sale."""

    __tablename__ = "sales"
    __table_args__ = (
        UniqueConstraint("business_id", "id"),
        CheckConstraint("status IN ('active', 'cancelled')", name="supported_status"),
        Index("ix_sales_business_date", "business_id", "sold_at"),
    )

    business_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("businesses.id", ondelete="CASCADE")
    )
    sold_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
    status: Mapped[str] = mapped_column(String(16), default="active", nullable=False)
    cancelled_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )


class SaleLine(IdentifierMixin, Base):
    """Keep unit prices and unit costs from the time of a sale."""

    __tablename__ = "sale_lines"
    __table_args__ = (
        UniqueConstraint("business_id", "id"),
        ForeignKeyConstraint(
            ["business_id", "sale_id"],
            ["sales.business_id", "sales.id"],
            name="fk_sale_line_sale_same_business",
        ),
        ForeignKeyConstraint(
            ["business_id", "product_id"],
            ["products.business_id", "products.id"],
            name="fk_sale_line_product_same_business",
        ),
        CheckConstraint("units > 0", name="positive_units"),
        CheckConstraint("unit_price >= 0", name="nonnegative_price"),
        CheckConstraint("unit_cost_snapshot >= 0", name="nonnegative_cost"),
        Index("ix_sale_lines_business_id", "business_id"),
    )

    business_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("businesses.id", ondelete="CASCADE")
    )
    sale_id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), nullable=False)
    product_id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), nullable=False)
    units: Mapped[Decimal] = mapped_column(Numeric(18, 3), nullable=False)
    unit_price: Mapped[Decimal] = mapped_column(Numeric(18, 2), nullable=False)
    unit_cost_snapshot: Mapped[Decimal] = mapped_column(Numeric(18, 2), nullable=False)
