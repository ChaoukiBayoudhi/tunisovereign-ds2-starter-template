"""Receipt mapping rules (no network, no database)."""
from agent.integrations import make_commitment
from agent.recorder import build_receipt
from skills.zk_custody_prover import ZKBatchCustodyProverSkill

SALT = "cd" * 32


def anchored_state() -> dict:
    return {
        "thread_id": "t-1",
        "commitment": "0x" + "ab" * 32, "zk_salt": SALT,
        "zk_public": {"units": 3000, "max_units": 9000},
        "zk_transfer": {"batch_id": "b1", "lot_number": "L1", "from_facility": "Tunis",
                        "to_facility": "Tataouine", "quantity": 3000},
        "plan": {"to_gov": "Tataouine"},
        "tx_hash": "0x" + "12" * 32,
        "chain": {"block": 7, "network": "anvil-31337", "contract": "0xabc"},
    }


def test_no_receipt_when_nothing_was_anchored():
    assert build_receipt({"commitment": "0x" + "ab" * 32}) is None   # no tx_hash
    assert build_receipt({"tx_hash": "0x" + "12" * 32}) is None      # no commitment


def test_receipt_follows_the_rules_of_member_a():
    receipt = build_receipt(anchored_state())
    pub = receipt["public_inputs_json"]
    assert pub["governorate"] == "Tataouine"          # filters the event for pharmacists
    assert pub["allocated_units"] == 3000 and pub["max_units"] == 9000
    assert pub["batch_id"] == "b1"
    assert receipt["salt_hex"] == SALT                # own field, off-chain
    assert SALT not in str(pub)                       # never in the public inputs
    assert receipt["block_number"] == 7
    assert receipt["tx_hash"].startswith("0x")


def test_committed_transfer_allows_the_recomputation_check():
    state = {"plan": {"gtin": "06191234567890", "from_gov": "Tunis",
                      "to_gov": "Tataouine", "approved": 3000},
             "anomaly": {"lot_number": "LOT-1"}, "stock_info": {"stock": {"Tunis": 9000}}}
    out = make_commitment(state)
    assert out["ok"] is True
    check = ZKBatchCustodyProverSkill().run({
        "mode": "verify", **out["transfer"],
        "commitment": out["commitment"], "salt": out["salt"]})
    assert check["ok"] is True