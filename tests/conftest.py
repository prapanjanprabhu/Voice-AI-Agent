"""Tests use their own databases and the offline rules, so they never touch demo data or a paid model."""
import os

os.environ["LLM_MODEL"] = "offline"
os.environ["LANGSMITH_TRACING"] = "false"

import psycopg
import pytest
from psycopg import conninfo

from app import config
from app.db.mongo import Mongo
from app.db.postgres import Postgres
from app.graph import run_call
from app.llm import build_extractor
from app.phone import ScriptedPhone
from app.rag import FaqAnswerer
from app.state import Services

# One database pair per pytest process, so test files can run side by side.
TEST_DB = f"repair_test_{os.getpid()}"


@pytest.fixture(scope="session")
def faq():
    return FaqAnswerer()


@pytest.fixture(scope="session")
def connections():
    with psycopg.connect(config.POSTGRES_DSN, autocommit=True) as admin:
        admin.execute(f"CREATE DATABASE {TEST_DB}")
        postgres = Postgres(conninfo.make_conninfo(config.POSTGRES_DSN, dbname=TEST_DB))
        postgres.create_tables()
        mongo = Mongo(config.MONGO_URI, TEST_DB)
        yield postgres, mongo
        postgres.close()
        mongo.client.drop_database(TEST_DB)
        mongo.close()
        admin.execute(f"DROP DATABASE {TEST_DB}")


@pytest.fixture
def services(connections, faq):
    postgres, mongo = connections
    result = Services(postgres=postgres, mongo=mongo, extractor=build_extractor(), faq=faq)
    for table in ("schedule", "call_responses", "waiting_list", "visits", "time_slots", "technicians", "customers"):
        postgres.conn.execute(f"DELETE FROM {table}")    # quicker than recreating the tables
    postgres.load_mock_data(config.tomorrow())
    mongo.reset()
    return result


@pytest.fixture
def call(services):
    """call(visit_id, script) runs one simulated call and returns the final state."""
    def run(visit_id, script):
        services.phone = ScriptedPhone(script)
        return run_call(visit_id, services)
    return run
