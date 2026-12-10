# DECISIONS.md

Every ambiguity in SPEC.md and how we resolved it. Agents: never decide silently; ask, then record here.

| # | Date/time | Ambiguity (quote spec sentence) | Options considered | Decision | Who approved |
|---|---|---|---|---|---|
| D-01 | 2026-12-10 19:20 | Several rules match and none stops: "reason_codes: From the matched rules … Order matters." (§8.2); "any matched DECLINE rule has freeze" (§10.2 step 6) | Most severe / last match / first match | Most severe decision wins (DECLINE > HOLD > APPROVE). reason_codes = reasons of matched rules in evaluation order, duplicates and NONE removed, `["NONE"]` if empty. Freeze when final is DECLINE and any matched DECLINE rule freezes. Code: `combine()` in `src/modules/rules/rules_engine.py` | Mrinmoy |
| D-02 | 2026-12-10 19:20 | "You may use … any way of reading the rules: a hand-written parser, a local model or an AI API" (§2) | Puku gateway / Claude API / hand parser | Puku AI gateway (Anthropic Messages compatible), stdlib `urllib`, no new dependency. Needs `PUKU_API_KEY` on the host. Disabled rules are not compiled. | Mrinmoy |

| D-03 | 2026-12-10 19:50 | "Each invalid test event has exactly one problem." (§8.4) | Any fixed order | Check order: MALFORMED_JSON → type missing/non-string → UNKNOWN_TYPE → MISSING_FIELD → INVALID_FIELD → UNKNOWN_SESSION → UNKNOWN_ACCOUNT → PAYLOAD_MISMATCH / STALE_SEQ. Duplicates are compared ignoring `received_at` ("no pipeline step uses it", §7.2). | Mrinmoy |
| D-04 | 2026-12-10 19:50 | Where night state lives | In memory / PostgreSQL schema on dev | In memory, one process (`src/modules/decide/decide_repo.py`). Faster and finishable in time. **Host must run a single worker.** A restart loses nights in progress. | Mrinmoy |
| D-05 | 2026-12-10 19:50 | "The expected answer is always the ACK" for SESSION_START / RULES_UPDATE (Rule Language §1.8); gateway latency measured 2–7 s per call | Compile inside the request (422 on timeout) / ACK at once and compile in the background | ACK at once; compile in the background (20 s budget). A money event waits for the ruleset in force for it, up to 6.8 s after its own arrival, else uses the last ready ruleset. A failed compile keeps the previous ruleset (default only after SESSION_START), as §1.8 says. We never send 422. | Mrinmoy |

## Error precedence (when more than one error applies)

Order we apply, top wins (fill from spec; ask if unclear):

1. Malformed JSON / wrong content-type
2. Validation errors
3. Not found
4. Conflict / state errors

## Assumptions to list in README

- (none yet)

## Verification note for D-05 (10 December 2026)

Rule Language §1.8 requires a compilation failure to return HTTP 422, consume the sequence turn and replay the same 422 on duplicate delivery. The expected ACK described in the scoring paragraph applies to a successful translation. During the audit the local service lacked its compiler key, acknowledged SESSION_START and then approved a payment that the supplied rule would decline. D-05 therefore leaves R-12 open. The module owner should review D-05 before changing the response behavior.

## D-06 — compilation failure response (supersedes D-05)

Approved by the user on 10 December 2026. Rule Language §1.8 requires compilation to finish within the request. Install the ruleset on success and ACK. On compilation failure or timeout return HTTP 422 with COMPILATION_FAILED and consume the sequence turn. Replay the stored response on duplicate delivery. A failed start retains the default and a failed update retains the previous ruleset.
