"""Agent 3: decides what happens to each visit and builds the technician schedule.

These are plain rules, not model calls: the same input always gives the same
schedule, and each one-line reason states the rule that was used.
"""
from datetime import date

from langgraph.runtime import Runtime

from app.messages import message
from app.state import CallState, DayState, Services

# outcome -> (visit status, send to a human?, reason)
#   confirmed = technician goes, held = slot kept until a human decides, released = slot is free
OUTCOMES = {
    "confirmed":      ("confirmed", False, "Customer confirmed {slot}."),
    "rescheduled":    ("confirmed", False, "Customer moved from {old_slot} to {slot}, which was free."),
    "cancelled":      ("released", False, "Customer cancelled, so {slot} is free for the waiting list."),
    "needs_new_time": ("released", True, "Slot {slot} is freed: customer {note}; a human must agree a new time."),
    "no_answer":      ("held", True, "No answer after {dials} calls; a human must check before a technician travels."),
    "no_choice":      ("held", True, "No valid key after {menu_tries} tries; a human must ask what the customer wants."),
    "unclear":        ("held", True, "Customer {note}; a human must confirm before a technician travels."),
    "urgent":         ("held", True, "Safety risk reported (“{problem}”); a human must act now."),
    "opted_out":      ("held", True, "Customer asked not to be called; a human must decide without phoning them."),
    "system_error":   ("held", True, "The call failed for a technical reason; a human must contact the customer."),
}


def decide(state: CallState) -> dict:
    """Pure function: call result in, decision out."""
    outcome = state["outcome"]
    status, to_human, reason = OUTCOMES[outcome]
    reason = reason.format(
        slot=state["slot"], old_slot=state["visit"]["slot"], note=state.get("note", ""),
        dials=state.get("dials", 0), menu_tries=state.get("menu_tries", 0),
        problem=state.get("details", {}).get("problem", ""))
    if questions := state.get("open_questions"):
        to_human = True
        reason += f" A human must answer: “{'”, “'.join(questions)}”"
    return {"outcome": outcome, "status": status, "sent_to_human": to_human,
            "priority": "urgent" if outcome == "urgent" else "normal", "reason": reason}


def decision_agent(state: CallState, runtime: Runtime[Services]) -> dict:
    """Decide one visit right after its call, so a freed slot is available at once."""
    services, visit = runtime.context, state["visit"]
    decision = decide(state)
    details = state.get("details", {})
    services.postgres.finish_visit(visit["id"], decision["status"], decision["outcome"],
                                   details.get("problem"), details.get("landmark"))
    if decision["outcome"] == "opted_out":
        services.postgres.set_do_not_call(visit["customer_id"])
    if decision["status"] == "confirmed":
        services.phone.say(message("bye_scheduled", visit["language"], slot=state["slot"]))
    return {"decision": decision}


def fill_free_slots(free: list[dict], waiting: list[dict]) -> tuple[list[dict], list[dict]]:
    """Give each waiting customer, longest wait first, a free slot when they are home.

    Returns (assignments, customers who are still waiting).
    """
    free, assigned, unplaced = list(free), [], []
    for customer in waiting:
        match = next((row for row in free if row["slot"] in customer["available_slots"]), None)
        if match is None:
            unplaced.append(customer)
            continue
        free.remove(match)
        assigned.append({**match, "customer": customer})
    return assigned, unplaced


def build_schedule(state: DayState, runtime: Runtime[Services]) -> dict:
    """Fill free slots from the waiting list and save tomorrow's schedule."""
    postgres, mongo = runtime.context.postgres, runtime.context.mongo
    day = date.fromisoformat(state["visit_date"])
    reasons = {result["visit_id"]: result["reason"] for result in state["results"]}
    freed_by = {(visit["technician_id"], visit["slot"]): visit["customer_name"]
                for visit in postgres.visits_on(day, "released")}

    rows = [{"slot": visit["slot"], "technician_id": visit["technician_id"], "visit_id": visit["id"],
             "waiting_id": None, "status": visit["status"], "reason": reasons[visit["id"]]}
            for visit in postgres.visits_on(day) if visit["status"] in ("confirmed", "held")]

    assigned, unplaced = fill_free_slots(postgres.free_slots(day), postgres.waiting_customers())
    logs = []
    for item in assigned:
        customer = item["customer"]
        freed = freed_by.get((item["technician_id"], item["slot"]))
        source = f"Slot freed by {freed}" if freed else "Slot was open"
        reason = f"{source}; {customer['customer_name']} has waited longest among those home at {item['slot']}."
        rows.append({"slot": item["slot"], "technician_id": item["technician_id"], "visit_id": None,
                     "waiting_id": customer["id"], "status": "from_waiting_list", "reason": reason})
        logs.append(("filled_from_waiting_list", customer, reason))
    for customer in unplaced:
        logs.append(("still_waiting", customer,
                     f"No free slot when {customer['customer_name']} is home "
                     f"({', '.join(customer['available_slots'])})."))

    postgres.save_schedule(day, rows)
    for decision, customer, reason in logs:
        mongo.log_decision(day, decision, reason, agent="decision_agent",
                           waiting_id=customer["id"], customer_id=customer["customer_id"])
    return {"schedule": rows}
