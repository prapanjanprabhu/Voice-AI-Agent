"""PostgreSQL: bookings, call responses and the final schedule."""
from datetime import date
from pathlib import Path

import psycopg
from psycopg.rows import dict_row

from app import mock_data

SQL_DIR = Path(__file__).parent

# Moves a visit to any technician who is free in the new slot. The unique index
# on visits rejects the update if another call takes that slot first.
MOVE_VISIT = """
UPDATE visits SET slot = %(slot)s, technician_id = (
    SELECT t.id FROM technicians t
    WHERE NOT EXISTS (
        SELECT 1 FROM visits v
        WHERE v.technician_id = t.id AND v.visit_date = visits.visit_date
          AND v.slot = %(slot)s AND v.status <> 'released')
    ORDER BY t.id LIMIT 1)
WHERE id = %(visit_id)s
RETURNING technician_id
"""

FREE_SLOTS = """
SELECT t.id AS technician_id, ts.code AS slot
FROM technicians t CROSS JOIN time_slots ts
WHERE NOT EXISTS (
    SELECT 1 FROM visits v
    WHERE v.technician_id = t.id AND v.slot = ts.code
      AND v.visit_date = %s AND v.status <> 'released')
ORDER BY ts.code, t.id
"""

VISIT = """
SELECT v.*, c.name AS customer_name, c.phone, c.language, c.do_not_call
FROM visits v JOIN customers c ON c.id = v.customer_id
"""


class Postgres:
    def __init__(self, dsn: str):
        self.conn = psycopg.connect(dsn, autocommit=True, row_factory=dict_row)

    def close(self) -> None:
        self.conn.close()

    def create_tables(self) -> None:
        """Drop and recreate every table."""
        self.conn.execute((SQL_DIR / "schema.sql").read_text(encoding="utf-8"))

    def load_mock_data(self, visit_date: date) -> None:
        with self.conn.transaction(), self.conn.cursor() as cur:
            cur.executemany("INSERT INTO technicians VALUES (%s, %s)", mock_data.TECHNICIANS)
            cur.executemany("INSERT INTO time_slots VALUES (%s, %s)", mock_data.TIME_SLOTS)
            cur.executemany("INSERT INTO customers (id, name, phone, language) VALUES (%s, %s, %s, %s)",
                            mock_data.CUSTOMERS)
            cur.executemany(
                "INSERT INTO visits (id, customer_id, technician_id, slot, appliance, address, visit_date)"
                " VALUES (%s, %s, %s, %s, %s, %s, %s)",
                [(*visit, visit_date) for visit in mock_data.VISITS])
            cur.executemany(
                "INSERT INTO waiting_list (id, customer_id, appliance, problem, address, available_slots, joined_at)"
                " VALUES (%s, %s, %s, %s, %s, %s, now() - make_interval(hours => %s))",
                mock_data.WAITING_LIST)

    # --- visits -----------------------------------------------------------
    def get_visit(self, visit_id: int) -> dict:
        row = self.conn.execute(VISIT + "WHERE v.id = %s", (visit_id,)).fetchone()
        if row is None:
            raise ValueError(f"Visit {visit_id} does not exist")
        return row

    def visits_on(self, visit_date: date, status: str | None = None) -> list[dict]:
        return self.conn.execute(
            VISIT + "WHERE v.visit_date = %s AND (%s::text IS NULL OR v.status = %s) ORDER BY v.id",
            (visit_date, status, status)).fetchall()

    def free_slots(self, visit_date: date) -> list[dict]:
        """Every technician/slot pair with no active visit."""
        return self.conn.execute(FREE_SLOTS, (visit_date,)).fetchall()

    def move_visit(self, visit_id: int, slot: str) -> bool:
        """Try to move a visit to another slot. False means the slot is full."""
        try:
            self.conn.execute(MOVE_VISIT, {"visit_id": visit_id, "slot": slot})
            return True
        except psycopg.errors.NotNullViolation:   # no technician is free
            return False
        except psycopg.errors.UniqueViolation:    # another call won the race
            return False

    def finish_visit(self, visit_id: int, status: str, outcome: str,
                     problem: str | None = None, landmark: str | None = None) -> None:
        self.conn.execute(
            "UPDATE visits SET status = %s, outcome = %s, problem = COALESCE(%s, problem),"
            " landmark = COALESCE(%s, landmark) WHERE id = %s",
            (status, outcome, problem, landmark, visit_id))

    # --- calls ------------------------------------------------------------
    def save_response(self, visit_id: int, stage: str, raw_input: str | None, response: str) -> None:
        self.conn.execute(
            "INSERT INTO call_responses (visit_id, stage, raw_input, response) VALUES (%s, %s, %s, %s)",
            (visit_id, stage, raw_input, response))

    def set_do_not_call(self, customer_id: int) -> None:
        self.conn.execute("UPDATE customers SET do_not_call = TRUE WHERE id = %s", (customer_id,))

    # --- waiting list and schedule ----------------------------------------
    def waiting_customers(self) -> list[dict]:
        """People still waiting, longest wait first. Opted-out customers are skipped."""
        return self.conn.execute(
            "SELECT w.*, c.name AS customer_name FROM waiting_list w"
            " JOIN customers c ON c.id = w.customer_id"
            " WHERE w.status = 'waiting' AND NOT c.do_not_call ORDER BY w.joined_at").fetchall()

    def save_schedule(self, visit_date: date, rows: list[dict]) -> None:
        """Replace the day's schedule in one transaction: all rows are saved or none."""
        with self.conn.transaction(), self.conn.cursor() as cur:
            cur.execute("DELETE FROM schedule WHERE visit_date = %s", (visit_date,))
            cur.executemany(
                "INSERT INTO schedule (visit_date, slot, technician_id, visit_id, waiting_id, status, reason)"
                " VALUES (%(visit_date)s, %(slot)s, %(technician_id)s, %(visit_id)s, %(waiting_id)s,"
                " %(status)s, %(reason)s)",
                [{**row, "visit_date": visit_date} for row in rows])
            cur.execute(
                "UPDATE waiting_list SET status = 'scheduled'"
                " WHERE id IN (SELECT waiting_id FROM schedule WHERE waiting_id IS NOT NULL)")

    def schedule_by_technician(self, visit_date: date) -> list[dict]:
        sql = (SQL_DIR / "schedule_by_technician.sql").read_text(encoding="utf-8")
        return self.conn.execute(sql, {"visit_date": visit_date}).fetchall()
