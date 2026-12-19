import pytest

from app.llm import create_chat_model


def test_create_chat_model_uses_environment_variables(monkeypatch):
    monkeypatch.setenv("LLM_API_KEY", "test-api-key")
    monkeypatch.setenv("LLM_MODEL", "test-model")

    captured = {}

    def fake_chat_model(**kwargs):
        captured.update(kwargs)
        return "fake-model"

    monkeypatch.setattr("app.llm.ChatGoogleGenerativeAI", fake_chat_model)

    result = create_chat_model()

    assert result == "fake-model"
    assert captured == {
        "model": "test-model",
        "api_key": "test-api-key",
        "thinking_level": "low",
        "max_retries": 1,
        "timeout": 60,
    }


def test_create_chat_model_requires_api_key(monkeypatch):
    monkeypatch.delenv("LLM_API_KEY", raising=False)
    monkeypatch.setenv("LLM_MODEL", "test-model")

    with pytest.raises(RuntimeError, match="LLM_API_KEY"):
        create_chat_model()


def test_create_chat_model_requires_model_name(monkeypatch):
    monkeypatch.setenv("LLM_API_KEY", "test-api-key")
    monkeypatch.delenv("LLM_MODEL", raising=False)

    with pytest.raises(RuntimeError, match="LLM_MODEL"):
        create_chat_model()
