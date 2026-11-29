# GS1BarcodeAndLotVerifierSkill

File: `skills/gs1_verifier.py` - Owner: member A - Tests: `backend/tests/test_gs1_skill.py`

## When to use
When an event carries a scanned box (`gtin` and `lot_number`) and the agent must be sure
the box is genuine before planning anything. The agent calls it in the `intake` node.

## Input
`run({"gtin": str, "lot_number": str, "scanned_governorate": str (optional)})`

## Output
{
  "valid": true | false,
  "reasons": ["GTIN_INVALID" | "UNKNOWN_LOT" | "EXPIRED" | "WRONG_GOVERNORATE"],
  "diversion_suspected": true | false,
  "batch_id": "uuid or null"
}

## Behaviour
1. Checks the GTIN check digit (8, 12, 13 or 14 digits).
2. Looks the (gtin, lot_number) pair up in MedicineBatch.
3. Flags an expired batch.
4. If the scan governorate differs from the assigned one: WRONG_GOVERNORATE and
   diversion_suspected = true.

## Requirements
Needs Django and the database (reads MedicineBatch). Not usable without them.

## In the agent
valid = false (or the skill unavailable: GS1_UNAVAILABLE) sends the run to alert_auditor.
Nothing is planned and nothing is anchored (fail closed).