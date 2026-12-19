import json
from typing import Annotated

from langchain_core.messages import ToolMessage
from langchain_core.tools import tool
from langgraph.prebuilt import ToolRuntime
from langgraph.types import Command
from pydantic import Field

from app.agents.state import OrderAgentState
from app.db.session import SessionLocal
from app.tools.checkout_tools import cancel_confirmation as cancel_order_confirmation
from app.tools.checkout_tools import compute_total as compute_order_total
from app.tools.checkout_tools import confirm_order as confirm_customer_order
from app.tools.checkout_tools import generate_receipt as generate_order_receipt
from app.tools.checkout_tools import request_confirmation as request_order_confirmation
from app.tools.menu_tools import search_menu as search_menu_records
from app.tools.order_tools import (
    AddItemInput,
    UpdateQuantityInput,
)
from app.tools.order_tools import add_item as add_order_item
from app.tools.order_tools import remove_item as remove_order_item
from app.tools.order_tools import update_quantity as update_order_quantity
from app.tools.order_tools import view_order as view_customer_order


def create_menu_tools():
    @tool
    def search_menu(
        query: str | None = None,
        category: str | None = None,
        vegetarian: bool | None = None,
        exclude_allergen: str | None = None,
    ) -> list[dict]:
        """Search the restaurant menu.

        Use this to find dishes, check categories, find vegetarian options,
        or exclude dishes containing a particular allergen.

        Returns menu items with their prices, availability, and details.
        """
        with SessionLocal() as db:
            items = search_menu_records(
                db,
                query=query,
                category=category,
                vegetarian=vegetarian,
                exclude_allergen=exclude_allergen,
            )

            return [item.model_dump() for item in items]

    return [search_menu]


def create_order_tools(session_id: str):
    """Create order tools bound to an application-controlled session."""

    if not session_id:
        raise ValueError("session_id must not be empty.")

    @tool
    def add_item(
        name: Annotated[str, Field(min_length=1)],
        quantity: Annotated[int, Field(ge=1, le=20)] = 1,
        notes: Annotated[str, Field(max_length=200)] = "",
    ) -> dict:
        """Add a menu item to the customer's current order.

        If the item is already present, its quantity will be increased.
        Use search_menu first if the requested dish is unclear.
        """
        with SessionLocal() as db:
            return add_order_item(
                db,
                session_id,
                AddItemInput(name=name, quantity=quantity, notes=notes),
            )

    @tool
    def remove_item(name: Annotated[str, Field(min_length=1)]) -> dict:
        """Remove a menu item completely from the customer's current order."""
        with SessionLocal() as db:
            return remove_order_item(db, session_id, name)

    @tool
    def update_quantity(
        name: Annotated[str, Field(min_length=1)],
        quantity: Annotated[int, Field(ge=1, le=20)],
    ) -> dict:
        """Set the quantity of an existing item in the customer's order."""
        with SessionLocal() as db:
            return update_order_quantity(
                db,
                session_id,
                UpdateQuantityInput(name=name, quantity=quantity),
            )

    @tool
    def view_order() -> dict:
        """Show the customer's current draft order and its total."""
        with SessionLocal() as db:
            return view_customer_order(db, session_id)

    return [add_item, remove_item, update_quantity, view_order]


def create_checkout_tools(session_id: str):
    """Create checkout tools bound to an application-controlled session."""

    if not session_id:
        raise ValueError("session_id must not be empty.")

    @tool
    def compute_total(runtime: ToolRuntime[OrderAgentState]) -> Command:
        """Calculate the current draft order's total.

        Returns the order ID, its items, individual subtotals, and total
        in cents. Use this before requesting customer confirmation.
        """
        with SessionLocal() as db:
            result = compute_order_total(db, session_id)

        return Command(
            update={
                "order_id": result.get("order_id"),
                "messages": [
                    ToolMessage(
                        content=json.dumps(result),
                        tool_call_id=runtime.tool_call_id,
                    )
                ],
            }
        )

    @tool
    def request_confirmation(
        runtime: ToolRuntime[OrderAgentState],
    ) -> Command:
        """Prepare the current order for customer confirmation.

        Recalculate the total from the database and request explicit
        customer approval before confirming the order.
        """
        with SessionLocal() as db:
            result = compute_order_total(db, session_id)

        if result.get("error") or not result.get("items"):
            response = {
                "success": False,
                "error": result.get("error", "empty_order"),
            }

            return Command(
                update={
                    "awaiting_confirmation": False,
                    "confirmed_total_cents": None,
                    "messages": [
                        ToolMessage(
                            content=json.dumps(response),
                            tool_call_id=runtime.tool_call_id,
                        )
                    ],
                }
            )

        confirmation = request_order_confirmation(result["total_cents"])

        response = {
            "success": True,
            "order_id": result["order_id"],
            "items": result["items"],
            "total_cents": result["total_cents"],
            "message": "The order is ready for customer confirmation.",
        }

        return Command(
            update={
                "order_id": result["order_id"],
                "awaiting_confirmation": confirmation["awaiting_confirmation"],
                "confirmed_total_cents": confirmation["confirmed_total_cents"],
                "messages": [
                    ToolMessage(
                        content=json.dumps(response),
                        tool_call_id=runtime.tool_call_id,
                    )
                ],
            }
        )

    @tool
    def confirm_order(
        runtime: ToolRuntime[OrderAgentState],
    ) -> Command:
        """Confirm the customer's order after explicit approval.

        Only call this after the customer has explicitly agreed to
        the order read-back.
        """
        state = runtime.state

        with SessionLocal() as db:
            result = confirm_customer_order(
                db=db,
                session_id=session_id,
                order_id=state.get("order_id"),
                awaiting_confirmation=state["awaiting_confirmation"],
                confirmed_total_cents=state["confirmed_total_cents"],
            )

        response = {
            **result,
            "message": (
                "Order confirmed successfully."
                if result.get("success")
                else "The order could not be confirmed."
            ),
        }

        return Command(
            update={
                "awaiting_confirmation": False,
                "confirmed_total_cents": None,
                "messages": [
                    ToolMessage(
                        content=json.dumps(response),
                        tool_call_id=runtime.tool_call_id,
                    )
                ],
            }
        )

    @tool
    def cancel_confirmation(runtime: ToolRuntime[OrderAgentState]) -> Command:
        """Cancel the pending confirmation because the customer wants changes."""

        result = cancel_order_confirmation()

        response = {
            "success": True,
            "message": (
                "Order confirmation cancelled. The customer can now make changes."
            ),
        }

        return Command(
            update={
                "awaiting_confirmation": result["awaiting_confirmation"],
                "confirmed_total_cents": result["confirmed_total_cents"],
                "messages": [
                    ToolMessage(
                        content=json.dumps(response),
                        tool_call_id=runtime.tool_call_id,
                    )
                ],
            }
        )

    @tool
    def generate_receipt(runtime: ToolRuntime[OrderAgentState]) -> Command:
        """Generate a receipt for the customer's confirmed order."""

        state = runtime.state

        with SessionLocal() as db:
            result = generate_order_receipt(
                db=db,
                session_id=session_id,
                order_id=state.get("order_id"),
            )

        return Command(
            update={
                "messages": [
                    ToolMessage(
                        content=json.dumps(result),
                        tool_call_id=runtime.tool_call_id,
                    )
                ],
            }
        )

    return [
        compute_total,
        request_confirmation,
        confirm_order,
        cancel_confirmation,
        generate_receipt,
    ]
