# Phase 3 implementation and local evidence

**Ready for independent review.** P1–P8 run locally on synthetic data. This is the implementer's verification. Independent review remains a separate task.

**Blocked for real customer data.** See the [pilot checklist](phase-3-pilot.md) for required evidence and the [operations runbook](phase-3-operations.md) for permissions, inventory, schedules, recovery, rollback and incident response. No deployment, shared database change, owner trial or hosted verification took place.

The [handoff](MARGIN_PHASE_3_IMPLEMENTATION.md) arrived untracked and is preserved. The original specifications and previous implementation and review records are unchanged. [README](../README.md) includes a walkthrough.

## Design decisions

- Keep one decision library. List queries derive status using the period pointer and review existence in the same SQL query. Overview links to relevant versions, including older ones. A missing target opens the appropriate statement month or existing draft. Saved versions remain pinned while owners inspect alternatives, corrections and older reviews.
- Actuals 1.0.0 and the planning readers remain in place. Outcome 1.0.0 reads frozen results. It checks local target month, location, reporting zone, known matching basis and statement engine. The application scopes both records to one business. The existing schema enforces USD and one location. Plans saved after the first target publication stay retrospective after a correction. New publication and save timestamps use insertion time after serialization. Older timestamps recorded at transaction start have limited ordering precision in close races.
- Compare operating profit with operating profit. The difference is reported less planned. For cost effects reverse that sign. Whole-month effects use net sales once and sum rounded projected components within each category. A separate allowance releases the unallocated planned fixed step because all reported costs are already in reported categories. It never implies that the expense did not occur. Omit the bridge and flag a mismatch if components cannot reconcile. Block inconsistent headline totals. Percentage-point movement uses a single ratio of cross-products and requires positive sales on both sides.
- Cost matches are a subset of category effects. Match only a unique eligible key, origin, label, category, sign and recurring identity. A CSV needs its original key. Adjustments, ambiguous keys and older components without provenance stay at category level. No matching by effect reference across months. An incremental decision gets only a whole-month profit comparison. The original displacement, costs, contribution and incremental estimate remain separate. An implementation answer conveys no evidence of causal effect.
- Store an immutable outcome snapshot per review with the exact version, revision, timestamp, implementation answer and outcome engine. New answers append. A business lock serializes publication, review, export preparation and closure. Reauthorize after acquiring the lock. Replay precedes the current-target check. New requests for a superseded target receive 409. Reopening a saved review reads its original snapshot.
- Read-only requests use repeatable read. Export preparation also writes an audit event, so it uses a transaction holding the same business lock as all owner writes and cleanup. This serializes preparation with plan creation. It does not page through UI history. A server-side cursor reads explicitly allowed columns in stable order. Bound uncompressed record bytes and final attachment at 24 MiB, returning 413 before streaming on overflow. The limit is a preparation guard, not a process memory ceiling. The database connection closes before serving the byte buffer in chunks. CSV escapes formula-like text, keeps signed numbers numeric and distinguishes effects, totals and matched subsets. ZIP preserves original nested data. No server download directory.
- Migration 005 introduces outcome_reviews, pilot_events and deletion_jobs with forced row security. The first two have scoped inserts and reads. Only privileged functions operate on deletion jobs. The evidence table deliberately outlives its tenant and has no cascading reference. Startup rejects excessive web grants. Closure is a special definer command so a disabled user can replay only the same receipt while their token still verifies. It derives the subject from the verified context, locks and checks the active owner and exact name, audits, creates evidence and deactivates membership atomically. A fingerprint guard prevents recreation after purge. The worker uses a separate role. The service never needs migration or worker credentials.
- Recent authentication uses verified Firebase auth_time with a 300-second default and a 1–900 second configurable window via RECENT_AUTH_SECONDS. Missing, non-integer, future or stale claims fail. The local anonymous emulator cannot challenge a reusable Google credential. Explicit verification gives the same disposable identity a random emulator-only email and password and reauthenticates it. Hosted verification uses the Google popup. Neither action submits closure. The UI clears private queries on identity change, ignores stale responses and keeps the closure receipt only in memory.
- Drafts get a seven-day in-app warning and expire after 30 days. Save explicitly renews an unchanged draft under its original ETag. Preview and viewing do not. Receipts expire at 24 hours and events at 90 days. Provider backups, independently protected evidence custody, production scheduling and alerts require external operation.

## API examples

Paths below are relative to an authorized `/api/v1/businesses/{business_id}`. Use UUIDs in place of brackets. All private responses use no-store.

