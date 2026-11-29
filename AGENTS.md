# AGENTS.md - PharmaSovereign-TN agent

Short entry point for any AI agent or developer working on the LangGraph agent.
Details of each Skill are in `docs/skills/<name>/SKILL.md` (read them only when needed).

## Mission
Reacts to a cold-chain excursion or a diversion, verifies the scan, checks the national
stock via MCP, plans an emergency transfer, then anchors a salted commitment on-chain.

## Entry points (agent/graph.py)
- `run_agent(trigger_source, payload) -> dict`: never raises. Returns
  `{thread_id, status, final_explanation, skills_trace, tx_hash, errors}`.
  status: PAUSED, ANCHORED, ESCALATED or FAILED. Blocking (LLM call): call it from a thread.
- `resume_agent(thread_id, approved) -> dict`: resumes a PAUSED thread (CRITICAL anomaly).

## Graph
intake -> mcp_context -> ml_verify -> planner (LLM) -> policy_gate
- policy_gate OK -> human_approval -> zk_prover -> web3_execute -> record -> END
- policy_gate refused -> replan -> planner (max 3 loops, MAX_REPLANS) -> alert_auditor -> record
- intake: a rejected GS1 scan goes straight to alert_auditor, nothing is planned
- human_approval: only CRITICAL anomalies pause (interrupt); the state is saved in PostgreSQL

## Rules
- The LLM proposes, the deterministic policy_gate decides. Never trust an LLM quantity.
- Every external component fails safe: no scan check = rejected, no commitment = nothing
  anchored, blockchain down = no tx_hash (never invented), LLM down = deterministic plan.
- The salt of a commitment never goes on-chain and never into public_inputs_json
  (only into OnChainZKReceipt.salt_hex).
- Django is accessed by direct import with `.objects.create` (never bulk_create:
  real-time alerts rely on post_save). Do not call django.setup() when Django already runs.
- No secrets in code. Settings come from environment variables:
  GROQ_API_KEY, GROQ_MODEL, POSTGRES_*, WEB3_RPC_URL, CONTRACT_ADDRESS, AGENT_PRIVATE_KEY,
  MCP_DATA_SOURCE (mock | db).

## Components
- State: `agent/state.py` - LLM planner: `agent/llm.py` (ReAct over the MCP tools, Groq)
- Adapters to the other members' code: `agent/integrations.py`
- Persistence: `agent/recorder.py` (AgentLoopExecution then OnChainZKReceipt),
  `agent/checkpoint.py` (PostgresSaver)
- MCP server: `mcp_server/tunisovereign_mcp.py` (2 resources, 2 tools), data in
  `mcp_server/inventory.py`

## Skills
- DarjaIntentParserSkill: `docs/skills/darja/SKILL.md`
- GS1BarcodeAndLotVerifierSkill: `docs/skills/gs1/SKILL.md`
- ZKBatchCustodyProverSkill: `docs/skills/zk/SKILL.md`
- ColdChainThermalDriftSkill: not available yet (ml_verify is still a mock)

## Tests
- `python -m pytest tests -q` from the repository root (no network, no database)
- `cd backend && python -m pytest tests -v` (tests that need the database)