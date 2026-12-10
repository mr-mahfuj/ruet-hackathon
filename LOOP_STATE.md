# Night Watch hardening loop

Current checkpoint: Round 1 complete. Round 2 pending. See NEEDS_HUMAN.md for open decisions.

The 50 deliveries include Night 0 (7) and seven scenarios (43). Local engine replay uses hand-translated compiler fixtures. The existing scenario runner checks explanation presence and type. Semantic fidelity requires a separate review. Night 0 additionally requires literal equality.

## Delivery audit

Delivery numbers are file positions. Each row cites SPEC.md. For rule-driven rows, Rule Language §§1.2–1.6 and §2 define the named predicates, facts and windows.

| Night / delivery | Status | Derivation | Spec reference |
|---|---|---|---|
| 0 / 1 | VERIFIED | Start P-03 | §8.2 “For every non-money event, the correct response is:” |
| 0 / 2 | VERIFIED | First failed login | §8.2 “For every non-money event, the correct response is:” |
| 0 / 3 | VERIFIED | Second failed login | §8.2 “For every non-money event, the correct response is:” |
| 0 / 4 | VERIFIED | SIM swap | §8.2 “For every non-money event, the correct response is:” |
| 0 / 5 | VERIFIED | Update installs R-2 | §8.2 “For every non-money event, the correct response is:” |
| 0 / 6 | VERIFIED | Two failed logins, swap 15 min ago, new payee, no earlier outgoing: only R-ATO-03 holds; 80000 − 15000 = 65000 | §10.1 “`APPROVE` on a money-out event debits the amount. `HOLD` reserves it, which lowers the available balance until an analyst decides. `DECLINE` changes nothing.” |
| 0 / 7 | VERIFIED | End | §8.2 “For every non-money event, the correct response is:” |
| 1 / 1 | VERIFIED | Start | §8.2 “For every non-money event, the correct response is:” |
| 1 / 2 | VERIFIED | 25000 − 50 = 24950; no earlier cards | §10.1 “`APPROVE` on a money-out event debits the amount. `HOLD` reserves it, which lowers the available balance until an analyst decides. `DECLINE` changes nothing.” |
| 1 / 3 | VERIFIED | 24950 − 80 = 24870; earlier maximum 50 | §10.1 “`APPROVE` on a money-out event debits the amount. `HOLD` reserves it, which lowers the available balance until an analyst decides. `DECLINE` changes nothing.” |
| 1 / 4 | VERIFIED | Two small cards, maximum 80; first stop declines and freezes | §10.1 “`APPROVE` on a money-out event debits the amount. `HOLD` reserves it, which lowers the available balance until an analyst decides. `DECLINE` changes nothing.” |
| 1 / 5 | VERIFIED | Frozen balance remains 24870 | §10.5 “Every later money-out event from a frozen account is declined at step 2. Money coming in is not affected.” |
| 1 / 6 | VERIFIED | 24870 + 10000 = 34870 | §10.1 “Money coming in is always credited, even into a frozen account.” |
| 1 / 7 | VERIFIED | End | §8.2 “For every non-money event, the correct response is:” |
| 2 / 1 | VERIFIED | Start | §8.2 “For every non-money event, the correct response is:” |
| 2 / 2 | VERIFIED | 50000 − 30000 = 20000 reserved for new payee | §10.1 “`APPROVE` on a money-out event debits the amount. `HOLD` reserves it, which lowers the available balance until an analyst decides. `DECLINE` changes nothing.” |
| 2 / 3 | VERIFIED | 25000 exceeds available 20000 | §10.2 “3. **Funds.** Available balance lower than `amount`: `DECLINE` with `["INSUFFICIENT_FUNDS"]`.” |
| 2 / 4 | VERIFIED | Second matching hold exceeds capacity; 20000 − 20000 = 0 | §10.2 “5. **Hold capacity.** The decision is `HOLD` and this hour's capacity is used up: the decision becomes `APPROVE` and `reason_codes` becomes `["HOLD_CAPACITY_EXCEEDED"]`. `matched_rules` does not change.” |
| 2 / 5 | VERIFIED | Release 30000 and confirm payee | §8.2 “For every non-money event, the correct response is:” |
| 2 / 6 | VERIFIED | Confirmed payee declined; 30000 remains | §10.1 “`APPROVE` on a money-out event debits the amount. `HOLD` reserves it, which lowers the available balance until an analyst decides. `DECLINE` changes nothing.” |
| 2 / 7 | VERIFIED | End | §8.2 “For every non-money event, the correct response is:” |
| 3 / 1 | VERIFIED | Start | §8.2 “For every non-money event, the correct response is:” |
| 3 / 2 | UNJUSTIFIED (multi-match combination) | Both hold; A precedes B by id; disabled balance rule skipped; 15000 × 100 / 1 = 1500000; 100000 − 15000 = 85000 | §10.1 “`APPROVE` on a money-out event debits the amount. `HOLD` reserves it, which lowers the available balance until an analyst decides. `DECLINE` changes nothing.” |
| 3 / 3 | VERIFIED | End | §8.2 “For every non-money event, the correct response is:” |
| 4 / 1 | VERIFIED | Start | §8.2 “For every non-money event, the correct response is:” |
| 4 / 2 | VERIFIED | 5000 + 40000 = 45000 | §10.1 “Money coming in is always credited, even into a frozen account.” |
| 4 / 3 | VERIFIED | One sender, outgoing sum 5000; internal credit raises receiver to 50000 | §10.1 “`APPROVE` on a money-out event debits the amount. `HOLD` reserves it, which lowers the available balance until an analyst decides. `DECLINE` changes nothing.” |
| 4 / 4 | VERIFIED | Second distinct sender, sum 10000; hold leaves 20000 | §10.1 “`APPROVE` on a money-out event debits the amount. `HOLD` reserves it, which lowers the available balance until an analyst decides. `DECLINE` changes nothing.” |
| 4 / 5 | VERIFIED | No payee; current 45000 included, one agent; decline leaves receiver at 50000 | §10.1 “`APPROVE` on a money-out event debits the amount. `HOLD` reserves it, which lowers the available balance until an analyst decides. `DECLINE` changes nothing.” |
| 4 / 6 | VERIFIED | End | §8.2 “For every non-money event, the correct response is:” |
| 5 / 1 | VERIFIED | Start | §8.2 “For every non-money event, the correct response is:” |
| 5 / 2 | VERIFIED | Add payee | §8.2 “For every non-money event, the correct response is:” |
| 5 / 3 | VERIFIED | Latest add 10 min ago; first paid two calendar days ago; earlier memo missing; stop at first rule; 120000 − 25000 = 95000 | §10.1 “`APPROVE` on a money-out event debits the amount. `HOLD` reserves it, which lowers the available balance until an analyst decides. `DECLINE` changes nothing.” |
| 5 / 4 | VERIFIED | End | §8.2 “For every non-money event, the correct response is:” |
| 6 / 1 | VERIFIED | Unknown night | §8.4 “The `session_id` has had no `SESSION_START`.” |
| 6 / 2 | VERIFIED | Start | §8.2 “For every non-money event, the correct response is:” |
| 6 / 3 | VERIFIED | Unknown event type | §8.4 “`type` is not one of the event types.” |
| 6 / 4 | VERIFIED | Invalid bill amount | §8.4 “A field has the wrong type or an impossible value: non-integer or non-positive amount, unknown rail, a malformed timestamp, and so on.” |
| 6 / 5 | VERIFIED | Unknown source | §8.4 “A money event's `account_id`, or the `counterparty.account_id` of an `INTERNAL` transfer, is not in `config.accounts`.” |
| 6 / 6 | VERIFIED | Required field absent | §8.4 “A required field is absent, or present with the value `null`.” |
| 6 / 7 | VERIFIED | Invalid requests consumed no turn; 50000 − 500 = 49500 | §10.1 “`APPROVE` on a money-out event debits the amount. `HOLD` reserves it, which lowers the available balance until an analyst decides. `DECLINE` changes nothing.” |
| 6 / 8 | VERIFIED | Same seq with changed payload | §8.4 “A `seq` you already have arrives with a different payload.” |
| 6 / 9 | VERIFIED | End | §8.2 “For every non-money event, the correct response is:” |
| 7 / 1 | VERIFIED | Start | §8.2 “For every non-money event, the correct response is:” |
| 7 / 2 | VERIFIED | Device change | §8.2 “For every non-money event, the correct response is:” |
| 7 / 3 | VERIFIED | Password reset | §8.2 “For every non-money event, the correct response is:” |
| 7 / 4 | VERIFIED | Reset 5 min ago by CALL_CENTER, change 10 min ago; 75000 − 20000 = 55000 | §10.1 “`APPROVE` on a money-out event debits the amount. `HOLD` reserves it, which lowers the available balance until an analyst decides. `DECLINE` changes nothing.” |
| 7 / 5 | VERIFIED | Replace rules | §8.2 “For every non-money event, the correct response is:” |
| 7 / 6 | VERIFIED | Replay original hold after replacement | §6 “The same event may reach you more than once (same `seq`, same payload). Answer a duplicate with exactly the response you gave that `seq` the first time, even if the rules have changed since.” |
| 7 / 7 | VERIFIED | End | §8.2 “For every non-money event, the correct response is:” |

