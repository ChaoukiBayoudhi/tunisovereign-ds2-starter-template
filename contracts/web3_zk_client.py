"""Web3.py client for TuniSovereignLedger.sol (salted SHA-256 commitment).

What it does
------------
1. Builds a salted commitment hash of the allocation (a commitment, NOT a
   real zero-knowledge proof). The salt is random for every receipt and is
   returned in ``zk_salt`` so the commitment can be re-checked later. The
   salt must stay off-chain (database), never on the blockchain.
2. Sends a REAL transaction to ``anchorZKSettlement`` on the local Anvil chain
   (ChainID 31337) and returns the real ``tx_hash`` and block number.
3. If no blockchain answers at all, it falls back to a SIMULATED receipt that
   is clearly labelled (``on_chain`` is False). A simulated receipt is never
   presented as a real transaction.

Environment variables (.env): WEB3_RPC_URL, CONTRACT_ADDRESS, AGENT_PRIVATE_KEY.
"""
import hashlib
import json
import logging
import math
import os
import secrets
from pathlib import Path
from typing import Optional

from web3 import Web3

try:  # read WEB3_RPC_URL, CONTRACT_ADDRESS, AGENT_PRIVATE_KEY from the .env file
    from dotenv import load_dotenv

    load_dotenv(Path(__file__).resolve().parent.parent / ".env")
except ImportError:  # python-dotenv missing: rely on real environment variables
    pass

logger = logging.getLogger(__name__)

BUILD_FILE = Path(__file__).resolve().parent / "build" / "TuniSovereignLedger.json"

# Chains where it is safe to deploy the contract automatically (local dev only).
LOCAL_CHAIN_IDS = {31337, 1337}

# The Django table limits network_name to 32 characters: keep labels short.
SIMULATED_NETWORK = "SIMULATED (no blockchain)"


class Web3SettlementError(RuntimeError):
    """The blockchain is reachable but the settlement could not be anchored."""


def build_zk_salted_commitment(
    node_code: str,
    approved_units: float,
    max_quota: float,
    salt: Optional[str] = None,
) -> tuple:
    """Return ``(commitment_hash, salt)``.

    A random salt is generated when none is given. A fixed salt would make the
    same request always produce the same hash, which the contract rejects
    ("Commitment already anchored") and which anyone could guess.
    """
    if approved_units > max_quota:
        raise ValueError(
            f"ZK Range Constraint Violated: approved_units ({approved_units}) "
            f"> max_quota ({max_quota})"
        )
    salt = salt or secrets.token_hex(16)
    witness = f"{node_code}|{approved_units:.2f}|{max_quota:.2f}|{salt}"
    return "0x" + hashlib.sha256(witness.encode("utf-8")).hexdigest(), salt


def _to_chain_units(value: float) -> int:
    """The contract stores whole units. Rounding down keeps approved <= max."""
    if not math.isfinite(value) or value < 0:
        raise ValueError(f"Invalid units value: {value}")
    return int(math.floor(value))


def _load_build() -> dict:
    if not BUILD_FILE.exists():
        raise Web3SettlementError(
            f"Compiled contract not found: {BUILD_FILE}. "
            "Run: python contracts/deploy_ledger.py"
        )
    return json.loads(BUILD_FILE.read_text(encoding="utf-8"))


def _connect(rpc_url: Optional[str] = None) -> Web3:
    url = rpc_url or os.getenv("WEB3_RPC_URL", "http://localhost:8545")
    return Web3(Web3.HTTPProvider(url, request_kwargs={"timeout": 5}))


def _send_transaction(w3: Web3, contract_call):
    """Send a transaction and wait for it to be mined. Returns the receipt."""
    private_key = os.getenv("AGENT_PRIVATE_KEY", "").strip()
    if private_key:
        account = w3.eth.account.from_key(private_key)
        tx = contract_call.build_transaction(
            {
                "from": account.address,
                "nonce": w3.eth.get_transaction_count(account.address),
                "chainId": w3.eth.chain_id,
            }
        )
        signed = account.sign_transaction(tx)
        tx_hash = w3.eth.send_raw_transaction(signed.raw_transaction)
    elif w3.eth.accounts:
        # Anvil exposes unlocked test accounts: no private key needed locally.
        tx_hash = contract_call.transact({"from": w3.eth.accounts[0]})
    else:
        raise Web3SettlementError(
            "No account available: set AGENT_PRIVATE_KEY in your .env file."
        )
    receipt = w3.eth.wait_for_transaction_receipt(tx_hash, timeout=30)
    if receipt.status != 1:
        raise Web3SettlementError(f"Transaction failed: {w3.to_hex(tx_hash)}")
    return receipt


def deploy_ledger(w3: Optional[Web3] = None) -> str:
    """Deploy TuniSovereignLedger and return its address."""
    w3 = w3 or _connect()
    if not w3.is_connected():
        raise Web3SettlementError(
            "Blockchain unreachable. Start it with: "
            "docker compose up -d anvil-blockchain"
        )
    build = _load_build()
    contract = w3.eth.contract(abi=build["abi"], bytecode=build["bytecode"])
    receipt = _send_transaction(w3, contract.constructor())
    return Web3.to_checksum_address(receipt.contractAddress)


