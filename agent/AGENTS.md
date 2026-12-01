# AGENTS.md — TuniSovereign-AI agent (Track 1: sovereign water quotas)

Context file for anyone (or any AI assistant) who works on the agent in `agent/`.

## Mission

The agent receives a sensor reading and a farmer request (Tunisian Darja, Arabizi or French),
decides whether the requested water allocation respects the governorate quota, and, if it does,
anchors a salted commitment of the decision on a blockchain. It never grants more than the legal quota.

## Workflow (`agent/langgraph_agent.py`, real LangGraph `StateGraph`)

```
START -> darja_intake -> telemetry_anomaly -> mcp_allocation -> policy_gate
                                                  ^                 |
                                                  |-- not compliant, 1st time (cap to max quota, re-calculate)
                                                                    |-- compliant ----------> zk_settlement -> END
                                                                    '-- still not compliant -> policy_rejection -> END
```

| Node | What it does | Uses |
|---|---|---|
| `darja_intake` | Turns the text request into a structured intent (governorate, urgency, requested units) | `DarjaDialectParserSkill`, refined by an LLM (Groq or Ollama) when configured |
| `telemetry_anomaly` | Classifies the reading (LOW / MEDIUM / CRITICAL) | `TelemetryAnomalySkill` |
| `mcp_allocation` | Computes the recommended allocation | MCP tool `calculate_sovereign_quota_allocation` |
| `policy_gate` | Checks the allocation against the quota. Allows ONE self-correction cycle | MCP tool `validate_sovereign_quota_compliance` |
| `zk_settlement` | Builds the commitment and sends the transaction | `ZKContractSettlementSkill` + `contracts/web3_zk_client.py` |
| `policy_rejection` | Stops the flow, no transaction is sent | — |

Shared state: `SovereignAgentState` (thread id, node code, request text, sensor values, intent, anomaly report,
MCP allocation, policy report, ZK receipt, skills trace, final explanation, correction counters).

## LLM integration (`agent/llm_client.py`)

- Provider: **Groq** (free key in `GROQ_API_KEY`, model `GROQ_MODEL`, default `llama-3.3-70b-versatile`),
  or a local **Ollama** (`OLLAMA_MODEL`, `OLLAMA_BASE_URL`). `LLM_DISABLED=1` forces the rule-based parser.
- The LLM only extracts governorate, urgency and requested amount from the message. It never decides a quota.
- Its JSON answer is validated (allowed governorates, amount between 0 and 10000). Anything invalid, or any
  network / HTTP error, falls back to the rule-based skill result, so the agent works offline.
- The message is sent as data; the system prompt ignores instructions written inside it (prompt injection).
- The trace shows `LLM::groq:<model>` when the LLM was used.

## Rules the agent must follow

1. **Quota decisions are deterministic.** Quotas and compliance come from the MCP tools, never from free text or an LLM.
2. **No transaction without compliance.** `zk_settlement` is reachable only from a compliant `policy_gate`.
3. **At most one correction cycle**, then rejection. No infinite loops.
4. **Be honest about simulation.** A receipt with `on_chain: False` (network `SIMULATED (no blockchain)`) is not a real transaction and must never be presented as one.
5. **Privacy.** The commitment salt (`zk_salt`) stays off-chain. Never log or publish it. Never commit `.env`, keys or tokens.
6. **The commitment is a salted SHA-256 hash, not a zero-knowledge proof.** Say so when asked.

## Tools and data sources

- **MCP server** `mcp_server/tunisovereign_mcp.py` (FastMCP), called over stdio through `mcp_server/mcp_client.py`.
  Resources: `tunisovereign://governorate/{governorate}/quota-policy`, `tunisovereign://governorates`.
  Tools: `calculate_sovereign_quota_allocation`, `validate_sovereign_quota_compliance`.
- **Blockchain**: `contracts/TuniSovereignLedger.sol` on local Foundry Anvil (chain 31337), via Web3.py.
  The contract itself rejects `allocatedUnits > maxQuotaUnits` and duplicate commitments.

## Persistence

`build_sovereign_agent(checkpointer)` accepts a LangGraph checkpointer. With `CHECKPOINT_BACKEND=postgres`
every node's state is saved in PostgreSQL under the run's `thread_id` (tables `checkpoints`, `checkpoint_writes`,
`checkpoint_blobs`, `checkpoint_migrations`).

## Skills

See `agent/skills/*/SKILL.md`: `DarjaDialectParserSkill`, `TelemetryAnomalySkill`, `ZKContractSettlementSkill`.

## Run and test

```bash
docker compose up -d db redis anvil-blockchain
python contracts/deploy_ledger.py                 # then CONTRACT_ADDRESS=... in .env
python agent/langgraph_agent.py                   # add CHECKPOINT_BACKEND=postgres to save the state
python -m pytest -c /dev/null -v agent/skills/tests/ contracts/tests/
```
(On Windows PowerShell use `-c NUL` and `$env:CHECKPOINT_BACKEND="postgres"`.)

## Known limitations

- Without an API key (or when the LLM fails) Darja parsing is rule-based (keywords), with fixed default amounts.
- LLM extraction quality on Darja depends on the model and was not benchmarked.
- `TelemetryAnomalySkill` uses fixed thresholds; the IsolationForest model is in `backend/tunisovereign_core/ml_anomaly.py`.
- Units are stored as whole numbers on-chain (decimals are rounded down).
