# Voice AI Agent for repair visits

An agent system that phones customers of a home appliance repair service, confirms tomorrow's visit, collects details in Hindi or English, and builds the technician schedule. Calls are simulated as text, and all data is mock data.

- [Flow diagram](docs/flow-diagram.md)
- [Integration design](docs/integration-design.md)
- [Results for the 8 test cases](docs/test-results.md)
- [Sample output of a full day](docs/sample-day.txt), run with Gemini 3.5 Flash-Lite
- [Fine-tuning samples (JSONL)](data/finetune_samples.jsonl)

## Setup

You need Python 3.12 and Docker.

```bash
git clone https://github.com/prapanjanprabhu/Voice-AI-Agent.git
cd Voice-AI-Agent
python -m venv .venv
.venv\Scripts\activate          # macOS or Linux: source .venv/bin/activate
pip install -r requirements.txt
copy .env.example .env          # macOS or Linux: cp .env.example .env
docker compose up -d --wait     # PostgreSQL on port 5440, MongoDB on port 27018
python -m app.cli setup
```

The first run downloads a 220 MB embedding model.

No API key is needed: with `LLM_MODEL=offline`, keyword rules turn replies into JSON. To use a real model, put its name and key in `.env`, for example `LLM_MODEL=google_genai:gemini-3.5-flash-lite` and `GOOGLE_API_KEY`.

## Commands

| Command | What it does |
|---|---|
| `python -m app.cli day` | Calls all 10 customers, then prints the schedule and the human cases |
| `python -m app.cli call 1` | You play the customer of visit 1 (run `setup` first) |
| `python -m app.cli cases` | Runs the 8 test cases and writes [test-results.md](docs/test-results.md) |
| `python -m app.cli schedule` | SQL query: tomorrow's schedule by technician |
| `python -m app.cli humans` | MongoDB query: cases sent to a human |
| `python -m app.cli document 5` | Shows the saved MongoDB document for visit 5 |
| `python -m app.cli ask "Is there a warranty?"` | Asks the FAQ directly |
| `python -m app.trace_demo --share` | Creates the two LangSmith traces |
| `pytest` | Runs the tests in separate databases |

`setup`, `day`, `cases` and `trace_demo` reset the mock data.

## How it works

| Part | File | Role |
|---|---|---|
| Calling agent | [calling.py](app/agents/calling.py) | Dials, plays the menu, saves every response, including no answer and wrong keys |
| Detail agent | [detail.py](app/agents/detail.py) | Asks for problem, landmark and time, one question at a time |
| FAQ agent | [faq.py](app/agents/faq.py), [rag.py](app/rag.py) | Answers questions from the [FAQ](data/faq.md) and [price list](data/price_list.csv) only |
| Decision agent | [decision.py](app/agents/decision.py) | Confirms, holds or releases each slot and fills free slots from the waiting list |
| Human handoff | [handoff.py](app/agents/handoff.py) | Tells the customer a person will follow up; the case is saved for the team |
| Graph | [graph.py](app/graph.py) | Connects the agents with state and conditional routing |
| Model calls | [llm.py](app/llm.py) | LangChain prompts and structured output, using the format in [models.py](app/models.py) |

### Main decisions

- **The model reads, rules decide.** The model only turns speech into JSON. Scheduling uses plain rules, so the same calls always give the same schedule and every reason is accurate.
- **Danger and opt-out do not depend on the model.** Replies such as "burning smell" or "do not call me" are caught by keyword rules before the model is called, so they work even when the model is down.
- **The agent does not guess.** It asks for each detail at most twice, then passes the call to a human.
- **A held slot is not given away.** If the customer might still want the visit, the slot stays reserved until a human decides. It is released only when the customer cancels or cannot take the booked time.
- **Prices must match an item.** "How much will the repair cost?" resembles every line of the price list but is answered by none, so a price is quoted only when the question names a listed item.

### Assumptions

- Each technician can repair any appliance and has four slots a day.
- Waiting customers already said when they are home, so they are placed in those slots without another call.
- The agent only books tomorrow. Requests for another day go to a human.

## Databases

**PostgreSQL** holds customers, visits, technicians, the waiting list, call responses and the schedule ([schema](app/db/schema.sql), [schedule query](app/db/schedule_by_technician.sql)). These records refer to each other and must stay correct when two calls happen at once. Foreign keys, transactions and unique constraints give that guarantee.

**MongoDB** holds call transcripts, the extracted JSON and decision logs. Each call has a different number of turns and fields, is written once and is read as a whole, so one document per call fits better than several joined tables. Cases sent to a human are found with:

```js
db.decision_logs.find({ sent_to_human: true }).sort({ priority: -1, visit_id: 1 })
```

**The same technician slot cannot be booked twice.** Two database rules enforce this, whatever the application code does:

1. A unique index on `visits (technician_id, visit_date, slot)` covers every visit that is not released. When two calls want the last free slot, the database accepts one and the other customer is told the slot is full.
2. A unique constraint on the same columns of `schedule` protects the final schedule, which is saved in one transaction.

## LangSmith traces

To create them yourself, set `LANGSMITH_TRACING=true`, `LANGSMITH_API_KEY` and the `LANGSMITH_ENDPOINT` of your account's region in `.env`, then run `python -m app.trace_demo --share`.

- **[Successful trace](https://aws.smith.langchain.com/public/0ad43451-e3cf-46ef-a83d-cd25b87048ea/r):** the customer asks for a full slot and accepts a free one.
- **[Failed trace](https://aws.smith.langchain.com/public/d8d6211a-024b-4d78-b27e-8b068f78f629/r):** a simulated outage takes the model down in the middle of a call. The error shows in LangSmith, the slot is held and a human is told.

## Limitations

- Calls are text only. A Twilio or Exotel adapter would implement `dial`, `say` and `listen` from [phone.py](app/phone.py), but a live line also needs the call to pause between webhooks.
- The offline rules understand common phrases, not every way of saying something. A real model handles free speech better.
- Human cases are listed, but there is no screen for closing them.
