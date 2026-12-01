"""Deploy TuniSovereignLedger on the local blockchain (Anvil).

Usage (from the project root, Anvil running):
    python contracts/deploy_ledger.py

Prints the contract address. Put it in your .env as CONTRACT_ADDRESS=...
"""
import hashlib
import os
import sys

REPOSITORY_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if REPOSITORY_ROOT not in sys.path:
    sys.path.insert(0, REPOSITORY_ROOT)

from contracts.web3_zk_client import (  # noqa: E402
    BUILD_FILE,
    Web3SettlementError,
    _connect,
    _load_build,
    deploy_ledger,
)


def main() -> int:
    source = os.path.join(REPOSITORY_ROOT, "contracts", "TuniSovereignLedger.sol")
    build = _load_build()
    with open(source, "rb") as handle:
        # Windows may store the file with CRLF line endings: ignore that.
        content = handle.read().replace(b"\r\n", b"\n")
        if hashlib.sha256(content).hexdigest() != build.get("sourceSha256"):
            print(
                "WARNING: TuniSovereignLedger.sol changed since it was compiled.\n"
                f"         {BUILD_FILE.name} is outdated: recompile it first."
            )
            return 1
    w3 = _connect()
    try:
        address = deploy_ledger(w3)
    except Web3SettlementError as error:
        print(f"ERROR: {error}")
        return 1
    print(f"TuniSovereignLedger deployed on chain {w3.eth.chain_id}")
    print(f"CONTRACT_ADDRESS={address}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
