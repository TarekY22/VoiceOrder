import json
from uuid import uuid4

import pytest
from langchain_core.messages import AIMessage, ToolMessage
from langgraph.graph import END, START, StateGraph
from langgraph.prebuilt import ToolNode

from app.agents.state import OrderAgentState
from app.agents.tools import (
    create_checkout_tools,
    create_menu_tools,
    create_order_tools,
)
from app.db.models import Order
from app.db.seed import seed_database
from app.db.session import SessionLocal


@pytest.fixture(scope="module", autouse=True)
def initialize_database():
    """Create the database schema and seed menu items for agent tests."""
    seed_database()


def test_search_menu_tool():
    tools = create_menu_tools()
    search_tool = tools[0]

    results = search_tool.invoke({"query": "chicken"})

    assert isinstance(results, list)
    assert len(results) > 0
    assert all("name" in item for item in results)


def test_order_tools():
    session_id = f"agent-test-{uuid4()}"

    tools = create_order_tools(session_id)
    add_tool, remove_tool, update_tool, view_tool = tools

    # Add an item.
    result = add_tool.invoke({"name": "Chicken Wrap", "quantity": 2})
    assert result["success"] is True

    # Verify the order.
    order = view_tool.invoke({})
    assert len(order["items"]) == 1
    assert order["items"][0]["quantity"] == 2

    # Update its quantity.
    result = update_tool.invoke({"name": "Chicken Wrap", "quantity": 3})
    assert result["success"] is True

    order = view_tool.invoke({})
    assert order["items"][0]["quantity"] == 3

    # Remove it.
    result = remove_tool.invoke({"name": "Chicken Wrap"})
    assert result["success"] is True

    order = view_tool.invoke({})
    assert order["items"] == []
    assert order["total_cents"] == 0


def test_compute_total_tool():
    session_id = f"checkout-test-{uuid4()}"

    order_tools = create_order_tools(session_id)
    add_tool = order_tools[0]

    checkout_tools = create_checkout_tools(session_id)

    # Create an order containing two Chicken Wraps.
    add_result = add_tool.invoke({"name": "Chicken Wrap", "quantity": 2})
    assert add_result["success"] is True

    # Build a small graph to execute the checkout tool.
    builder = StateGraph(OrderAgentState)
    builder.add_node("tools", ToolNode(checkout_tools))
    builder.add_edge(START, "tools")
    builder.add_edge("tools", END)

    graph = builder.compile()

    # Invoke the graph with a simulated model tool call.
    result = graph.invoke(
        {
            "messages": [
                AIMessage(
                    content="",
                    tool_calls=[
                        {
                            "name": "compute_total",
                            "args": {},
                            "id": "compute-total-test",
                            "type": "tool_call",
                        }
                    ],
                )
            ],
            "order_id": None,
            "awaiting_confirmation": False,
            "confirmed_total_cents": None,
        }
    )

    # Verify the graph state was updated.
    assert result["order_id"] is not None

    # Verify the tool returned its result.
    tool_message = result["messages"][-1]
    assert isinstance(tool_message, ToolMessage)

    tool_result = json.loads(tool_message.content)

    assert tool_result["success"] is True
    assert len(tool_result["items"]) == 1
    assert tool_result["items"][0]["name"] == "Chicken Wrap"
    assert tool_result["items"][0]["quantity"] == 2
    assert tool_result["total_cents"] == 25000


def test_request_confirmation_tool():
    session_id = f"confirmation-test-{uuid4()}"

    order_tools = create_order_tools(session_id)
    add_tool = order_tools[0]

    add_result = add_tool.invoke({"name": "Chicken Wrap", "quantity": 2})
    assert add_result["success"] is True

    builder = StateGraph(OrderAgentState)
    builder.add_node("tools", ToolNode(create_checkout_tools(session_id)))
    builder.add_edge(START, "tools")
    builder.add_edge("tools", END)

    graph = builder.compile()

    result = graph.invoke(
        {
            "messages": [
                AIMessage(
                    content="",
                    tool_calls=[
                        {
                            "name": "request_confirmation",
                            "args": {},
                            "id": "request-confirmation-test",
                            "type": "tool_call",
                        }
                    ],
                )
            ],
            "order_id": None,
            "awaiting_confirmation": False,
            "confirmed_total_cents": None,
        }
    )

    assert result["awaiting_confirmation"] is True
    assert result["confirmed_total_cents"] == 25000
    assert result["order_id"] is not None

    tool_message = result["messages"][-1]
    tool_result = json.loads(tool_message.content)

    assert tool_result["success"] is True
    assert tool_result["total_cents"] == 25000


def test_confirm_order_tool():
    session_id = f"confirm-test-{uuid4()}"

    # Create an order with one item.
    order_tools = create_order_tools(session_id)
    add_tool = order_tools[0]

    add_result = add_tool.invoke({"name": "Chicken Wrap", "quantity": 2})
    assert add_result["success"] is True

    # Build a small graph to execute checkout tools.
    checkout_tools = create_checkout_tools(session_id)

    builder = StateGraph(OrderAgentState)
    builder.add_node("tools", ToolNode(checkout_tools))
    builder.add_edge(START, "tools")
    builder.add_edge("tools", END)

    graph = builder.compile()

    initial_state = {
        "messages": [
            AIMessage(
                content="",
                tool_calls=[
                    {
                        "name": "request_confirmation",
                        "args": {},
                        "id": "request-confirmation-test",
                        "type": "tool_call",
                    }
                ],
            )
        ],
        "order_id": None,
        "awaiting_confirmation": False,
        "confirmed_total_cents": None,
    }

    # Step 1: Request confirmation.
    result = graph.invoke(initial_state)

    assert result["awaiting_confirmation"] is True
    assert result["confirmed_total_cents"] == 25000
    assert result["order_id"] is not None

    order_id = result["order_id"]

    # Step 2: Simulate the confirmation tool call.
    result = graph.invoke(
        {
            **result,
            "messages": [
                *result["messages"],
                AIMessage(
                    content="",
                    tool_calls=[
                        {
                            "name": "confirm_order",
                            "args": {},
                            "id": "confirm-order-test",
                            "type": "tool_call",
                        }
                    ],
                ),
            ],
        }
    )

    # Step 3: Verify the tool response.
    tool_message = result["messages"][-1]

    assert isinstance(tool_message, ToolMessage)

    tool_result = json.loads(tool_message.content)

    assert tool_result["success"] is True
    assert tool_result["status"] == "confirmed"
    assert tool_result["order_id"] == order_id
    assert tool_result["total_cents"] == 25000

    # Step 4: Verify graph confirmation state was cleared.
    assert result["awaiting_confirmation"] is False
    assert result["confirmed_total_cents"] is None

    # Step 5: Verify the database was updated.
    with SessionLocal() as db:
        order = db.get(Order, order_id)

        assert order is not None
        assert order.status == "confirmed"
        assert order.confirmed_at is not None
