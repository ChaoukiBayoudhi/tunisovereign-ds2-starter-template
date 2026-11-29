"""Save each finished agent run in AgentLoopExecution, then its OnChainZKReceipt (member A's tables)."""
import logging
import os
import sys
from pathlib import Path
from typing import Any

logger = logging.getLogger(__name__)
BACKEND_DIR = Path(__file__).resolve().parent.parent / "backend"


def trace_as_dicts(trace: list[str]) -> list[dict[str, Any]]:
    """['intake', 'planner'] -> [{'step': 1, 'name': 'intake'}, {'step': 2, 'name': 'planner'}]"""
    return [{"step": i, "name": name} for i, name in enumerate(trace, start=1)]


def build_record(state: dict[str, Any]) -> dict[str, Any]:
    """Map the agent state to the fields of AgentLoopExecution (pure function, easy to test)."""
    plan = state.get("plan", {})
    errors = state.get("errors", [])
    tx_hash = state.get("tx_hash")

    if errors:
        confidence = 0.0
    else:  # heuristic: LLM plan > fallback plan, minus 0.1 per replan
        base = 0.9 if plan.get("source") == "llm" else 0.7
        confidence = max(0.0, round(base - 0.1 * state.get("step_count", 0), 2))

    if tx_hash:
        recommendation = (f"Transfer {plan.get('approved')} units of {plan.get('gtin')} "
                          f"from {plan.get('from_gov')} to {plan.get('to_gov')}. "
                          f"Anchored in tx {str(tx_hash)[:18]}...")
    else:
        recommendation = "No transfer executed: " + ("; ".join(errors) or "unknown reason")

    return {
        "thread_id": state.get("thread_id", ""),
        "trigger_source": str(state.get("trigger_source", ""))[:64],
        "darja_transcript": state.get("transcript", ""),
        "parsed_intent_json": state.get("intent", {}),
        "mcp_tools_invoked": list(state.get("tools_invoked", [])),
        "skills_executed": trace_as_dicts(state.get("trace", [])),
        "final_recommendation": recommendation,
        "confidence_score": confidence,
    }


def build_receipt(state: dict[str, Any]) -> dict[str, Any] | None:
    """Map the agent state to the fields of OnChainZKReceipt (pure function).

    Returns None when nothing was anchored. The salt only goes into salt_hex,
    never into public_inputs_json."""
    if not (state.get("tx_hash") and state.get("commitment")):
        return None
    public = state.get("zk_public", {})
    transfer = state.get("zk_transfer", {})
    chain = state.get("chain", {})
    return {
        "zk_commitment_hash": state["commitment"],
        "salt_hex": state.get("zk_salt", ""),
        "public_inputs_json": {
            "units": public.get("units"),
            "allocated_units": public.get("units"),
            "max_units": public.get("max_units"),
            "governorate": state.get("plan", {}).get("to_gov", ""),
            "batch_id": transfer.get("batch_id"),
            "thread_id": state.get("thread_id", ""),
            "contract": chain.get("contract"),
            "transfer": transfer,   # needed by verify_receipt; stays in the database
        },
        "tx_hash": state["tx_hash"],
        "block_number": int(chain.get("block") or 0),
        "network_name": str(chain.get("network") or "Foundry-Anvil-Local")[:32],
    }


def _setup_django() -> None:
    """Make the Django ORM usable from the agent process (no-op if Django already runs)."""
    import django
    from django.apps import apps

    if str(BACKEND_DIR) not in sys.path:
        sys.path.insert(0, str(BACKEND_DIR))
    os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings")
    if not apps.ready:
        django.setup()


def _verify_on_chain(receipt) -> None:
    """Re-read the contract with D's verify_receipt. Never raises (blockchain may be down)."""
    try:
        from tunisovereign_core.chain_integration import verify_receipt
        verify_receipt(receipt)
    except Exception:
        logger.warning("Receipt not verified on-chain", exc_info=True)


def save_execution(state: dict[str, Any]) -> int | None:
    """Write the AgentLoopExecution first, then the OnChainZKReceipt (both with .objects.create).

    Never raises: the agent must not crash on a database error."""
    try:
        _setup_django()
        from tunisovereign_core.models import AgentLoopExecution, OnChainZKReceipt
        execution = AgentLoopExecution.objects.create(**build_record(state))
    except Exception:  # frontier: database / Django setup
        logger.exception("Could not record the agent execution")
        return None

    receipt_fields = build_receipt(state)
    if receipt_fields:
        try:
            receipt = OnChainZKReceipt.objects.create(agent_execution=execution, **receipt_fields)
            _verify_on_chain(receipt)
        except Exception:  # the execution is already saved: keep it
            logger.exception("Could not record the on-chain receipt")
    return execution.pk