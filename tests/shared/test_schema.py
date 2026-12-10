import os
from pathlib import Path
import subprocess

import pytest


MIGRATION = Path(__file__).resolve().parents[2] / "src/shared/store/001_initial.sql"
pytestmark = pytest.mark.skipif(
    os.environ.get("NIGHT_WATCH_TEST_POSTGRES") != "1",
    reason="requires a disposable PostgreSQL database configured via libpq",
)

CHECKS = """
INSERT INTO sessions (session_id, config, next_seq, active_rules, ruleset_default)
VALUES ('night-a', '{}', 4, NULL, '{"decision":"APPROVE","reason":"NONE"}'),
       ('night-b', '{}', 2, '{}', '{"decision":"APPROVE","reason":"NONE"}');

INSERT INTO accounts (session_id, account_id, customer_id, available_balance)
VALUES ('night-a', 'A-1', 'C-1', 500), ('night-b', 'A-1', 'C-1', 900);

INSERT INTO processed_events
    (session_id, seq, event_type, event_ts, payload, response_status, response_body)
VALUES
    ('night-a', 1, 'SESSION_START', '2026-12-10T22:00:00+06:00',
     '{}', 422, '{"error":"COMPILATION_FAILED"}'),
    ('night-a', 3, 'TRANSFER', '2026-12-10T22:01:00+06:00',
     '{"account_id":"A-1","memo":"বাংলা"}', 200,
     '{"decision":"HOLD","reason_codes":["FIRST","SECOND"],"matched_rules":[],"actions":[],"balance_after":500,"facts":{"f.last_memo":null},"explanation":""}'),
    ('night-b', 1, 'SESSION_START', '2026-12-10T22:00:00+06:00',
     '{}', 200, '{"decision":"ACK","reason_codes":["NONE"],"matched_rules":[],"actions":[]}');

INSERT INTO holds (session_id, ref_seq, account_id, amount)
VALUES ('night-a', 3, 'A-1', 50);
UPDATE holds SET resolution = 'FRAUD' WHERE session_id = 'night-a' AND ref_seq = 3;

INSERT INTO confirmed_fraud_payees (session_id, payee_account_id)
VALUES ('night-a', 'external-payee');

DO $$
BEGIN
    IF NOT EXISTS (
        SELECT 1 FROM processed_events
        WHERE session_id = 'night-a' AND seq = 1 AND response_status = 422
          AND response_body::jsonb = '{"error":"COMPILATION_FAILED"}'
    ) THEN RAISE EXCEPTION 'compilation error was not retained'; END IF;
    IF EXISTS (
        SELECT 1 FROM processed_events WHERE session_id = 'night-a' AND seq = 2
    ) OR (SELECT next_seq FROM sessions WHERE session_id = 'night-a') <> 4
    THEN RAISE EXCEPTION 'skipped sequence was not distinguishable'; END IF;
    IF NOT EXISTS (
        SELECT 1 FROM processed_events
        WHERE session_id = 'night-a' AND seq = 3
          AND response_body->'reason_codes'->>1 = 'SECOND'
          AND json_typeof(response_body->'facts'->'f.last_memo') = 'null'
    ) THEN RAISE EXCEPTION 'response changed on storage'; END IF;
    IF (SELECT available_balance FROM accounts
        WHERE session_id = 'night-b' AND account_id = 'A-1') <> 900
    THEN RAISE EXCEPTION 'account state crossed nights'; END IF;

    BEGIN
        INSERT INTO processed_events SELECT * FROM processed_events
        WHERE session_id = 'night-a' AND seq = 3;
        RAISE EXCEPTION 'duplicate sequence was accepted';
    EXCEPTION WHEN unique_violation THEN NULL;
    END;

    BEGIN
        INSERT INTO holds (session_id, ref_seq, account_id, amount)
        VALUES ('night-b', 3, 'A-1', 50);
        RAISE EXCEPTION 'hold referenced an event in another night';
    EXCEPTION WHEN foreign_key_violation THEN NULL;
    END;
END
$$;
"""


def test_initial_schema():
    migration = MIGRATION.read_text()
    result = subprocess.run(
        ["psql", "-X", "-w", "-v", "ON_ERROR_STOP=1"],
        input=f"BEGIN;\n{migration}\nSET LOCAL search_path TO night_watch;\n{CHECKS}\nROLLBACK;\n",
        capture_output=True,
        text=True,
        timeout=15,
    )
    assert result.returncode == 0, result.stderr
