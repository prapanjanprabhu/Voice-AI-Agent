"""Rules, safety guards, RAG and the fine-tuning samples."""
import json

import pytest
from langchain_core.runnables import RunnableLambda

from app import config, rules
from app.llm import build_extractor
from app.models import CustomerReply, GroundedAnswer
from app.rag import FaqAnswerer


@pytest.mark.parametrize("text, slot, possible", [
    ("9 to 11", "09-11", []), ("Come at 4 pm", "16-18", []), ("2-4", "14-16", []), ("चार बजे", "16-18", []),
    ("gyarah baje", "11-13", []), ("शाम को आइए", "16-18", []), ("around 12 pm", "11-13", []),
    ("Come sometime after lunch, maybe", None, ["14-16", "16-18"]), ("morning", None, ["09-11", "11-13"]),
    ("before 11 am", None, ["11-13"]), ("gate 2, B block", None, []), ("9 pm", None, []), ("रात 9 बजे", None, []), ("9 to 11 am", "09-11", []), ("5 am", None, []),
])
def test_find_slots(text, slot, possible):
    assert rules.find_slots(text) == (slot, possible)


@pytest.mark.parametrize("text, urgent", [
    ("There is a burning smell", True), ("smoke is coming", True), ("जलने की बदबू", True), ("jalne ki smell", True),
    ("fridge se current lag raha hai", True), ("Near the fire station", False), ("Not cooling", False)])
def test_urgent(text, urgent):
    assert rules.is_urgent(text) is urgent


@pytest.mark.parametrize("text, opt_out", [
    ("Do not call me again", True), ("Don’t call me", True), ("stop calling", True), ("call mat karo", True),
    ("Please don't call before 10", False), ("Call me when you arrive", False)])
def test_opt_out(text, opt_out):
    assert rules.is_opt_out(text) is opt_out


def test_one_reply_can_fill_every_field():
    reply = rules.extract({"asked": "problem", "booked_slot": "09-11",
                           "reply": "Fridge is not cooling, near SBI bank, come at 4 pm"})
    assert (reply.problem, reply.landmark, reply.preferred_slot) == ("Fridge is not cooling", "near SBI bank", "16-18")


def test_guards_overrule_a_model_that_misses_danger_and_opt_out():
    careless = build_extractor(RunnableLambda(lambda _: CustomerReply(intent="provide_details")))
    result = careless.invoke({"asked": "problem", "booked_slot": "09-11", "reply": "Burning smell! Do not call me again"})
    assert result.urgent and result.intent == "opt_out"


@pytest.mark.parametrize("question, expected", [
    ("Is there a warranty?", "30-day"), ("Can I pay by UPI?", "UPI"), ("How long will the visit take?", "45 to 90"),
    ("Do I have to be home?", "adult"), ("Does he have an id card?", "photo ID"),
    ("What is the visit charge?", "₹299"), ("How much does an AC gas refill cost?", "₹2500")])
def test_faq_answers_from_the_documents(faq, question, expected):
    assert expected in faq.answer(question)


def test_faq_answers_in_hindi(faq):
    assert "वारंटी" in faq.answer("क्या मरम्मत पर वारंटी है?", "hi")


@pytest.mark.parametrize("question", [
    "How much will the repair cost?", "मरम्मत का कितना खर्च आएगा?", "kitna kharcha aayega?",
    "Who is the owner of your company?", "Do you sell new phones?", "What is the weather tomorrow?",
    "Which technician is coming?", "Can the technician bring a ladder?", "Can I get a discount?"])
def test_faq_admits_when_it_does_not_know(faq, question):
    assert faq.answer(question) is None


def test_model_can_reject_weak_context(faq):
    answerer = FaqAnswerer.__new__(FaqAnswerer)
    answerer.store = faq.store
    answerer.answerer = RunnableLambda(lambda _: GroundedAnswer(answerable=False, answer="a guess"))
    assert answerer.answer("Is there a warranty?") is None


def test_finetune_samples_match_the_json_format():
    lines = (config.DATA_DIR / "finetune_samples.jsonl").read_text(encoding="utf-8").splitlines()
    assert len(lines) == 10
    for line in lines:
        roles = [message["role"] for message in json.loads(line)["messages"]]
        assert roles == ["system", "user", "assistant"]
        target = json.loads(json.loads(line)["messages"][-1]["content"])
        assert CustomerReply.model_validate(target, strict=True).model_dump() == target