| Request | Result |
| --- | --- |
| `GET /plans?target=2026-02` | Matching versions with outcome status |
| `POST /comparisons` with `{"versions":["<version>"],"revision":"<target>"}` | Existing aligned version fields plus outcome. Omit revision for current target. One to three distinct versions with matching mode, baseline and target |
| `GET /outcomes/{version}` | Current comparison, draft link when waiting, review history. Optional revision pins an actual. Optional review selects the frozen review |
| `POST /reviews` with `{"version_id":"<version>","revision_id":"<actual>","status":"Implemented"}` | Append one review with Idempotency-Key |
| `GET /export?scope=statement&revision=<actual>` | Statement CSV |
| `GET /export?scope=comparison&versions=<version>&review=<review>` | Historical comparison CSV. For alternatives repeat versions and omit review. An optional revision pins a shared target |
| `GET /export?scope=account` | Recent sign-in required. ZIP with margin-1 manifest and 13 JSON files |
| `POST /exports/{ref}/completed` | Deduplicated client acknowledgment using X-Export-ID from preparation |
| `DELETE` at the business path with `{"name":"Test Cafe"}` | Recent sign-in and Idempotency-Key required. 202 confirms disablement and queues purge. It does not certify provider deletion |

## Observed verification

On macOS with standalone Node 24, pnpm 11, Python 3.13, demo Firebase Auth, Chrome and disposable PostgreSQL 16 containers, used environment overrides with `make -e` to leave the developer database alone. The original head 004 passed 52 Python and five web tests. Upgraded that populated database and checked fresh installations at 005. Existing Phase 2 browser workflows and both planning modes still pass.

| Boundary | Local result |
| --- | --- |
| P1–P4 | Original API, domain and owner tests cover scoping, setup, CSV controls, signed reversals, publication and bridge. Chrome includes empty states, phone deficit, stale settings and correction history |
| P5–P7 | Planning, decision and browser suites cover ceilings, mixed drivers, capacity, signed adjustments, alternative selection, stale editor recovery, immutable versions, model upgrade and reviewed rebase |
| P8 finance | Independent January–February fixture yielded $2,000 baseline, $2,700 planned and $2,260 reported. Effects were −$200 sales, +$120 ingredients, −$200 payroll, −$60 rent and −$100 marketing. Reported margin 20.93% versus 24.55% planned, −3.62 points. Profit rose $260 versus baseline and fell $440 short of plan. Corrected rent produced $2,160 and −$540. Original review retained −$440 and pinned CSV was byte-identical. Shift estimate −$600, resulting $1,400 and reported gap +$860. Realized shift return remains unknown |
| P8 history and access | Tests cover concurrent correction, replay, changed request payloads, scope reset after commit and rollback, denial of direct job access, foreign export and review IDs, closure racing draft creation, old sessions, event counts and draft/receipt expiry. Parsed ZIP counts and 51-version archive with competing creation. Exercised size rejection using a reduced test cap |
| Contracts and build | Repeated `make contracts` matched checksums for OpenAPI, TypeScript, catalog and sample. Only OpenAPI and TypeScript changed. Ruff, mypy, ESLint, TypeScript, Prettier and `make check test build` passed. 61 Python and five Vitest tests. Starlette TestClient deprecation and Rollup annotation warnings remain |
| Browser and image | `PW_CHANNEL=chrome make -e e2e` passed nine journeys against the compiled SPA. Inspected 375 and 1360 px outcome screens, tested keyboard type-ahead and focus, 200% CSS zoom, downloading, reauthentication, cancel, closure and a second owner. `make smoke` with an isolated SMOKE_NETWORK passed health after startup retries, SPA deep link, immutable JS and JSON API 404 |
| Restore | Two synthetic owners, real pg_dump before closure, emulated provider deletion, expired claim and retry, isolated pg_restore, missing and stale evidence rejected, replay twice, zero deleted tenant rows, scoped control reports, settings, plan and review equal. Final drill snapshot age 1.18 seconds and restore plus verification 0.80 seconds, within local 24-hour and eight-hour objectives. This tiny drill excludes hosted provisioning, operator response and large backups |

### Warm local latency

Ran `PYTHONPATH=apps/api/src:apps/api/tests BENCH_PORT=18754 .venv/bin/python scripts/benchmark.py` against a single loopback Uvicorn process. Ten worker threads and ten synthetic owners, one warm-up batch per endpoint followed by three batches of ten. Nearest-rank p95 of 30 request-to-response wall-clock observations via HTTPX, including emulator verification and PostgreSQL. Each baseline had one sales and three cost lines. Each multipart import created a new draft from 2,000 one-cent aggregate sales rows. No client rendering or debounce.

| Endpoint | Final warm p95 | Architecture target |
| --- | ---: | ---: |
| Overview | 35 ms | <750 ms |
| Full preview | 41 ms | <400 ms |
| CSV import | 2,074 ms | <5,000 ms |

Cold provider login, hosted latency, sustained throughput, maximum-size archive memory, other browser engines, assistive technology, real Google authentication, accounting and owner validation, protected checkpoint storage, backup expiry and provider disaster recovery remain unverified. The local worker and scripts require explicit operation. No recurring production jobs were installed.
