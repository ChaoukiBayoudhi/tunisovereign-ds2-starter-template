"""The MCP server reads real batches from the database when MCP_DATA_SOURCE=db."""
import datetime

import pytest

from mcp_server.tunisovereign_mcp import plan_emergency_rebalancing, query_national_stock
from tunisovereign_core.models import MedicalFacility, MedicineBatch

GTIN = "06190000000012"


@pytest.fixture
def batches(db, monkeypatch):
    monkeypatch.setenv("MCP_DATA_SOURCE", "db")
    tunis = MedicalFacility.objects.create(
        name="PCT Tunis", facility_type="DEPOT", governorate="Tunis", stock_quota_limit=100000)
    sfax = MedicalFacility.objects.create(
        name="Hedi Chaker", facility_type="HOSPITAL", governorate="Sfax", stock_quota_limit=5000)
    for lot, quantity, facility in [("L1", 3000, tunis), ("L2", 2000, tunis), ("L3", 400, sfax)]:
        MedicineBatch.objects.create(
            gtin=GTIN, lot_number=lot, expiry_date=datetime.date(2030, 1, 1),
            assigned_governorate=facility.governorate, quantity=quantity,
            current_facility=facility)


def test_stock_is_summed_per_governorate_from_the_database(batches):
    out = query_national_stock(GTIN)
    assert out["source"] == "database" and out["found"] is True
    assert out["stock"] == {"Tunis": 5000, "Sfax": 400}
    assert out["total"] == 5400


def test_plan_uses_database_quantities(batches):
    out = plan_emergency_rebalancing(GTIN, "Tunis", 99999)
    assert out["source"] == "database"
    assert out["surplus"] == 4500                 # 5000 - 100 * 5 days of reserve
    assert out["approved"] == 4500 and out["to_gov"] == "Sfax"


def test_unknown_gtin_is_not_replaced_by_mock_data(batches):
    out = query_national_stock("06191234567890")  # a mock GTIN, absent from the database
    assert out["found"] is False and out["source"] == "database"