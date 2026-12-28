"""Check persistent records, access rules, and database integrity."""

from collections.abc import Iterator
from datetime import UTC, date, datetime
from decimal import Decimal
from pathlib import Path
from typing import Protocol
from uuid import UUID

import pytest
from sqlalchemy import create_engine, event, select
from sqlalchemy.engine import Engine
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, sessionmaker

from pulso.application.expense_service import ExpenseService
from pulso.application.ingredient_service import IngredientService
from pulso.domain.exceptions import (
    BusinessAccessDenied,
    InvalidBusinessData,
    RecordNotFound,
)
from pulso.infrastructure.database.base import Base
from pulso.infrastructure.database.models import (
    Business,
    Expense,
    Ingredient,
    Membership,
    Product,
    Purchase,
    PurchaseLine,
    Sale,
    SaleLine,
    User,
)
from pulso.infrastructure.database.repositories import (
    SqlBusinessAccess,
    SqlExpenseRepository,
    SqlIngredientRepository,
)
from pulso.infrastructure.database.session import make_session_factory


class SqliteCursor(Protocol):
    """Describe the small cursor interface used by this test."""

    def execute(self, statement: str) -> object:
        """Run a database option statement."""
        ...

    def close(self) -> None:
        """Close the temporary cursor."""
        ...


class SqliteConnection(Protocol):
    """Describe the SQLite connection methods used by this test."""

    def cursor(self) -> SqliteCursor:
        """Create a cursor for database options."""
        ...


@pytest.fixture
def database_engine(tmp_path: Path) -> Iterator[Engine]:
    """Create a real database file that can be reopened in the tests."""
    engine = create_engine(f"sqlite:///{tmp_path / 'pulso_test.db'}")

    # SQLite only checks foreign keys when this option is enabled.
    @event.listens_for(engine, "connect")
    def enable_foreign_keys(
        dbapi_connection: SqliteConnection, connection_record: object
    ) -> None:
        """Enable foreign key checks on every SQLite connection."""
        cursor = dbapi_connection.cursor()
        cursor.execute("PRAGMA foreign_keys=ON")
        cursor.close()

    Base.metadata.create_all(engine)
    yield engine
    engine.dispose()


@pytest.fixture
def sample_accounts(
    database_engine: Engine,
) -> tuple[sessionmaker[Session], UUID, UUID, UUID, UUID]:
    """Create two businesses with different owners."""
    factory = make_session_factory(database_engine)
    with factory.begin() as session:
        owner = User(email="owner@example.test", password_hash="hashed-only")
        stranger = User(email="other@example.test", password_hash="hashed-only")
        business_a = Business(name="Bakery A", currency="BOB")
        business_b = Business(name="Bakery B", currency="BOB")
        session.add_all([owner, stranger, business_a, business_b])
        session.flush()
        session.add_all(
            [
                Membership(user_id=owner.id, business_id=business_a.id, role="owner"),
                Membership(
                    user_id=stranger.id, business_id=business_b.id, role="owner"
                ),
            ]
        )
        identities = owner.id, stranger.id, business_a.id, business_b.id
    return factory, *identities


def test_ingredient_survives_session_restart(
    sample_accounts: tuple[sessionmaker[Session], UUID, UUID, UUID, UUID],
) -> None:
    """Create, change, and reload an ingredient in separate sessions."""
    factory, owner_id, _, business_id, _ = sample_accounts
    with factory.begin() as session:
        service = IngredientService(
            access=SqlBusinessAccess(session),
            ingredients=SqlIngredientRepository(session),
        )
        created = service.create(
            user_id=owner_id,
            business_id=business_id,
            name="Flour",
            base_unit="kg",
        )
        updated = service.rename(
            user_id=owner_id,
            business_id=business_id,
            ingredient_id=created.id,
            name="Wheat flour",
        )
        assert updated.name == "Wheat flour"

    # Open a new session to prove that the committed row can be read.
    with factory() as session:
        service = IngredientService(
            access=SqlBusinessAccess(session),
            ingredients=SqlIngredientRepository(session),
        )
        found = service.get(
            user_id=owner_id, business_id=business_id, ingredient_id=created.id
        )
        assert found.name == "Wheat flour"
        assert (
            len(service.list_for_business(user_id=owner_id, business_id=business_id))
            == 1
        )


