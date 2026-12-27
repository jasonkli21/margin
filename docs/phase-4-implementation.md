# Phase 4 implementation and local evidence

**Repository-wide review** — Ready for the separate four-phase review on synthetic data. This is the implementer's handoff. The [Phase 4 plan](MARGIN_PHASE_4_IMPLEMENTATION.md) arrived untracked and is preserved. Base commit `cdf7082` has actuals 1.0.0, planning 1.0.1, outcome 1.0.1 and Alembic 005. These readers and the prior frozen results are unchanged.

**Real customer use** — Blocked. Keep the [pilot gates](phase-3-pilot.md) and [operations runbook](phase-3-operations.md) in force. No customer data, hosted migration, production calls, provider authorization or deployment took place.

## Scope and evidence

| Area | Owner workflow | Evidence |
| --- | --- | --- |
| F1 | Forecast → Monthly, Budget and Compare. Reopen a specific forecast, published budget or tracking snapshot after a correction. | `test_contiguous_and_cutoff`, `test_compounding_precedence_and_reversal`, `test_history`, forecast browser journey |
| F2 | Forecast → Cash. Open a week, inspect dated events and compare a named alternative against its pinned base. | `test_daily_low_and_opening_risk`, `test_month_end_and_exception`, `test_allocation`, `test_deposit_replacement`, invoice browser journey |
| F3 | Current items on Overview. Open a source record, check the threshold or dismiss that evidence. | `test_thresholds_and_sparse_share`, `test_reserve_priority_and_racing_saves`, `test_history` and invoice tests |
| F4 | Menu → Ingredients, Recipes, Sales mix. Compare a date-specific cost with the original save. | `test_units_missing_yield_ties_and_fractional_mix`, `test_invoice_recipe_cash`, menu and POS browser journey |
| F5 | Review invoice and POS files in memory. Accounting imports use Statements and its mandatory controls. | `test_bounded_intake`, both synthetic PDF fixtures, `test_providers.py`, prior CSV and publishing tests |
| F6 | Generated schemas, scoped immutable history, reports, archive, closure, purge and recovery. | `test_workspace.py`, `fields.test.ts`, earlier regression suites, `scripts/drill.py`, benchmark and image checks |

