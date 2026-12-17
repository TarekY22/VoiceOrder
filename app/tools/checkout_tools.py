from datetime import UTC, datetime

from sqlalchemy import func, select
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.db.models import MenuItem, Order, OrderItem


def request_confirmation(total_cents: int) -> dict[str, object]:
    return {
        "awaiting_confirmation": True,
        "confirmed_total_cents": total_cents,
    }


def cancel_confirmation() -> dict[str, object]:
    return {
        "awaiting_confirmation": False,
        "confirmed_total_cents": None,
    }


def compute_total(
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
                "order_id": None,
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

        total = sum(item["subtotal_cents"] for item in items)

        return {
            "success": True,
            "order_id": order.id,
            "items": items,
            "total_cents": total,
        }

    except SQLAlchemyError:
        db.rollback()
        return {"error": "database_error"}


def confirm_order(
    db: Session,
    session_id: str,
    order_id: int | None,
    awaiting_confirmation: bool,
    confirmed_total_cents: int | None,
) -> dict[str, object]:

    try:
        # 1. Check whether this order was already confirmed.
        if order_id is not None:
            existing_order = db.scalar(
                select(Order).where(
                    Order.id == order_id,
                    Order.session_id == session_id,
                )
            )

            if existing_order is not None and existing_order.status == "confirmed":
                return {
                    "success": True,
                    "order_id": existing_order.id,
                    "total_cents": existing_order.total_cents,
                    "status": "confirmed",
                    "already_confirmed": True,
                }

        # 2. Require confirmation if the order is not already confirmed.
        if not awaiting_confirmation:
            return {"error": "confirmation_required"}

        # 3. Find the current draft order.
        order = None

        if order_id is not None:
            order = db.scalar(
                select(Order).where(
                    Order.id == order_id,
                    Order.session_id == session_id,
                    Order.status == "draft",
                )
            )

        if order is None:
            order = db.scalar(
                select(Order).where(
                    Order.session_id == session_id,
                    Order.status == "draft",
                )
            )

        if order is None:
            return {"error": "order_not_found"}

        # 4. Validate the confirmation total.
        if confirmed_total_cents is None:
            return {"error": "confirmation_total_missing"}

        # 5. Make sure the order contains at least one item.
        items_statement = select(OrderItem).where(OrderItem.order_id == order.id)
        order_items = db.scalars(items_statement).all()

        if not order_items:
            return {"error": "empty_order"}

        # 6. Recalculate the total directly from the database.
        total_statement = (
            select(func.sum(OrderItem.quantity * MenuItem.price_cents))
            .join(MenuItem, OrderItem.menu_item_id == MenuItem.id)
            .where(OrderItem.order_id == order.id)
        )

        current_total = db.scalar(total_statement) or 0

        # 7. Ensure the order hasn't changed since confirmation was requested.
        if current_total != confirmed_total_cents:
            return {
                "error": "total_mismatch",
                "current_total_cents": current_total,
                "awaiting_confirmation": False,
                "confirmed_total_cents": None,
            }

        # 8. Confirm and persist the order.
        order.status = "confirmed"
        order.total_cents = current_total
        order.confirmed_at = datetime.now(UTC)

        db.commit()

        return {
            "success": True,
            "order_id": order.id,
            "total_cents": current_total,
            "status": "confirmed",
            "already_confirmed": False,
        }

    except SQLAlchemyError:
        db.rollback()
        return {
            "error": "database_error",
            "awaiting_confirmation": False,
            "confirmed_total_cents": None,
        }


def generate_receipt(
    db: Session,
    session_id: str,
    order_id: int,
) -> dict[str, object]:
    try:
        # 1. Retrieve the order and verify session ownership.
        order_statement = select(Order).where(
            Order.id == order_id,
            Order.session_id == session_id,
        )
        order = db.scalar(order_statement)

        if order is None:
            return {"error": "order_not_found"}

        # 2. Only confirmed orders can have receipts.
        if order.status != "confirmed":
            return {"error": "order_not_confirmed"}

        # 3. Retrieve the order items and their menu details.
        items_statement = (
            select(OrderItem, MenuItem)
            .join(MenuItem, OrderItem.menu_item_id == MenuItem.id)
            .where(OrderItem.order_id == order.id)
            .order_by(MenuItem.name)
        )

        rows = db.execute(items_statement).all()

        # 4. Format the receipt.
        receipt_lines = [
            "========== VOICEORDER RECEIPT ==========",
            f"Order ID: {order.id}",
            "Status: CONFIRMED",
            "",
        ]

        for order_item, menu_item in rows:
            subtotal_cents = order_item.quantity * menu_item.price_cents

            item_line = (
                f"{menu_item.name:<20}"
                f"x{order_item.quantity:<5}"
                f"{subtotal_cents / 100:>8.2f} EGP"
            )
            receipt_lines.append(item_line)

        receipt_lines.extend(
            [
                "-" * 40,
                f"{'TOTAL:':<25}{order.total_cents / 100:>8.2f} EGP",
                "=" * 40,
                "Thank you for your order!",
            ]
        )

        return {
            "success": True,
            "order_id": order.id,
            "receipt": "\n".join(receipt_lines),
        }

    except SQLAlchemyError:
        db.rollback()
        return {"error": "database_error"}
