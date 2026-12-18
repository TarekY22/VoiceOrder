from typing import Annotated, TypedDict

from langchain_core.messages import AnyMessage
from langgraph.graph import add_messages


class OrderAgentState(TypedDict):
    messages: Annotated[list[AnyMessage], add_messages]
    order_id: int | None
    awaiting_confirmation: bool
    confirmed_total_cents: int | None
