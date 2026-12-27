# Margin · Phase 4 implementation plan

Financial planning, cash visibility and restaurant operations · Handoff for one implementation session before independent repository-wide review

## 1. Product outcome

An owner can answer four questions with numbers they can inspect.

1. What do I expect to earn over the next year, and how does that compare with my budget?
2. Can I cover payroll and rent over the next 13 weeks? Which payment puts me below my reserve?
3. What changed materially, and which source records explain the difference?
4. Which dishes contribute most after ingredient costs, and what happens when a supplier changes prices?

Deliver these workflows end to end with synthetic data. Extend the completed P1–P8 product. Keep all earlier reporting, scenario, outcome and account workflows functional.

| Scope | Completion standard |
|---|---|
| F1 · Monthly forecast and budget | Reproducible rolling forecast, editable budget versions, comparisons and actuals tracking |
| F2 · Cash planning | Dated cash events, 13 weekly balances, daily lows, reserve warnings and saved alternatives |
| F3 · Insights | Explainable trends, exceptions and owner actions with evidence links |
| F4 · Food economics | Supplier prices, usable yields, recipe costs, menu contribution and sales mix |
| F5 · Intake and adapters | Working invoice extraction, review, deduplication, accounting and POS file imports, tested provider boundaries |
| F6 · Integration and hardening | Accessible UI, privacy lifecycle, migration, regression, documentation and review evidence |

Complete F1–F6. Live provider connectivity is conditional on approved sandbox access. Leave generative AI, autonomous actions, production synchronization, payroll administration, inventory accounting, multiple locations and billing outside this release. No empty controls or simulated live connections.

## 2. Repository and design constraints

Start with git status --short. Read AGENTS.md, README.md, this plan, all four original MARGIN specifications, prior implementation notes and review fixes, the Phase 3 independent review, operations documentation and docs/phase-3-pilot.md. Inspect migrations, roles, contracts, generated assets, maintenance functions, exports and tests. Resolve differences against the current checkout. Update the active phase in AGENTS.md. Preserve original specifications, historical reports and unrelated changes.

The reviewed Phase 3 repository reports Alembic head 005 and outcome engine 1.0.1 with historical readers. Confirm before adding forward migrations. Keep existing financial engines and stored snapshots readable. Add separate version identifiers for new calculations and extraction rules. Use the current FastAPI application, Python domain, application commands, parameterized SQL gateway and React feature structure. No new service or scheduled network dependency is required for local use.

- Centralize calculations in pure typed Python. Use integer cents for posted amounts, Decimal for unit costs, rates and fractional quantities. Transport amounts and decimals as strings. Preserve current rounding conventions. Round only at defined boundaries and reconcile totals from displayed lines.
- Pin source revision IDs, local dates, basis, assumptions, method version and results when saving. New actuals or prices may mark projections out of date. Show differences and let owners create a fresh version. Never silently rewrite a budget, forecast, recipe cost, plan or reviewed result.
- Use the restaurant's local time zone and calendar. Distinguish omitted values, zero, excluded records and owner estimates. Keep accounting results, cash movement and theoretical food costs separate.
- Work on isolated local infrastructure with synthetic records. No real customer data, remote provisioning, production calls, destructive shared-database operations or deployment. Complete every locally feasible path before reporting blockers.

## 3. F1 · Monthly planning

Build a Forecast workspace with a monthly view and a Cash tab. Keep Decisions for individual what-if scenarios and outcomes. Link into both from Overview. Start with a useful empty state and a guided path for owners with one statement.

**Forecast method v1**

1. Pick an explicit as-of month. Default to the most recent published month. Use only compatible published revisions available to the selected forecast. Exclude drafts, future periods, missing months and mismatched bases. Older saved forecasts always use their pinned inputs. A reconstruction using newer corrections must be labeled retrospective.
2. Generate the next 12 calendar months. Default to a trailing three-month mean by sales and operating category using contiguous, comparable data. Show the exact included months. With only one or two months provide a labeled provisional baseline and require confirmation. With none permit manual planning. Never treat absent months as zeros or train on projected results.
3. Allow explicit assumptions for sales growth, fixed costs, cost ratios, recurring changes, one-time amounts and per-month overrides. Define monthly versus annual rates and compounding. Show the precedence of overrides over generated values. Preserve the chosen baseline, avoid applying growth twice and prevent recurring costs already in actuals from being added again. Offer prior-year matching only with adequate comparable history. Do not claim statistical confidence from sparse data.
4. Show net sales, COGS, gross profit, loaded labor, occupancy, other operating costs, depreciation, operating profit and margin with drill-down. Calculate annual margins from totals. For zero or negative sales keep dollar results and explain missing ratios.

