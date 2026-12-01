"""Five-node LangGraph workflow for the TuniSovereign agent."""

import os
import sys
from typing import Any, Dict, List, Literal, TypedDict

from langgraph.graph import END, START, StateGraph

REPOSITORY_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if REPOSITORY_ROOT not in sys.path:
    sys.path.insert(0, REPOSITORY_ROOT)

from agent.skills.tunisovereign_skills import (
    DarjaDialectParserSkill,
    TelemetryAnomalySkill,
    ZKContractSettlementSkill,
)
from agent.llm_client import refine_intent_with_llm
from contracts.web3_zk_client import anchor_commitment_on_anvil
from mcp_server.mcp_client import call_mcp_tool


class SovereignAgentState(TypedDict, total=False):
    """Shared state passed between the five LangGraph nodes."""

    thread_id: str
    node_code: str
    darja_input: str
    moisture_pct: float
    temp_c: float
    flow_l_min: float
    parsed_intent: Dict[str, Any]
    anomaly_report: Dict[str, Any]
    mcp_allocation: Dict[str, Any]
    policy_report: Dict[str, Any]
    zk_receipt: Dict[str, Any]
    skills_trace: List[str]
    final_explanation: str
    policy_correction_count: int
    policy_correction_applied: bool
    policy_recalculation_pending: bool


def parse_darja_request(state: SovereignAgentState) -> Dict[str, Any]:
    """Node 1: convert the Darja request into a structured intent.

    The rule-based skill always runs. If an LLM (Groq / Ollama) is configured
    it refines the result; if it fails, the rule-based result is kept.
    """
    skill = DarjaDialectParserSkill()
    baseline = skill.execute(state["darja_input"])
    intent = refine_intent_with_llm(state["darja_input"], baseline)
    trace = [skill.skill_name]
    if intent.get("parser"):
        trace.append(f"LLM::{intent['parser']}")
    return {
        "parsed_intent": intent,
        "skills_trace": state.get("skills_trace", []) + trace,
    }


def detect_telemetry_anomaly(state: SovereignAgentState) -> Dict[str, Any]:
    """Node 2: classify the incoming sensor telemetry."""
    skill = TelemetryAnomalySkill()
    report = skill.execute(
        state["moisture_pct"], state["temp_c"], state["flow_l_min"]
    )
    return {
        "anomaly_report": report,
        "skills_trace": state.get("skills_trace", []) + [skill.skill_name],
    }


def calculate_mcp_allocation(state: SovereignAgentState) -> Dict[str, Any]:
    """Node 3: call the allocation tool through the MCP protocol."""
    intent = state["parsed_intent"]
    allocation = call_mcp_tool(
        "calculate_sovereign_quota_allocation",
        {
            "governorate": intent["governorate"],
            "current_metric_value": state["moisture_pct"],
            "ambient_temp_c": state["temp_c"],
            "requested_units": intent["requested_units"],
        },
    )
    return {
        "mcp_allocation": allocation,
        "skills_trace": state.get("skills_trace", [])
        + ["MCP::calculate_sovereign_quota_allocation"],
    }


def policy_self_correction_gate(state: SovereignAgentState) -> Dict[str, Any]:
    """Node 4: call the MCP policy tool and permit one correction cycle."""
    allocation = state["mcp_allocation"]
    report = call_mcp_tool(
        "validate_sovereign_quota_compliance",
        {
            "governorate": allocation["governorate"],
            "approved_units": allocation["recommended_units"],
        },
    )
    attempts = state.get("policy_correction_count", 0)
    updates: Dict[str, Any] = {
        "policy_report": report,
        "policy_recalculation_pending": False,
        "skills_trace": state.get("skills_trace", [])
        + ["MCP::validate_sovereign_quota_compliance"],
    }

    if not report["is_compliant"] and attempts < 1:
        # Correct the requested amount, then return to the MCP allocation node.
        intent = dict(state["parsed_intent"])
        intent["requested_units"] = report["max_daily_quota"]
        updates.update(
            {
                "parsed_intent": intent,
                "policy_correction_count": attempts + 1,
                "policy_correction_applied": True,
                "policy_recalculation_pending": True,
            }
        )
    return updates


def route_after_policy_gate(
    state: SovereignAgentState,
) -> Literal["recalculate", "settle", "reject"]:
    """Choose settlement, one recalculation, or rejection."""
    if state["policy_report"]["is_compliant"]:
        return "settle"
    if state.get("policy_recalculation_pending", False):
        return "recalculate"
    return "reject"


def settle_with_zk_commitment(state: SovereignAgentState) -> Dict[str, Any]:
    """Node 5: create the ZK receipt and pass it to the Web3.py client."""
    allocation = state["mcp_allocation"]
    intent = state["parsed_intent"]
    approved_units = allocation["recommended_units"]
    max_quota = allocation["max_daily_quota"]

    skill = ZKContractSettlementSkill()
    skill_receipt = skill.execute(
        node_code=state["node_code"],
        governorate=intent["governorate"],
        approved_units=approved_units,
        max_quota=max_quota,
        thread_id=state["thread_id"],
    )
    web3_receipt = anchor_commitment_on_anvil(
        node_code=state["node_code"],
        governorate=intent["governorate"],
        agent_thread_id=state["thread_id"],
        approved_units=approved_units,
        max_quota=max_quota,
    )
    receipt = {
        **skill_receipt,
        **web3_receipt,
        "skill": skill.skill_name,
    }
    explanation = (
        f"[TuniSovereign-AI Agent | Thread {state['thread_id']}] "
        f"Parsed request for {intent['governorate']} (Node {state['node_code']}). "
        f"Anomaly status: {state['anomaly_report']['severity']} "
        f"(confidence={state['anomaly_report']['anomaly_confidence']}). "
        f"MCP recommended {approved_units} units "
        f"(maximum quota: {max_quota}). "
        f"Policy status: {state['policy_report']['status']}. "
        f"ZK commitment: {receipt['zk_commitment_hash'][:18]}... "
        f"Transaction reference: {receipt['tx_hash'][:18]}... "
        f"Network: {receipt['network']}."
    )
    return {
        "zk_receipt": receipt,
        "final_explanation": explanation,
        "skills_trace": state.get("skills_trace", [])
        + [skill.skill_name, "Web3.py::anchor_commitment_on_anvil"],
    }


