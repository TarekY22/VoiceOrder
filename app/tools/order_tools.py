from pydantic import BaseModel, Field
from sqlalchemy import func, select
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.db.models import MenuItem, Order, OrderItem
from app.tools.matching import match_menu_item


class AddItemInput(BaseModel):
    name: str = Field(min_length=1)
    quantity: int = Field(default=1, ge=1, le=20)
    notes: str = Field(default="", max_length=200)


class UpdateQuantityInput(BaseModel):
    name: str = Field(min_length=1)
    quantity: int = Field(ge=1, le=20)


def resolve_menu_item(
    db: Session,
    name: str,
) -> MenuItem | dict[str, object]:
    menu_items = db.scalars(select(MenuItem)).all()

    item_names = [item.name for item in menu_items]

    result = match_menu_item(name, item_names)

    if result.status == "not_found":
        return {"error": "not_found"}

    if result.status == "ambiguous":
        return {
            "error": "ambiguous",
            "candidates": [match.name for match in result.matches],
        }

    matched_name = result.matches[0].name

    matched_item = next(item for item in menu_items if item.name == matched_name)

    if not matched_item.available:
        return {"error": "unavailable", "name": matched_item.name}

    return matched_item


def get_or_create_draft_order(
    db: Session,
    session_id: str,
) -> Order:
    statement = select(Order).where(
        Order.session_id == session_id,
        Order.status == "draft",
    )

    order = db.scalar(statement)

    if order is not None:
        return order

    order = Order(session_id=session_id)
    db.add(order)
    db.flush()

    return order


def add_item(
    db: Session,
    session_id: str,
    item_input: AddItemInput,
) -> dict[str, object]:
    try:
        # 1. Resolve the requested menu item.
        result = resolve_menu_item(db, item_input.name)

        if isinstance(result, dict):
            db.rollback()
            return result

        menu_item = result

        # 2. Get the current draft or create one.
        order = get_or_create_draft_order(db, session_id)

        # 3. Check whether this item is already in the order.
        statement = select(OrderItem).where(
            OrderItem.order_id == order.id,
            OrderItem.menu_item_id == menu_item.id,
        )

        existing_item = db.scalar(statement)

        if existing_item:
            new_quantity = existing_item.quantity + item_input.quantity

            if new_quantity > 20:
                db.rollback()
                return {"error": "invalid_quantity"}

            existing_item.quantity = new_quantity

            if item_input.notes:
                existing_item.notes = item_input.notes

        else:
            db.add(
                OrderItem(
                    order_id=order.id,
                    menu_item_id=menu_item.id,
                    quantity=item_input.quantity,
                    notes=item_input.notes,
                )
            )

        # 4. Recalculate the order total.
        total = recalculate_order_total(db, order)

        # 5. Persist the changes.
        db.commit()

        return {
            "success": True,
            "message": "Item added successfully.",
            "order_id": order.id,
            "item_name": menu_item.name,
            "quantity": (
                existing_item.quantity if existing_item else item_input.quantity
            ),
            "unit_price_cents": menu_item.price_cents,
            "total_cents": total,
            "awaiting_confirmation": False,
        }

    except SQLAlchemyError:
        db.rollback()
        return {"error": "database_error"}


def recalculate_order_total(db: Session, order: Order) -> int:
    db.flush()

    statement = (
        select(
            func.coalesce(
                func.sum(OrderItem.quantity * MenuItem.price_cents),
                0,
            )
        )
        .join(MenuItem, OrderItem.menu_item_id == MenuItem.id)
        .where(OrderItem.order_id == order.id)
    )

    total = db.scalar(statement) or 0
    order.total_cents = total

    return total


def remove_item(
    db: Session,
    session_id: str,
    name: str,
) -> dict[str, object]:
    try:
        result = resolve_menu_item(db, name)

        if isinstance(result, dict):
            db.rollback()
            return result

        menu_item = result

        order_statement = select(Order).where(
            Order.session_id == session_id,
            Order.status == "draft",
        )
        order = db.scalar(order_statement)

        if order is None:
            db.rollback()
            return {"error": "not_in_order"}

        item_statement = select(OrderItem).where(
            OrderItem.order_id == order.id,
            OrderItem.menu_item_id == menu_item.id,
        )
        order_item = db.scalar(item_statement)

        if order_item is None:
            db.rollback()
            return {"error": "not_in_order"}

        db.delete(order_item)

        total = recalculate_order_total(db, order)
        db.commit()

        return {
            "success": True,
            "message": "Item removed successfully.",
            "order_id": order.id,
            "item_name": menu_item.name,
            "total_cents": total,
            "awaiting_confirmation": False,
        }

    except SQLAlchemyError:
        db.rollback()
        return {"error": "database_error"}


def update_quantity(
    db: Session,
    session_id: str,
    item_input: UpdateQuantityInput,
) -> dict[str, object]:
    try:
        result = resolve_menu_item(db, item_input.name)

        if isinstance(result, dict):
            db.rollback()
            return result

        menu_item = result

        order_statement = select(Order).where(
            Order.session_id == session_id,
            Order.status == "draft",
        )
        order = db.scalar(order_statement)

        if order is None:
            db.rollback()
            return {"error": "not_in_order"}

        item_statement = select(OrderItem).where(
            OrderItem.order_id == order.id,
            OrderItem.menu_item_id == menu_item.id,
        )
        order_item = db.scalar(item_statement)

        if order_item is None:
            db.rollback()
            return {"error": "not_in_order"}

        order_item.quantity = item_input.quantity

        total = recalculate_order_total(db, order)
        db.commit()

        return {
            "success": True,
            "message": "Quantity updated successfully.",
            "order_id": order.id,
            "item_name": menu_item.name,
            "quantity": order_item.quantity,
            "unit_price_cents": menu_item.price_cents,
            "total_cents": total,
            "awaiting_confirmation": False,
        }

    except SQLAlchemyError:
        db.rollback()
        return {"error": "database_error"}


def view_order(
    db: Session,
    session_id: str,
) -> dict[str, object]:
    try:
        order_statement = select(Order).where(
            Order.session_id == session_id,
            Order.status == "draft",
        )
        order = db.scalar(order_statement)

        if order is None:
            return {
                "success": True,
                "order": None,
                "items": [],
                "total_cents": 0,
            }

        items_statement = (
            select(OrderItem, MenuItem)
            .join(MenuItem, OrderItem.menu_item_id == MenuItem.id)
            .where(OrderItem.order_id == order.id)
            .order_by(MenuItem.name)
        )

        rows = db.execute(items_statement).all()

        items = [
            {
                "name": menu_item.name,
                "quantity": order_item.quantity,
                "unit_price_cents": menu_item.price_cents,
                "subtotal_cents": (order_item.quantity * menu_item.price_cents),
                "notes": order_item.notes,
            }
            for order_item, menu_item in rows
        ]

        return {
            "success": True,
            "order_id": order.id,
            "status": order.status,
            "items": items,
            "total_cents": order.total_cents,
        }

    except SQLAlchemyError:
        db.rollback()
        return {"error": "database_error"}
