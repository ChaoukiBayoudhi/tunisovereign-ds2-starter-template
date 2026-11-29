"""run_agent writes an AgentLoopExecution (LLM, scan, ZK and blockchain are simulated)."""
import pytest
from langgraph.checkpoint.memory import MemorySaver

from agent import graph as graph_module
from tunisovereign_core.models import AgentLoopExecution


@pytest.fixture(autouse=True)
def simulate(monkeypatch):
    saver = MemorySaver()   # one shared saver, so that a paused thread can be resumed
    monkeypatch.setattr(graph_module, "_open_checkpointer", lambda stack: saver)
    monkeypatch.setattr(graph_module, "react_plan", lambda gtin, from_gov, qty: {
        "gtin": gtin, "from_gov": from_gov, "to_gov": "Tataouine", "qty": qty,
        "rationale": "fake", "source": "llm", "tools_used": ["query_national_stock"]})
    monkeypatch.setattr(graph_module, "verify_scan", lambda anomaly: {})
    monkeypatch.setattr(graph_module, "make_commitment", lambda state: {
        "ok": True, "commitment": "0x" + "ab" * 32, "salt": "cd" * 32,
        "public_inputs": {"units": state["plan"]["approved"], "max_units": 9000}})
    monkeypatch.setattr(graph_module, "anchor_on_chain", lambda *args: {
        "ok": True, "tx_hash": "0x" + "12" * 32, "block": 7,
        "network": "anvil-31337", "contract": "0xabc"})


def test_run_agent_creates_an_agent_loop_execution(db):
    result = graph_module.run_agent("ANOMALY", {"thread_id": "t-db-1", "qty": 9000})

    assert result["status"] == "ANCHORED"
    assert result["thread_id"] == "t-db-1"
    assert result["final_explanation"]
    names = [step["name"] for step in result["skills_trace"]]
    assert names[0] == "intake" and "replan" in names

    execution = AgentLoopExecution.objects.get(thread_id="t-db-1")
    assert execution.trigger_source == "ANOMALY"
    assert execution.confidence_score == 0.8           # LLM plan, one replan
    assert execution.skills_executed[0]["name"] == "intake"
    assert "Anchored" in execution.final_recommendation


def test_critical_run_is_saved_only_after_the_auditor_resumes_it(db):
    paused = graph_module.run_agent(
        "ANOMALY", {"thread_id": "t-db-2", "qty": 3000, "severity": "CRITICAL"})
    assert paused["status"] == "PAUSED"
    assert paused["tx_hash"] is None
    assert not AgentLoopExecution.objects.filter(thread_id="t-db-2").exists()

    done = graph_module.resume_agent("t-db-2", approved=True)
    assert done["status"] == "ANCHORED"
    assert AgentLoopExecution.objects.filter(thread_id="t-db-2").count() == 1


def test_refused_critical_run_is_saved_as_escalated(db):
    graph_module.run_agent("ANOMALY", {"thread_id": "t-db-3", "qty": 3000, "severity": "CRITICAL"})
    done = graph_module.resume_agent("t-db-3", approved=False)
    assert done["status"] == "ESCALATED"
    assert "Auditor refused the transfer" in done["errors"]
    assert AgentLoopExecution.objects.get(thread_id="t-db-3").confidence_score == 0.0