def reject_non_compliant_allocation(state: SovereignAgentState) -> Dict[str, Any]:
    """Stop settlement if the allocation remains non-compliant after correction."""
    report = state["policy_report"]
    return {
        "final_explanation": (
            "Settlement rejected: allocation remains non-compliant after "
            f"{state.get('policy_correction_count', 0)} correction attempt(s). "
            f"Policy status: {report['status']}."
        ),
        "zk_receipt": {},
        "skills_trace": state.get("skills_trace", []) + ["PolicyGate::REJECT"],
    }


def build_sovereign_agent(checkpointer=None):
    """Build and compile the five-node cyclic LangGraph state machine.

    When a checkpointer is given (MemorySaver or PostgresSaver), LangGraph saves
    the state after every node, so each run can be inspected and resumed.
    """
    graph = StateGraph(SovereignAgentState)
    graph.add_node("darja_intake", parse_darja_request)
    graph.add_node("telemetry_anomaly", detect_telemetry_anomaly)
    graph.add_node("mcp_allocation", calculate_mcp_allocation)
    graph.add_node("policy_gate", policy_self_correction_gate)
    graph.add_node("zk_settlement", settle_with_zk_commitment)
    graph.add_node("policy_rejection", reject_non_compliant_allocation)

    graph.add_edge(START, "darja_intake")
    graph.add_edge("darja_intake", "telemetry_anomaly")
    graph.add_edge("telemetry_anomaly", "mcp_allocation")
    graph.add_edge("mcp_allocation", "policy_gate")
    graph.add_conditional_edges(
        "policy_gate",
        route_after_policy_gate,
        {
            "recalculate": "mcp_allocation",
            "settle": "zk_settlement",
            "reject": "policy_rejection",
        },
    )
    graph.add_edge("zk_settlement", END)
    graph.add_edge("policy_rejection", END)
    return graph.compile(checkpointer=checkpointer)


# Compile once and reuse the graph for every invocation.
sovereign_agent = build_sovereign_agent()


def run_sovereign_agent_loop(
    initial_state: SovereignAgentState,
    checkpointer=None,
) -> SovereignAgentState:
    """Run the LangGraph workflow with a fresh trace and correction count.

    Without a checkpointer (default, used by the unit tests) nothing is saved.
    With a checkpointer, the state is saved under the run's thread_id.
    """
    state = dict(initial_state)
    state["skills_trace"] = []
    state["policy_correction_count"] = 0
    state["policy_correction_applied"] = False
    state["policy_recalculation_pending"] = False
    if checkpointer is None:
        return sovereign_agent.invoke(state)
    agent = build_sovereign_agent(checkpointer)
    config = {"configurable": {"thread_id": state["thread_id"]}}
    return agent.invoke(state, config=config)


def get_postgres_uri() -> str:
    """Build the PostgreSQL connection string from the .env variables."""
    user = os.getenv("POSTGRES_USER", "postgres")
    password = os.getenv("POSTGRES_PASSWORD", "postgres")
    host = os.getenv("POSTGRES_HOST", "localhost")
    port = os.getenv("POSTGRES_PORT", "5433")
    database = os.getenv("POSTGRES_DB", "tunisovereign_db")
    return f"postgresql://{user}:{password}@{host}:{port}/{database}"


def run_sovereign_agent_loop_postgres(
    initial_state: SovereignAgentState,
) -> SovereignAgentState:
    """Run the workflow and persist every step in PostgreSQL."""
    from langgraph.checkpoint.postgres import PostgresSaver

    with PostgresSaver.from_conn_string(get_postgres_uri()) as saver:
        saver.setup()  # creates the checkpoint tables the first time
        return run_sovereign_agent_loop(initial_state, checkpointer=saver)


if __name__ == "__main__":
    sample_state: SovereignAgentState = {
        "thread_id": "ds2-kasserine-2026-001",
        "node_code": "KAS-SBEITLA-PLOT-04",
        "darja_input": (
            "Ya khouya fi Kasserine el sonda habtet 28% "
            "wel skhana 37 darja, lazmenna maa urgent!"
        ),
        "moisture_pct": 28.4,
        "temp_c": 37.2,
        "flow_l_min": 182.0,
    }
    if os.getenv("CHECKPOINT_BACKEND", "").lower() == "postgres":
        result = run_sovereign_agent_loop_postgres(sample_state)
        print("State saved in PostgreSQL under thread:", sample_state["thread_id"])
    else:
        result = run_sovereign_agent_loop(sample_state)
    print(result["final_explanation"])
    print("Trace:", " -> ".join(result["skills_trace"]))
