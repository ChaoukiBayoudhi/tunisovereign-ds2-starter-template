# Membre 2 — FastMCP interface

This note documents the backend FastMCP surface implemented in
`mcp_server/tunisovereign_mcp.py`. It is intended as an integration contract
for the agent/orchestration work owned by the next member.

## Resources

- `tunisovereign://governorate/{governorate}/quota-policy`
  - Input: governorate name, e.g. `Kasserine`, `Gafsa`, `Tunis`.
  - Returns: `max_daily_quota`, `critical_threshold`, and `priority_tier`.
- `tunisovereign://governorates`
  - Returns: a `count` and a sorted `governorates` list containing each
    configured governorate and its policy values.

## Tools

- `calculate_sovereign_quota_allocation`
  - Inputs: `governorate`, `current_metric_value`, optional
    `ambient_temp_c` (default 31.0), optional `requested_units` (default 1200.0).
  - Returns the recommended allocation, daily maximum, compliance boolean,
    priority tier, and utilization ratio. The recommendation is capped at the
    configured daily maximum.
- `validate_sovereign_quota_compliance`
  - Inputs: `governorate`, `approved_units`.
  - Returns `is_compliant`, `status` (`COMPLIANT` or `NON_COMPLIANT`),
    the configured maximum, and any excess units.
  - Negative approved amounts raise `ValueError`.

## Prompt

- `sovereign_auditor_system_prompt(track_name, governorate)` returns the
  standard auditor system prompt.

## Local verification

From the repository root, run:

```bash
pipenv install --dev
pipenv run python -m unittest backend.tunisovereign_core.tests.test_mcp_server -v
```

The Python functions can be unit-tested directly. For protocol-level
integration, run the server with the MCP SDK installed and connect the
LangGraph/host client using the configured MCP transport. Do not import the
Python functions directly as a substitute for MCP protocol discovery in the
final integrated flow.
