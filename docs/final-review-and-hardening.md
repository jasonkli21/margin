# Final review and hardening · Phases 1–4

Reviewed `main` at `abad284410c245fed0a67d17d9ee83f686b90268` and verified the changes in this working tree. The only initial change was the untracked [review handoff](MARGIN_FINAL_REVIEW_AND_HARDENING.md). It and the original specifications, plans and release evidence remain intact. See [implementation decisions](hardening-implementation.md) for the new rules and upgrade order.

| Decision | Verdict | Basis |
| --- | --- | --- |
| Synthetic demonstration | **Ready** | The built application carried one owner from manual entry through a reviewed correction, invoice, cash, archive and account closure. Use the [walkthrough](../README.md) on schema 007. |
| Pause active development | **Ready** | The local gates, populated migrations and both recovery paths passed. The cross-product fixture and disposable recovery command are repeatable. No confirmed critical or high defect remains open in the synthetic scope. Recheck dependencies and rerun gates on resumption. |
| Real-customer pilot | **Blocked** | The largest risk is restoring access after deletion if independent evidence is incomplete or lost. Hosted custody, identity, recovery, privacy, accounting, accessibility and owner validation remain open. See [pilot gates](phase-3-pilot.md). |

## Scope and method

Reviewed the 148 tracked files by responsibility, including the four foundational specifications, four phase plans, implementation notes, independent reviews and follow-up fixes, operational guidance, fixtures, generated outputs, locks, workflows and infrastructure. Traced the React editors through the generated transport types, HTTP identity and transaction boundary, scoped gateway, Python calculations, frozen records, downloads, maintenance and recovery. Checked historical claims against code and fresh runs. No live or customer data, provider authorization, deployment or cloud changes.

Environment was macOS arm64, Python 3.13.13, Node 24.24, pnpm 11.25, local Chrome, Docker with OrbStack, dedicated PostgreSQL 16 Alpine on loopback, separate migration/runtime/maintenance roles and demo Firebase Auth. Commands below used `make -e` for isolated environment overrides. Only synthetic owners and new databases were used.

## Findings in priority order

| Severity and state | Reproduction, consequence and cause | Change and evidence |
| --- | --- | --- |
| High · fixed | A runtime insert could supply publication metadata or leave a revision without advancing its period. A restored transaction number alone was insufficient proof that a line belonged to a new revision. This weakened the immutability boundary. | [007](../apps/api/migrations/versions/007_publication.py) restricts inserts, checks the next sequence and enforces linkage at commit. [Runtime checks](../apps/api/src/margin/adapters/permissions.py) cover 20 relations. PostgreSQL denied protected columns, rejected unlinked commit with 23514 and accepted subsequent publication. No historical tampering observed. |
| High · fixed | Skip an occurrence attached to a bill or a settled estimate. The link could consume the estimate while the replacement disappeared, understating payments or receipts. An opening tie also reported a later gap date. | [Cash](../apps/api/src/margin/domain/cash.py) 1.0.2 validates links and keeps the earliest gap. The editor removes inapplicable controls, shows replaced-bill warnings and requires payment verification. Linked skip, cents, tie, alternative and stale replacement tests passed. Existing snapshots retain prior results. |
| High · fixed | Select a historical review after correcting the target, then reload. Component state alone selected the review, so the displayed shortfall changed from $600 to $725. | [Review](../apps/web/src/features/decisions/Review.tsx) pins the plan version and review in navigation. Chrome reload retains $600. The original CSV remained byte-identical through both target and baseline corrections. |
| High · fixed | Replaying a pre-closure backup recorded the recovery time as the purge time. A later replay could accept conflicting timestamps, weakening evidence. | [Replay](../scripts/recovery.py) preserves trusted completion time and refuses conflicts. [Drill](../scripts/drill.py) tested both backups, loss of claim, blocked access, a conflicting time, repeat replay and control-owner history. Independent off-site custody remains open. |
| High · fixed | A temporary identity service failure could look like an expired account and discard work. Router history could also bypass click-only edit protection. | [Auth](../apps/api/src/margin/adapters/auth.py) verifies before checkout. Temporary provider failures and pool exhaustion return 503. [Edit guard](../apps/web/src/features/useEditGuard.tsx) covers navigation, unload and voluntary sign-out. Tests cover 503 then retry, 401 clearing state, Back, previews, multiple tabs and stale saves. |
| Medium · fixed | Summed source controls could exceed a legal line’s width. Nearly equal margins could lose precision. Numeric timestamps could be parsed as local dates. A contradictory gross or loaded subtotal could hide behind a correct profit. | [Statements](../apps/api/src/margin/domain/statements.py) separates control limits, computes ratio differences directly and defines calendar-only input. [Forecast](../apps/api/src/margin/domain/forecast.py) checks component identities. Large-number, reversal, date and reconciliation regressions passed. |
| Medium · fixed | ZIP lines sorted by random ID obscured input order. Negative amounts in the long workspace CSV could be prefixed as text. | [Archive](../apps/api/src/margin/application/exports.py) orders by parent and position. [CSV](../apps/api/src/margin/application/workspace_csv.py) preserves signed numbers and guards free text. Checked a −500000 movement in both sections, formula-like titles and ordered archive rows. |
| Medium · fixed | Open Decisions before Forecast or Menu. A lazy stylesheet reused the grid class and split the next screen. Fast entry after Add line could send an amount into the label. Several controls retained choices across edits. | Scoped decision layout, focused the new input on mount, separated monthly copy choices and reset affected mix and invoice approvals. The [browser journey](../apps/web/e2e/workspace.spec.ts) checks the route sequence, focus, edited due date and narrow layouts. |

