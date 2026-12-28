"""Summarize local records without pretending to know Google's project quota."""

from datetime import UTC, datetime, timedelta
from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from pulso.infrastructure.database.models import AiUsage


def usage_groups(session: Session, business_id: UUID) -> dict[str, object]:
    """Aggregate all recorded requests, not just the last fifty."""
    by_date = session.execute(
        select(func.date(AiUsage.created_at), func.count(AiUsage.id))
        .where(AiUsage.business_id == business_id)
        .group_by(func.date(AiUsage.created_at))
        .order_by(func.date(AiUsage.created_at).desc())
        .limit(30)
    )
    by_model = session.execute(
        select(AiUsage.model_id, func.count(AiUsage.id))
        .where(AiUsage.business_id == business_id)
        .group_by(AiUsage.model_id)
    )
    statuses = {
        status: count
        for status, count in session.execute(
            select(AiUsage.status, func.count(AiUsage.id))
            .where(AiUsage.business_id == business_id)
            .group_by(AiUsage.status)
        ).all()
    }
    minute = session.execute(
        select(func.count(AiUsage.id), func.sum(AiUsage.input_tokens)).where(
            AiUsage.business_id == business_id,
            AiUsage.created_at >= datetime.now(UTC) - timedelta(minutes=1),
        )
    ).one()
    return {
        "successful_requests": statuses.get("success", 0),
        "failed_requests": sum(
            count for status, count in statuses.items() if status in {"error", "quota"}
        ),
        "interrupted_requests": statuses.get("interrupted", 0),
        "requests_by_date": [
            {"label": str(day), "requests": count} for day, count in by_date
        ],
        "requests_by_model": [
            {"label": model, "requests": count} for model, count in by_model
        ],
        "local_requests_last_minute": minute[0],
        "local_input_tokens_last_minute": minute[1],
    }
