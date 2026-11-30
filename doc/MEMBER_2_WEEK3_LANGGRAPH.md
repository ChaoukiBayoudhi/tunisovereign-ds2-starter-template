# Member 2 — Week 3: LangGraph Agent

## Scope

This contribution implements the five-node LangGraph workflow in
`agent/langgraph_agent.py`, on the dedicated branch
`feature/membre-2-week3-langgraph`.

## Graph flow

```text
START
  |
  v
1. darja_intake
  |
  v
2. telemetry_anomaly
  |
  v
3. mcp_allocation
  |
  v
4. policy_gate ---- non-compliant (first attempt) ----+
  |                                                   |
  | compliant                                         v
  v                                            3. mcp_allocation
5. zk_settlement                                      |
  |                                                   |
 END <------------------ policy_rejection <-----------+
```

### Node responsibilities

1. **Darja intake** — uses `DarjaDialectParserSkill` to extract the governorate,
   intent and requested units from the Tunisian Darja request.
2. **Telemetry anomaly** — uses `TelemetryAnomalySkill` to classify the sensor
   measurements.
3. **MCP allocation** — calls `calculate_sovereign_quota_allocation`.
4. **Policy gate** — calls `validate_sovereign_quota_compliance`; if the result
   is non-compliant, it lowers the requested amount to the policy maximum and
   routes back to the allocation node once. A still-invalid result is rejected.
5. **ZK settlement** — applies the settlement skill's quota guard and invokes
   the Web3 client to create the commitment receipt.

## Important execution status

- The workflow is now built with LangGraph `StateGraph`, compiled, and invoked
  through `run_sovereign_agent_loop`.
- The graph contains five main processing nodes and a terminal rejection node.
- The Solidity contract source exists at
  `contracts/TuniSovereignLedger.sol`.
- The current Web3 client supports a deterministic offline receipt when Anvil
  is not reachable. In that mode, its transaction hash is simulated: it is **not**
  an on-chain transaction and does **not** prove that the Solidity contract was
  deployed or called.
- A real on-chain settlement still requires compiling the contract, starting
  Anvil, deploying the contract, and wiring its deployed address, ABI and signer
  into the Web3 client.

## Local setup and run

Install the dependencies from the repository's existing environment workflow,
then run from the repository root:

```bash
pipenv install
pipenv run python agent/langgraph_agent.py
```

The local Anvil integration is optional for the offline workflow. Do not report
a simulated receipt as a real blockchain deployment.

## Validation status

Tests have not been executed yet. Run the project tests only when the team is
ready for the agreed test phase.
