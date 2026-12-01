"""Tests for the Web3 client and the TuniSovereignLedger contract.

They run on a real chain: an in-memory test chain if `eth-tester` is
installed, otherwise the local Anvil (docker compose up -d anvil-blockchain).
They are skipped when neither is available.

Run:  python -m pytest -c NUL -v contracts/tests/      (Windows)
      python -m pytest -c /dev/null -v contracts/tests/ (Linux / macOS)
"""
import os
import re

import pytest
from web3 import Web3
from web3.exceptions import ContractLogicError

from contracts import web3_zk_client as client

# A revert raises ContractLogicError on Anvil, TransactionFailed on eth-tester.
try:
    from eth_tester.exceptions import TransactionFailed
    REVERT_ERRORS = (ContractLogicError, TransactionFailed)
except ImportError:
    REVERT_ERRORS = (ContractLogicError,)


@pytest.fixture()
def w3():
    try:
        from web3 import EthereumTesterProvider

        provider = EthereumTesterProvider()
        chain = Web3(provider)
    except Exception:  # eth-tester not installed: use Anvil
        chain = client._connect(os.getenv("WEB3_RPC_URL", "http://localhost:8545"))
        if not chain.is_connected():
            pytest.skip("No test chain: install eth-tester or start Anvil")
    return chain


@pytest.fixture()
def contract_address(w3, monkeypatch):
    monkeypatch.delenv("AGENT_PRIVATE_KEY", raising=False)
    return client.deploy_ledger(w3)


def anchor(w3, address, **overrides):
    args = dict(
        node_code="KAS-SBEITLA-PLOT-04",
        governorate="Kasserine",
        agent_thread_id="thread-test-1",
        approved_units=3150.0,
        max_quota=4200.0,
    )
    args.update(overrides)
    return client.anchor_commitment_on_anvil(w3=w3, contract_address=address, **args)


def test_real_transaction_is_anchored_on_chain(w3, contract_address):
    receipt = anchor(w3, contract_address)

    assert receipt["on_chain"] is True
    assert re.fullmatch(r"0x[0-9a-f]{64}", receipt["tx_hash"])
    assert receipt["block_number"] > 0
    assert len(receipt["network"]) <= 32  # Django column limit
    # The transaction really exists on the chain.
    assert w3.eth.get_transaction(receipt["tx_hash"]) is not None


def test_settlement_can_be_read_back_from_contract(w3, contract_address):
    receipt = anchor(w3, contract_address)
    stored = client.read_settlement_on_chain(
        receipt["zk_commitment_hash"], w3=w3, contract_address=contract_address
    )

    assert stored["governorate"] == "Kasserine"
    assert stored["agent_thread_id"] == "thread-test-1"
    assert stored["allocated_units"] == 3150
    assert stored["max_quota_units"] == 4200


def test_unknown_commitment_is_not_found(w3, contract_address):
    assert client.read_settlement_on_chain(
        "0x" + "ab" * 32, w3=w3, contract_address=contract_address
    ) is None


def test_contract_itself_rejects_quota_breach(w3, contract_address):
    """Bypass the Python check: the smart contract must still refuse."""
    build = client._load_build()
    contract = w3.eth.contract(address=contract_address, abi=build["abi"])
    with pytest.raises(REVERT_ERRORS, match="Quota breach rejected"):
        contract.functions.anchorZKSettlement(
            b"\x01" * 32, "Kasserine", "thread-x", 5000, 4200
        ).call()


def test_python_check_rejects_quota_breach_before_sending(w3, contract_address):
    with pytest.raises(ValueError, match="Range Constraint Violated"):
        anchor(w3, contract_address, approved_units=5000.0, max_quota=4200.0)


def test_same_request_twice_gives_two_distinct_receipts(w3, contract_address):
    first = anchor(w3, contract_address)
    second = anchor(w3, contract_address)

    assert first["zk_commitment_hash"] != second["zk_commitment_hash"]
    assert first["tx_hash"] != second["tx_hash"]


def test_contract_refuses_a_duplicate_commitment(w3, contract_address):
    build = client._load_build()
    contract = w3.eth.contract(address=contract_address, abi=build["abi"])
    args = (b"\x02" * 32, "Gafsa", "thread-dup", 100, 200)
    first_tx = contract.functions.anchorZKSettlement(*args).transact(
        {"from": w3.eth.accounts[0]}
    )
    # Anvil mines every 2 s: wait until the first transaction is in a block.
    w3.eth.wait_for_transaction_receipt(first_tx)
    with pytest.raises(REVERT_ERRORS, match="already anchored"):
        contract.functions.anchorZKSettlement(*args).call()


def test_commitment_can_be_rechecked_with_its_salt():
    commitment, salt = client.build_zk_salted_commitment("NODE-1", 10.0, 20.0)
    again, _ = client.build_zk_salted_commitment("NODE-1", 10.0, 20.0, salt=salt)

    assert commitment == again
    assert len(commitment) == 66


def test_decimal_units_are_rounded_down_and_stay_compliant():
    assert client._to_chain_units(3705.6) == 3705
    assert client._to_chain_units(4200.0) == 4200


def test_unreachable_blockchain_gives_a_labelled_simulated_receipt():
    dead = Web3(Web3.HTTPProvider("http://127.0.0.1:1", request_kwargs={"timeout": 1}))
    receipt = client.anchor_commitment_on_anvil(
        "KAS-1", "Kasserine", "thread-offline", 100.0, 200.0, w3=dead
    )

    assert receipt["on_chain"] is False
    assert receipt["network"] == client.SIMULATED_NETWORK
    assert receipt["tx_hash"].startswith("0x")


def test_missing_contract_on_a_real_network_raises_clear_error(w3, monkeypatch):
    monkeypatch.setattr(client, "LOCAL_CHAIN_IDS", set())  # pretend: not local
    with pytest.raises(client.Web3SettlementError, match="No contract found"):
        client.anchor_commitment_on_anvil(
            "KAS-1", "Kasserine", "t", 100.0, 200.0, w3=w3,
            contract_address="0x" + "11" * 20,
        )


def test_missing_contract_on_local_chain_is_deployed_automatically(w3, monkeypatch):
    monkeypatch.delenv("AGENT_PRIVATE_KEY", raising=False)
    monkeypatch.setattr(client, "LOCAL_CHAIN_IDS", {w3.eth.chain_id})
    receipt = client.anchor_commitment_on_anvil(
        "KAS-1", "Kasserine", "t-auto", 100.0, 200.0, w3=w3,
        contract_address="0x" + "11" * 20,
    )
    assert receipt["on_chain"] is True
    assert w3.eth.get_code(receipt["contract_address"])


def test_transaction_signed_with_agent_private_key(w3, contract_address, monkeypatch):
    """The path used with AGENT_PRIVATE_KEY from the .env file."""
    account = w3.eth.account.create()
    funding = w3.eth.send_transaction(
        {"from": w3.eth.accounts[0], "to": account.address, "value": 10**18}
    )
    w3.eth.wait_for_transaction_receipt(funding)
    monkeypatch.setenv("AGENT_PRIVATE_KEY", account.key.hex())

    receipt = anchor(w3, contract_address, agent_thread_id="thread-signed")
    stored = client.read_settlement_on_chain(
        receipt["zk_commitment_hash"], w3=w3, contract_address=contract_address
    )

    assert receipt["on_chain"] is True
    assert stored["verifier_agent"] == account.address
