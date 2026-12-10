# DECISIONS.md

Every ambiguity in SPEC.md and how we resolved it. Agents: never decide silently; ask, then record here.

| # | Date/time | Ambiguity (quote spec sentence) | Options considered | Decision | Who approved |
|---|---|---|---|---|---|
| D-01 | | | | | |

## Error precedence (when more than one error applies)

Order we apply, top wins (fill from spec; ask if unclear):

1. Malformed JSON / wrong content-type
2. Validation errors
3. Not found
4. Conflict / state errors

## Assumptions to list in README

- (none yet)
