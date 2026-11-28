import hashlib
import hmac
import os

from .base import BaseAgentSkill

FIELDS = ("batch_id", "lot_number", "from_facility", "to_facility", "quantity")


class ZKBatchCustodyProverSkill(BaseAgentSkill):
    """
    Engagement cryptographique (commitment) d'un transfert de lot de medicaments.

      C = SHA-256(batch_id | lot_number | from_facility | to_facility | quantity || sel)

    - Le sel (32 octets aleatoires) reste HORS chaine (stocke en base).
    - Seul C (32 octets) va on-chain : aucune donnee du lot n'est lisible sur la blockchain.
    - Verification : on recalcule C avec le sel pour prouver que les donnees n'ont pas change.

    Limite (a dire a l'oral) : c'est un commitment sale, PAS une preuve ZK-SNARK.
    Il cache les donnees et prouve leur integrite, mais pour verifier il faut reveler
    les donnees et le sel au verificateur (l'auditeur). Le controle
    quantity <= manifest_quantity est fait ici ET par le contrat (require).

    Entree mode "commit" : {"mode": "commit", batch_id, lot_number, from_facility,
                            to_facility, quantity, manifest_quantity}
    Sortie               : {"ok": True, "commitment": "0x...", "salt": "hex",
                            "public_inputs": {"units": int, "max_units": int}}
                           ou {"ok": False, "reasons": [codes]}

    Entree mode "verify" : {"mode": "verify", commitment, salt, + les 5 champs}
    Sortie               : {"ok": bool, "reasons": [codes]}
    """

    name = "zk_batch_custody_prover"

    @staticmethod
    def _payload(data: dict) -> bytes:
        parts = []
        for field in FIELDS:
            value = str(data[field]).strip()
            if "|" in value:
                raise ValueError(f"Le champ {field} ne doit pas contenir '|'")
            parts.append(value)
        return "|".join(parts).encode("utf-8")

    @classmethod
    def compute(cls, data: dict, salt: bytes) -> str:
        return "0x" + hashlib.sha256(cls._payload(data) + salt).hexdigest()

    def run(self, data: dict) -> dict:
        mode = data.get("mode", "commit")
        missing = [f for f in FIELDS if data.get(f) in (None, "")]
        if missing:
            return {"ok": False, "reasons": [f"MISSING_{f.upper()}" for f in missing]}

        try:
            quantity = int(data["quantity"])
        except (TypeError, ValueError):
            return {"ok": False, "reasons": ["QUANTITY_NOT_INTEGER"]}
        if quantity <= 0:
            return {"ok": False, "reasons": ["QUANTITY_NOT_POSITIVE"]}

        if mode == "commit":
            manifest = int(data.get("manifest_quantity", quantity))
            if quantity > manifest:
                return {"ok": False, "reasons": ["QUOTA_BREACH"]}
            salt = os.urandom(32)
            return {
                "ok": True,
                "commitment": self.compute(data, salt),
                "salt": salt.hex(),
                "public_inputs": {"units": quantity, "max_units": manifest},
            }

        if mode == "verify":
            try:
                salt = bytes.fromhex(str(data.get("salt", "")))
            except ValueError:
                return {"ok": False, "reasons": ["SALT_INVALID"]}
            expected = self.compute(data, salt)
            ok = hmac.compare_digest(expected, str(data.get("commitment", "")).lower())
            return {"ok": ok, "reasons": [] if ok else ["COMMITMENT_MISMATCH"]}

        return {"ok": False, "reasons": ["UNKNOWN_MODE"]}