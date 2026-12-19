import logging
import time
import uuid

from langchain_core.messages import HumanMessage, SystemMessage

from app.agents.tools import (
    create_checkout_tools,
    create_menu_tools,
    create_order_tools,
)
from app.agents.worker_loop import create_tool_loop
from app.db.seed import seed_database
from app.llm import create_chat_model

SYSTEM_PROMPT = """You are VoiceOrder, a helpful restaurant ordering assistant.

Rules:
- Use search_menu for menu questions. Never invent menu items, prices, or availability.
- Use the order tools to add, remove, update, and view items.
- If an item is unclear, search the menu before adding it.
- Explain unavailable or invalid items politely.
- After an order change, briefly summarize what changed.
- When the customer is ready to finish, calculate the total and request confirmation.
- Read back the items and total, then ask whether the customer wants to place the order.
- Only call confirm_order after the customer explicitly agrees.
- If the customer wants changes, cancel the pending confirmation first.
- Generate a receipt after a successful confirmation.
- Keep replies concise and natural, as if speaking to a customer.
- Do not use Markdown, bullet points, or emojis in customer-facing replies.
"""


def extract_text(content: object) -> str:
    """Extract readable text from a LangChain message content value."""
    if isinstance(content, str):
        return content

    if isinstance(content, list):
        return "\n".join(
            block["text"]
            for block in content
            if isinstance(block, dict)
            and block.get("type") == "text"
            and isinstance(block.get("text"), str)
        )

    return str(content)


def main() -> None:
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    )
    # Initialize the database and create a unique customer session.
    seed_database()

    session_id = str(uuid.uuid4())
    model = create_chat_model()

    # Build the tools available to the ordering agent.
    tools = (
        create_menu_tools()
        + create_order_tools(session_id)
        + create_checkout_tools(session_id)
    )

    graph = create_tool_loop(model, tools)

    # Initialize the conversation state.
    state = {
        "messages": [SystemMessage(content=SYSTEM_PROMPT)],
        "order_id": None,
        "awaiting_confirmation": False,
        "confirmed_total_cents": None,
    }

    print("VoiceOrder terminal chat")
    print("Type 'exit' or 'quit' to end the session.\n")

    while True:
        try:
            user_input = input("You: ").strip()

        except (EOFError, KeyboardInterrupt):
            print("\nGoodbye!")
            break

        if not user_input:
            continue

        if user_input.lower() in {"exit", "quit"}:
            print("Goodbye!")
            break

        # Create a new input state without modifying the current state.
        input_state = {
            **state,
            "messages": [
                *state["messages"],
                HumanMessage(content=user_input),
            ],
        }

        # Measure the complete graph execution time.
        start_time = time.perf_counter()

        try:
            state = graph.invoke(input_state)

            elapsed = time.perf_counter() - start_time

            reply = extract_text(state["messages"][-1].content)

            print(f"Assistant: {reply}")
            print(f"[Debug] Turn completed in {elapsed:.2f} seconds.\n")

        except Exception as exc:
            elapsed = time.perf_counter() - start_time

            print(f"Assistant: Sorry, something went wrong: {type(exc).__name__}.")
            print(f"[Debug] Failed after {elapsed:.2f} seconds.\n")


if __name__ == "__main__":
    main()
