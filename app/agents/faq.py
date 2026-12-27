"""Answers a customer question from the FAQ, then returns to the detail agent."""
from langgraph.runtime import Runtime

from app.messages import message
from app.state import CallState, Services


def faq_agent(state: CallState, runtime: Runtime[Services]) -> dict:
    services, language, question = runtime.context, state["visit"]["language"], state["question"]
    answer = services.faq.answer(question, language)
    services.phone.say(answer or message("faq_unknown", language))
    if answer:
        return {"question": None}
    return {"question": None, "open_questions": [*state.get("open_questions", []), question]}
