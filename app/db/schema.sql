-- PostgreSQL schema. Re-running this file resets the mock data.
DROP TABLE IF EXISTS schedule, call_responses, waiting_list, visits, time_slots, technicians, customers CASCADE;

CREATE TABLE customers (
    id          INT PRIMARY KEY,
    name        TEXT NOT NULL,
    phone       TEXT NOT NULL UNIQUE,
    language    TEXT NOT NULL DEFAULT 'en' CHECK (language IN ('en', 'hi')),
    do_not_call BOOLEAN NOT NULL DEFAULT FALSE
);

CREATE TABLE technicians (
    id   INT PRIMARY KEY,
    name TEXT NOT NULL
);

CREATE TABLE time_slots (
    code  TEXT PRIMARY KEY,
    label TEXT NOT NULL
);

CREATE TABLE visits (
    id            INT PRIMARY KEY,
    customer_id   INT  NOT NULL REFERENCES customers,
    technician_id INT  NOT NULL REFERENCES technicians,
    visit_date    DATE NOT NULL,
    slot          TEXT NOT NULL REFERENCES time_slots,
    appliance     TEXT NOT NULL,
    address       TEXT NOT NULL,
    problem       TEXT,
    landmark      TEXT,
    -- booked: not called yet | confirmed | held: a human must decide
    -- released: the slot is free again
    status        TEXT NOT NULL DEFAULT 'booked'
                  CHECK (status IN ('booked', 'confirmed', 'held', 'released')),
    outcome       TEXT
);

-- Double-booking guard 1: one active visit per technician, day and slot.
-- Released visits are excluded, so their slot can be used again.
CREATE UNIQUE INDEX one_active_visit_per_slot
    ON visits (technician_id, visit_date, slot) WHERE status <> 'released';

CREATE TABLE waiting_list (
    id              INT PRIMARY KEY,
    customer_id     INT  NOT NULL REFERENCES customers,
    appliance       TEXT NOT NULL,
    problem         TEXT NOT NULL,
    address         TEXT NOT NULL,
    available_slots TEXT[] NOT NULL,   -- times the customer said they will be home
    joined_at       TIMESTAMPTZ NOT NULL,
    status          TEXT NOT NULL DEFAULT 'waiting' CHECK (status IN ('waiting', 'scheduled'))
);

CREATE TABLE call_responses (
    id         BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    visit_id   INT  NOT NULL REFERENCES visits,
    stage      TEXT NOT NULL CHECK (stage IN ('menu', 'details')),
    raw_input  TEXT,                   -- NULL when there was no answer
    response   TEXT NOT NULL,          -- confirm, cancel, reschedule, wrong_key, no_answer, ...
    created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TABLE schedule (
    id            BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    visit_date    DATE NOT NULL,
    slot          TEXT NOT NULL REFERENCES time_slots,
    technician_id INT  NOT NULL REFERENCES technicians,
    visit_id      INT  UNIQUE REFERENCES visits,
    waiting_id    INT  UNIQUE REFERENCES waiting_list,
    status        TEXT NOT NULL CHECK (status IN ('confirmed', 'held', 'from_waiting_list')),
    reason        TEXT NOT NULL,
    CHECK (num_nonnulls(visit_id, waiting_id) = 1),
    -- Double-booking guard 2: the final schedule can never hold a slot twice.
    UNIQUE (technician_id, visit_date, slot)
);
