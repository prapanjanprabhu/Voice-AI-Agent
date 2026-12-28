"""Double booking, waiting list, full-day run and failure handling."""
import psycopg
import pytest
from langchain_core.runnables import RunnableLambda

from app import config
from app.agents.decision import fill_free_slots
from app.graph import run_day
from app.llm import build_extractor
from app.mock_data import SCRIPTS
from app.phone import ScriptedPhone


def scripted(services):
    services.phone_for = lambda visit_id: ScriptedPhone(SCRIPTS[visit_id])


def test_full_day(services):
    scripted(services)
    run_day(config.tomorrow(), services)
    rows = services.postgres.schedule_by_technician(config.tomorrow())
    slots = [(row["technician"], row["time"]) for row in rows]
    assert len(slots) == len(set(slots)) == 11
    assert all(row["reason"] for row in rows)

    waiting = {row["customer"] for row in rows if row["status"] == "from_waiting_list"}
    assert waiting == {"Gopal Reddy", "Lata Mishra", "Nikhil Jain"}   # Farah is only home 9-11, which is full

    cases = services.mongo.human_cases()
    assert [case["visit_id"] for case in cases] == [6, 2, 3, 4, 7, 8]  # urgent first
    assert services.mongo.db.call_transcripts.count_documents({}) == 10


def test_database_rejects_double_booking_of_visits(services):
    with pytest.raises(psycopg.errors.UniqueViolation):
        services.postgres.conn.execute("UPDATE visits SET technician_id = 1, slot = '09-11' WHERE id = 2")


def test_database_rejects_double_booking_of_schedule(services):
    row = {"slot": "09-11", "technician_id": 1, "visit_id": 1, "waiting_id": None, "status": "confirmed", "reason": "x"}
    with pytest.raises(psycopg.errors.UniqueViolation):
        services.postgres.save_schedule(config.tomorrow(), [row, {**row, "visit_id": 2}])
    assert services.postgres.schedule_by_technician(config.tomorrow()) == []   # rolled back


def test_move_to_full_slot_changes_nothing(services):
    assert services.postgres.move_visit(5, "09-11") is False
    assert services.postgres.get_visit(5)["slot"] == "11-13"


def test_waiting_list_is_first_come_first_served():
    free = [{"technician_id": 1, "slot": "09-11"}]
    first, second = ({"id": n, "available_slots": ["09-11"]} for n in (1, 2))
    assigned, unplaced = fill_free_slots(free, [first, second])
    assert [item["customer"]["id"] for item in assigned] == [1]
    assert unplaced == [second]


def test_model_outage_keeps_customers_and_finishes_the_day(services):
    def outage(_):
        raise ConnectionError("model is down")

    scripted(services)
    services.extractor = build_extractor(RunnableLambda(outage))
    results = {item["visit_id"]: item for item in run_day(config.tomorrow(), services)["results"]}
    assert len(results) == 10
    assert (results[1]["outcome"], results[1]["status"], results[1]["sent_to_human"]) == ("system_error", "held", True)
    assert results[9]["outcome"] == "cancelled"      # needs no model
    assert (results[6]["outcome"], results[6]["priority"]) == ("urgent", "urgent")   # danger is never lost
    assert results[8]["outcome"] == "opted_out" and services.postgres.get_visit(8)["do_not_call"]
    saved = services.mongo.db.call_transcripts.find_one({"visit_id": 1})
    assert "model is down" in saved["error"] and saved["turns"]
