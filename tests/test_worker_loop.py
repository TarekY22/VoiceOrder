from langchain_core.messages import AIMessage, HumanMessage
from langchain_core.tools import tool

from app.agents.worker_loop import (
    FALLBACK_MESSAGE,
    MAX_TOOL_ITERATIONS,
    create_tool_loop,
)


class ScriptedModel:
    """A fake model that returns predefined responses."""

    def __init__(self, responses):
        self.responses = iter(responses)
        self.call_count = 0

    def bind_tools(self, tools):
        return self

    def invoke(self, messages):
        self.call_count += 1
        return next(self.responses)


def initial_state():
    return {
        "messages": [HumanMessage(content="Please help me.")],
        "order_id": None,
        "awaiting_confirmation": False,
        "confirmed_total_cents": None,
    }


def make_tool_call(call_id="call-1"):
    return AIMessage(
        content="",
        tool_calls=[
            {
                "name": "record_tool",
                "args": {"value": "test"},
                "id": call_id,
                "type": "tool_call",
            }
        ],
    )


def create_record_tool(executed):
    @tool
    def record_tool(value: str) -> str:
        """Record a value for testing."""
        executed.append(value)
        return f"Recorded {value}"

    return record_tool


def test_worker_loop_returns_final_response_without_tools():
    model = ScriptedModel([AIMessage(content="Hello!")])
    graph = create_tool_loop(model, [])

    result = graph.invoke(initial_state())

    assert result["messages"][-1].content == "Hello!"
    assert result["tool_iterations"] == 0
    assert result["tool_loop_cap_reached"] is False
    assert model.call_count == 1


def test_worker_loop_executes_tool_and_returns_final_response():
    executed = []
    tool_instance = create_record_tool(executed)

    model = ScriptedModel(
        [
            make_tool_call(),
            AIMessage(content="The tool was executed."),
        ]
    )

    graph = create_tool_loop(model, [tool_instance])
    result = graph.invoke(initial_state())

    assert executed == ["test"]
    assert result["messages"][-1].content == "The tool was executed."
    assert result["tool_iterations"] == 1
    assert result["tool_loop_cap_reached"] is False
    assert model.call_count == 2


def test_worker_loop_stops_at_iteration_cap():
    executed = []
    tool_instance = create_record_tool(executed)

    responses = [make_tool_call(f"call-{i}") for i in range(MAX_TOOL_ITERATIONS + 1)]

    model = ScriptedModel(responses)
    graph = create_tool_loop(model, [tool_instance])

    result = graph.invoke(initial_state())

    assert len(executed) == MAX_TOOL_ITERATIONS
    assert result["tool_iterations"] == MAX_TOOL_ITERATIONS
    assert result["tool_loop_cap_reached"] is True
    assert result["messages"][-1].content == FALLBACK_MESSAGE
    assert model.call_count == MAX_TOOL_ITERATIONS + 1
