from datetime import date

from .base import BaseAgentSkill


class GS1BarcodeAndLotVerifierSkill(BaseAgentSkill):
    """
    Vérifie un scan GS1 :
      1) la clé de contrôle du GTIN
      2) l'existence du lot (gtin + numéro de lot)
      3) la date d'expiration
      4) le gouvernorat du scan (détournement si différent du gouvernorat assigné)

    Entrée  : {"gtin": str, "lot_number": str, "scanned_governorate": str (optionnel)}
    Sortie  : {"valid": bool, "reasons": [codes], "diversion_suspected": bool, "batch_id": str|None}
    """

    name = "gs1_barcode_and_lot_verifier"

    @staticmethod
    def gtin_check_digit_ok(gtin: str) -> bool:
        if not gtin.isdigit() or len(gtin) not in (8, 12, 13, 14):
            return False
        digits = [int(c) for c in gtin]
        body, check = digits[:-1], digits[-1]
        total = sum(d * (3 if i % 2 == 0 else 1) for i, d in enumerate(reversed(body)))
        return (10 - total % 10) % 10 == check

    def run(self, data: dict) -> dict:
        from tunisovereign_core.models import MedicineBatch  # import tardif : Django doit être prêt

        gtin = str(data.get("gtin", "")).strip()
        lot = str(data.get("lot_number", "")).strip()
        scanned_gov = data.get("scanned_governorate")

        result = {"valid": False, "reasons": [], "diversion_suspected": False, "batch_id": None}

        if not self.gtin_check_digit_ok(gtin):
            result["reasons"].append("GTIN_INVALID")
            return result

        batch = (
            MedicineBatch.objects.select_related("current_facility")
            .filter(gtin=gtin, lot_number=lot)
            .first()
        )
        if batch is None:
            result["reasons"].append("UNKNOWN_LOT")
            return result

        result["batch_id"] = str(batch.id)

        if batch.expiry_date < date.today():
            result["reasons"].append("EXPIRED")

        if scanned_gov and scanned_gov != batch.assigned_governorate:
            result["reasons"].append("WRONG_GOVERNORATE")
            result["diversion_suspected"] = True

        result["valid"] = len(result["reasons"]) == 0
        return result