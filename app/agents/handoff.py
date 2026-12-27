"""Human handoff: tells the customer what happens next. save_call puts the case in the human queue."""
from langgraph.runtime import Runtime

from app.messages import message
from app.state import CallState, Services

NOBODY_ON_THE_LINE = {"no_answer"}


def human_handoff(state: CallState, runtime: Runtime[Services]) -> dict:
    visit, decision = state["visit"], state["decision"]
    outcome = decision["outcome"]
    # A confirmed customer with an open question already heard what happens next,
    # and an opted-out customer who was never dialled is not on the line.
    if outcome in NOBODY_ON_THE_LINE or decision["status"] == "confirmed" or visit["do_not_call"]:
        return {}
    key = {"urgent": "handoff_urgent", "opted_out": "opted_out"}.get(outcome, "handoff")
    runtime.context.phone.say(message(key, visit["language"]))
    return {}