_auto_deployed: dict = {}


def _get_contract(w3: Web3, contract_address: Optional[str] = None):
    """Return the ledger contract, deploying it on a local chain if missing."""
    build = _load_build()
    address = contract_address or os.getenv("CONTRACT_ADDRESS", "").strip()
    if address:
        address = Web3.to_checksum_address(address)
        if w3.eth.get_code(address):
            return w3.eth.contract(address=address, abi=build["abi"])

    chain_id = w3.eth.chain_id
    if chain_id not in LOCAL_CHAIN_IDS:
        raise Web3SettlementError(
            f"No contract found at CONTRACT_ADDRESS ({address or 'not set'}) "
            f"on chain {chain_id}. Deploy it first and update your .env."
        )
    # A restarted Anvil loses its state: redeploy once and reuse the address.
    cache_key = (w3.provider.endpoint_uri if hasattr(w3.provider, "endpoint_uri")
                 else id(w3.provider), chain_id)
    cached = _auto_deployed.get(cache_key)
    if cached and w3.eth.get_code(cached):
        return w3.eth.contract(address=cached, abi=build["abi"])
    new_address = deploy_ledger(w3)
    _auto_deployed[cache_key] = new_address
    logger.warning(
        "Ledger contract was not deployed: deployed it automatically at %s. "
        "Put CONTRACT_ADDRESS=%s in your .env to keep this address.",
        new_address, new_address,
    )
    return w3.eth.contract(address=new_address, abi=build["abi"])


def anchor_commitment_on_anvil(
    node_code: str,
    governorate: str,
    agent_thread_id: str,
    approved_units: float,
    max_quota: float,
    w3: Optional[Web3] = None,
    contract_address: Optional[str] = None,
) -> dict:
    """Anchor the commitment on the blockchain and return the receipt.

    Raises ValueError if approved_units > max_quota (checked before sending).
    The smart contract performs the same check again and would revert.
    """
    commitment_hash, salt = build_zk_salted_commitment(
        node_code, approved_units, max_quota
    )
    public_inputs = {
        "governorate": governorate,
        "approved_units": approved_units,
        "max_quota": max_quota,
        "range_proof_valid": approved_units <= max_quota,
    }

    w3 = w3 or _connect()
    if not w3.is_connected():
        logger.warning("Blockchain unreachable: returning a SIMULATED receipt.")
        fake_tx = hashlib.sha256(
            f"{commitment_hash}|{governorate}|{agent_thread_id}".encode("utf-8")
        ).hexdigest()
        return {
            "zk_commitment_hash": commitment_hash,
            "zk_salt": salt,
            "tx_hash": "0x" + fake_tx,
            "block_number": 0,
            "network": SIMULATED_NETWORK,
            "on_chain": False,
            "contract_address": None,
            "public_inputs": public_inputs,
        }

    contract = _get_contract(w3, contract_address)
    receipt = _send_transaction(
        w3,
        contract.functions.anchorZKSettlement(
            bytes.fromhex(commitment_hash[2:]),
            governorate,
            agent_thread_id,
            _to_chain_units(approved_units),
            _to_chain_units(max_quota),
        ),
    )
    return {
        "zk_commitment_hash": commitment_hash,
        "zk_salt": salt,
        "tx_hash": w3.to_hex(receipt.transactionHash),
        "block_number": receipt.blockNumber,
        # Django limits network_name to 32 characters.
        "network": f"Anvil-Local (ChainID {w3.eth.chain_id})"[:32],
        "on_chain": True,
        "contract_address": contract.address,
        "gas_used": receipt.gasUsed,
        "public_inputs": public_inputs,
    }


def read_settlement_on_chain(
    commitment_hash: str,
    w3: Optional[Web3] = None,
    contract_address: Optional[str] = None,
) -> Optional[dict]:
    """Read a settlement back from the blockchain (None if not anchored)."""
    w3 = w3 or _connect()
    contract = _get_contract(w3, contract_address)
    (hash_bytes, governorate, thread_id, allocated, max_quota,
     timestamp, verifier) = contract.functions.settlements(
        bytes.fromhex(commitment_hash[2:])
    ).call()
    if timestamp == 0:
        return None
    return {
        "zk_commitment_hash": "0x" + hash_bytes.hex(),
        "governorate": governorate,
        "agent_thread_id": thread_id,
        "allocated_units": allocated,
        "max_quota_units": max_quota,
        "timestamp": timestamp,
        "verifier_agent": verifier,
    }


if __name__ == "__main__":
    result = anchor_commitment_on_anvil(
        node_code="KAS-SBEITLA-PLOT-04",
        governorate="Kasserine",
        agent_thread_id="ds2-kasserine-2026-001",
        approved_units=3150.0,
        max_quota=4200.0,
    )
    print("Receipt:", json.dumps(result, indent=2, default=str))