**Budget and tracking.** Allow creating a budget from a forecast or manual inputs, editing monthly cells, copying across selected months, reverting unsaved changes and publishing an immutable budget version. Preserve the original budget when refreshing a rolling forecast. Compare budget, forecast and published actuals by month and year to date. Match exactly the same closed months for YTD comparisons. Show missing coverage, favorable and adverse profit effects, and percentage-point margin changes using existing conventions. Reuse the Phase 3 variance logic where semantics agree. Never fabricate a Phase 2 plan to store an annual budget.

**Exit:** Save a budget, publish another month, inspect its variance, correct the statement and refresh the forecast. Earlier versions and explicit historical comparisons remain reproducible.

## 4. F2 · Thirteen-week cash forecast

Start from a dated opening available balance and owner-defined minimum reserve. An opening balance is measured before the first day's events. Use 91 consecutive local calendar days in 13 seven-day buckets with visible dates. No implicit conversion of monthly profit to cash.

- Capture dated receipts and payments including supplier bills, payroll, rent, processor settlements, taxes, debt payments, equipment purchases, draws and financing. Allow one-time, weekly, biweekly and monthly schedules, end dates, exceptions and date changes. Preserve the intended day after a short month. Define weekend behavior explicitly. Keep paid items already reflected in opening cash out of projected totals.
- Offer an explicit, editable timing assumption to turn projected sales into estimated receipts. Distinguish card deposits net of fees from gross sales. Reconcile or replace estimates with identified settlements and reviewed bills instead of adding them twice. Use deterministic cent allocation for split amounts. Show estimates separately from confirmed obligations.
- For each day compute closing = opening + receipts − payments. Carry closing to the next opening. Show weekly totals, closing balance, lowest end-of-day balance and date, first day below reserve, first negative day and maximum reserve gap. State that daily closing figures cannot assess intraday payment order. Include the opening balance in starting-risk checks.
- Allow a named alternative such as a delayed settlement, rent change or equipment purchase. Show base versus alternative and the specific events behind the change. A saved version freezes event occurrences and source references. Rolling forward requires a newly confirmed opening balance or an explicitly labeled estimate.
- Provide a readable weekly table alongside a chart with a reserve line. Select a week to see daily events. Lead with the tightest date and dollar gap, even when week-end balances look healthy.

**Exit:** An owner can reproduce any weekly total, move a payment, compare the low point and restore the original forecast without changing actuals.

## 5. F3 · Explainable financial insights

Use deterministic rules with stable codes, thresholds, versions, dates, source IDs and plain-language explanations. Do not introduce an LLM dependency. Surface at most three prioritized items on Overview and link to details within Forecast, Decisions or Menu.

- Required rules include reserve shortfall, material budget variance, rising labor or food cost share, unusually high category expense and supplier price increase affecting a recipe. Show observation, comparison period, magnitude, threshold, evidence and a concrete action such as reviewing an invoice or modeling a price.
- For unusual monthly expense, start with the median of the previous six comparable closed months. Require at least four observations, positive baseline and both a 20% increase and $250 excess. Treat these as configurable product defaults, not industry benchmarks. Use explicit handling for a new expense or zero baseline. Suppress unsupported seasonality claims.
- Rank liquidity risk first, then material financial impact. Group repeated evidence. Never add overlapping impacts together. Avoid causal statements. For corrections, recompute current insights and preserve any historical snapshot. Keep dismissed items hidden only for the same evidence version.
- Test near-threshold cases, missing history, repeated events, offsetting costs and negative denominators. Distinguish “No material exceptions found” from “More history needed.”

