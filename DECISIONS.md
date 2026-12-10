# DECISIONS.md

Every ambiguity in SPEC.md and how we resolved it. Agents: never decide silently; ask, then record here.

| # | Date/time | Ambiguity (quote spec sentence) | Options considered | Decision | Who approved |
|---|---|---|---|---|---|
| D-01 | 2026-12-10 19:20 | Several rules match and none stops: "reason_codes: From the matched rules … Order matters." (§8.2); "any matched DECLINE rule has freeze" (§10.2 step 6) | Most severe / last match / first match | Most severe decision wins (DECLINE > HOLD > APPROVE). reason_codes = reasons of matched rules in evaluation order, duplicates and NONE removed, `["NONE"]` if empty. Freeze when final is DECLINE and any matched DECLINE rule freezes. Code: `combine()` in `src/modules/rules/rules_engine.py` | Mrinmoy |
| D-02 | 2026-12-10 19:20 | "You may use … any way of reading the rules: a hand-written parser, a local model or an AI API" (§2) | Puku gateway / Claude API / hand parser | Puku AI gateway (Anthropic Messages compatible), stdlib `urllib`, no new dependency. Needs `PUKU_API_KEY` on the host. Disabled rules are not compiled. | Mrinmoy |

## Error precedence (when more than one error applies)

Order we apply, top wins (fill from spec; ask if unclear):

1. Malformed JSON / wrong content-type
2. Validation errors
3. Not found
4. Conflict / state errors

## Assumptions to list in README

- (none yet)
