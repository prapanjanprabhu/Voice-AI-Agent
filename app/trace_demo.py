"""Create one successful and one failed LangSmith trace and print share links.

    python -m app.trace_demo           create the traces
    python -m app.trace_demo --share   also make public links (mock data only)

The failed trace simulates a model outage in the middle of a call. The error is
visible in LangSmith, and the customer still ends up in the human queue.
"""
import argparse
import os
import sys
import time

from langchain_core.runnables import RunnableLambda
from langchain_core.tracers.langchain import wait_for_all_tracers
from langsmith import Client, uuid7

from app.graph import record_failure, run_call
from app.llm import build_extractor
from app.mock_data import SCRIPTS
from app.phone import ScriptedPhone
from app.services import create_services, reset_data

SUCCESS_VISIT, FAILED_VISIT = 5, 1


def model_outage(_inputs: dict):
    raise ConnectionError("Simulated outage: the language model did not respond")


def share(client: Client, run_id) -> str:
    """Runs reach LangSmith a few seconds after they finish, so try more than once."""
    for attempt in range(10):
        try:
            return client.share_run(run_id)
        except Exception:
            if attempt == 9:
                raise
            time.sleep(3)


def main() -> None:
    sys.stdout.reconfigure(encoding="utf-8")
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--share", action="store_true", help="create public links")
    args = parser.parse_args()
    if os.getenv("LANGSMITH_TRACING", "").lower() != "true" or not os.getenv("LANGSMITH_API_KEY"):
        sys.exit("Set LANGSMITH_TRACING=true and LANGSMITH_API_KEY in .env first.")

    services = create_services()
    reset_data(services)
    success_id, failed_id = uuid7(), uuid7()

    services.phone = ScriptedPhone(SCRIPTS[SUCCESS_VISIT])
    decision = run_call(SUCCESS_VISIT, services, {"run_id": success_id, "run_name": "successful call"})["decision"]
    print(f"Successful call: {decision['reason']}")

    services.phone = ScriptedPhone(SCRIPTS[FAILED_VISIT])
    services.extractor = build_extractor(RunnableLambda(model_outage, name="language_model"))
    try:
        run_call(FAILED_VISIT, services, {"run_id": failed_id, "run_name": "failed call"})
    except ConnectionError as error:
        print(f"Failed call: {error}")
        print(f"Recovery: {record_failure(FAILED_VISIT, services, error)['reason']}")

    wait_for_all_tracers()
    if args.share:
        client = Client()
        print(f"Success trace: {share(client, success_id)}\nFailed trace:  {share(client, failed_id)}")
    else:
        print("Traces sent. Open your LangSmith project, or run again with --share for public links.")


if __name__ == "__main__":
    main()
