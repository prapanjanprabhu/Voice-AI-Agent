"""The 8 test cases from the assignment, plus close variants."""
import pytest
from langchain_core.runnables import RunnableLambda

from app import rules
from app.graph import run_call
from app.llm import build_extractor
from app.mock_data import SCRIPTS
from app.phone import ScriptedPhone


def said(state):
    return " ".join(turn["text"] for turn in state["transcript"] if turn["speaker"] == "agent")


def responses(services, visit_id):
    return [row["response"] for row in services.postgres.conn.execute(
        "SELECT response FROM call_responses WHERE visit_id = %s ORDER BY id", (visit_id,))]


def check(state, status, human, priority="normal"):
    decision = state["decision"]
    assert (decision["status"], decision["sent_to_human"], decision["priority"]) == (status, human, priority)


def test_case_1_wrong_key_then_valid_key(call, services):
    state = call(1, SCRIPTS[1])
    check(state, "confirmed", False)
    assert "not one of the options" in said(state)
    assert responses(services, 1)[:2] == ["wrong_key", "confirm"]


def test_case_1_only_wrong_keys_goes_to_human(call, services):
    check(call(1, ["7", "7", "9"]), "held", True)
    assert responses(services, 1) == ["wrong_key"] * 3


def test_case_2_no_answer_is_saved_and_held(call, services):
    check(call(2, SCRIPTS[2]), "held", True)
    assert responses(services, 2) == ["no_answer", "no_answer"]


def test_case_3_not_home_frees_the_slot(call, services):
    check(call(3, SCRIPTS[3]), "released", True)
    assert {"technician_id": 2, "slot": "11-13"} in services.postgres.free_slots(services.postgres.get_visit(3)["visit_date"])


def test_case_3_not_home_but_gives_a_new_time(call, services):
    state = call(3, ["1", "Actually, I will not be home", "4 pm", "Not heating", "Near the lake"])
    check(state, "confirmed", False)
    assert services.postgres.get_visit(3)["slot"] == "16-18"


def test_case_4_vague_time_is_not_guessed(call, services):
    state = call(4, SCRIPTS[4])
    check(state, "held", True)
    assert "Please choose one: 2 to 4 pm, 4 to 6 pm" in said(state)
    assert services.postgres.get_visit(4)["slot"] == "09-11"


@pytest.mark.parametrize("keeps_possible_slots", [True, False])
def test_case_4_model_that_calls_a_vague_time_a_reschedule(call, services, keeps_possible_slots):
    """Gemini sometimes labels vague replies "reschedule". The booked slot must still be held."""
    def like_gemini(inputs):
        reply = rules.extract(inputs)
        if inputs["asked"] != "slot":
            return reply
        slots = reply.possible_slots if keeps_possible_slots else []
        return reply.model_copy(update={"intent": "reschedule", "possible_slots": slots})

    services.extractor = build_extractor(RunnableLambda(like_gemini))
    check(call(4, SCRIPTS[4]), "held", True)
    assert services.postgres.get_visit(4)["slot"] == "09-11"


def test_asking_to_change_the_time_then_choosing(call, services):
    state = call(7, ["1", "I want another time", "Not cooling", "Near the park", "4 pm"])
    check(state, "confirmed", False)
    assert services.postgres.get_visit(7)["slot"] == "16-18"


def test_case_4_vague_then_exact(call, services):
    state = call(4, ["1", "Not cooling", "Near the park", "Come sometime after lunch, maybe", "2 to 4 pm"])
    check(state, "confirmed", False)
    assert services.postgres.get_visit(4)["slot"] == "14-16"


def test_case_5_full_slot_offers_free_times(call, services):
    state = call(5, SCRIPTS[5])
    check(state, "confirmed", False)
    assert "9 to 11 am is already full" in said(state)
    assert services.postgres.get_visit(5)["slot"] == "14-16"


def test_case_5_insists_on_full_slot(call):
    state = call(5, ["3", "9 am", "9 am"])
    check(state, "released", True)
    assert "full" in state["decision"]["reason"]


def test_case_5_confirmed_customer_can_keep_the_booked_slot(call, services):
    state = call(7, ["1", "Not cooling", "Near the park", "Can you come at 9 am?", "2 to 4 pm then"])
    check(state, "confirmed", False)
    assert services.postgres.get_visit(7)["slot"] == "14-16"


@pytest.mark.parametrize("script", [
    SCRIPTS[6], ["burning smell from my fridge!"], ["1", "माइक्रोवेव से जलने की बदबू आ रही है"],
    ["1", "Not heating", "Near the lake", "9 am, and there is smoke coming out"]])
def test_case_6_burning_smell_is_urgent(call, script):
    state = call(6, script)
    check(state, "held", True, "urgent")
    assert "switch the appliance off" in said(state)


def test_case_7_unknown_price_goes_to_human_but_visit_stays(call):
    state = call(7, SCRIPTS[7])
    check(state, "confirmed", True)
    assert "I do not have that information" in said(state)
    assert "₹" not in said(state)
    assert "How much will the repair cost?" in state["decision"]["reason"]


def test_known_question_is_answered_without_a_human(call):
    state = call(7, ["1", "Is there a warranty on the repair?", "Not cooling", "Near the park", "yes"])
    check(state, "confirmed", False)
    assert "30-day warranty" in said(state)


def test_endless_questions_stop(call):
    state = call(7, ["1"] + ["What is the repair cost?"] * 20)
    check(state, "held", True)


@pytest.mark.parametrize("script", [SCRIPTS[8], ["Do not call me again"], ["1", "मुझे दोबारा कॉल मत करना"]])
def test_case_8_opt_out_blocks_later_calls(call, services, script):
    check(call(8, script), "held", True)
    assert services.postgres.get_visit(8)["do_not_call"] is True

    services.phone = ScriptedPhone(["1"])
    again = run_call(8, services)
    assert again["transcript"] == []          # never dialled


def test_cancel(call):
    check(call(9, SCRIPTS[9]), "released", False)


def test_other_day_goes_to_human(call):
    state = call(5, ["3", "Monday morning please"])
    check(state, "released", True)
    assert "Monday" in state["decision"]["reason"]


def test_hindi_call(call, services):
    state = call(10, SCRIPTS[10])
    check(state, "confirmed", False)
    visit = services.postgres.get_visit(10)
    assert (visit["problem"], visit["landmark"]) == ("फ्रिज ठंडा नहीं कर रहा है", "हनुमान मंदिर के पास")
    assert {item["language"] for item in state["extracted"]} == {"hi"}


def test_silence_during_details_goes_to_human(call):
    check(call(1, ["1", "Not spinning"]), "held", True)