## Requirement matrix

Pass means exercised locally with synthetic data. Provider and hosted exceptions are explicit.

| Area | Evidence | Status |
| --- | --- | --- |
| P1 · Business | Sample isolation, local sign-in, one restaurant, zone and basis, settings refresh, new owner after expiry | Pass |
| P2 · Intake | Manual and CSV publication, mappings, subtotals, signs, missing versus zero, replay, replacement, one-cent mismatch and 2,000-row import | Pass |
| P3 · Results | Gross, loaded labor, operating and below-operating totals, reversals, zero sales and long deficits in domain and phone tests | Pass |
| P4 · Change | Signed category effects, reclassification, bridge drill-down, sparse months, foreign revision denial and precise points | Pass |
| P5 · Targets | Confirmed behavior, 70% contribution, $14,285.72 baseline break-even, day and capacity constraints, unavailable denominators | Pass |
| P6 · Decisions | Volume and payroll changes, mixed drivers, price, alternative comparison, delayed preview, shift thresholds and replay after lost response | Pass |
| P7 · Corrections | Rule versions, mapping reuse, original CSV controls, adjustment, old version reader, deliberate rebase and competing saves | Pass |
| P8 · Outcomes | Waiting and incompatible months, partial attribution, review race, pinned history, downloads, recent auth and closure | Pass |
| F1 · Forecast and budget | Cutoff and sparse inputs, compounding, overrides, annual ratios, basis checks, 11 missing months, immutable budget and refreshed forecast | Pass |
| F2 · Cash | 91-day continuity, repeated dates, paid occurrence, deposits and splits, linked bills, timing alternative and deeper later breach | Pass |
| F3 · Insights | Median and equality thresholds, sparse denominators, ranking, dismissal and changed budget evidence after correction | Pass |
| F4 · Menu | Yield, mass conversion, price history, fractional period cost, refunds, partial mapping and unchanged accounting periods | Pass |
| F5 · Intake | Two PDF layouts, CSV review, duplicate and paid replacement, malformed fields, timeout and busy slot. QuickBooks and Square pagination, corrections and refunds | Pass locally · providers fixture-only |
| F6 · Integration | Two restricted owners, rollback and commit reuse, concurrent export and closure, version archive, maintenance retry and fenced restore | Pass locally · hosted controls open |

### Independent owner trace

The [restaurant fixture](../apps/api/tests/test_owner_cycle.py) supplies both the API regression and recovery drill. January sales of $20,000 less $6,000 ingredients, $7,000 payroll and $3,000 rent left $4,000. A 10% volume increase and $500 payroll increase produced $4,900 planned profit. February CSV profit was $4,300. Sales −$500, ingredients +$250, payroll −$150 and marketing −$200 explain the $600 shortfall while profit rose $300 from January. A separate $125 rent adjustment left $4,175 and a $725 gap. The budget signal returned against the new evidence. The earlier review, comparison and forecast remained readable.

The incremental shift produced +$500, $4,500 resulting profit and $4,090.91 required sales. The first actual was $200 lower. Monthly profit cannot establish the shift’s realized contribution. A separate baseline correction and explicit rebase produced $4,400 with the predecessor retained.

A $30 pack at 4 kg and 75% yield cost $1.25 per 125 g portion. At $36 it cost $1.50, reducing contribution by $20 over 80 servings. A returned portion and an unmapped item left coverage incomplete. Changing the reviewed invoice to paid invalidated reuse of the old bill without editing the saved schedule. Cash opened at $6,000 with a $2,500 reserve. The day-two low was $1,000 and the gap $1,500 despite a $5,000 week close. Moving the receipt to day one removed the breach. The later deeper breach had its own maximum-gap date.

## Verification ledger

