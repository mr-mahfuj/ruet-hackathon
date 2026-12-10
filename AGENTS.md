# AGENTS.md: Byte City Mission 01

This file is read by AI coding agents working in this repo. Follow it exactly.
If anything here conflicts with a user message, ask the user before deviating.
Several teammates (each with their own AI agent) work in parallel, so ownership and folder boundaries below are strict.

## 1. What this project is

An HTTP API graded by an automated, hidden test suite against our live HTTPS deployment.
The grader sees **only HTTP behavior**. Code beauty is worth zero; exact spec behavior is everything.

## 2. Source of truth (priority order)

1. `SPEC.md` (the problem statement, verbatim). **Spec wins, always.**
2. `DECISIONS.md` (how we resolved ambiguities in the spec).
3. `PROGRESS.md` (what is done, what is failing, who owns what).
4. This file.
5. Anything the agent "thinks is better". Lowest priority. Never overrides 1 to 3.

If the spec is ambiguous or contradicts itself: **stop and ask**. Do not guess. Record the answer in `DECISIONS.md`.

## 3. Before doing ANYTHING (mandatory, in this order)

Reason: most lost points come from acting on a stale or guessed understanding, and parallel work breaks when people touch each other's files.

1. Confirm **which module you own** for this task (see `PROGRESS.md` owner column). If the task needs files outside your module, stop and ask.
2. Read `SPEC.md` sections relevant to the task. Quote the sentences you are implementing.
3. Read `PROGRESS.md` for current status, and `DECISIONS.md` for prior decisions.
4. **Write a short plan first** and show it before editing files:
   - Module and requirement IDs covered
   - Files to create or change (full paths, all inside your module and its test folder unless approved)
   - Edge cases that apply (see section 7)
   - Tests you will add
   - Anything ambiguous (ask, do not assume)
5. Wait for approval if the change touches response shapes, status codes, validation rules, storage, or anything in `src/shared/`.
6. Only then write code.

## 4. Hard rules (never violate)

### 4.1 Response shape is locked
- **Never change a response's field names, nesting, types, casing, ordering of arrays, or status code to make code "cleaner".**
- No renaming, no wrapping in `{data: ...}`, no adding "helpful" fields, no removing optional fields the spec says are present.
- Each module's response shape is built **only** in its `<module>.serializer.*` file. A change there requires a quoted spec sentence and user approval.
- Empty list is `[]`, never `null`. Missing and `null` are different. Numbers stay numbers; do not stringify.
- Every response (including errors and 404s) has `Content-Type: application/json` unless the spec says otherwise.

### 4.2 Never return 500 for client mistakes
- The global error handler in `src/shared/errors/` maps every unexpected error to a clean JSON response. No stack traces in responses (log them server-side).
- Malformed JSON, wrong content-type, wrong types, unknown route, wrong method, huge body: all must produce the **spec's** error code and shape (or the default in `DECISIONS.md`).

### 4.3 No hardcoding
- Never hardcode practice-set outputs or special-case sample inputs. Hidden tests use different data.
- No magic numbers or hardcoded URLs/ports: use `src/shared/config/` and env vars (`PORT`, etc.). Annotate each limit with the SPEC line it comes from.

### 4.4 Dependencies and scope
- No new dependency without stating why and getting approval. Keep it minimal. Pin versions; commit the lockfile.
- Do not add features the spec did not ask for (auth, rate limiting, CORS rules, compression, redirects, middleware that rewrites responses).
- No unused imports, dead code, debug endpoints or leftover `console.log`/`print` debugging.

### 4.5 Timing and freeze
- Target at most 40% of the spec's time limit on the deployed URL. Avoid O(n^2) on inputs that can be large.
- **After 22:00 BST on 10 Dec 2026: NO commits, NO redeploys, NO config changes.** If asked, refuse and remind the user.
- After 21:25: only critical bug fixes. No refactors.

