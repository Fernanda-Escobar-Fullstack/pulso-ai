"""Check Alembic upgrades and downgrades with a temporary database."""

from pathlib import Path

import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import create_engine, inspect


def test_alembic_upgrade_and_downgrade(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    # Use a file so different Alembic connections see the same database.
    database = tmp_path / "migrations.db"
    url = f"sqlite+pysqlite:///{database}"
    monkeypatch.setenv("DATABASE_URL", url)
    base = Path(__file__).resolve().parents[1]
    config = Config(str(base / "alembic.ini"))
    config.set_main_option("script_location", str(base / "migrations"))

    # Up creates every table from the first schema revision.
    command.upgrade(config, "head")
    engine = create_engine(url)
    names = set(inspect(engine).get_table_names())
    assert {
        "users",
        "businesses",
        "memberships",
        "ingredients",
        "chat_messages",
        "alembic_version",
    } <= names
    engine.dispose()

    # Down removes the domain tables when we test with empty data.
    command.downgrade(config, "base")
    engine = create_engine(url)
    assert "users" not in inspect(engine).get_table_names()
    engine.dispose()


def test_product_price_migration_keeps_existing_records(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Keep old products and actual historical sale prices without a guessed usual price."""

    from sqlalchemy import text

    url = f"sqlite+pysqlite:///{tmp_path / 'old-prices.db'}"
    monkeypatch.setenv("DATABASE_URL", url)
    base = Path(__file__).resolve().parents[1]
    config = Config(str(base / "alembic.ini"))
    config.set_main_option("script_location", str(base / "migrations"))
    command.upgrade(config, "d31f6a8c2b40")
    engine = create_engine(url)
    with engine.begin() as connection:
        connection.execute(
            text(
                "INSERT INTO products (id, business_id, name, is_active) VALUES ('product', 'business', 'Capuchino', 1)"
            )
        )
        connection.execute(
            text(
                "INSERT INTO sales (id, business_id, status) VALUES ('sale', 'business', 'active')"
            )
        )
        connection.execute(
            text(
                "INSERT INTO sale_lines (id, business_id, sale_id, product_id, units, unit_price, unit_cost_snapshot) VALUES ('line', 'business', 'sale', 'product', 10, 14, 13)"
            )
        )
    engine.dispose()
    command.upgrade(config, "head")
    engine = create_engine(url)
    with engine.connect() as connection:
        product = connection.execute(
            text("SELECT name, sale_price FROM products WHERE id = 'product'")
        ).one()
        assert product.name == "Capuchino"
        assert product.sale_price is None
        sale = connection.execute(
            text(
                "SELECT units, unit_price, unit_cost_snapshot FROM sale_lines WHERE id = 'line'"
            )
        ).one()
        assert tuple(sale) == (10, 14, 13)
    engine.dispose()


def test_ingredient_snapshots_are_backfilled_without_rewriting_prices(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from sqlalchemy import text

    url = f"sqlite+pysqlite:///{tmp_path / 'ingredient-history.db'}"
    monkeypatch.setenv("DATABASE_URL", url)
    base = Path(__file__).resolve().parents[1]
    config = Config(str(base / "alembic.ini"))
    config.set_main_option("script_location", str(base / "migrations"))
    command.upgrade(config, "a19b7e540c32")
    engine = create_engine(url)
    with engine.begin() as connection:
        connection.execute(
            text(
                "INSERT INTO ingredients (id,business_id,name,base_unit,is_active) VALUES ('ingredient','business','Mayonesa','kg',1)"
            )
        )
        connection.execute(
            text(
                "INSERT INTO products (id,business_id,name,is_active) VALUES ('product','business','Clásica',1)"
            )
        )
        connection.execute(
            text(
                "INSERT INTO purchases (id,business_id,purchased_at,created_at,record_type) VALUES ('purchase','business','2026-12-10 12:00:00','2026-12-10 12:00:00','daily')"
            )
        )
        connection.execute(
            text(
                "INSERT INTO purchase_lines (id,business_id,purchase_id,ingredient_id,quantity,unit,total_price) VALUES ('line','business','purchase','ingredient',1,'kg',49)"
            )
        )
        connection.execute(
            text(
                "INSERT INTO recipe_versions (id,business_id,product_id,version_number,yield_units,preparation,created_at) VALUES ('recipe','business','product',1,1,'','2026-12-11 12:00:00')"
            )
        )
        connection.execute(
            text(
                "INSERT INTO recipe_items (id,business_id,recipe_version_id,ingredient_id,quantity,unit) VALUES ('item','business','recipe','ingredient',15,'g')"
            )
        )
    command.upgrade(config, "head")
    with engine.connect() as connection:
        row = connection.execute(
            text(
                "SELECT ingredient_name_snapshot,base_unit_snapshot,total_price FROM purchase_lines"
            )
        ).one()
        assert tuple(row) == ("Mayonesa", "kg", 49)
        cost = connection.execute(
            text("SELECT ingredient_name_snapshot,cost_snapshot FROM recipe_items")
        ).one()
        assert cost[0] == "Mayonesa" and abs(float(cost[1]) - 0.735) < 0.000000001
    engine.dispose()
