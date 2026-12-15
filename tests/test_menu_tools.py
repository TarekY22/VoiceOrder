import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import Session

from app.db.models import Base, MenuItem
from app.db.seed import MENU_ITEMS
from app.tools.menu_tools import search_menu


@pytest.fixture
def db_session():
    engine = create_engine("sqlite:///:memory:")
    Base.metadata.create_all(engine)

    with Session(engine) as session:
        session.add_all(MenuItem(**item) for item in MENU_ITEMS)
        session.commit()
        yield session

    engine.dispose()


def test_search_menu_returns_all_items(db_session):
    results = search_menu(db_session)

    assert len(results) == 24


def test_search_menu_by_name(db_session):
    results = search_menu(db_session, query="Chicken Wrap")

    assert any(item.name == "Chicken Wrap" for item in results)


def test_search_menu_by_category(db_session):
    results = search_menu(db_session, category="drinks")

    assert len(results) == 5
    assert all(item.category == "drinks" for item in results)


@pytest.mark.parametrize("vegetarian", [True, False])
def test_search_menu_by_vegetarian(db_session, vegetarian):
    results = search_menu(db_session, vegetarian=vegetarian)

    assert all(item.vegetarian is vegetarian for item in results)


def test_search_menu_excludes_allergen(db_session):
    results = search_menu(db_session, exclude_allergen="dairy")

    assert all("dairy" not in item.allergens.split(",") for item in results)


def test_search_menu_includes_unavailable_items(db_session):
    results = search_menu(db_session, query="Garlic Bread")

    assert len(results) == 1
    assert results[0].available is False