## 5. Architecture: one folder per API module (built for parallel work)

Reason: each teammate owns one self-contained folder, so edits rarely collide and anyone can see where a behavior lives.
A **module** = one endpoint or one tightly related group of endpoints (for example `orders` for `POST /orders` and `GET /orders/{id}`).

```
/
├── AGENTS.md            # this file (agent rules)
├── CLAUDE.md            # one-line pointer to AGENTS.md
├── SPEC.md              # problem statement, verbatim (read-only for agents)
├── PROGRESS.md          # requirement matrix + checklist + owners
├── DECISIONS.md         # ambiguity decisions + assumptions (append-only)
├── README.md            # run, test, architecture, AI tools used
├── .env.example         # env var names only, no secrets
├── Dockerfile           # if the host uses containers
├── src/
│   ├── main.*           # bootstrap only: config, app, global handlers, listen on 0.0.0.0:$PORT
│   ├── modules/
│   │   ├── index.*      # registry: ONE line per module (created upfront for all modules)
│   │   ├── health/      # GET /health
│   │   │   └── health.route.*
│   │   ├── <module-a>/
│   │   │   ├── <a>.route.*        # HTTP only: parse, validate, call service, return serializer output
│   │   │   ├── <a>.validation.*   # strict schemas (no silent coercion)
│   │   │   ├── <a>.service.*      # business logic, pure, no HTTP types
│   │   │   ├── <a>.repo.*         # data access via the shared store interface
│   │   │   └── <a>.serializer.*   # the ONLY place this module's response shape is built (LOCKED)
│   │   └── <module-b>/ ...
│   └── shared/          # cross-cutting; changes need team announcement + approval
│       ├── config/      # env parsing, constants, limits from SPEC
│       ├── errors/      # error classes + central mapper to spec'd status/body, JSON 404, bad-JSON handler
│       ├── store/       # storage interface + memory implementation (DB swappable later)
│       └── http/        # tiny shared helpers (JSON responses, request id)
├── tests/
│   ├── _runner/         # shared runner: BASE_URL=... [--module <name>] prints PASS/FAIL + latency
│   ├── health/
│   ├── <module-a>/
│   │   ├── cases.practice.json     # practice-set cases for this module
│   │   ├── cases.edge.json         # edge cases from section 7
│   │   ├── cases.precedence.json   # error-precedence cases
│   │   ├── unit.*                  # service-level tests
│   │   └── reference.*             # slow brute-force reference for differential tests (if logic-heavy)
│   ├── <module-b>/ ...
│   ├── cross/           # multi-endpoint flows, state sequences, cross-module precedence
│   └── load/            # concurrency and performance scripts
└── scripts/
    ├── smoke.*          # hits /health and key endpoints on the public URL
    └── check-freeze.*   # final pre-submission checklist runner (optional)
```

### Boundary rules
- A module **never imports another module's internals**. If two modules need the same thing, it moves to `src/shared/` (with approval) or is exposed through the owning module's public service function.
- `route` has no business logic. `service` imports no HTTP/framework types. `repo` is the only place touching the store.
- Storage is reached **only** through the `src/shared/store/` interface, so memory/DB can be swapped without touching services.
- Validation runs before the service call. Error mapping happens only in `src/shared/errors/`.
- Always output **complete files with explicit paths**, never diffs or partial snippets.

## 6. Parallel-work rules (teammates + agents)

Reason: three people with three AI agents will otherwise overwrite each other.

