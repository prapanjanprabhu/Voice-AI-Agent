"""LangGraph wiring.

call graph: one customer, from dialling to a saved decision
day graph:  every booked visit in turn, then the technician schedule
"""
import logging
from datetime import date

from langgraph.graph import END, START, StateGraph
from langgraph.runtime import Runtime

from app.agents.calling import calling_agent
from app.agents.decision import OUTCOMES, build_schedule, decision_agent
from app.agents.detail import detail_agent
from app.agents.faq import faq_agent
from app.agents.handoff import human_handoff
from app.state import CallState, DayState, Services

log = logging.getLogger(__name__)


# --- one call --------------------------------------------------------------
def after_calling(state: CallState) -> str:
    if state.get("outcome"):
        return "decision_agent"
    return "detail_agent" if state.get("choice") else "calling_agent"


def after_detail(state: CallState) -> str:
    if state.get("outcome"):
        return "decision_agent"
    return "faq_agent" if state.get("question") else "detail_agent"


def after_decision(state: CallState) -> str:
    return "human_handoff" if state["decision"]["sent_to_human"] else "save_call"


def save_call(state: CallState, runtime: Runtime[Services]) -> dict:
    """Store the transcript, the extracted JSON and the decision log in MongoDB."""
    services, visit = runtime.context, state["visit"]
    _save_to_mongo(services, visit, state["decision"], state.get("extracted", []))
    return {"transcript": services.phone.turns}


def _save_to_mongo(services: Services, visit: dict, decision: dict, extracted: list, error: str | None = None) -> None:
    services.mongo.save_call(visit, decision["outcome"], services.phone.turns, extracted, error)
    services.mongo.log_decision(
        visit["visit_date"], decision["status"], decision["reason"], agent="decision_agent",
        visit_id=visit["id"], customer_id=visit["customer_id"], outcome=decision["outcome"],
        sent_to_human=decision["sent_to_human"], priority=decision["priority"])


def build_call_graph():
    graph = StateGraph(CallState, context_schema=Services)
    for node in (calling_agent, detail_agent, faq_agent, decision_agent, human_handoff, save_call):
        graph.add_node(node.__name__, node)
    graph.add_edge(START, "calling_agent")
    graph.add_conditional_edges("calling_agent", after_calling, ["calling_agent", "detail_agent", "decision_agent"])
    graph.add_conditional_edges("detail_agent", after_detail, ["detail_agent", "faq_agent", "decision_agent"])
    graph.add_edge("faq_agent", "detail_agent")
    graph.add_conditional_edges("decision_agent", after_decision, ["human_handoff", "save_call"])
    graph.add_edge("human_handoff", "save_call")
    graph.add_edge("save_call", END)
    return graph.compile(name="visit_call")


CALL_GRAPH = build_call_graph()


def run_call(visit_id: int, services: Services, config: dict | None = None) -> dict:
    """Call one customer. Raises if a model or database fails."""
    visit = services.postgres.get_visit(visit_id)
    settings = {"tags": [f"visit-{visit_id}"], "metadata": {"visit_id": visit_id}, "recursion_limit": 60, **(config or {})}
    return CALL_GRAPH.invoke({"visit": visit, "slot": visit["slot"], "original_ok": True},
                             settings, context=services)


def record_failure(visit_id: int, services: Services, error: Exception) -> dict:
    """A crashed call must not lose the customer: hold the slot and tell a human."""
    status, to_human, reason = OUTCOMES["system_error"]
    decision = {"outcome": "system_error", "status": status, "reason": reason,
                "sent_to_human": to_human, "priority": "normal"}
    services.postgres.finish_visit(visit_id, status, "system_error")
    _save_to_mongo(services, services.postgres.get_visit(visit_id), decision, [], error=repr(error))
    return decision


# --- a full day ------------------------------------------------------------
def load_visits(state: DayState, runtime: Runtime[Services]) -> dict:
    day = date.fromisoformat(state["visit_date"])
    return {"pending": [visit["id"] for visit in runtime.context.postgres.visits_on(day, "booked")]}


def call_next_customer(state: DayState, runtime: Runtime[Services]) -> dict:
    services, (visit_id, *rest) = runtime.context, state["pending"]
    services.phone = services.phone_for(visit_id)
    try:
        decision = run_call(visit_id, services)["decision"]
    except Exception as error:   # one failed call must not stop the other customers
        log.exception("Call for visit %s failed", visit_id)
        decision = record_failure(visit_id, services, error)
    return {"pending": rest, "results": [{"visit_id": visit_id, **decision}]}


def more_calls(state: DayState) -> str:
    return "call_next_customer" if state["pending"] else "build_schedule"


def build_day_graph():
    graph = StateGraph(DayState, context_schema=Services)
    for node in (load_visits, call_next_customer, build_schedule):
        graph.add_node(node.__name__, node)
    graph.add_edge(START, "load_visits")
    graph.add_conditional_edges("load_visits", more_calls, ["call_next_customer", "build_schedule"])
    graph.add_conditional_edges("call_next_customer", more_calls, ["call_next_customer", "build_schedule"])
    graph.add_edge("build_schedule", END)
    return graph.compile(name="day_of_calls")


DAY_GRAPH = build_day_graph()


def run_day(visit_date: date, services: Services) -> dict:
    return DAY_GRAPH.invoke({"visit_date": visit_date.isoformat(), "results": []},
                            {"recursion_limit": 100}, context=services)
