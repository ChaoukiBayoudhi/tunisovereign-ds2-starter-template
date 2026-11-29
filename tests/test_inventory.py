"""MCP inventory rules without a database (mock data and fallbacks)."""
from mcp_server import inventory
from mcp_server.tunisovereign_mcp import (critical_shortages, plan_emergency_rebalancing,
                                          query_national_stock)

GTIN = "06191234567890"


def test_mock_source_is_the_default():
    out = query_national_stock(GTIN)
    assert out["found"] is True and out["source"] == "mock"
    assert out["total"] == 10430


def test_plan_keeps_the_reserve_and_picks_the_lowest_runway():
    out = plan_emergency_rebalancing(GTIN, "Tunis", 9000)
    assert out["surplus"] == 8500                 # 9000 - 100 * 5 days of reserve
    assert out["approved"] == 8500 and out["ok"] is True
    assert out["to_gov"] == "Tataouine"


def test_unknown_gtin_and_unknown_governorate():
    assert query_national_stock("00000000000000")["found"] is False
    assert plan_emergency_rebalancing(GTIN, "Atlantis", 10)["ok"] is False


def test_single_governorate_has_nowhere_to_send(monkeypatch):
    monkeypatch.setattr(inventory, "load_stock",
                        lambda: ({GTIN: {"Tunis": 9000}}, "mock"))
    out = plan_emergency_rebalancing(GTIN, "Tunis", 100)
    assert out["ok"] is False and "no other governorate" in out["reason"]


def test_critical_shortages_lists_only_runways_below_the_minimum():
    found = {(s["gtin"], s["governorate"]): s["runway_days"] for s in critical_shortages()}
    assert found[(GTIN, "Tataouine")] == 4.0      # 80 / 20 = 4 days < 5
    assert (GTIN, "Jendouba") not in found        # 150 / 30 = exactly 5 days: not below
    assert (GTIN, "Tunis") not in found           # 9000 / 100 = 90 days


def test_database_failure_falls_back_to_the_mock_data(monkeypatch):
    monkeypatch.setenv("MCP_DATA_SOURCE", "db")

    def broken():
        raise RuntimeError("database down")

    monkeypatch.setattr(inventory, "_db_stock", broken)
    out = query_national_stock(GTIN)
    assert out["found"] is True and out["source"] == "mock"