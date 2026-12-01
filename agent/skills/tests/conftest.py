import pytest


@pytest.fixture(autouse=True)
def _no_real_llm_calls(monkeypatch):
    """Tests never call a real LLM, even if a key exists in the .env file."""
    monkeypatch.setenv("LLM_DISABLED", "1")
