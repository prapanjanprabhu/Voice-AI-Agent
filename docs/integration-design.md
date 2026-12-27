# Integration design

How the agent plugs into an existing booking platform. This is a design only; none of it is built in this repository.

```mermaid
flowchart LR
    platform["Booking platform<br/>(owns bookings)"]
    api["Agent API<br/>checks signature, saves event"]
    queue[["Job queue"]]
    worker["Call worker<br/>(LangGraph)"]
    tel["Telephony<br/>(Twilio or Exotel)"]
    pg[("PostgreSQL")]
    mongo[("MongoDB")]
    desk["Human help desk"]

    platform -->|"1. webhook: visit.booked, visit.changed"| api
    api --> queue --> worker
    worker <-->|"2. call, keys, speech"| tel
    worker <--> pg
    worker --> mongo
    worker -->|"3. PATCH visit"| platform
    worker -->|"4. open case"| desk
    desk -->|"5. webhook: case.resolved"| api
```

## APIs and webhooks

| Direction | Endpoint | Purpose |
|---|---|---|
| Platform → agent | `POST /webhooks/bookings` | `visit.booked`, `visit.changed`, `visit.cancelled` |
| Telephony → agent | `POST /webhooks/calls/{call_id}` | Key pressed, speech text, no answer, call ended |
| Help desk → agent | `POST /webhooks/cases` | `case.resolved` with the human's decision |
| Agent → platform | `GET /visits?date=`, `GET /technicians/availability?date=` | Nightly sync, in case a webhook was missed |
| Agent → platform | `PATCH /visits/{id}` | New status, slot, technician and reason |
| Agent → help desk | `POST /cases` | Case with priority, reason and transcript link |

Every webhook is signed (HMAC) and carries an `event_id`. The API saves the event, answers `200` at once and does the work in the queue.

## Database tables

The tables in [schema.sql](../app/db/schema.sql) stay the same. `customers`, `visits` and `technicians` gain an `external_id` that links them to the platform. Two tables are added:

| Table | Key columns | Why |
|---|---|---|
| `webhook_events` | `event_id` (unique), `type`, `payload`, `processed_at` | A repeated webhook is ignored |
| `outbox` | `id`, `target`, `payload`, `attempts`, `sent_at` | Updates are written in the same transaction as the visit, then sent and retried |

## Failure handling

| Failure | What happens |
|---|---|
| Webhook arrives twice | The unique `event_id` makes the second one a no-op |
| Webhook never arrives | The nightly sync finds the difference |
| Platform API is down | The outbox retries with increasing delays; after 5 tries a human case is opened |
| Platform changed the same slot | The platform wins: it returns `409`, the visit is held and a human decides |
| Two calls want one slot | The unique index on technician, date and slot lets only one succeed |
| Customer does not answer | One more try, then the slot is held and a human decides |
| Call drops, or speech or model fails | The slot is held and a human gets the transcript so far |
| MongoDB is down | Bookings still work from PostgreSQL; transcripts wait in the queue |
| Customer opts out | `do_not_call` is set before the call ends and checked before every dial |

**Privacy:** phone numbers stay in PostgreSQL, transcripts are deleted after 90 days, and API keys live in a secret store.
