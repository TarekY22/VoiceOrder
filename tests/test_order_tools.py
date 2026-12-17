import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import Session

from app.db.models import Base, MenuItem, Order
from app.db.seed import MENU_ITEMS
from app.tools.order_tools import (
    AddItemInput,
    UpdateQuantityInput,
    add_item,
    get_or_create_draft_order,
    remove_item,
    resolve_menu_item,
    update_quantity,
    view_order,
)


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

    assert result["error"] == "ambiguous"
    assert any("Chicken Wrap" in name for name in result["candidates"])


def test_resolve_ambiguous_match(db_session):
    result = resolve_menu_item(db_session, "chicken wra")

    assert result["error"] == "ambiguous"
    assert len(result["candidates"]) >= 2


def test_resolve_not_found(db_session):
    result = resolve_menu_item(db_session, "Sushi")

    assert result == {"error": "not_found"}


def test_resolve_unavailable_item(db_session):
    result = resolve_menu_item(db_session, "Garlic Bread")

    assert result == {
        "error": "unavailable",
        "name": "Garlic Bread",
    }


def test_get_or_create_draft_order_reuses_existing_draft(db_session):
    first_order = get_or_create_draft_order(db_session, "session-1")
    second_order = get_or_create_draft_order(db_session, "session-1")

    assert first_order.id == second_order.id
    assert first_order.session_id == "session-1"
    assert first_order.status == "draft"

    orders = db_session.query(Order).filter_by(session_id="session-1").all()
    assert len(orders) == 1


def test_get_or_create_draft_order_creates_separate_orders_for_different_sessions(
    db_session,
):
    first_order = get_or_create_draft_order(db_session, "session-1")
    second_order = get_or_create_draft_order(db_session, "session-2")

    assert first_order.id != second_order.id
    assert first_order.session_id == "session-1"
    assert second_order.session_id == "session-2"


def test_get_or_create_draft_order_creates_new_draft_after_confirmation(
    db_session,
):
    first_order = get_or_create_draft_order(db_session, "session-1")

    first_order.status = "confirmed"
    db_session.commit()

    second_order = get_or_create_draft_order(db_session, "session-1")

    assert second_order.id != first_order.id
    assert first_order.status == "confirmed"
    assert second_order.status == "draft"
    assert second_order.session_id == "session-1"


def test_add_item_creates_order(db_session):
    result = add_item(
        db_session,
        "session-1",
        AddItemInput(name="Chicken Wrap", quantity=2),
    )

    assert result["success"] is True
    assert result["quantity"] == 2
    assert result["total_cents"] > 0
    assert result["awaiting_confirmation"] is False


def test_add_item_increases_existing_quantity(db_session):
    add_item(
        db_session,
        "session-1",
        AddItemInput(name="Chicken Wrap", quantity=2),
    )

    result = add_item(
        db_session,
        "session-1",
        AddItemInput(name="Chicken Wrap", quantity=3),
    )

    assert result["success"] is True
    assert result["quantity"] == 5


def test_add_item_rejects_quantity_above_limit(db_session):
    result = add_item(
        db_session,
        "session-1",
        AddItemInput(name="Chicken Wrap", quantity=20),
    )

    assert result["success"] is True

    result = add_item(
        db_session,
        "session-1",
        AddItemInput(name="Chicken Wrap", quantity=1),
    )

    assert result == {"error": "invalid_quantity"}


def test_add_item_rejects_unavailable_item(db_session):
    result = add_item(
        db_session,
        "session-1",
        AddItemInput(name="Garlic Bread"),
    )

    assert result["error"] == "unavailable"


def test_add_item_rejects_unknown_item(db_session):
    result = add_item(
        db_session,
        "session-1",
        AddItemInput(name="Completely Unknown Food"),
    )

    assert result["error"] == "not_found"


def test_add_item_recalculates_order_total(db_session):
    result = add_item(
        db_session,
        "session-1",
        AddItemInput(name="Chicken Wrap", quantity=2),
    )

    assert result["total_cents"] == result["unit_price_cents"] * 2


def test_remove_item_success(db_session):
    add_item(db_session, "session-1", AddItemInput(name="Chicken Wrap", quantity=2))

    result = remove_item(db_session, "session-1", "Chicken Wrap")

    assert result["success"] is True
    assert result["item_name"] == "Chicken Wrap"
    assert result["total_cents"] == 0
    assert result["awaiting_confirmation"] is False


def test_remove_item_not_in_order(db_session):
    add_item(db_session, "session-1", AddItemInput(name="Chicken Wrap"))

    result = remove_item(db_session, "session-1", "Classic Burger")

    assert result == {"error": "not_in_order"}


def test_remove_item_without_draft_order(db_session):
    result = remove_item(db_session, "session-1", "Chicken Wrap")

    assert result == {"error": "not_in_order"}


def test_update_quantity_success(db_session):
    add_item(db_session, "session-1", AddItemInput(name="Chicken Wrap", quantity=2))

    result = update_quantity(
        db_session,
        "session-1",
        UpdateQuantityInput(name="Chicken Wrap", quantity=5),
    )

    assert result["success"] is True
    assert result["quantity"] == 5
    assert result["total_cents"] == result["unit_price_cents"] * 5
    assert result["awaiting_confirmation"] is False


def test_update_quantity_not_in_order(db_session):
    result = update_quantity(
        db_session,
        "session-1",
        UpdateQuantityInput(name="Chicken Wrap", quantity=3),
    )

    assert result == {"error": "not_in_order"}


def test_update_quantity_rejects_unavailable_item(db_session):
    result = update_quantity(
        db_session,
        "session-1",
        UpdateQuantityInput(name="Garlic Bread", quantity=2),
    )

    assert result == {"error": "unavailable", "name": "Garlic Bread"}


def test_update_quantity_rejects_invalid_quantity(db_session):
    with pytest.raises(ValueError):
        UpdateQuantityInput(name="Chicken Wrap", quantity=21)


def test_view_order_empty(db_session):
    result = view_order(db_session, "session-1")

    assert result["success"] is True
    assert result["order"] is None
    assert result["items"] == []
    assert result["total_cents"] == 0


def test_view_order_with_items(db_session):
    add_item(db_session, "session-1", AddItemInput(name="Chicken Wrap", quantity=2))

    result = view_order(db_session, "session-1")

    assert result["success"] is True
    assert result["status"] == "draft"
    assert len(result["items"]) == 1
    assert result["items"][0]["name"] == "Chicken Wrap"
    assert result["items"][0]["quantity"] == 2
    assert result["total_cents"] > 0


def test_view_order_is_session_specific(db_session):
    add_item(db_session, "session-1", AddItemInput(name="Chicken Wrap"))

    result = view_order(db_session, "session-2")

    assert result["success"] is True
    assert result["order"] is None
    assert result["items"] == []
    assert result["total_cents"] == 0
