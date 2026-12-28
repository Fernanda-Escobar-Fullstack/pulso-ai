"""Load fictional demonstration records for an existing authorized Demo Kitchen owner."""

import argparse
from datetime import date
from uuid import UUID

from pulso.core.config import Settings
from pulso.infrastructure.database.demo_kitchen_demo import seed_demo_kitchen
from pulso.infrastructure.database.session import make_engine
from sqlalchemy.orm import Session


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Idempotent fictional Demo Kitchen demo. No selling prices or sales are generated."
    )
    parser.add_argument("--business-id", type=UUID, required=True)
    parser.add_argument("--owner-id", type=UUID, required=True)
    parser.add_argument(
        "--first-date", type=date.fromisoformat, default=date(2026, 12, 10)
    )
    args = parser.parse_args()
    settings = Settings()
    if not settings.database_url:
        parser.error("DATABASE_URL is required. Run migrations first.")
    engine = make_engine(settings.database_url)
    try:
        with Session(engine) as session, session.begin():
            result = seed_demo_kitchen(
                session,
                business_id=args.business_id,
                owner_id=args.owner_id,
                first_date=args.first_date,
            )
        print(result)
    finally:
        engine.dispose()


if __name__ == "__main__":
    main()