Baseline before changes: uncredentialed pytest 37 passed, 6 failed (gateway-dependent fixtures returned 422), 2 skipped. Literal Night 0 replay 6/7 before scalar rendering fix. After fix: golden 7/7, offline scenario replays 43/43. Prior runner skipped equality for explanation; §14 says “the exact expected status and body.” Now the entire golden body is compared. Golden data unchanged.

Round 1 plan — Facts, R-03. Under tests/decide add cases.facts.json and test_hardening.py. Start a night, process an earlier transfer, replace rules, then query a single fact through a compiled condition. Exercise inclusive and exclusive endpoints, key applicability, current-event participation, amount precision, empty values, latest memo and timestamps. Verify all graded fields.

Round 1 | area: Facts | time (Dhaka): 20:58  
Cases added: 15 (ambiguous: 0)  
Failures: A(code) 0, B(test) 0, C(ambiguous) 0 during the round. Phase 0 fixed the literal explanation mismatch.  
Full suite: Night0 7/7, original50 50/50 inclusive, new 15/15. Pytest 58 passed, 2 skipped (gateway and PostgreSQL). Run with `python -m pytest -p tests.decide.offline_scenarios`.  
Needs human: H-01. Clean-area streak: 1. Open failures: none in offline suite.  
Checklist: Facts sampled (15); rules, concurrency, ordering, consequences, ledger, idempotency, validation, isolation pending (0 each).

## Final handoff · 20:59 Dhaka, 10 December 2026

Stopped at the user's wrap-up request. One round completed. Facts gained 15 cases. All other areas gained zero. No unfinished round was staged. Final local verification of commit 5c407c6: 58 passed, 2 skipped in 1.61 s. The skipped checks require a live gateway credential and an opted-in disposable PostgreSQL database.

Phase 0 fixed one explanation mismatch and strengthened one golden test; no original expected body or golden data changed. The audit classified 49 deliveries VERIFIED and one UNJUSTIFIED in part (Night 03 delivery 2, H-01 in NEEDS_HUMAN.md). No contradictory expected values were found. Rule translation, hosted concurrency and latency remain unverified by this run.

The deployment owner should review and integrate the audit branch into main, deploy one worker from main, then verify the served revision, health, a fresh Night 0 replay and a bounded live compilation. SESSION_START provides accounts and balances; the running implementation uses in-memory state and needs no database seed. Keep the host available through 22:00 Dhaka on 12 December. Submit the HTTPS base URL, accessible GitHub repository and explanation video before 22:00 Dhaka on 10 December.
