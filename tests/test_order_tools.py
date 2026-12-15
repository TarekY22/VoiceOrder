import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import Session

from app.db.models import Base, MenuItem
from app.db.seed import MENU_ITEMS
from app.tools.matching import MatchResult
from app.tools.order_tools import resolve_menu_item


@pytest.fixture
def db_session():
    engine = create_engine("sqlite:///:memory:")
    Base.metadata.create_all(engine)

    with Session(engine) as session:
        session.add_all(MenuItem(**item) for item in MENU_ITEMS)
        session.commit()
        yield session

    engine.dispose()


def test_resolve_exact_match(db_session):
    result = resolve_menu_item(db_session, "Chicken Wrap")

    assert isinstance(result, MenuItem)
    assert result.name == "Chicken Wrap"


def test_resolve_typo_is_ambiguous(db_session):
    result = resolve_menu_item(db_session, "chiken wrap")

    assert isinstance(result, MatchResult)
    assert result.status == "ambiguous"
    assert any(item.name == "Chicken Wrap" for item in result.matches)


def test_resolve_ambiguous_match(db_session):
    result = resolve_menu_item(db_session, "chicken wra")

    assert isinstance(result, MatchResult)
    assert result.status == "ambiguous"
    assert len(result.matches) >= 2


def test_resolve_not_found(db_session):
    result = resolve_menu_item(db_session, "Sushi")

    assert isinstance(result, MatchResult)
    assert result.status == "not_found"


def test_resolve_unavailable_item(db_session):
    result = resolve_menu_item(db_session, "Garlic Bread")

    assert result == {
        "error": "unavailable",
        "name": "Garlic Bread",
    }
