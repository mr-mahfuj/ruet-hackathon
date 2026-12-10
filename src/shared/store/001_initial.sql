CREATE SCHEMA IF NOT EXISTS night_watch;

-- SPEC §§6, 7.7 and Rule Language §1.8. Keep the default available
-- when SESSION_START cannot be compiled. Lock this row during a turn.
CREATE TABLE IF NOT EXISTS night_watch.sessions (
    session_id text PRIMARY KEY,
    config jsonb NOT NULL,
    next_seq numeric NOT NULL DEFAULT 1 CHECK (next_seq >= 1 AND scale(next_seq) = 0),
    active_rules jsonb,
    ruleset_default jsonb NOT NULL
);

-- SPEC §§10.1 and 10.5. Available balance already includes open reservations.
CREATE TABLE IF NOT EXISTS night_watch.accounts (
    session_id text NOT NULL REFERENCES night_watch.sessions (session_id),
    account_id text NOT NULL,
    customer_id text NOT NULL,
    available_balance numeric NOT NULL CHECK (scale(available_balance) = 0),
    frozen boolean NOT NULL DEFAULT false,
    PRIMARY KEY (session_id, account_id)
);

-- SPEC §§6, 8.4 and Rule Language §1.6. A missing row below next_seq is
-- a skipped turn. Store the serialized response as json to preserve it on replay.
CREATE TABLE IF NOT EXISTS night_watch.processed_events (
    session_id text NOT NULL REFERENCES night_watch.sessions (session_id),
    seq numeric NOT NULL CHECK (seq >= 1 AND scale(seq) = 0),
    event_type text NOT NULL,
    event_ts timestamptz NOT NULL,
    payload jsonb NOT NULL,
    response_status smallint NOT NULL CHECK (response_status IN (200, 422)),
    response_body json NOT NULL,
    PRIMARY KEY (session_id, seq)
);

CREATE INDEX IF NOT EXISTS processed_events_history_idx
    ON night_watch.processed_events (session_id, event_type, event_ts);

-- SPEC §§10.3–10.4. Retain resolved holds for hourly capacity accounting.
-- The held event supplies its timestamp; only transfers on INTERNAL have a recipient.
CREATE TABLE IF NOT EXISTS night_watch.holds (
    session_id text NOT NULL,
    ref_seq numeric NOT NULL,
    account_id text NOT NULL,
    internal_recipient_account_id text,
    amount numeric NOT NULL CHECK (amount > 0 AND scale(amount) = 0),
    resolution text CHECK (resolution IN ('FRAUD', 'LEGIT')),
    PRIMARY KEY (session_id, ref_seq),
    FOREIGN KEY (session_id, ref_seq)
        REFERENCES night_watch.processed_events (session_id, seq),
    FOREIGN KEY (session_id, account_id)
        REFERENCES night_watch.accounts (session_id, account_id),
    FOREIGN KEY (session_id, internal_recipient_account_id)
        REFERENCES night_watch.accounts (session_id, account_id)
);

-- SPEC §10.4. Payees may belong to another institution.
CREATE TABLE IF NOT EXISTS night_watch.confirmed_fraud_payees (
    session_id text NOT NULL REFERENCES night_watch.sessions (session_id),
    payee_account_id text NOT NULL,
    PRIMARY KEY (session_id, payee_account_id)
);