def test_unauthorized_owner_cannot_read_or_write(
    sample_accounts: tuple[sessionmaker[Session], UUID, UUID, UUID, UUID],
) -> None:
    """Block a user from changing another owner's business."""
    factory, owner_id, stranger_id, business_id, _ = sample_accounts
    with factory.begin() as session:
        service = IngredientService(
            access=SqlBusinessAccess(session),
            ingredients=SqlIngredientRepository(session),
        )
        created = service.create(
            user_id=owner_id,
            business_id=business_id,
            name="Milk",
            base_unit="l",
        )

    with factory() as session:
        service = IngredientService(
            access=SqlBusinessAccess(session),
            ingredients=SqlIngredientRepository(session),
        )
        # A user without membership cannot read or change this record.
        with pytest.raises(BusinessAccessDenied):
            service.get(
                user_id=stranger_id,
                business_id=business_id,
                ingredient_id=created.id,
            )
        with pytest.raises(BusinessAccessDenied):
            service.rename(
                user_id=stranger_id,
                business_id=business_id,
                ingredient_id=created.id,
                name="Changed",
            )


def test_repository_always_filters_business_id(
    sample_accounts: tuple[sessionmaker[Session], UUID, UUID, UUID, UUID],
) -> None:
    """Hide other-business records even when IDs are known."""
    factory, owner_id, _, business_a, business_b = sample_accounts
    with factory.begin() as session:
        repo = SqlIngredientRepository(session)
        saved = repo.create(business_id=business_a, name="Salt", base_unit="g")
    with factory() as session:
        repo = SqlIngredientRepository(session)
        with pytest.raises(RecordNotFound):
            repo.get(business_id=business_b, ingredient_id=saved.id)
        with pytest.raises(RecordNotFound):
            repo.rename(business_id=business_b, ingredient_id=saved.id, name="Bad")
        assert repo.list_for_business(business_id=business_b) == []
        # The right owner can still read the record afterward.
        service = IngredientService(access=SqlBusinessAccess(session), ingredients=repo)
        found = service.get(
            user_id=owner_id, business_id=business_a, ingredient_id=saved.id
        )
        assert found.name == "Salt"


def test_expense_persists_with_decimal_amount(
    sample_accounts: tuple[sessionmaker[Session], UUID, UUID, UUID, UUID],
) -> None:
    """Create and update a Decimal expense across transactions."""
    factory, owner_id, _, business_id, _ = sample_accounts
    with factory.begin() as session:
        service = ExpenseService(
            access=SqlBusinessAccess(session), expenses=SqlExpenseRepository(session)
        )
        saved = service.create(
            user_id=owner_id,
            business_id=business_id,
            category="Rent",
            amount=Decimal("1250.50"),
            period_start=date(2026, 11, 1),
            period_end=date(2026, 11, 30),
        )
        assert saved.amount == Decimal("1250.50")
    with factory.begin() as session:
        service = ExpenseService(
            access=SqlBusinessAccess(session), expenses=SqlExpenseRepository(session)
        )
        updated = service.change_amount(
            user_id=owner_id,
            business_id=business_id,
            expense_id=saved.id,
            amount=Decimal("1200.00"),
        )
        assert updated.amount == Decimal("1200.00")
    with factory() as session:
        found = session.scalar(select(Expense).where(Expense.id == saved.id))
        assert found is not None
        assert found.amount == Decimal("1200.00")


def test_expense_rejects_bad_amounts(
    sample_accounts: tuple[sessionmaker[Session], UUID, UUID, UUID, UUID],
) -> None:
    """Reject invalid amounts before starting a database change."""
    factory, owner_id, _, business_id, _ = sample_accounts
    with factory() as session:
        service = ExpenseService(
            access=SqlBusinessAccess(session), expenses=SqlExpenseRepository(session)
        )
        # An expense cannot be negative or contain hidden fractional cents.
        for amount in (Decimal("-2"), Decimal("NaN"), Decimal("1.234")):
            with pytest.raises(InvalidBusinessData):
                service.create(
                    user_id=owner_id,
                    business_id=business_id,
                    category="Rent",
                    amount=amount,
                    period_start=date(2026, 11, 1),
                    period_end=date(2026, 11, 30),
                )


