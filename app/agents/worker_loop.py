import logging
from typing import Any

from langchain_core.messages import AIMessage
from langchain_google_genai import ChatGoogleGenerativeAI
from langgraph.graph import END, START, StateGraph
from langgraph.prebuilt import ToolNode, tools_condition

from app.agents.state import OrderAgentState

logger = logging.getLogger(__name__)

MAX_TOOL_ITERATIONS = 6

FALLBACK_MESSAGE = (
    "Sorry, I had trouble processing that request. Could you say it again?"
)


class WorkerLoopState(OrderAgentState, total=False):
    tool_iterations: int
    tool_loop_cap_reached: bool


def create_tool_loop(
    model: ChatGoogleGenerativeAI,
    tools: list[Any],
):
    model_with_tools = model.bind_tools(tools)

    def reset_tool_loop(state: WorkerLoopState) -> dict:
        return {
            "tool_iterations": 0,
            "tool_loop_cap_reached": False,
        }

    def call_model(state: WorkerLoopState) -> dict:
        response = model_with_tools.invoke(state["messages"])

        if response.tool_calls:
            iterations = state.get("tool_iterations", 0)

            if iterations >= MAX_TOOL_ITERATIONS:
                logger.warning("tool_loop_cap_reached")

                return {
                    "messages": [AIMessage(content=FALLBACK_MESSAGE)],
                    "tool_loop_cap_reached": True,
                }

            return {
                "messages": [response],
                "tool_iterations": iterations + 1,
            }

        return {
            "messages": [response],
            "tool_loop_cap_reached": False,
        }

    builder = StateGraph(WorkerLoopState)

    builder.add_node("reset", reset_tool_loop)
    builder.add_node("agent", call_model)
    builder.add_node("tools", ToolNode(tools))

    builder.add_edge(START, "reset")
    builder.add_edge("reset", "agent")

    builder.add_conditional_edges(
        "agent",
        tools_condition,
        {
            "tools": "tools",
            "__end__": END,
        },
    )

    builder.add_edge("tools", "agent")

    return builder.compile()
