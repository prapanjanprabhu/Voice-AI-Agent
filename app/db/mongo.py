"""MongoDB: call transcripts, extracted JSON and agent decision logs."""
from datetime import date, datetime, timezone

from pymongo import MongoClient

# The query for cases sent to a human. "urgent" sorts after "normal", so -1 puts it first.
HUMAN_CASES = {"sent_to_human": True}


class Mongo:
    def __init__(self, uri: str, db_name: str):
        self.client = MongoClient(uri, serverSelectionTimeoutMS=5000)
        self.db = self.client[db_name]

    def close(self) -> None:
        self.client.close()

    def reset(self) -> None:
        for name in ("call_transcripts", "decision_logs"):
            self.db[name].delete_many({})
        self.db.decision_logs.create_index([("sent_to_human", 1), ("priority", -1)])

    def save_call(self, visit: dict, outcome: str, turns: list[dict], extractions: list[dict],
                  error: str | None = None) -> None:
        """One document per call: what was said and the JSON taken from each reply."""
        self.db.call_transcripts.insert_one({
            "visit_id": visit["id"], "customer_id": visit["customer_id"],
            "visit_date": visit["visit_date"].isoformat(), "outcome": outcome,
            "turns": turns, "extracted": extractions, "error": error,
            "created_at": datetime.now(timezone.utc)})

    def log_decision(self, visit_date: date, decision: str, reason: str, *, sent_to_human: bool = False,
                     priority: str = "normal", **details) -> None:
        self.db.decision_logs.insert_one({
            "visit_date": visit_date.isoformat(), "decision": decision, "reason": reason,
            "sent_to_human": sent_to_human, "priority": priority, **details,
            "created_at": datetime.now(timezone.utc)})

    def human_cases(self) -> list[dict]:
        return list(self.db.decision_logs.find(HUMAN_CASES, {"_id": 0}).sort([("priority", -1), ("visit_id", 1)]))
