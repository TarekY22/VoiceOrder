import pytest
from sqlalchemy import create_engine
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.db.models import Base, Order


def test_order_defaults_and_constraints() -> None:
    engine = create_engine("sqlite:///:memory:")
    Base.metadata.create_all(engine)

    with Session(engine) as session:
        order = Order(session_id="session-123")
        session.add(order)
        session.commit()
        session.refresh(order)

        assert order.id is not None
        assert order.session_id == "session-123"
        assert order.status == "draft"
        assert order.total_cents == 0
        assert order.created_at is not None
        assert order.confirmed_at is None

        duplicate_draft = Order(session_id="session-123", status="draft")
        session.add(duplicate_draft)

        with pytest.raises(IntegrityError):
            session.commit()

        session.rollback()

        order.status = "confirmed"
        session.commit()

        new_order = Order(session_id="session-123")
        session.add(new_order)
        session.commit()

        assert new_order.id is not None
        assert new_order.status == "draft"

    engine.dispose()
