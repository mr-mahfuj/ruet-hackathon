# PROGRESS.md

Agents: update this file after every task. Never mark 🟢 without running the tests.

**Legend**
- 🔴 not started or failing
- 🟡 in progress
- 🟢 passing (local AND public URL)
- ⚪ blocked or ambiguous (see DECISIONS.md)

**Last updated:** 2026-12-10 18:13 Bangladesh time by Codex

## Deployment

| Item | Status | Notes |
|---|---|---|
| Public HTTPS URL live | 🔴 | |
| `GET /health` returns 200 | 🔴 | |
| Always-on (no sleep) confirmed | 🔴 | |
| Uptime monitor active | 🔴 | |
| Auto-deploy disabled | 🔴 | |

## Requirements matrix

Requirements cite [SPEC.md](SPEC.md). Test paths are planned. Edit **only your own rows** (Owner column) to avoid merge conflicts.

| ID | Module | Owner | Endpoint | Condition | Expected status | Expected body | Test case file | Status |
|---|---|---|---|---|---|---|---|---|
| R-01 | health | | `GET /health` | Ready within 90 seconds (§§5, 12) | 200 | {"status":"ok"} | `tests/health/cases.practice.json` | 🟡 |
| R-02 | decide | | `POST /decide` | Valid non-money event (§8.2) | 200 | ACK, NONE, empty matched rules and actions | `tests/decide/cases.practice.json` | 🔴 |
| R-03 | decide | | `POST /decide` | Money event (§§8, 10) | 200 | Decision, reason codes, matched rules, actions, available balance, explanation, and facts when rules run | `tests/decide/cases.practice.json` | 🔴 |
| R-04 | decide | | `POST /decide` | Invalid JSON or non-object (§8.4) | 400 | MALFORMED_JSON | `tests/decide/cases.edge.json` | 🔴 |
| R-05 | decide | | `POST /decide` | Absent or null required field where null is disallowed (§§7, 8.4) | 400 | MISSING_FIELD | `tests/decide/cases.edge.json` | 🔴 |
| R-06 | decide | | `POST /decide` | Wrong field type or impossible value (§8.4) | 400 | INVALID_FIELD | `tests/decide/cases.edge.json` | 🔴 |
| R-07 | decide | | `POST /decide` | Unrecognized event type (§8.4) | 400 | UNKNOWN_TYPE | `tests/decide/cases.edge.json` | 🔴 |
| R-08 | decide | | `POST /decide` | Event for an unstarted session (§8.4) | 400 | UNKNOWN_SESSION | `tests/decide/cases.edge.json` | 🔴 |
| R-09 | decide | | `POST /decide` | Unknown money account or internal payee account (§8.4) | 400 | UNKNOWN_ACCOUNT | `tests/decide/cases.edge.json` | 🔴 |
| R-10 | decide | | `POST /decide` | Known sequence with a different payload (§8.4) | 409 | PAYLOAD_MISMATCH | `tests/decide/cases.edge.json` | 🔴 |
| R-11 | decide | | `POST /decide` | Late delivery after a sequence gap was skipped (§§6, 8.4) | 409 | STALE_SEQ | `tests/decide/cases.edge.json` | 🔴 |
| R-12 | decide | | `POST /decide` | Compilation fails on SESSION_START or RULES_UPDATE (§§5, 8.4, 9) | 422 | COMPILATION_FAILED and the sequence turn is consumed | `tests/decide/test_decide_unit.py` | 🟡 local pass, deployment pending |
| R-13 | decide | | `POST /decide` | Identical delivery for a processed sequence (§6) | Original status | Exact original response | `tests/decide/cases.edge.json` | 🔴 |
| R-14 | decide | | `POST /decide` | Concurrent nights, out-of-order deliveries, and same-account bursts (§§2, 6, 12) | Per event | Isolated state and sequence-ordered effects. Honor the configured gap timeout and 8-second HTTP deadline. | `tests/decide/cases.edge.json` | 🔴 |

## Module ownership

| Module | Owner | Branch | Status |
|---|---|---|---|
| shared + registry (lead) | | feat/shared | 🔴 |
| health | | feature/health | 🟡 |
| decide | Mrinmoy | feat/decide | 🟡 local: Night 0 over HTTP with live compiler OK; 7 `test`-branch nights pass; unit tests pass. Not deployed yet |
| rules (compiler, engine, facts, features; no route) | Mrinmoy | feature/my-feature (merged into feat/decide) | 🟡 unit + live compiler tests pass locally |

