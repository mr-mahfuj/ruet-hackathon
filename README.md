# Night Watch

Night Watch is the Byte City Bank fraud decision service for Mission 01. Each simulated night has its own session, balances, holds, freezes, event history, and live ruleset. The service must process events in sequence and reply synchronously, including when deliveries arrive out of order or repeat.

## Local development

From the repository root, with FastAPI and Uvicorn installed, run `python -m uvicorn src.main:app`. The current FastAPI scaffold loads, and both contest endpoints are pending. See [PROGRESS.md](PROGRESS.md) for implementation and test status.

## PostgreSQL setup

Install the PostgreSQL command-line client (`psql`). Set `DATABASE_URL` in your local `.env` to the connection URI for an existing PostgreSQL database. The role needs permission to create the `night_watch` schema, or permission to create tables in that schema if it already exists.

From the repository root, load your local environment and verify the connection before creating the tables:

```bash
source .env
psql -X -w -v ON_ERROR_STOP=1 --dbname="$DATABASE_URL" -c 'SELECT 1;'
psql -X -w -v ON_ERROR_STOP=1 --single-transaction --dbname="$DATABASE_URL" \
  --file=src/shared/store/001_initial.sql
psql -X -w -v ON_ERROR_STOP=1 --dbname="$DATABASE_URL" -c '\dt night_watch.*'
```

The migration creates `sessions`, `accounts`, `processed_events`, `holds`, and `confirmed_fraud_payees`. Run the setup once per database. The tables support session state and replay. [SPEC.md](SPEC.md) and the [Night Watch Rule Language](night_watch_rule_language.md) define the graded HTTP behavior.

## HTTP contract

| Method | Path | Required behavior |
| --- | --- | --- |
| `GET` | `/health` | Return HTTP 200 with `{"status":"ok"}`. The grader allows up to 90 seconds for readiness. |
| `POST` | `/decide` | Accept one JSON event and return one JSON response within 8 seconds, including any wait for an earlier event. |

The contract and bank mechanics are in [SPEC.md](SPEC.md), §§5–10. Use the companion *Night Watch Rule Language* for compilation, rule evaluation, and the fact and feature definitions. Use `Night_Watch_Night_0.json` to replay the practice deliveries in their supplied waves and compare each status and body.

## Submission

Submit the public HTTPS base URL, GitHub repository, and explanation video by December 10, 2026 at 10:00 p.m. Bangladesh time. Keep the service available until December 12 at 10:00 p.m. The repository can be public or shared with the organizer account. See [SPEC.md](SPEC.md), §§4 and 12–14.

## AI tools

OpenAI Codex was used for the FastAPI scaffold, database migration and tests, and repository documentation.