def test_database_prevents_cross_business_purchase_lines(
    sample_accounts: tuple[sessionmaker[Session], UUID, UUID, UUID, UUID],
) -> None:
    """Prevent purchase lines from linking ingredients of another business."""
    factory, _, _, business_a, business_b = sample_accounts
    with factory.begin() as session:
        ingredient = Ingredient(business_id=business_b, name="Butter", base_unit="kg")
        purchase = Purchase(business_id=business_a, purchased_at=datetime.now(UTC))
        session.add_all([ingredient, purchase])
        session.flush()
        keys = ingredient.id, purchase.id

    with pytest.raises(IntegrityError), factory.begin() as session:
        session.add(
            PurchaseLine(
                business_id=business_a,
                purchase_id=keys[1],
                ingredient_id=keys[0],
                quantity=Decimal("2.000"),
                unit="kg",
                total_price=Decimal("40.00"),
            )
        )
        session.flush()


def test_sale_keeps_historical_cost_and_price(
    sample_accounts: tuple[sessionmaker[Session], UUID, UUID, UUID, UUID],
) -> None:
    """Keep sold values after the product record changes."""
    factory, _, _, business_id, _ = sample_accounts
    with factory.begin() as session:
        product = Product(business_id=business_id, name="Cake")
        sale = Sale(business_id=business_id, sold_at=datetime.now(UTC))
        session.add_all([product, sale])
        session.flush()
        line = SaleLine(
            business_id=business_id,
            sale_id=sale.id,
            product_id=product.id,
            units=Decimal("2.000"),
            unit_price=Decimal("30.00"),
            unit_cost_snapshot=Decimal("12.50"),
        )
        session.add(line)
        session.flush()
        saved_id = line.id
        product.name = "Birthday Cake"

    with factory() as session:
        recorded = session.get(SaleLine, saved_id)
        assert recorded is not None
        assert recorded.unit_price == Decimal("30.00")
        assert recorded.unit_cost_snapshot == Decimal("12.50")


def test_database_rejects_negative_expense(
    sample_accounts: tuple[sessionmaker[Session], UUID, UUID, UUID, UUID],
) -> None:
    """Stop invalid expenses even if they bypass the service layer."""
    factory, _, _, business_id, _ = sample_accounts
    with pytest.raises(IntegrityError), factory.begin() as session:
        session.add(
            Expense(
                business_id=business_id,
                category="Bad",
                amount=Decimal("-1.00"),
                period_start=date(2026, 11, 1),
                period_end=date(2026, 11, 30),
            )
        )
        session.flush()


def test_data_survives_engine_restart(tmp_path: Path) -> None:
    """Keep data on disk when the database engine is replaced."""
    database_url = f"sqlite:///{tmp_path / 'restart_check.db'}"
    first_engine = create_engine(database_url)
    Base.metadata.create_all(first_engine)
    with make_session_factory(first_engine).begin() as session:
        business = Business(name="Persistent Bakery", currency="BOB")
        session.add(business)
        session.flush()
        business_id = business.id
    first_engine.dispose()

    # Create a new connection to the same file after closing the first one.
    new_engine = create_engine(database_url)
    with make_session_factory(new_engine)() as session:
        saved = session.get(Business, business_id)
        assert saved is not None
        assert saved.name == "Persistent Bakery"
    new_engine.dispose()


def test_failed_transaction_is_rolled_back(
    sample_accounts: tuple[sessionmaker[Session], UUID, UUID, UUID, UUID],
) -> None:
    """Avoid saving half of a failed business operation."""
    factory, _, _, business_id, _ = sample_accounts

    # A failed transaction must not save the ingredient.
    with pytest.raises(RuntimeError), factory.begin() as session:
        session.add(Ingredient(business_id=business_id, name="Unsaved", base_unit="kg"))
        session.flush()
        raise RuntimeError("Stop the operation")

    with factory() as session:
        saved = session.scalar(
            select(Ingredient).where(Ingredient.business_id == business_id)
        )
        assert saved is None
