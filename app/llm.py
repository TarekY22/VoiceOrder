import os

from langchain_google_genai import ChatGoogleGenerativeAI


def create_chat_model() -> ChatGoogleGenerativeAI:
    api_key = os.getenv("LLM_API_KEY")
    model_name = os.getenv("LLM_MODEL")

    if not api_key:
        raise RuntimeError("LLM_API_KEY is not configured.")

    if not model_name:
        raise RuntimeError("LLM_MODEL is not configured.")

    return ChatGoogleGenerativeAI(
        model=model_name,
        api_key=api_key,
        thinking_level="low",
        max_retries=1,
        timeout=60,
    )
