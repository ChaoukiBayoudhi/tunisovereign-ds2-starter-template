from datetime import date, timedelta

import pytest

from skills.gs1_verifier import GS1BarcodeAndLotVerifierSkill
from tunisovereign_core.models import MedicalFacility, MedicineBatch

VALID_GTIN = "4006381333931"      # EAN-13 valide (clé de contrôle correcte)
BAD_CHECK_GTIN = "4006381333932"  # même code, clé fausse


@pytest.fixture
def skill():
    return GS1BarcodeAndLotVerifierSkill()


@pytest.fixture
def batch(db):
    facility = MedicalFacility.objects.create(
        name="Dépôt test", facility_type="DEPOT", governorate="Tunis", stock_quota_limit=1000
    )
    return MedicineBatch.objects.create(
        gtin=VALID_GTIN, lot_number="LOT-T1", expiry_date=date.today() + timedelta(days=30),
        assigned_governorate="Sfax", quantity=100, current_facility=facility,
    )


# ---------- Tests sans base de données (clé de contrôle) ----------
def test_gtin_check_digit_valid():
    assert GS1BarcodeAndLotVerifierSkill.gtin_check_digit_ok(VALID_GTIN) is True


def test_gtin_check_digit_wrong():
    assert GS1BarcodeAndLotVerifierSkill.gtin_check_digit_ok(BAD_CHECK_GTIN) is False


def test_gtin_bad_format():
    assert GS1BarcodeAndLotVerifierSkill.gtin_check_digit_ok("ABC123") is False
    assert GS1BarcodeAndLotVerifierSkill.gtin_check_digit_ok("12345") is False


# ---------- Tests avec base de données ----------
def test_run_invalid_gtin(skill, db):
    out = skill.run({"gtin": BAD_CHECK_GTIN, "lot_number": "X"})
    assert out["valid"] is False
    assert "GTIN_INVALID" in out["reasons"]


def test_run_unknown_lot(skill, batch):
    out = skill.run({"gtin": VALID_GTIN, "lot_number": "INCONNU"})
    assert out["valid"] is False
    assert "UNKNOWN_LOT" in out["reasons"]


def test_run_nominal(skill, batch):
    out = skill.run({"gtin": VALID_GTIN, "lot_number": "LOT-T1", "scanned_governorate": "Sfax"})
    assert out["valid"] is True
    assert out["reasons"] == []
    assert out["diversion_suspected"] is False
    assert out["batch_id"] == str(batch.id)


def test_run_diversion(skill, batch):
    out = skill.run({"gtin": VALID_GTIN, "lot_number": "LOT-T1", "scanned_governorate": "Jendouba"})
    assert out["valid"] is False
    assert out["diversion_suspected"] is True
    assert "WRONG_GOVERNORATE" in out["reasons"]


def test_run_expired(skill, batch):
    batch.expiry_date = date.today() - timedelta(days=1)
    batch.save()
    out = skill.run({"gtin": VALID_GTIN, "lot_number": "LOT-T1", "scanned_governorate": "Sfax"})
    assert out["valid"] is False
    assert "EXPIRED" in out["reasons"]