## 6. F4 · Recipe costing and menu profitability

Create a compact Menu area with ingredients, recipes and sales mix. Support direct entry before integrating files. Make units and missing costs conspicuous.

1. Record supplier, product, effective date, pack count, pack size, unit, cost, usable yield and source. Normalize compatible mass, volume and count units using Decimal. Require an explicit ingredient-specific conversion for incompatible dimensions. Reject zero pack sizes, invalid yields and cyclic subrecipes if subrecipes are supported.
2. Compute usable unit cost = pack cost / (total purchased quantity × usable yield). Sum precise ingredient quantities and optional direct packaging for a batch. Divide by sellable portions. Apply yield once. Keep an audit trail for price changes. A missing price makes the result incomplete. Resolve applicable prices as of the chosen date with deterministic tie handling.
3. Show net selling price, theoretical ingredient cost per serving, food cost percentage and contribution after specified direct costs. Optional packaging must be identified separately. Never allocate all overhead to dishes or describe contribution as net profit.
4. Accept manual or imported item sales with stable menu mapping, quantities, refunds, discounts and net sales. Use effective recipe versions and distinguish observed revenue from list-price estimates. Show quantity coverage and unmapped items. Reconcile sales-mix totals using unrounded batch costs with documented rounding. Compare theoretical ingredient cost with recorded COGS only for compatible periods and scopes. Explain differences without assigning them to waste or theft.
5. Let owners preview a supplier price change, identify affected recipes and see per-serving and period contribution changes at explicit quantities. Save reviewed changes without retroactively repricing history.

**Exit:** A reviewed invoice updates current ingredient costs and affected recipe estimates. Earlier reports retain old prices. No invoice or sales-mix import posts an expense or sale into actuals automatically.

## 7. F5 · Invoice and provider intake

Deliver a local review queue shared by file import and future provider adapters. Keep financial statement imports on the existing draft and reconciliation path.

**Invoice extraction.** Accept a bounded CSV and text-based PDF format using a maintained parser. Extract supplier, invoice number, dates, line descriptions, quantities, units, prices, tax, fees and total where present. Include at least two distinct synthetic PDF layouts. Show source evidence and field-level uncertainty. Fall back to correction or manual entry for scans and unsupported layouts. Add local OCR only if practical, with the same verification. Never imply a scan was read when it was not.

Validate size, pages, type, parser resource usage and content limits server-side. Do not execute embedded content or fetch external resources. Discard raw files after processing. Keep only required normalized data. Allow corrections, exclusion and cancellation. Require cent-level reconciliation of items, credits, tax, freight and totals before confirmation. Distinguish invoice date, due date and payment status. Explicitly approve each ingredient mapping and any linked cash obligation. Do not equate purchases with consumption.

**Accounting and POS adapters.** Define typed provider-neutral inputs for a statement draft, invoice and item-sale batch. Implement working accounting and sales-mix CSV importers with downloadable templates, mappings and validation. Use deterministic synthetic QuickBooks and Square contract fixtures covering pagination, duplicate delivery, corrections, refunds and failures. Maintain business-scoped source IDs, content fingerprints and import receipts. Repeated import is harmless. Changed records require review. Never silently append a replacement.

Verify current official documentation before writing provider-specific clients. Where approved sandbox credentials and access exist, exercise read-only QuickBooks accounting and Square item-sales adapters with least-privilege scopes, timeouts, bounded retries, rate-limit handling and safe disconnect. Do not initiate live authorization or request secrets in chat. Without access, finish fixture-backed adapters and file workflows, hide unavailable connection controls and document exactly what remains unverified. Keep provider secrets and raw payloads out of logs, archives and the client.

## 8. F6 · Cross-cutting obligations

