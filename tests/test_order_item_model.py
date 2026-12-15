import pytest
from sqlalchemy import create_engine, event
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.db.models import Base, MenuItem, Order, OrderItem


@pytest.fixture
def engine():
    engine = create_engine("sqlite:///:memory:")

    @event.listens_for(engine, "connect")
    def enable_foreign_keys(dbapi_connection, connection_record):
        cursor = dbapi_connection.cursor()
        cursor.execute("PRAGMA foreign_keys=ON")
        cursor.close()

    Base.metadata.create_all(engine)

    yield engine

    engine.dispose()


def create_parent_records(session: Session) -> tuple[Order, MenuItem]:
    order = Order(session_id="session-123")
    menu_item = MenuItem(
        name="Chicken Wrap",
        category="wraps",
        price_cents=12500,
    )

    session.add_all([order, menu_item])
    session.commit()

    session.refresh(order)
    session.refresh(menu_item)

    return order, menu_item


def test_order_item_defaults(engine) -> None:
    with Session(engine) as session:
        order, menu_item = create_parent_records(session)

        order_item = OrderItem(
            order_id=order.id,
            menu_item_id=menu_item.id,
        )

        session.add(order_item)
        session.commit()
        session.refresh(order_item)

        assert order_item.id is not None
        assert order_item.order_id == order.id
        assert order_item.menu_item_id == menu_item.id
        assert order_item.quantity == 1
        assert order_item.notes == ""


@pytest.mark.parametrize("quantity", [0, 21])
def test_order_item_rejects_invalid_quantity(engine, quantity: int) -> None:
    with Session(engine) as session:
        order, menu_item = create_parent_records(session)

        order_item = OrderItem(
            order_id=order.id,
            menu_item_id=menu_item.id,
            quantity=quantity,
        )

        session.add(order_item)

        with pytest.raises(IntegrityError):
            session.commit()

        session.rollback()


def test_order_item_rejects_duplicate_item(engine) -> None:
    with Session(engine) as session:
        order, menu_item = create_parent_records(session)

        first_item = OrderItem(
            order_id=order.id,
            menu_item_id=menu_item.id,
        )

        session.add(first_item)
        session.commit()

        duplicate_item = OrderItem(
            order_id=order.id,
            menu_item_id=menu_item.id,
        )

        session.add(duplicate_item)

        with pytest.raises(IntegrityError):
            session.commit()

        session.rollback()


def test_order_item_rejects_invalid_order_reference(engine) -> None:
    with Session(engine) as session:
        _, menu_item = create_parent_records(session)

        order_item = OrderItem(
            order_id=9999,
            menu_item_id=menu_item.id,
        )

        session.add(order_item)

        with pytest.raises(IntegrityError):
            session.commit()

        session.rollback()


def test_order_item_rejects_invalid_menu_item_reference(engine) -> None:
    with Session(engine) as session:
        order, _ = create_parent_records(session)

        order_item = OrderItem(
            order_id=order.id,
            menu_item_id=9999,
        )

        session.add(order_item)

        with pytest.raises(IntegrityError):
            session.commit()

        session.rollback()
