# Night Watch

Night Watch is Byte City Bank’s fraud decision API for Mission 01 of the RUET CSE Fest hackathon. It processes banking events in sequence, applies the risk desk’s current rules, and tracks balances, holds, freezes, and analyst verdicts separately for each simulated night. Duplicate deliveries replay their original response.

## Installation

Use Python 3.10, the version used in CI. From the repository root, create a virtual environment and install the pinned application and test dependencies.

```bash
python3.10 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
```

## Run locally

The service uses the Puku gateway to compile spoken rules on `SESSION_START` and `RULES_UPDATE`. Set `PUKU_API_KEY` in the server environment. In Bash, you can enter the key without displaying it or including its value in shell history.

```bash
read -rsp 'Puku API key: ' PUKU_API_KEY && echo
export PUKU_API_KEY
python -m src.main
```

The server listens on port 8000 by default and binds to `0.0.0.0`. To choose another port, run `PORT=8080 python -m src.main`. Run **one worker in one instance** because active nights live in process memory. Restarting the server clears them. Each night’s `SESSION_START` supplies the accounts and opening balances, so local runs need no database setup or seed data.

Check readiness from a second terminal.

```bash
curl -fsS http://127.0.0.1:8000/health
```

| Endpoint | Behavior |
| --- | --- |
| `GET /health` | Returns HTTP 200 with `{"status":"ok"}`. |
| `POST /decide` | Accepts one JSON event and returns its decision, acknowledgement, or error. The eight-second deadline includes compilation and any wait for an earlier sequence number. |

## Tests

Run these commands from the repository root with the virtual environment active. The tests call the FastAPI app directly, so you can run them with the server stopped.

**Offline suite.** This uses hand-translated rules for scenario replays and skips the live gateway and optional PostgreSQL checks.

```bash
env -u PUKU_API_KEY -u NIGHT_WATCH_TEST_POSTGRES python -m pytest -q -p tests.decide.offline_scenarios
```

**Focused checks.** The first command replays the golden Night 0 fixture. The second runs the health endpoint and fact-boundary tests.

```bash
python -m pytest -q tests/decide/test_night0.py
python -m pytest -q tests/health tests/decide/test_hardening.py
```

**Live compilation.** With `PUKU_API_KEY` exported, the first command checks the Night 0 translation against the documented rules. The second runs the suite in CI mode and makes additional gateway calls for the scenario nights.

```bash
python -m pytest -q tests/rules/test_compiler.py::test_night0_rules_compile_to_documented_json
python -m pytest -q
```

**Optional PostgreSQL schema check.** Install the `psql` client and configure a disposable database through the usual PostgreSQL connection variables. The test applies the migration and checks it inside a transaction that rolls back.

```bash
PGDATABASE=night_watch_test NIGHT_WATCH_TEST_POSTGRES=1 python -m pytest -q tests/shared/test_schema.py
```

## Repository guide

| Path | Contents |
| --- | --- |
| [src/modules/decide](src/modules/decide/) | Event validation, sequence handling, session state, and ledger effects |
| [src/modules/rules](src/modules/rules/) | Spoken-rule compilation, fact calculation, and rule evaluation |
| [Night 0 fixture](tests/decide/night0.json) | Practice deliveries with expected HTTP statuses and response bodies |
| [Problem statement](SPEC.md) and [rule language](night_watch_rule_language.md) | HTTP contract, banking mechanics, rule operators, and feature definitions |
| [Decisions](DECISIONS.md) and [progress](PROGRESS.md) | Implementation decisions and verification history |

## Submission

Submit the public HTTPS base URL, an organizer-accessible GitHub repository, and an explanation video by **22:00 Bangladesh time on 10 December 2026**. Keep the service available through **22:00 on 12 December 2026**.

## AI tools

The team used **OpenAI Codex**, **Google Antigravity**, and **Claude** during development.
