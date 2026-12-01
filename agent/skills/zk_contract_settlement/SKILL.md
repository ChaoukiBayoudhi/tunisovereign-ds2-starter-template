---
name: zk-contract-settlement
description: Validate quota bounds and build the salted SHA-256 commitment receipt before the blockchain transaction.
---

# ZKContractSettlementSkill

Code: `agent/skills/tunisovereign_skills.py` — used by the last node (`zk_settlement`).

## When to use
Only after the policy gate declared the allocation compliant.

## Input
`execute(node_code, governorate, approved_units, max_quota, thread_id)`

## Output (dict)
`skill`, `zk_commitment_hash` (0x + 64 hex), `tx_hash`, `block_number`, `network`, `public_inputs`
(governorate, approved_units, max_quota, quota_compliance_verified).

## Rules
- Raises `ValueError` if `approved_units > max_quota`, `approved_units < 0`, `max_quota <= 0`, or a text field is empty.
- Raises `TypeError` for non-numeric amounts.
- Deterministic: same input gives the same hash (fixed project salt).

## Important
This skill only builds a **simulated** receipt. The **real** transaction is sent by
`contracts/web3_zk_client.py`, which uses a random salt per receipt and whose fields
(`zk_commitment_hash`, `tx_hash`, `block_number`, `network`) replace the skill's in the final receipt.
It is a commitment, not a zero-knowledge proof.