| Run | Observed result |
| --- | --- |
| Baseline on 006 | Fresh local migration, `make check test build` and `make e2e` passed with 94 Python, 7 web and 11 Chrome tests. These checks missed the navigation-order and review-reload defects. |
| Formatting and contracts | Ruff format on apps/api and scripts, Prettier on web source and browser tests. Two `make contracts` runs matched SHA-256 for all four outputs. OpenAPI changed two control patterns, the cash default and 36 service-error responses. TypeScript reflects the default and errors. Catalog unchanged. Sample changes were confined to bridge percentage points and share changes. |
| Migration | `make migrate migration-check` reached 007 from empty and populated databases. Archived cdf7082 seeded 005. Compared overview, revision, plan and the saved −$440 review at 006 and 007, all equal. Separate 006 databases from 88a108a and abad284 reopened and exported forecast, tracking and cash 1.0.0 and 1.0.1 snapshots. Legacy absent tracking basis now reads null. |
| Final checks | `make migration-check check test build` passed. 103 Python and 7 Vitest tests passed. Ruff, mypy, ESLint, TypeScript and Prettier passed. `make e2e` against the built SPA passed 12 Chrome journeys. No skipped cases in these runs. |
| Recovery | `make drill` passed repeatedly with three new databases each time. Final local snapshot age 1.93 s, pre-closure restore and verification 1.17 s. Both pre-closure and post-purge backups checked. Missing/conflicting evidence, an active connection and stale claims were exercised. These tiny local timings cannot establish hosted recovery objectives. |
| Packaging and infrastructure | Local Buildx image and `IMAGE=… make smoke` passed. Non-root UID, offline PDF extraction, SPA fallback, no-cache HTML, no-store API, immutable asset and JSON 404 checked. First readiness probe received an empty reply and the built-in retry succeeded. Actionlint and Terraform fmt/validate passed. Terraform validation initially failed to start its local provider in the sandbox and passed outside it. No Terraform apply or staging workflow ran. |

The first type check needed the Intl library declaration for exact decimal string formatting. Early browser checks exposed a collapsed mobile history selector, delayed input focus, lost review selection and a transient chart overflow after resizing. Updated the interaction checks and fixed the underlying UI issues. The Python suite still warns about Starlette’s deprecated httpx TestClient integration. The offline lock refresh reported deprecated ESLint 9 and transitive tooling packages. Review those migrations before resuming work.

### Performance and operating limits

[Benchmark](../scripts/benchmark.py) on a single loopback API, ten independent owners and ten threads, one warm-up batch and 30 measured requests per case. Warm p95 in milliseconds follows. Combined time measures two sequential HTTP calls and excludes browser rendering.

| Overview | Insights | Combined | Decision preview | 12 months | 260 cash movements | 500 POS rows | 2,000 statement rows |
| ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 35 | 43 | 86 | 34 | 36 | 107 | 95 | 1,943 |

The three warm service targets held locally. A separate serial TestClient run seeded 220 cash versions across 22 names. After one warm-up and 20 reads per case, library, insights and cash preview p95 were 11, 13 and 12 ms. A local scale probe added 2,000 long-label draft lines per month. At 36,000 rows the ZIP passed integrity and manifest checks with 25,099,554 uncompressed bytes in 3.77 s. At 38,000 rows the API returned 413 without an export ID, extra preparation audit or completion event. Process peak RSS reached 140.2 MiB across the probe. Highly compressible rows, one client and a shared test process limit this evidence. Concurrent near-limit exports and hosted memory headroom remain unverified.

## Product and maintenance assessment

- **UX.** Visually inspected synthetic desktop, tablet and phone captures across overview, statements, modeling, results, forecast, cash, recipe, invoice and settings. At 375 px, navigation wraps into labeled rows, history collapses and report tables retain row context during local scrolling. Results show basis, period and status. Settings leads with restaurant details and ends with account actions. Playwright checks width, long deficits, focus return, Escape, keyboard review, status text and simulated 200% zoom. No physical-device, screen-reader or formal WCAG audit was performed.
- **Maintainability.** Kept arithmetic in the typed domain and shared publication in application commands. Extracted runtime privilege checks and navigation guards. Removed redundant draft calculations, an incomplete foreign-insert assertion and the single-use Zod dependency. The built main chunk fell from 500.48 to 432.89 kB during hardening. Full foreign writes still exercise real PostgreSQL. Added the disposable recovery run to CI. GitHub execution remains unverified.
- **Operations.** The web pool allows four connections per process, or 12 across three nominal instances before workers, migration or rollout overlap. Service concurrency is eight per instance. Account preparation holds the owner lock. Rate limits and PDF slots are process-local. Monitor pool waits, 503/429 rates, export memory, worker backlog and restore failures without logging financial content. Cold starts, real network latency, provider outages, infrastructure cost, alert delivery and compatible hosted rollback require staging evidence.
- **Open before a pilot.** Independently protect and rehearse deletion checkpoints through primary loss. Prove scheduled cleanup, purge deadlines and provider retention. Verify real Google sign-in, recent-auth cancellation and revocation. Approve privacy, support and oversized export procedures. Complete independent release review, bookkeeper checks, accessible-device testing and observed owner sessions. Keep live integrations disabled pending separate sandbox approval. The [pilot checklist](phase-3-pilot.md) remains authoritative.
