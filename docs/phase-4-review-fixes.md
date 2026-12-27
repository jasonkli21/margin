# Phase 4 review fixes and verification

Companion to the [independent findings](phase-4-independent-review.md). All exercises used synthetic local data.

## Implementation decisions

- **F1** — Forecast 1.0.1 compounds the baseline sum before division. The workspace excludes actuals beyond the business-local current month, leaving explicit manual projections available. A published current month is eligible. Tracking 1.0.1 carries the selected basis even with no matches. Earlier snapshots can omit it. Frozen assumptions use the saved baseline. The editor clears recurring confirmations on relevant changes and surfaces newly available actuals.
- **F2** — Cash 1.0.1 rejects the paid flag on a repeating series. Skip a paid occurrence by date. Changing the event list or invoice resets the replacement choice. Server-side validation projects invoice amounts, zones and predecessor status, and reads only the base fields needed for alternatives. Saved schedules retain their original flows.
- **F3** — Insights 1.0.1 uses the maximum-gap date, filters supplier impacts to effective recipes, compares share thresholds by integer cross-products and handles the earliest valid month. A replaced bill triggers a review link in place of an obsolete reserve amount and occupies one of the three slots. An insight version change can resurface evidence dismissed under the old engine.
- **F4** — Recipe, price and mix 1.0.1 parse decimal inputs with Decimal and retain exact integer ratios through half-up rounding. Per-serving impact equals the difference of displayed serving costs. Period impact rounds the precise difference times volume once, so multiplying a rounded serving delta may differ. Daily catalog and serving lookups are cached only within one batch. Item and conversion edits discard stale selections. Incomplete coverage and superseded invoice actions are explicit.
- **F5** — File review rejects malformed quoting, non-ISO dates and incomplete delimited PDF items. Each API process permits one concurrent PDF child and returns 429 while busy. Existing supported extraction layouts and saved fields are unchanged. Provider fixtures reject malformed responses, repeated Square line IDs and discounts above gross. No live adapters or credentials were added.
- **F6** — The archive writes workspace records in save order without exposing a global counter. Legacy engine identifiers and result values are read directly from snapshots. No migration or historical data rewrite was required. New SQL tests require PostgreSQL 42501 for foreign scope and author violations and 23503 for a foreign parent. The original rollout evidence remains intact.

## Observed verification

On arm64 macOS with Python 3.13, Node 24, pnpm 11, the Firebase demo emulator and isolated PostgreSQL 16 containers:

- Repeated `make contracts` and verified identical checksums across all four generated files. Reviewed the OpenAPI and TypeScript changes for engine defaults, tracking basis and the stale schedule reference. Catalog and sample stayed byte-identical.
- Ran the repository formatters and `make migration-check check test build`. Head 006, lint, strict typing, formatting, 94 Python tests, seven web tests and the production build passed. Starlette TestClient deprecation and Rollup annotation warnings remain.
- Applied migrations to a fresh database. Separately seeded 005 with the archived Phase 3 code at `cdf7082`, upgraded to 006 and compared the entire outcome response under the restricted runtime, including the −$440 profit gap.
- Ran `make e2e` in Chrome against the compiled SPA. All 11 journeys passed. The two Phase 4 journeys check 1360 and 375 px widths, keyboard preview, error recovery, corrections, exports, invoice review, menu costs, cash alternatives, coverage and sign-out.
- Built a separate image and ran `make smoke` on the isolated network. Health passed after startup retries, along with SPA fallback, immutable asset caching and JSON API 404. Parsed the first synthetic invoice in the non-root image with networking disabled.
- Repeated `scripts/drill.py` on fresh fenced databases, including emulator deletion, pre-closure and post-purge restores, repeated deletion replay and control-owner comparisons. Final snapshot age was 1.93 seconds and restore plus verification took 0.88 seconds.
- Ran `scripts/benchmark.py` with ten synthetic owners, ten threads, one warm-up and 30 measured requests per endpoint. Warm p95 was 33 ms for overview, 35 ms for a full decision preview, 37 ms for a 12-month projection, 104 ms for 260 cash events over 91 days, 93 ms for extraction of 500 POS rows and 2,197 ms for a 2,000-row statement import. Overview excludes the separate insights call.

## Remaining limits

Synthetic regression gates passed. Keep real customer use blocked pending [pilot validation](phase-3-pilot.md). The local timings do not establish hosted capacity or recovery objectives. Validate high-cardinality histories, PDF isolation and per-identity throttling under hosted concurrency, the 24 MiB archive fallback, assistive technology and physical devices. Confirm independent accounting review, provider sandbox behavior, hosted authentication, protected deletion evidence, retention monitoring and backup expiry before onboarding owners.
