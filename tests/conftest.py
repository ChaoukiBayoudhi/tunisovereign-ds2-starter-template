"""Root tests always use the deterministic mock stock, whatever .env says."""
import pytest


@pytest.fixture(autouse=True)
def mock_stock_source(monkeypatch):
    monkeypatch.setenv("MCP_DATA_SOURCE", "mock")