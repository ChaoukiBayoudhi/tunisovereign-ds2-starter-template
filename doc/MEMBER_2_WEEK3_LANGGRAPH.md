# Member 2 — Week 3: MCP Tools Integration with LangGraph

## Scope

This contribution connects the two quota tools exposed by the FastMCP server
to the LangGraph workflow using the MCP client protocol over local stdio.

## MCP integration

The agent no longer imports and calls the decorated Python tool functions
directly. It uses `mcp_server/mcp_client.py`, which:

1. Starts `mcp_server/tunisovereign_mcp.py` as a local MCP stdio server.
2. Opens an MCP `ClientSession` and initializes the protocol.
3. Calls the requested MCP tool by its registered name.
4. Returns the structured tool result to the LangGraph node.
5. Closes the session and server process.

The workflow calls:
- `calculate_sovereign_quota_allocation` from the allocation node.
- `validate_sovereign_quota_compliance` from the policy gate.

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
3. mcp_allocation  <--------------------+
  |                                     |
  v                                     |
4. policy_gate -- correction needed ----+
  |
  +-- compliant --> 5. zk_settlement --> END
  |
  +-- still non-compliant --> policy_rejection --> END
```

The graph has five main processing nodes and one terminal rejection node.
The policy gate permits one correction/recalculation cycle.

## Local execution

From the repository root, install the dependencies with the existing Pipenv
environment and run:

```bash
pipenv install
pipenv run python agent/langgraph_agent.py
```

The MCP server is launched automatically by the client bridge for each tool
call; a separate manual MCP server process is not required.

## Current limitations

- This contribution integrates the quota tools through the MCP protocol.
- The current Web3 client still returns a simulated receipt when Anvil is
  unavailable. A simulated receipt is not a real blockchain transaction.
- Contract compilation, deployment, and an actual on-chain contract call
  remain separate blockchain integration work.
- Tests have not been run yet.
