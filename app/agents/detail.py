"""Agent 2: asks for the problem, landmark and time slot, and stores the answers as JSON."""
from langgraph.runtime import Runtime

from app import config
from app.messages import message
from app.models import SLOTS, CustomerReply
from app.state import CallState, Services


def next_field(state: CallState) -> str | None:
    """The next missing detail. The time comes first when the booked time does not work."""
    details = state.get("details", {})
    order = ("problem", "landmark", "slot") if state["original_ok"] else ("slot", "problem", "landmark")
    return next((name for name in order if not details.get(name)), None)


def free_slot_codes(state: CallState, services: Services) -> list[str]:
    free = {row["slot"] for row in services.postgres.free_slots(state["visit"]["visit_date"])}
    return [slot for slot in SLOTS if slot in free]


def _bookable(state: CallState, services: Services) -> list[str]:
    """Free slots, plus the customer's own slot while it still works for them."""
    free = free_slot_codes(state, services)
    return [slot for slot in SLOTS if slot in free or (state["original_ok"] and slot == state["slot"])]


def _ask(field: str, state: CallState, services: Services) -> None:
    visit, language = state["visit"], state["visit"]["language"]
    if field != "slot":
        text = message(f"ask_{field}", language, appliance=visit["appliance"])
    elif state.get("options"):
        text = message("ask_slot_choose", language, options=state["options"])
    elif state["original_ok"]:
        text = message("ask_slot_booked", language, slot=state["slot"])
    else:
        text = message("ask_slot_new", language, options=free_slot_codes(state, services))
    services.phone.say(text)


def detail_agent(state: CallState, runtime: Runtime[Services]) -> dict:
    """Ask one question and process one reply. The graph loops until an outcome is set."""
    services, visit = runtime.context, state["visit"]
    field = next_field(state)
    if field is None:
        return {"outcome": "confirmed" if state["slot"] == visit["slot"] else "rescheduled"}

    asks = dict(state.get("asks", {}))
    if asks.get(field, 0) >= config.MAX_ASKS_PER_FIELD:
        # Two tries are enough. A human takes over instead of a guess.
        no_time = field == "slot" and not state["original_ok"]
        note = state.get("note") if field == "slot" else None
        return {"outcome": "needs_new_time" if no_time else "unclear",
                "note": note or f"gave no clear answer about the {field}"}
    if field == "slot" and not state["original_ok"] and not free_slot_codes(state, services):
        return {"outcome": "needs_new_time", "note": "needs another time but tomorrow is full"}

    _ask(field, state, services)
    asks[field] = asks.get(field, 0) + 1
    text = services.phone.listen()
    if text is None:
        return {"asks": asks}

    reply: CustomerReply = services.extractor.invoke(
        {"asked": field, "booked_slot": state["slot"], "reply": text})
    # An urgent reply is stored as urgent even when its main intent is something else.
    services.postgres.save_response(visit["id"], "details", text, "urgent" if reply.urgent else reply.intent)
    update = {"asks": asks, "extracted": [{"asked": field, "reply": text, **reply.model_dump()}]}
    return {**update, **_apply(reply, text, field, state, services, asks)}


def _apply(reply: CustomerReply, text: str, field: str, state: CallState, services: Services, asks: dict) -> dict:
    """Turn one structured reply into state changes. The most serious meaning wins."""
    details = {**state.get("details", {})}
    for name in ("problem", "landmark"):
        if value := getattr(reply, name):
            details[name] = value

    if reply.urgent:
        return {"outcome": "urgent", "details": details}
    if reply.intent == "opt_out":
        return {"outcome": "opted_out", "details": details}
    if reply.intent == "cancel":
        services.phone.say(message("choice_cancel", state["visit"]["language"]))
        return {"outcome": "cancelled", "details": details}
    if reply.other_day:
        return {"outcome": "needs_new_time", "details": details, "original_ok": False,
                "note": f"asked for another day ({reply.other_day})"}

    update: dict = {"details": details}
    asked_before = state.get("questions_asked", 0)
    if reply.question and asked_before < config.MAX_QUESTIONS:
        update |= {"question": reply.question, "questions_asked": asked_before + 1}
        if not getattr(reply, "preferred_slot" if field == "slot" else field):
            update["asks"] = {**asks, field: asks[field] - 1}   # asking us something is not a failed answer

    return {**update, **_apply_time(reply, text, field, state, services, details)}


def _apply_time(reply: CustomerReply, text: str, field: str, state: CallState, services: Services,
                details: dict) -> dict:
    """Handle everything about the visit time. Changes `details` when a slot is agreed."""
    phone, language = services.phone, state["visit"]["language"]
    update: dict = {}
    if reply.intent == "not_home" and state["original_ok"]:
        # The customer changed their mind after pressing 1.
        details.pop("slot", None)
        update = {"original_ok": False, "note": "will not be home at the booked time and gave no new time"}
        phone.say(message("not_home", language, slot=state["slot"]))
    elif reply.intent == "reschedule" and not (reply.preferred_slot or reply.possible_slots):
        # Wanting another time is not a clear no, so the booked slot is kept while we offer others.
        details.pop("slot", None)
        update = {"options": state.get("options") or _bookable(state, services),
                  "note": state.get("note") or "asked about another time but did not choose one"}

    wanted = reply.preferred_slot
    if wanted is None and field == "slot" and reply.intent == "confirm":
        # "Yes" accepts the only time on offer. It does not choose between several.
        offered = state.get("options") or ([state["slot"]] if state["original_ok"] else [])
        wanted = offered[0] if len(offered) == 1 else None

    if wanted == state["slot"]:
        details["slot"] = wanted
    elif wanted:
        # The database reserves the slot now, so what we tell the customer is true.
        if services.postgres.move_visit(state["visit"]["id"], wanted):
            phone.say(message("slot_moved", language, slot=wanted))
            details["slot"] = wanted
            update |= {"slot": wanted, "options": []}
        else:
            phone.say(message("slot_full", language, slot=wanted))
            update |= {"options": _bookable(state, services),
                       "note": f"asked for {wanted}, which is full"}
    elif reply.possible_slots:
        bookable = _bookable(state, services)
        options = [slot for slot in reply.possible_slots if slot in bookable]
        update |= {"options": options or bookable, "note": f"gave only a vague time: “{text}”"}
    return update
