"""Data shared by the nodes of the graphs."""
import operator
from dataclasses import dataclass
from typing import Annotated, Any, Callable, TypedDict

from langchain_core.runnables import Runnable

from app.db.mongo import Mongo
from app.db.postgres import Postgres
from app.phone import Phone


@dataclass
class Services:
    """Connections passed to every node. They are not part of the state."""
    postgres: Postgres
    mongo: Mongo
    extractor: Runnable
    faq: Any                                   # app.rag.FaqAnswerer or a test double
    phone: Phone | None = None                 # the line for the current call
    phone_for: Callable[[int], Phone] | None = None   # visit id -> phone, used for a full day


class CallState(TypedDict, total=False):
    """State of one customer call."""
    visit: dict                 # booking as it was before the call
    dials: int                  # how often we dialled
    menu_tries: int             # how often the menu was played
    choice: str                 # confirm | cancel | reschedule
    outcome: str                # set when the conversation is over; see OUTCOMES in decision.py
    slot: str                   # slot the visit currently holds
    original_ok: bool           # False once the customer rejects the booked time
    details: dict               # problem, landmark, slot agreed so far
    asks: dict                  # question name -> times asked
    options: list[str]          # slots to offer after a vague answer
    note: str                   # why details are unclear, used in the reason
    question: str | None        # customer question waiting for the FAQ
    questions_asked: int
    open_questions: list[str]   # questions the FAQ could not answer
    extracted: Annotated[list[dict], operator.add]
    decision: dict
    transcript: list[dict]


class DayState(TypedDict, total=False):
    """State of one full day of calls."""
    visit_date: str
    pending: list[int]
    results: Annotated[list[dict], operator.add]
    schedule: list[dict]
