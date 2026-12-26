CREATE TABLE IF NOT EXISTS customers (
    id text PRIMARY KEY,
    name text NOT NULL,
    do_not_call boolean NOT NULL DEFAULT false
);
CREATE TABLE IF NOT EXISTS technicians (
    id text PRIMARY KEY,
    name text NOT NULL
);
CREATE TABLE IF NOT EXISTS visits (
    service_day date NOT NULL,
    id text NOT NULL,
    customer_id text NOT NULL REFERENCES customers,
    original_tech text REFERENCES technicians,
    original_slot text NOT NULL CHECK (original_slot IN ('09','11','14','16')),
    status text NOT NULL,
    PRIMARY KEY (service_day, id)
);
CREATE TABLE IF NOT EXISTS waiting_list (
    service_day date NOT NULL,
    visit_id text NOT NULL,
    position integer NOT NULL CHECK (position > 0),
    assigned boolean NOT NULL,
    PRIMARY KEY (service_day, visit_id),
    UNIQUE (service_day, position),
    FOREIGN KEY (service_day, visit_id) REFERENCES visits
);
CREATE TABLE IF NOT EXISTS call_responses (
    event_id text PRIMARY KEY,
    service_day date NOT NULL,
    visit_id text NOT NULL,
    scenario text NOT NULL,
    key_pressed text,
    reply text NOT NULL,
    outcome text NOT NULL,
    recorded_at timestamptz NOT NULL DEFAULT now(),
    FOREIGN KEY (service_day, visit_id) REFERENCES visits
);
-- Held capacity and dispatchable assignments must compete for the same key.
CREATE TABLE IF NOT EXISTS schedule (
    service_day date NOT NULL,
    technician_id text NOT NULL REFERENCES technicians,
    slot text NOT NULL CHECK (slot IN ('09','11','14','16')),
    visit_id text NOT NULL,
    state text NOT NULL CHECK (state IN ('confirmed','rescheduled','standby','hold')),
    reason text NOT NULL,
    PRIMARY KEY (service_day, technician_id, slot),
    UNIQUE (service_day, visit_id),
    FOREIGN KEY (service_day, visit_id) REFERENCES visits
);
CREATE TABLE IF NOT EXISTS outbox (
    event_id text PRIMARY KEY,
    payload jsonb NOT NULL
);
