import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import Session

from app.db.models import Base, MenuItem, Order
from app.db.seed import MENU_ITEMS
from app.tools.checkout_tools import (
    cancel_confirmation,
    compute_total,
    confirm_order,
    generate_receipt,
    request_confirmation,
)
from app.tools.order_tools import AddItemInput, add_item


@pytest.fixture
def db_session():
    engine = create_engine("sqlite:///:memory:")
    Base.metadata.create_all(engine)

    with Session(engine) as session:
        session.add_all(MenuItem(**item) for item in MENU_ITEMS)
        session.commit()
        yield session

    engine.dispose()


def test_request_confirmation():
    result = request_confirmation(2500)

    assert result == {
        "awaiting_confirmation": True,
        "confirmed_total_cents": 2500,
    }


def test_cancel_confirmation():
    result = cancel_confirmation()

    assert result == {
        "awaiting_confirmation": False,
        "confirmed_total_cents": None,
    }


def test_compute_total_empty_order(db_session):
    result = compute_total(db_session, "session-1")

    assert result == {
        "success": True,
        "order_id": None,
        "items": [],
        "total_cents": 0,
    }


def test_compute_total_with_items(db_session):
    add_item(
        db_session,
        "session-1",
        AddItemInput(name="Chicken Wrap", quantity=2),
    )

    result = compute_total(db_session, "session-1")

    assert result["success"] is True
    assert result["total_cents"] > 0
    assert len(result["items"]) == 1

    item = result["items"][0]
    assert item["name"] == "Chicken Wrap"
    assert item["quantity"] == 2
    assert item["subtotal_cents"] == item["unit_price_cents"] * 2


def test_confirm_order_requires_confirmation(db_session):
    result = confirm_order(
        db_session,
        session_id="session-1",
        order_id=None,
        awaiting_confirmation=False,
        confirmed_total_cents=None,
    )

    assert result == {"error": "confirmation_required"}


def test_confirm_order_success(db_session):
    add_item(
        db_session,
        "session-1",
        AddItemInput(name="Chicken Wrap", quantity=2),
    )

    total_result = compute_total(db_session, "session-1")

    result = confirm_order(
        db_session,
        session_id="session-1",
        order_id=total_result["order_id"],
        awaiting_confirmation=True,
        confirmed_total_cents=total_result["total_cents"],
    )

    assert result["success"] is True
    assert result["status"] == "confirmed"
    assert result["total_cents"] == total_result["total_cents"]

    saved_order = db_session.get(Order, result["order_id"])

    assert saved_order.status == "confirmed"
    assert saved_order.confirmed_at is not None


def test_confirm_empty_order(db_session):
    order = Order(session_id="session-1", status="draft")
    db_session.add(order)
    db_session.commit()

    result = confirm_order(
        db_session,
        session_id="session-1",
        order_id=order.id,
        awaiting_confirmation=True,
        confirmed_total_cents=0,
    )

    assert result == {"error": "empty_order"}
    assert order.status == "draft"


def test_confirm_order_idempotency(db_session):
    add_item(
        db_session,
        "session-1",
        AddItemInput(name="Chicken Wrap", quantity=2),
    )

    total_result = compute_total(db_session, "session-1")

    first_result = confirm_order(
        db_session,
        session_id="session-1",
        order_id=total_result["order_id"],
        awaiting_confirmation=True,
        confirmed_total_cents=total_result["total_cents"],
    )

    order = db_session.get(Order, first_result["order_id"])
    original_confirmed_at = order.confirmed_at

    second_result = confirm_order(
        db_session,
        session_id="session-1",
        order_id=first_result["order_id"],
        awaiting_confirmation=False,
        confirmed_total_cents=first_result["total_cents"],
    )

    assert second_result["success"] is True
    assert second_result["already_confirmed"] is True
    assert order.confirmed_at == original_confirmed_at

    second_result = confirm_order(
        db_session,
        session_id="session-1",
        order_id=total_result["order_id"],
        awaiting_confirmation=False,
        confirmed_total_cents=total_result["total_cents"],
    )

    assert second_result["success"] is True
    assert second_result["already_confirmed"] is True
    assert second_result["status"] == "confirmed"
    assert second_result["order_id"] == first_result["order_id"]


def test_generate_receipt_success(db_session):
    add_item(
        db_session,
        "session-1",
        AddItemInput(name="Chicken Wrap", quantity=2),
    )

    total_result = compute_total(db_session, "session-1")

    confirm_order(
        db_session,
        session_id="session-1",
        order_id=total_result["order_id"],
        awaiting_confirmation=True,
        confirmed_total_cents=total_result["total_cents"],
    )

    result = generate_receipt(
        db_session,
        session_id="session-1",
        order_id=total_result["order_id"],
    )

    assert result["success"] is True
    assert result["order_id"] == total_result["order_id"]
    assert "VOICEORDER RECEIPT" in result["receipt"]
    assert "Chicken Wrap" in result["receipt"]
    assert "x2" in result["receipt"]
    assert "TOTAL:" in result["receipt"]
    assert "Thank you for your order!" in result["receipt"]


def test_generate_receipt_unconfirmed_order(db_session):
    add_item(
        db_session,
        "session-1",
        AddItemInput(name="Chicken Wrap", quantity=1),
    )

    total_result = compute_total(db_session, "session-1")

    result = generate_receipt(
        db_session,
        session_id="session-1",
        order_id=total_result["order_id"],
    )

    assert result == {"error": "order_not_confirmed"}


def test_generate_receipt_wrong_session(db_session):
    add_item(
        db_session,
        "session-1",
        AddItemInput(name="Chicken Wrap", quantity=1),
    )

    total_result = compute_total(db_session, "session-1")

    confirm_order(
        db_session,
        session_id="session-1",
        order_id=total_result["order_id"],
        awaiting_confirmation=True,
        confirmed_total_cents=total_result["total_cents"],
    )

    result = generate_receipt(
        db_session,
        session_id="session-2",
        order_id=total_result["order_id"],
    )

    assert result == {"error": "order_not_found"}