- Extend existing business-scoped routes with typed forecast, budget, cash, insight, ingredient, recipe and intake resources. Follow current conventions for immutable versions, stale edits, transaction ownership, audit and idempotency. Require a fresh preview after conflicting source updates. Preserve unsaved edits during recoverable failures.
- Add forward Alembic migrations after the verified head. Use composite tenant foreign keys, forced read/write row security, narrow grants and matching runtime and maintenance privilege checks. Isolate new tenant tables using real restricted-role PostgreSQL tests. Verify a populated upgrade from 005 and a fresh database.
- Extend Phase 3 report downloads and account ZIP with new user-visible records, assumptions, source versions, import history and coverage. Preserve consistent snapshots, CSV safety and archive limits. Include every new table and frozen copy in account closure, retention, purge and recovery replay. Test closure racing imports and a restore before and after deletion. Keep the independent deletion evidence intact.
- Preserve the current restrained visual language. Keep Overview focused. Group related controls under Forecast and Menu rather than adding a tab per capability. Provide numeric inputs, clear units, visible focus, labeled tables, meaningful empty states and accessible chart alternatives. Inspect desktop and 375 px mobile. Clear all private state on sign-out.
- Avoid new cloud dependencies for local features. Bound parsing and calculations. Extend existing benchmark scripts with a 12-month forecast, 91-day schedule and representative menu import. Record data sizes, environment and p95 alongside Phase 3 results. Check for N+1 queries and regressions.

## 9. Independent acceptance examples

Use these known answers alongside broader property, integration and browser coverage. Do not generate expected values using production code.

| Case | Expected result |
|---|---|
| Three closed months with net sales $10,000, $11,000 and $12,000, flat forecast, costs $8,800 per month | Monthly sales $11,000, profit $2,200, margin 20%. Twelve months of sales $132,000 and profit $26,400 |
| Budget sales $11,000 and costs $8,800. Actual sales $10,600 and costs $8,900 | Profit $1,700. Sales effect −$400, cost effect −$100, total variance −$500 |
| Opening $5,000, reserve $2,000. Day 2 payroll $4,200, day 5 receipt $3,500, no other events | Day 2 low $800, reserve gap $1,200. Week 1 closes at $4,300. Week 2 opens at $4,300 |
| Move the same receipt to day 1 | Week 1 still closes at $4,300. Lowest daily close $4,300. No reserve breach |
| $10 split evenly across three dates | Exactly $10 total. One $3.34 and two $3.33 receipts in deterministic order |
| 5 kg pack at $40, 80% usable yield. Recipe uses 150 g per serving plus $1.80 other ingredients. Net price $12 | $1.50 pack ingredient, $3.30 total cost, 27.5% food cost and $8.70 contribution |
| Same pack rises to $48 with 100 portions sold at unchanged price | Cost rises $0.30 per serving. Contribution falls $30. Historical version remains $3.30 per serving |
| Prior six expenses $900, $950, $1,000, $1,000, $1,050, $4,000. Current $1,300 | Median $1,000. Flag +$300 and +30%. Suppress the same rule with only three comparable observations |

## 10. Verification and handoff

1. Run domain tests for month ends, leap dates, missing months, historical cutoffs, cent conservation, cash continuity, units, yields, sales coverage, threshold behavior and duplicate ingestion.
2. Run API and PostgreSQL tests for version conflicts, foreign identifiers, pooled scope reset, concurrency, rollback, disabled accounts, exports, purge and isolated restoration. Preserve all P1–P8 regression suites.
3. Exercise both owner journeys in a browser. Publish history → forecast → budget → close month → inspect variance → export. Review invoice → update recipe → inspect contribution → add obligation → compare reserve risk. Test error recovery, permissions, mobile and keyboard interaction.
4. Follow AGENTS.md formatting and generation instructions. Run make contracts, make migration-check on the isolated upgraded database, make check test build, make e2e and make smoke. Inspect generated changes. Use the repository’s isolated network configuration where needed. Repair regressions and rerun. Record specific unavailable checks.
5. Update README with a synthetic walkthrough and AGENTS.md with enduring conventions. Write docs/phase-4-implementation.md with F1–F6 traceability, design choices, model definitions, migration and permissions changes, verification results, benchmarks, provider capability matrix and residual risks. Update operations and pilot documentation for new data and gates.

Conclude with separate assessments of readiness for repository-wide review and real customer use. Keep the Phase 3 pilot blockers visible until verified. Do not mark fixture success as live provider validation. Do not conduct the independent four-phase review in this implementation session.
