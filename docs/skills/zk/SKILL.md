# ZKBatchCustodyProverSkill

File: `skills/zk_custody_prover.py` - Owner: member D - Tests: `tests/test_zk_custody_skill.py`

## When to use
Once a transfer is approved (policy_gate and, for CRITICAL cases, the human), to create
the commitment that will be anchored on-chain (node `zk_prover`), or to verify one later.

## Input
- commit: `{"mode": "commit", batch_id, lot_number, from_facility, to_facility, quantity,
  manifest_quantity}`
- verify: `{"mode": "verify", commitment, salt, + the five fields above}`

## Output
- commit: `{"ok": true, "commitment": "0x...", "salt": "hex",
  "public_inputs": {"units": int, "max_units": int}}`
- verify: `{"ok": bool, "reasons": []}`
- on refusal: `{"ok": false, "reasons": [codes]}`; codes: MISSING_<FIELD>,
  QUANTITY_NOT_INTEGER, QUANTITY_NOT_POSITIVE, QUOTA_BREACH, SALT_INVALID,
  COMMITMENT_MISMATCH, UNKNOWN_MODE

## Behaviour
C = SHA-256(batch_id | lot_number | from_facility | to_facility | quantity || 32-byte salt).
Only C goes on-chain. The salt stays off-chain. quantity > manifest_quantity is refused
(QUOTA_BREACH) here and again by the smart contract.

## Limit (to say at the oral)
This is a salted commitment, not a ZK-SNARK. It hides the data and proves its integrity,
but verifying requires revealing the data and the salt to the verifier (the auditor).

## In the agent
Node `zk_prover` calls it through `agent/integrations.py`. A failure adds an error and
nothing is anchored. The salt goes only into OnChainZKReceipt.salt_hex.