Shared storage setup (Codex) passed the migration test on local PostgreSQL. The
five `night_watch` tables were also verified in the configured database.
The HTTP service uses in-memory session state under D-04.

## Practice set

| Metric | Value |
|---|---|
| Total cases | 8 nights, 50 deliveries (Night 0 and seven scenario files) |
| Passing (local) | 8/8 nights, 50/50 deliveries on the corrected audit branch |
| Passing (public URL) | 8/8 nights, 50/50 deliveries |

## Edge-case coverage

| Category | Status | Notes |
|---|---|---|
| Type matrix per field | 🔴 | |
| Boundaries (L-1, L, L+1) | 🔴 | |
| Malformed JSON / wrong content-type | 🔴 | |
| Unknown route / wrong method / trailing slash | 🔴 | |
| Error precedence | 🔴 | |
| State sequences (create/update/delete twice) | 🔴 | |
| Ordering and pagination | 🔴 | |
| Concurrency | 🔴 | |
| Performance vs time limit (public URL) | 🔴 | |
| Differential test vs reference | 🔴 | |
| Fuzz (no 500s) | 🔴 | |

## Submission checklist

| Item | Status |
|---|---|
| README complete, AI tools listed | 🔴 |
| No secrets, `.env` ignored, unused imports removed | 🔴 |
| Lockfile committed | 🔴 |
| Phone test on mobile data | 🔴 |
| Video recorded and link works logged out | 🔴 |
| Form submitted: base URL, repo, video | 🔴 |
| Repository public or shared with the organizer GitHub account | 🔴 |
| Service available through December 12 at 22:00 Bangladesh time | 🔴 |
| Freeze: no commits/redeploys after 22:00 | 🔴 |

## Known gaps

- Audit on 10 December 2026, local revision `bfac50e`. Both HTTP endpoints responded on localhost and on the supplied Render deployment. The deployed revision was not independently identified.
- Before the local compiler key was configured, local pytest with disposable PostgreSQL produced 37 passes, 6 failures and 1 skip (live compiler). The local process had no PUKU_API_KEY. HTTP validation scenario 06 passed locally. Every other night had at least one incorrect rule-dependent response.
- In the initial replay, Render returned the expected statuses, JSON content type and fixture fields for all 50 deliveries using fresh sessions. Health took 0.223 s and the slowest fixture delivery took 0.197 s. An additional fresh balance-threshold rule correctly declined in 4.340 s and its duplicate repeated the response. Locally the same rule produced APPROVE.
- R-12 is open. The local service returned ACK despite the unavailable compiler. D-05 also permits use of an older ruleset while compilation is pending. See Rule Language §1.8.
- The eight nights do not establish hidden-case correctness, sustained 30-request burst performance, cold-start readiness or 48-hour availability. The requirement matrix above is the module owners’ tracking record.

### Rerun with the local compiler key

All 44 pytest tests passed in 19.90 s, including live compilation and the disposable PostgreSQL schema test. In a separate localhost HTTP server process, 49 of 50 deliveries passed. Night 03 sequence 2 returned HOLD and the expected balance and facts, but omitted R-DORM-A and ACCOUNT_TAKEOVER. The slowest local fixture response took 5.118 s. Different results across the two processes warrant checking repeated fresh translations of R-DORM-A.

Render again passed all 50 deliveries. Its slowest fixture response took 0.288 s. Both targets correctly declined a fresh balance-threshold case and replayed the same response on duplicate delivery. The earlier R-12 finding remains open.

### Approved R-12 and Night 03 changes

The updated branch passed all 45 pytest tests and all 50 localhost fixture deliveries. The slowest local delivery took 4.834 seconds. With compilation deliberately unavailable, localhost returned the required 422 on start and duplicate, then applied the default on the next payment. The update failure and retention of the previous ruleset passed in the unit suite.

Three fresh compiler processes preserved the explicit negation and both hour bounds in R-DORM-A. The earlier missed match was not reproduced. The existing Render deployment passed all 50 fixture deliveries. Verification of the updated code on Render awaits deployment by the deployment owner.

Local Night Watch hardening on the audit branch: R-03 has 15 additional HTTP fact cases. The 50 existing deliveries, including all seven exact Night 0 bodies, passed with offline rule fixtures. See LOOP_STATE.md for round results.