See the [owner walkthrough](../README.md#plan-the-year-and-check-cash) for reproducible inputs.

## Calculation decisions

All new engines live in [the Python domain](../apps/api/src/margin/domain). Amounts travel as strings of signed cents. Rates and fractional quantities travel as decimal strings. Percentages use percentage units. A 10% growth assumption is `10`. Use Decimal and half-up projection rounding. JavaScript converts input strings to cents with the existing BigInt utilities. Chart coordinates and percentage display are visual approximations. The tables provide numerical equivalents.

### Operating forecast and budget

- Forecast 1.0.0 starts the month after an explicit local as-of month. The current revision for that month anchors a contiguous walk backward over up to three published months from the same reporting zone, known basis and actuals engine. The default UI starts at the latest publication. A missing or incompatible month ends the run. A one- or two-month run needs provisional consent. Manual planning requires all six groups. Prior-year matching requires twelve contiguous statements. A correction in the baseline or an already observed target month marks a reconstruction retrospective. An as-of month is a period cutoff, not a reconstruction of the database clock at that time.
- For month index n starting at 1, projected sales equal the unrounded baseline times (1 + monthly growth / 100) raised to n. Prior-year mode uses the corresponding calendar month's baseline. Annual rates are not accepted. Costs default to the corresponding category average or prior-year amount. Fixed cost and percentage of planned sales are mutually exclusive. Apply sales changes before expense ratios. A recurring change is an additional fixed amount from its start, with explicit confirmation it is incremental. A one-time change applies only in its month. A cell override wins over generated values and earlier recurring changes. No implicit recurring draft rules are injected. One change per group and month, up to 144. Copy leaves existing edits intact.
- Round each projected group once. Deduct COGS, loaded labor including owner wages, occupancy, other operations including utilities, and depreciation from net sales. Gross profit deducts only COGS. Exclude below-operating amounts. Annual margin uses summed profit over summed sales. Nonpositive sales suppress margins. Copying a forecast to a budget starts from the saved rows and applies no second growth or ratio adjustment.
- Tracking 1.0.0 uses the Phase 3 signed profit effect helper and a cross-product margin difference in percentage points. It shows pairwise monthly results and separate calendar-year subtotals over the exact shared closed months. It lists missing actuals and uncovered plan dates. Historical pins replace only their own current month. Saving freezes the actual IDs and the compared versions. The accounting and decision tables receive no synthetic plan.
- Independent fixture with $10,000, $11,000 and $12,000 sales and $8,800 expenses gave $11,000 monthly sales, $2,200 profit and 20% margin. Twelve months gave $132,000 and $26,400. Actual $10,600 less $8,900 gave $1,700, with −$400 revenue and −$100 cost effects. The browser also reopened an earlier −$400 comparison after the corrected −$500 result.

### Cash

Cash 1.0.0 starts before events on the opening date. Include the opening amount in first-breach and maximum-gap tests. Report the lowest daily close separately even when opening risk was worse. Use 91 local days, 13 seven-day weeks, earliest date for tied lows, calendar weekends, inclusive ends, and the original monthly day clipped to each month's length. Skip or move the scheduled occurrence by its original date. Payments and receipts use positive inputs and explicit direction. Paid items already in opening cash are omitted. No bank connection or intraday ordering is inferred. Moving the opening date clears the amount and defaults to estimated status.

A card schedule treats all selected projected sales as card receipts. Round the full month's fee once. Divide net cents over evenly spaced calendar interval ends, allocating remainder cents to earlier splits, then apply the stated calendar delay. Only dates in range enter balances. Replace an estimated deposit by its scheduled date with a one-time settlement. Use a reviewed unpaid invoice once. Replace a selected one-time estimate or skip the matching recurring payment occurrence. An owner still needs to identify equivalent differently labeled events. No matching by amount alone. Limits are 100 schedules, 91 exceptions each, six sales months and 1,500 in-range events. Cash suggestions never change a statement.

With $5,000 opening, $2,000 reserve, day-two $4,200 payroll and day-five $3,500 settlement, the low was $800, gap $1,200, week-one close and week-two opening $4,300. Moving the receipt to day one kept that weekly close and raised the low to $4,300. Three equal splits of $10 gave $3.34, $3.33 and $3.33.

### Insights

Insights 1.0.0 ranks the most recently saved eligible base cash schedule first, then absolute impact. It uses the latest compatible statement, the most recently saved current budget covering that month, and the latest price impact per affected recipe. Exclude cash schedules that have ended. Report up to three findings. Group unusual expenses ahead of a share signal on the same group. Never sum overlapping effects. A dismissal freezes the item and hides only its evidence digest, including the source versions. A correction can surface a fresh item.

Product defaults are any reserve shortfall, a profit gap of at least $250 in either direction, a labor or COGS share increase of at least two percentage points from the preceding calendar month with positive sales, and a decrease in contribution at the reviewed supplier-change quantity. Share impact is excess dollars at current sales. The unusual expense rule compares the latest observation with the median of up to six previous comparable statements, minimum four. Require both 20% and $250. Suppress negative medians and label a material increase from zero as new. With prior $900, $950, $1,000, $1,000, $1,050 and $4,000, current $1,300 flagged $300 and 30%. Three prior observations suppressed the rule. These are observations without causal or seasonal inference.

### Menu

Recipe, price and mix engines use independent 1.0.0 identifiers. The ingredient name is a stable, case-insensitive key across suppliers. Choose the latest applicable effective date and break ties by serialized insertion order. Replacing a reviewed invoice removes its superseded mappings from the active price book. Frozen reports keep the old source IDs and values. The live date selector uses the current corrected book for that date.

Normalize kg, g, lb and oz to grams, L and ml to milliliters, and each to count. Cross-dimension use needs an ingredient-specific base purchase quantity per recipe unit. No general density, subrecipes or overhead allocation. Divide total pack cost by count × size × unit factor × usable fraction. Apply yield once, then multiply precise rates by batch quantities. Divide by sellable portions. Round ingredient and packaging components separately for single-serving contribution. Missing prices suppress complete results. A $40 five-kilogram pack with 80% usable yield contributed $1.50 for 150 g. Adding $1.80 gave $3.30, 27.5% and $8.70 contribution on $12. The $48 replacement cost $0.30 more per serving and reduced contribution by $30 on 100 portions.

Use the effective recipe and price on each sale date. Observed net already includes refunds and discounts. When missing, use gross units × list price less the two deductions. Returned portions reverse theoretical quantity. A standalone prior-period return requires observed net. Apply precise serving costs to net units and allocate residual cents by successive differences of rounded cumulative food and packaging totals in source order. Covered food cost can be partial. Suppress whole-batch contribution for unmatched or incomplete items. Only compare recorded COGS if the owner confirms compatible full-month ingredient scope, every item is covered, revenue is observed and matches statement net sales exactly, and month, zone, known reporting basis and engine agree. Timing, inventory movement and classification can differ. The gap establishes no cause.

## Intake and provider boundaries

| Source | Locally exercised | External status |
| --- | --- | --- |
| Accounting CSV | Existing header mapping, draft, byte-hash deduplication, independent controls and locked publication | Local only |
| Invoice CSV and text PDF | Bounded extraction, evidence, correction, exclusions, exact reconciliation, optional approved price mappings and unpaid obligation | No OCR, remote processor or automatic posting |
| POS CSV | Daily aggregate rows, stable item mapping suggestions from saved batches, manual correction, returns, discounts, observed and estimated revenue | Local only |
| QuickBooks Online | Injected Account query pages, one-column monthly USD ProfitAndLoss sections and data rows, deduplication fingerprint, corrections and failure tests. Output uses the existing statement draft contract. | Fixture only. No approved sandbox access or live client |
| Square | Injected completed orders for one location, cursor pages, duplicate and changed delivery, local close date, item returns and discounts. Output uses the item-sale batch contract. | Fixture only. No approved sandbox access or live client |

Reviewed Intuit's [Reports API](https://static.developer.intuit.com/output_html/qbo/docs/workflows/run-reports.html) and [query pagination](https://static.developer.intuit.com/output_html/qbo/docs/learn/explore-the-quickbooks-online-api/data-queries.html). Account entity queries page separately from the statement report. Reviewed Square's [SearchOrders](https://developer.squareup.com/reference/square/orders-api/search-orders), [sale line](https://developer.squareup.com/reference/square/objects/OrderLineItem) and [return line](https://developer.squareup.com/reference/square/objects/OrderReturnLineItem). Synthetic fetchers accept a five-second timeout argument. Stop at 20 pages, three attempts per transient failure, a repeated cursor or a rate-limit response. There is no credential store or live connection UI. Before enabling any provider, separately authorize a read-only sandbox exercise, verify actual payloads and scope limits including Square ORDERS_READ, Intuit accounting permissions, OAuth state, encrypted credential custody, revocation and disconnect, late orders, corrections, inclusive taxes, unallocated refunds, throttling and reconciliation. Fixture behavior does not validate those systems.

The browser queue holds up to five files as normalized previews in memory. One 2 MiB request per file. Use the [invoice](../apps/web/public/invoice.csv) and [sales](../apps/web/public/mix.csv) headers, up to 100 and 500 rows respectively. Use USD decimal strings and ISO dates. Repeat invoice header amounts on every CSV line. The restricted text layouts use [colon fields and pipe items](../tests/fixtures/invoice-1.pdf) or [equals fields and semicolon products](../tests/fixtures/invoice-2.pdf). Each item is description, pack count, pack size, unit and price per pack. Check all PDF fields and payment status. Missing charges need explicit entries, including zeros. The parser neither executes embedded code nor resolves links. Unsupported documents require manual entry.

Extraction rules csv-1 and pdf-1 discard raw bytes. The isolated pypdf interpreter receives an empty environment, a three-second CPU limit, five-second wall timeout, five-page cap and 16,000 characters per page. Linux uses a 384 MiB address-space cap. macOS uses a best-effort peak RSS watchdog because the kernel rejected the address-space limit. This is process isolation, not a network or filesystem jail. Confirm deployed resource and egress policies before untrusted use. Multiply each included unit price by its quantity and round to cents, add tax, freight and fees and subtract positive credits. Require exact total equality. Only explicitly mapped lines can change prices. Keep purchases separate from consumption.

## Persistence, access and lifecycle

The typed endpoints below are relative to the authenticated business path. The OpenAPI discriminated unions define the exact request and response bodies.

| Endpoint | Purpose |
| --- | --- |
| GET /workspace and /workspace/{id} | Version index, current published totals, POS suggestions and individual frozen versions |
| POST /workspace/previews and POST /workspace | Preview and confirm forecast, budget, tracking, cash, ingredient, recipe, mix, invoice or dismissal |
| GET /menu?as_of=YYYY-MM-DD and GET /insights | Current effective estimates and ranked current evidence |
| POST /intake/extract | Multipart file and invoice or mix kind, read-only |
| GET /export?scope=workspace&versions={id} | One frozen version as CSV with analysis table and field-level detail |

Migration 006 adds one forced-RLS table for immutable records. A composite membership FK and same-business, same-kind, same-key preceding-sequence FK protect the version chain. Maximum sequence is current, with no mutable pointer. Runtime has scoped SELECT and column INSERT only. Startup checks forced policies, forbidden grants and generated fields. The worker's existing all-relation grant checks include the new table. Cross-feature references inside JSON are resolved against the authorized tenant before use. No new credential or background job.

Identity is verified before checkout. The business lock, post-lock authorization, receipt lookup, quoted original sequence (zero for a new series), parent ID, server recomputation, preview hash, insertion, audit and receipt share one transaction. The stable series key uses kind and normalized title, or supplier and invoice number. An exact repeat returns the existing result. Changed reviewed content creates a successor. Keep names stable when correcting imports. Reusing a name intentionally continues a series. A frozen source can be chosen expressly for a historical comparison. Mutable current-source changes that affect a preview require a new review. Batched reads fetch histories, references and effective catalogs without a query per month, ingredient, sale or event.

Report CSV uses the existing spreadsheet guard. The account ZIP adds workspace_versions.json, preserving normalized inputs, source keys, fingerprints, version links, results, coverage and dismissal evidence. No raw uploads, credentials or author subjects. The existing 24 MiB export guard applies. All workspace history lasts until owner purge. Receipts retain the 24-hour lifecycle. Membership disablement immediately removes access. Guarded deletion cascades through membership in both the worker and replay without deleting the independent evidence. The new code does not alter the lifetime of older drafts or events.

## Verification and limitations

Synthetic local environment on arm64 macOS, Python 3.13, Node 24, pnpm 11, Chrome, Auth emulator and disposable PostgreSQL 16 on isolated Docker networks. No shared database changes.

- Applied 005, populated a decision and actuals using archived Phase 3 code, upgraded to 006, verified head and reopened the −$440 outcome under runtime. A separate fresh installation reached 006. The real-role suite exercised commit and rollback scope reset, denied mutation and foreign reads, concurrent saves, atomic rollback, receipt reuse, source conflicts, archive parsing, closure racing intake and disabled access.
- Repeated make contracts with matching checksums. Reviewed the route and schema changes in OpenAPI and TypeScript. The generated category catalog and synthetic sample stayed byte-identical. Ran the repository formatters, make migration-check and make check test build with isolated environment overrides. Ruff, strict mypy, ESLint, TypeScript, Prettier, 84 Python tests, seven web tests and production build passed. Starlette's TestClient deprecation and Rollup annotation warnings remain.
- The [drill](../scripts/drill.py) used two emulator owners, a simulated expired worker claim and actual local identity deletion. Restored a pre-closure backup and a separate post-purge backup into fenced databases. Rejected incomplete or conflicting evidence and existing sessions. Replayed twice and verified all tenant tables plus control settings, reports, plans, outcomes, cash history and frozen cash output. Final measured pre-closure backup age at recovery 1.86 seconds and restore plus verification 0.92 seconds. These tiny synthetic tests do not establish hosted objectives.
- make smoke passed on the isolated network after startup retries, including image health, SPA routing, immutable JS caching and JSON API 404. Also exercised PDF extraction in the non-root Linux image with Docker networking disabled.
- Chrome journeys through the compiled SPA cover the earlier workflows and both Phase 4 paths. Checked 1360 and 375 px layouts, keyboard preview, error recovery, correction, pinned comparisons, CSV download, invoice approval, menu contribution, cash alternative, partial POS coverage and sign-out. Narrow tables scroll within their panels. Actual assistive technology, other engines and physical devices remain open.

### Local warm p95

Ran [scripts/benchmark.py](../scripts/benchmark.py) against one loopback Uvicorn process. Ten independent synthetic owners and ten threads, one warm-up batch then three timed batches of ten per endpoint. Nearest-rank p95 of HTTPX wall time including emulator verification and PostgreSQL. Chrome regression work overlapped the final run.

| Request | Size | Phase 3 review-fix p95 | Phase 4 p95 |
| --- | --- | ---: | ---: |
| Overview API | Four statement lines | 34 ms | 48 ms |
| Decision full preview | Three expenses | 37 ms | 37 ms |
| Statement import | 2,000 sales rows | 4,510 ms | 2,041 ms |
| Monthly forecast preview | One published month, twelve projected | — | 39 ms |
| Cash preview | 20 weekly schedules, 260 events, 91 days | — | 116 ms |
| POS extraction | 500 rows | — | 85 ms |

This is a short local exercise. The overview timing excludes the separate insights request. Timing differences between runs are not proof of improvement. Large version lists, maximum concurrent PDF loads, high-cardinality price histories and sustained hosted throughput need profiling. Current bounds include 1,200 statement revisions per planning read, 2,000 catalog versions, 5,000 packs, 5,000 suggested POS keys, 50 recipe ingredients, 100 affected recipes per price preview and 2 MiB per calculated result. Use pagination or dedicated retrieval before exceeding local scale. Keep independent accounting and owner validation, hosted authentication, recovery after primary loss, continuous protected deletion evidence, scheduled maintenance and alerts, backup expiry and privacy review as release prerequisites.
