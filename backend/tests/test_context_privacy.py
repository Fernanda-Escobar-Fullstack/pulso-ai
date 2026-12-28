"""Keep model retrieval inside the caller's private conversation."""

from pathlib import Path
from uuid import uuid4

from sqlalchemy import create_engine
from sqlalchemy.orm import Session

from pulso.infrastructure.database.assistant_context import SqlAssistantContext
from pulso.infrastructure.database.base import Base
from pulso.infrastructure.database.models import (
    Business,
    ChatMessage,
    ChatThread,
    MediaAsset,
    User,
)


def test_retrieval_filters_user_business_and_thread(tmp_path: Path) -> None:
    engine = create_engine(f"sqlite:///{tmp_path / 'context.db'}")
    Base.metadata.create_all(engine)
    with Session(engine) as session:
        user = User(email="first@example.com", password_hash="test")
        other = User(email="second@example.com", password_hash="test")
        business = Business(name="First", currency="BOB", business_type="restaurant")
        foreign = Business(name="Second", currency="BOB", business_type="restaurant")
        session.add_all([user, other, business, foreign])
        session.flush()
        own = ChatThread(business_id=business.id, user_id=user.id, tab="general")
        private = ChatThread(business_id=business.id, user_id=other.id, tab="general")
        separate = ChatThread(business_id=business.id, user_id=user.id, tab="general")
        outside = ChatThread(business_id=foreign.id, user_id=user.id, tab="general")
        session.add_all([own, private, separate, outside])
        session.flush()
        for thread, marker in [
            (own, "OWN"),
            (private, "PRIVATE"),
            (separate, "SEPARATE"),
            (outside, "OUTSIDE"),
        ]:
            session.add(
                ChatMessage(
                    business_id=thread.business_id,
                    thread_id=thread.id,
                    role="user",
                    text=f"hamburguesa {marker}",
                    modality="text",
                )
            )
            session.add(
                MediaAsset(
                    business_id=thread.business_id,
                    uploaded_by=thread.user_id,
                    thread_id=thread.id,
                    type="image/png",
                    storage_key=str(uuid4()),
                )
            )
        session.flush()
        context = SqlAssistantContext(session).build(
            business_id=business.id,
            user_id=user.id,
            thread_id=own.id,
            query="hamburguesa",
        )
        assert "OWN" in context
        assert all(
            marker not in context for marker in ["PRIVATE", "SEPARATE", "OUTSIDE"]
        )
        import json

        assert len(json.loads(context)["documents"]) == 1
    engine.dispose()
