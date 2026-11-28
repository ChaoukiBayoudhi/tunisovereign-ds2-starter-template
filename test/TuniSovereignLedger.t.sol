// SPDX-License-Identifier: MIT
pragma solidity ^0.8.20;

import "forge-std/Test.sol";
import "../contracts/TuniSovereignLedger.sol";

/// Tests du contrat (J1, membre D). Lancer : forge test -vv
/// Track 2 : allocatedUnits = quantite transferee, maxQuotaUnits = quantite du manifeste PCT.
contract TuniSovereignLedgerTest is Test {
    TuniSovereignLedger ledger;
    bytes32 constant C1 = keccak256("lot-INSULINE-001");

    event SettlementAnchored(
        bytes32 indexed zkCommitmentHash,
        string governorate,
        string agentThreadId,
        uint256 allocatedUnits,
        uint256 timestamp
    );

    function setUp() public {
        ledger = new TuniSovereignLedger();
    }

    // 1. Succes : 300 unites transferees <= 500 du manifeste
    function test_AnchorSucceeds() public {
        ledger.anchorZKSettlement(C1, "Sfax", "thread-001", 300, 500);
        (bytes32 h, string memory gov, , uint256 units, uint256 maxU, uint256 ts, address agent) =
            ledger.settlements(C1);
        assertEq(h, C1);
        assertEq(gov, "Sfax");
        assertEq(units, 300);
        assertEq(maxU, 500);
        assertGt(ts, 0);
        assertEq(agent, address(this));
        assertEq(ledger.settlementHashes(0), C1);
    }

    // 2. Limite : egalite autorisee (500 <= 500)
    function test_AnchorAtExactQuota() public {
        ledger.anchorZKSettlement(C1, "Jendouba", "thread-002", 500, 500);
        (, , , uint256 units, , , ) = ledger.settlements(C1);
        assertEq(units, 500);
    }

    // 3. Depassement refuse : 600 > 500
    function test_RevertWhenQuotaExceeded() public {
        vm.expectRevert(bytes("Quota breach rejected by smart contract"));
        ledger.anchorZKSettlement(C1, "Tataouine", "thread-003", 600, 500);
    }

    // 4. Double ancrage refuse
    function test_RevertOnDoubleAnchor() public {
        ledger.anchorZKSettlement(C1, "Sfax", "thread-004", 100, 500);
        vm.expectRevert(bytes("Commitment already anchored"));
        ledger.anchorZKSettlement(C1, "Sfax", "thread-004", 100, 500);
    }

    // 5. L'evenement est emis
    function test_EmitsEvent() public {
        vm.expectEmit(true, false, false, true);
        emit SettlementAnchored(C1, "Sfax", "thread-005", 200, block.timestamp);
        ledger.anchorZKSettlement(C1, "Sfax", "thread-005", 200, 500);
    }

    // 6. Fuzz : toute quantite > manifeste est refusee
    function testFuzz_RevertAboveQuota(uint128 maxU, uint128 extra) public {
        vm.assume(extra > 0);
        uint256 units = uint256(maxU) + uint256(extra);
        vm.expectRevert(bytes("Quota breach rejected by smart contract"));
        ledger.anchorZKSettlement(C1, "Sfax", "thread-fuzz", units, maxU);
    }
}