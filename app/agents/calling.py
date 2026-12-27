"""Agent 1: dials the customer, plays the 1/2/3 menu and saves every response."""
from langgraph.runtime import Runtime

from app import config, rules
from app.messages import message
from app.state import CallState, Services

KEYS = {"1": "confirm", "2": "cancel", "3": "reschedule"}


def calling_agent(state: CallState, runtime: Runtime[Services]) -> dict:
    """One attempt. The graph runs this node again while no choice or outcome is set."""
    services, visit = runtime.context, state["visit"]
    phone, language = services.phone, visit["language"]

    if visit["do_not_call"]:
        return {"outcome": "opted_out"}

    def save(raw: str | None, response: str) -> None:
        services.postgres.save_response(visit["id"], "menu", raw, response)

    tries = state.get("menu_tries", 0)
    if tries == 0:                                  # not connected yet
        dials = state.get("dials", 0) + 1
        if not phone.dial():
            save(None, "no_answer")
            return {"dials": dials, **({"outcome": "no_answer"} if dials >= config.MAX_DIALS else {})}
        phone.say(message("greeting", language, name=visit["customer_name"],
                          appliance=visit["appliance"], slot=visit["slot"]))

    phone.say(message("menu", language))
    reply = phone.listen()
    tries += 1

    if choice := KEYS.get(reply or ""):
        save(reply, choice)
        phone.say(message(f"choice_{choice}", language))
        update = {"menu_tries": tries, "choice": choice, "original_ok": choice == "confirm"}
        return {**update, "outcome": "cancelled"} if choice == "cancel" else update

    # People also speak at the menu, and these two must never be ignored.
    if reply and rules.is_urgent(reply):
        save(reply, "urgent")
        return {"menu_tries": tries, "outcome": "urgent", "details": {"problem": reply}}
    if reply and rules.is_opt_out(reply):
        save(reply, "opt_out")
        return {"menu_tries": tries, "outcome": "opted_out"}

    save(reply, "wrong_key" if reply else "silent")
    phone.say(message("wrong_key" if reply else "silent", language))
    return {"menu_tries": tries, **({"outcome": "no_choice"} if tries >= config.MAX_MENU_TRIES else {})}