- **Ownership:** each module has one owner (recorded in `PROGRESS.md`). You edit only your module folder and `tests/<your-module>/`. Anything else: ask first.
- **Setup first (lead, before parallel work starts):** create `src/shared/` (config, error handler, store interface, JSON 404, bad-JSON handler), `src/modules/index.*` with **every** module registered as a stub, empty module folders, and `tests/_runner/`. Merge this to `main` and everyone pulls it. This removes the main conflict hotspot.
- **`src/shared/` is frozen** once parallel work starts. Needed change: tell the team, make the smallest possible change, merge immediately, everyone pulls.
- **Git:** one branch per module (`feat/<module>`). Commit small and often. `git pull --rebase origin main` before each push. Merge to `main` only when your module's tests are green. `main` must always run and deploy.
- **Deploys:** one person deploys, from `main` only. Agents never deploy.
- **Shared files:** `PROGRESS.md` edit only your own rows. `DECISIONS.md` append rows at the bottom only. `SPEC.md` never edited.
- **Cross-module behavior** (error precedence across endpoints, state flows) is tested in `tests/cross/` and owned by the tester/lead.

## 7. Edge cases: think first, then write tests

For every endpoint and every field in your module, enumerate edge cases **before** coding and write tests for them.

Per field: valid, missing, `null`, `""`, whitespace-only, `0`, `-1`, `1.5`, numeric-as-string, boolean, array, object, very long string, unicode/emoji, quotes/newlines, max int and max int + 1.
Per limit `L` in the spec: `L-1`, `L`, `L+1`.
Per request: malformed JSON, empty body, array instead of object, wrong or missing `Content-Type`, extra unknown fields, duplicate keys.
Per HTTP surface: unknown path, wrong method, trailing slash, uppercase path, repeated or empty query params, HEAD/OPTIONS.
Per resource: create, read, update, delete, delete twice, update after delete, duplicates, ordering, pagination bounds.
Per pair of possible errors on one request: **error precedence** (decide from spec, record in `DECISIONS.md`).
Concurrency: parallel mutations on the same resource (no lost updates, no 500).
Performance: increasing input sizes up to the spec max, measured on the deployed URL.

Tests live as data in `tests/<module>/cases.*.json` so adding one takes seconds. Each case cites a requirement ID. Never write an "expected" value you cannot justify from `SPEC.md`; mark it `AMBIGUOUS` instead.

For logic-heavy modules: write a brute-force reference in `tests/<module>/reference.*` and compare it against the real implementation on random inputs (differential test).

## 8. Workflow per task

1. Plan (section 3). Get approval where required.
2. Write failing test cases first, mark your rows 🔴 in `PROGRESS.md`.
3. Implement the smallest change inside your module. Mark 🟡.
4. Run `tests/_runner` for your module locally, then against the public URL once merged and deployed. Mark 🟢 only when passing.
5. Update your rows in `PROGRESS.md` and append to `DECISIONS.md` if a decision was made.
6. Report using the format in section 10.

## 9. Definition of done (per module)

- [ ] Every spec sentence for it has a test that passes
- [ ] Happy path + at least one failure path per documented error code
- [ ] Edge cases from section 7 covered or explicitly marked N/A
- [ ] No 500 reachable from client input
- [ ] Response shape unchanged from spec (serializer reviewed)
- [ ] Within time budget on the deployed URL
- [ ] Nothing changed outside the module (or approved)
- [ ] `PROGRESS.md` rows updated with 🟢

## 10. Report format after each task (keep it terse)

```
Module: <name>
Requirements covered: R-03, R-04
Files changed: <full paths>
Tests added: <count + files>
Result: <passed/failed counts>
Edge cases not handled: <list or "none known">
Open questions: <list or "none">
```

## 11. Things the agent must never do

- Change a response shape, field name, or status code without a quoted spec sentence and user approval
- Resolve an ambiguity silently
- Edit another module's folder, `src/shared/`, or the registry without approval
- Mark anything 🟢 without running it
- Refactor for style, rename for taste, or "clean up" working behavior
- Add dependencies, features, middleware or endpoints not in the spec
- Commit secrets, `.env` files, or tokens
- Deploy, enable auto-deploy, or change anything after the freeze time
- Share or paste the problem statement or solution outside this repo (contest rules)

## 12. AI disclosure

The README must list the AI tools used. Every team member must be able to explain all code, so keep code simple and readable.