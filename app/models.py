"""The JSON format that free text or speech is converted into."""
from typing import Literal, Optional

from pydantic import BaseModel, Field

Slot = Literal["09-11", "11-13", "14-16", "16-18"]
SLOTS: tuple[str, ...] = ("09-11", "11-13", "14-16", "16-18")

Intent = Literal[
    "provide_details", "confirm", "cancel", "reschedule",
    "not_home", "question", "opt_out", "unclear",
]


class CustomerReply(BaseModel):
    """Structured version of one customer reply."""

    intent: Intent = Field(description="The main thing the customer wants")
    problem: Optional[str] = Field(None, description="What is wrong with the appliance, in the customer's words")
    landmark: Optional[str] = Field(None, description="A place near the customer's address")
    preferred_slot: Optional[Slot] = Field(
        None, description="Only when the customer clearly means exactly one slot, otherwise null")
    possible_slots: list[Slot] = Field(
        default_factory=list, description="Slots that fit a vague time such as 'after lunch'")
    other_day: Optional[str] = Field(None, description="Set when the customer asks for a day other than tomorrow")
    question: Optional[str] = Field(None, description="A question the customer asked us")
    urgent: bool = Field(False, description="True for burning smell, smoke, sparks, fire, electric shock or gas leak")
    language: Literal["en", "hi"] = Field("en", description="hi for Hindi, including Hindi in Latin letters")


class GroundedAnswer(BaseModel):
    """An FAQ answer that may only use the retrieved text."""

    answerable: bool = Field(description="False if the context does not contain the answer")
    answer: str = Field("", description="One or two short sentences, empty when not answerable")
