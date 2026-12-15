import pytest
from sqlalchemy import create_engine
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.db.models import Base, MenuItem


def test_menu_item_defaults_and_constraints() -> None:
    engine = create_engine("sqlite:///:memory:")
    Base.metadata.create_all(engine)

    with Session(engine) as session:
        item = MenuItem(
            name="Chicken Wrap",
            category="wraps",
            price_cents=12500,
        )
        session.add(item)
        session.commit()
        session.refresh(item)

        assert item.id is not None
        assert item.vegetarian is False
        assert item.allergens == ""
        assert item.available is True

        invalid_item = MenuItem(
            name="Invalid Item",
            category="wraps",
            price_cents=0,
        )
        session.add(invalid_item)

        with pytest.raises(IntegrityError):
            session.commit()

        session.rollback()

    engine.dispose()
