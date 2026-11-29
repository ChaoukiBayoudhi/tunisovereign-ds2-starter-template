from agent.mcp_client import match_via_mcp
"""Graphe LangGraph Track 6 : audit -> comparaison -> question -> pause mentor -> décision."""
from langgraph.checkpoint.memory import MemorySaver
from langgraph.graph import END, START, StateGraph
from langgraph.types import interrupt

from agent.fixtures import HOLDER_DID, JOB
from agent.state import AgentState, decide, pass_rate


def initial_state(assessment: dict) -> AgentState:
    """Entrée du graphe : le résultat d'évaluation (M2) + l'offre + le titulaire."""
    return {
        **assessment,
        "required_skills": JOB["required_skills"],
        "holder_did": HOLDER_DID,
        "review": None,
        "credential_id": None,
        "trace": [],
    }


def audit(state: AgentState) -> dict:
    line = (
        f"audit: {state['assessment_id']} -> tests {state['tests_passed']}/{state['tests_total']} "
        f"({pass_rate(state):.0%}), constats graves: {state.get('high_severity_count', 0)}"
    )
    return {"trace": [line]}


def compare(state: AgentState) -> dict:
    job, gap = match_via_mcp(state["job_id"], state.get("skills_with_evidence", []))
    return {
        "required_skills": job["required_skills"],
        "gap_report": gap,
        "trace": [
            f"mcp resource skills://job/{state['job_id']} -> exigences {job['required_skills']}",
            f"mcp tool match_evidence -> couvertes={gap['covered']} manquantes={gap['missing']}",
        ],
    }


def ask_question(state: AgentState) -> dict:
    question = "Pourquoi as-tu utilisé LEFT JOIN dans cette requête ?"
    return {"oral_question": question, "trace": [f"question d'oral: {question}"]}


def await_review(state: AgentState) -> dict:
    """Pause : le graphe s'arrête ici jusqu'à ce que la revue du mentor arrive."""
    review = interrupt({"submission_id": state["submission_id"], "question": state["oral_question"]})
    return {"review": review, "trace": [f"revue reçue: {review}"]}


def decide_node(state: AgentState) -> dict:
    decision, reason = decide(state)
    return {"decision": decision, "decision_reason": reason, "trace": [f"décision: {decision} ({reason})"]}


def issue(state: AgentState) -> dict:
    # Émission SIMULÉE : sera remplacée par W3CVerifiableCredentialMinterSkill (service de M4).
    return {"credential_id": "VC-001", "trace": ["émission simulée: VC-001 pour sql"]}


def request_evidence(state: AgentState) -> dict:
    decision, reason = decide(state)
    return {
        "decision": decision,
        "decision_reason": reason,
        "credential_id": None,
        "trace": [f"nouvelle demande de preuves: {reason}"],
    }


def route_after_compare(state: AgentState) -> str:
    # Seuil ou sécurité en échec : inutile de solliciter le mentor.
    return "request_evidence" if decide(state)[0] == "request_more_evidence" else "ask_question"


def route_after_decision(state: AgentState) -> str:
    return {"issue": "issue", "waiting_review": "await_review"}.get(state["decision"], "request_evidence")


def build_graph(checkpointer=None):
    g = StateGraph(AgentState)
    g.add_node("audit", audit)
    g.add_node("compare", compare)
    g.add_node("ask_question", ask_question)
    g.add_node("await_review", await_review)
    g.add_node("decide_node", decide_node)
    g.add_node("issue", issue)
    g.add_node("request_evidence", request_evidence)

    g.add_edge(START, "audit")
    g.add_edge("audit", "compare")
    g.add_conditional_edges("compare", route_after_compare, ["ask_question", "request_evidence"])
    g.add_edge("ask_question", "await_review")
    g.add_edge("await_review", "decide_node")
    g.add_conditional_edges("decide_node", route_after_decision, ["issue", "await_review", "request_evidence"])
    g.add_edge("issue", END)
    g.add_edge("request_evidence", END)
    return g.compile(checkpointer=checkpointer or MemorySaver())