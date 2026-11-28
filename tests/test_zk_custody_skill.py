"""Tests de ZKBatchCustodyProverSkill (J3, membre D). Lancer : python -m pytest tests -v"""
import re

from skills.zk_custody_prover import ZKBatchCustodyProverSkill

TRANSFER = {
    "batch_id": "b6f1c2d0-0000-4000-8000-000000000001",
    "lot_number": "LOT-INS-2026-01",
    "from_facility": "PCT-RADES",
    "to_facility": "CHU-HEDI-CHAKER-SFAX",
    "quantity": 300,
    "manifest_quantity": 500,
}
skill = ZKBatchCustodyProverSkill()


def test_commitment_format_32_octets():
    r = skill.run({"mode": "commit", **TRANSFER})
    assert r["ok"] is True
    assert re.fullmatch(r"0x[0-9a-f]{64}", r["commitment"])
    assert len(bytes.fromhex(r["salt"])) == 32
    assert r["public_inputs"] == {"units": 300, "max_units": 500}


def test_sel_aleatoire_donne_des_commitments_differents():
    c1 = skill.run({"mode": "commit", **TRANSFER})["commitment"]
    c2 = skill.run({"mode": "commit", **TRANSFER})["commitment"]
    assert c1 != c2  # sans sel, on pourrait deviner les donnees par force brute


def test_verification_reussit_avec_le_bon_sel():
    r = skill.run({"mode": "commit", **TRANSFER})
    v = skill.run({"mode": "verify", **TRANSFER, "commitment": r["commitment"], "salt": r["salt"]})
    assert v == {"ok": True, "reasons": []}


def test_verification_echoue_si_quantite_modifiee():
    r = skill.run({"mode": "commit", **TRANSFER})
    falsifie = {**TRANSFER, "quantity": 299}
    v = skill.run({"mode": "verify", **falsifie, "commitment": r["commitment"], "salt": r["salt"]})
    assert v["ok"] is False and "COMMITMENT_MISMATCH" in v["reasons"]


def test_verification_echoue_avec_un_autre_sel():
    r = skill.run({"mode": "commit", **TRANSFER})
    v = skill.run({"mode": "verify", **TRANSFER, "commitment": r["commitment"], "salt": "00" * 32})
    assert v["ok"] is False


def test_depassement_du_manifeste_refuse():
    r = skill.run({"mode": "commit", **TRANSFER, "quantity": 600})
    assert r == {"ok": False, "reasons": ["QUOTA_BREACH"]}


def test_champ_manquant():
    data = {k: v for k, v in TRANSFER.items() if k != "lot_number"}
    r = skill.run({"mode": "commit", **data})
    assert r["ok"] is False and "MISSING_LOT_NUMBER" in r["reasons"]


def test_aucune_donnee_en_clair_dans_le_commitment():
    r = skill.run({"mode": "commit", **TRANSFER})
    for valeur in ("LOT-INS", "SFAX", "PCT", "RADES"):
        assert valeur.lower() not in r["commitment"]
        