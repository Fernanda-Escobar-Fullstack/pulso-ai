"""Apply the owner-approved Demo Kitchen catalog without replacing historical transactions."""

import argparse
from uuid import UUID

from pulso.core.config import Settings
from pulso.infrastructure.database.demo_kitchen_catalog import reconcile_demo_kitchen
from pulso.infrastructure.database.session import make_engine
from sqlalchemy.orm import Session


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Correct only the authorized Demo Kitchen catalog. Preserve transactions; never generate sales."
    )
    parser.add_argument("--business-id", type=UUID, required=True)
    parser.add_argument("--owner-id", type=UUID, required=True)
    args = parser.parse_args()
    settings = Settings()
    if not settings.database_url:
        parser.error("DATABASE_URL is required. Run migrations first.")
    engine = make_engine(settings.database_url)
    try:
        with Session(engine) as session, session.begin():
            result = reconcile_demo_kitchen(
                session,
                business_id=args.business_id,
                owner_id=args.owner_id,
            )
        print(result)
    finally:
        engine.dispose()


if __name__ == "__main__":
    main()
