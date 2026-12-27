# Margin · Comprehensive review and hardening
**Astra High Codex handoff · Phases 1–4 · P1–P8 and F1–F6**

## Mission

Take responsibility for the quality of the entire application before development pauses. Review the current checkout independently, reproduce problems, implement fixes, improve usability and maintainability, and verify the final tree. A findings-only report is insufficient. Exercise judgment beyond this checklist. Follow the evidence wherever one defect may affect another module.

Success means an owner can trace a figure from its source through a decision, a later result and an export. A maintainer can change one financial rule without accidentally changing historical records. A second business stays isolated throughout the account lifecycle.

This is a consolidation pass. Fill material gaps in delivered requirements, simplify awkward workflows and remove unnecessary complexity. Defer new product lines, live integrations, generative AI, billing, multi-location support and wholesale architectural or visual rewrites. Keep the synthetic-data restriction. Do not deploy, provision cloud resources, connect live accounts, use customer data or run destructive operations on shared databases.

## 1. Establish the review baseline

1. Run git status --short and record HEAD, branch, environment and existing edits. Preserve unrelated work. Read applicable AGENTS.md, README.md and the four foundational MARGIN specs under docs/. Read each phase plan, implementation note, independent review and review-fix note, plus phase-3-operations.md and phase-3-pilot.md. Reconcile later decisions with earlier specifications. Preserve historical evidence and original specs.
2. Inventory tracked application code, database migrations and grants, generated contracts, tests, fixtures, scripts, packaging, CI, infrastructure and operator documentation. Identify high-risk files by responsibility, coupling, duplication, data sensitivity and change history. Cover the full checkout regardless of the latest diff.
3. Start from documented local setup on disposable PostgreSQL and Firebase Auth emulator infrastructure. Confirm database targets and roles before applying migrations or running maintenance scripts. Use isolated ports and networks. Record baseline failures and skipped checks before edits. Inspect CI conditions and whether each important test actually runs.
4. Maintain a compact working matrix of P1–P8, F1–F6 and cross-cutting concerns. Track intended behavior, actual code path, evidence, defects, fixes, retest and open questions. Keep it current through context compaction. Finish all areas even if one suite is blocked. Do not spend the whole session retesting Phase 4.
5. Walk the existing product before refactoring. Record friction and exact reproduction steps. Prioritize financial correctness, isolation and data loss, then workflow completeness, accessibility and cross-feature consistency. Address meaningful code and documentation debt throughout.

### Starting evidence to challenge

The Phase 4 review-fix note reports schema head 006, 94 Python tests, seven web tests and 11 Chrome journeys. These are historical observations, not a test quota. Verify the current head. Check the 1.0.1 readers and fixes for outcomes, forecasts, tracking, cash, insights, recipe pricing and mix alongside legacy snapshots. The provider adapters use fixtures. Hosted identity, provider behavior, accessibility on physical devices and operational controls remain unverified unless evidence establishes otherwise.

## 2. Trace complete owner journeys

Use one synthetic restaurant across A–D and an unrelated control owner throughout. Test actual browser, API, persisted data and exported results. Use explicit published revision and plan-version IDs. Pick closed months in the business time zone or use a controlled clock. Verify after reload, after an intervening correction and under a second session. Add durable regression coverage for gaps.

### A. Publish → decide → review → correct → export

Enter the first month manually. Plan for the next month before publishing it via CSV. Use the same basis, location and reporting scope. All figures are dollars. Confirm omitted costs zero.

| Line | Baseline | Plan | Target actual | Profit effect vs. plan |
|---|---:|---:|---:|---:|
| Net sales | 20,000 | 22,000 | 21,500 | −500 |
| Ingredients | 6,000 | 6,600 | 6,350 | +250 |
| Loaded payroll | 7,000 | 7,500 | 7,650 | −150 |
| Rent | 3,000 | 3,000 | 3,000 | 0 |
| Marketing | 0 | 0 | 200 | −200 |
| **Operating profit** | **4,000** | **4,900** | **4,300** | **−600** |

Model +10% volume, constant prices, ingredients tied to volume and a $500 fixed increase on existing payroll. Before the increase baseline contribution is 70% and break-even sales round up to $14,285.72. Profit rose $300 against baseline but missed plan by $600. Verify both explanations throughout the UI and CSV. Save the review. Correct rent upward $125. The new profit is $4,175 and gap −$725. Old review and pinned export still show −$600. Correct the original baseline separately and inspect stale warnings, deliberate rebase, immutable predecessor and changed assumption review.

Also run an incremental shift at $5,000 new sales, 55% incremental contribution, $2,000 loaded cost and $250 displaced contribution. Expected delta +$500, resulting profit $4,500, required new sales $4,090.91. The original actual is $200 below this expectation. The realized effect of the shift cannot be inferred from monthly profit. Check that the UI never claims it can.

### B. Statement → forecast → budget → insight

Freeze a forecast and publish a budget from a known historical cutoff. Publish a later statement, then correct it. Verify a subsequent refresh reveals new inputs and leaves earlier versions unchanged. A forecast, a budget and a decision targeting the same month retain their own identities. Compare matching closed months only. Check basis, margin denominators, missing coverage and links back to the right evidence. Exercise dismissing an insight, changing its underlying evidence and loading a prior snapshot.

### C. Invoice → recipe → sales mix → cash

Review an invoice, correct one field, confirm it, reimport it and then replace it. Verify deduplication, distinct effective dates, price provenance and explicit handling of linked obligations. Check that neither purchase nor menu revenue gets posted twice to actuals. Test a missing recipe mapping and a refund. A superseded invoice must prompt review without silently rewriting a saved schedule.

- A $30 pack of 4 kg with 75% yield provides 3 kg usable. A 125 g portion costs $1.25. Raise pack cost to $36. New portion cost is $1.50 and 80 servings cost $20 more. Separately test a sub-cent difference where period impact differs from multiplying displayed serving deltas. Preserve exact ratios until the documented rounding step.
- Start with $6,000 cash and a $2,500 reserve. Pay $5,000 on day 2 and receive $4,000 on day 6. Week closes at $5,000 but the first low is $1,000 on day 2 and the reserve gap is $1,500. Move the receipt to day 1. Same closing balance, no breach. Add a later larger breach to distinguish first risk from maximum gap. Verify continuity over all 91 days.

### D. Export → close → purge → restore

Seed every workspace record type, corrections, review history, recurring rules, drafts and receipts. Download the account ZIP. Parse the manifest, CSV and workspace_versions.json. Compare values, version links, counts, order and exclusions to the authorized snapshot. Repeat during a concurrent save. Verify safe failure near and above the documented 24 MiB limit, useful recovery guidance and no false completion event or partial archive passed off as complete.

Exercise stale and recent authentication, cancellation, duplicate closure requests, existing sessions, blocked recreation, worker retry and purge. Use the documented isolated recovery drill with pre-closure and post-purge backups. Verify deletion evidence survives independently, missing or invalid evidence blocks reopening, replay is idempotent and control-owner records remain identical. Verify Phase 4 data explicitly. Keep all exercises on throwaway local resources.

## 3. Functional and financial audit

Walk each requirement through HTTP schema, application command, pure domain, storage, read model, UI and export where applicable. Use independently calculated expected values. Test boundaries and combinations in addition to happy paths.

| Coverage | Required checks |
|---|---|
| P1–P2 · Setup and intake | Sample separation, new owner, timezone, basis, empty versus zero, sign convention, CSV limits, saved mappings, subtotals, recurring collisions, duplicate and replacement workflows, cancellation, errors retaining edits |
| P3–P4 · Statements | Net sales, returns, discounts, COGS, loaded labor, occupancy, overhead, depreciation, below-operating items, transfers and draws. Verify both controls before adjustments. Check reversals, offsetting one-cent errors, zero sales, missing months, reclassification and exact attribution |
| P5–P6 · Modeling | Fixed, mixed, price-linked and volume-linked costs, independent demand changes, thresholds, missing denominators, target sales rounding, capacity warnings, three alternatives, no-op identity, preview race and stale save |
| P7–P8 · History | Legacy readers, recurring edits, multi-step corrections, duplicate labels and keys, partial rebase, engine upgrade, waiting and incompatible targets, review history, adjustment origin, fixed allowance, export and closure |
| F1 · Forecast and budget | Local current versus future months, sparse history, no look-ahead, correct compounding before division, monthly overrides, recurring assumptions reset, annual margins from totals, matching basis even with zero matches |
| F2–F3 · Cash and insights | Month ends, leap dates, repeated schedules, individual paid occurrences, replacement reset, settlement overlap and cent conservation. Validate threshold equality, denominators, evidence identity, deduplication, ranking and stale bill links |
| F4 · Menu | Unit compatibility, yields, portions, effective recipes, direct costs versus overhead, refunds and discounts, missing costs and incomplete coverage, stale selections, theoretical costs versus reported COGS |
| F5–F6 · Intake and lifecycle | Supported CSV/PDF layouts, malformed rows, dates, totals, review and correction, parser bounds and busy recovery. Validate provider fixtures, repeated source IDs, no implied live sync, immutable workspace history and archive completeness |

When detail is unreliable, distinguish a reliable headline from unsupported attribution. Reject contradictory totals. Prove that no recomputation, formatting or export path changes historical cents. Version semantic fixes and preserve readers. Check negative values, extreme valid inputs, percentage points, stable ordering, half-cent rounding and undefined values in every channel.

## 4. Architecture, code and test quality

- Map data flow across Python domain, application commands, SQL gateway, HTTP schemas, generated TypeScript, React features, jobs and scripts. Inspect repeated orchestration, circular dependencies, mixed responsibilities, broadly typed payloads and divergent calculations. Compare similar workflows before extracting shared logic.
- Prioritize high-value simplifications. Split modules where responsibilities change independently, isolate pure transforms from effects, name money and unit fields clearly and consolidate genuinely shared rules. Remove dead paths and obsolete scaffolding with evidence. Avoid arbitrary line limits, generic repositories and rewrites that simply move code. Keep unrelated formatting churn out of the diff.
- Check transaction ownership, query counts, serializations, cancellation, cache keys, render churn, unnecessary refetches and stale form state. Review extension points for future engine versions and provider changes. Preserve compatible contracts. Never edit generated outputs by hand.
- Add concise comments for surprising financial choices, historical compatibility, transaction ordering and privacy invariants. Remove stale comments and narration of obvious code. Favor readable tests with small named fixtures and explicit expected values.
- Review the tests themselves. Replace vacuous assertions, brittle structure snapshots, production helpers used as oracles, over-mocking and redundant trivial cases. Preserve unique behavioral coverage. Add focused unit, property, integration or journey tests at the boundary most likely to regress. Check error paths and races deterministically. No arbitrary coverage quota or relaxed assertions to get green builds.

## 5. Product and design pass

Act as an owner unfamiliar with accounting terminology. Inspect actual rendered screens, including Overview, Statements, Decisions, outcomes, Forecast, Cash, Menu, intake and Settings. Walk every important action, confirmation and failure state. Improve the product directly wherever the change is justified.

- Make the primary answer and next action obvious. Always identify month, scope, status and basis where relevant. Distinguish reported, assumed, forecast, budget and cash amounts. Make any surprising result traceable to its source.
- Preserve the restrained neutral design. Unify spacing, typography, navigation, controls, action hierarchy, dialogs, forms, numeric alignment, chart labels and empty states. Reduce competing cards, duplicate actions and excessive copy. Prefer progressive disclosure for advanced assumptions. Keep destructive actions distinct.
- Inspect desktop, tablet and 375 px phone layouts. Exercise long account labels, large negative values, dense tables, zoom, keyboard-only operation, focus return, escape, status announcements, contrast and non-color cues. Provide text alternatives and accessible table headers. Avoid clipped amounts and page-wide horizontal scrolling.
- Verify slow previews, out-of-order responses, failed saves, expired identity, dirty navigation, back/forward, repeated clicks, refresh, multiple tabs and sign-out. Protect in-progress edits while authorized and clear private state when authorization changes.
- Record concise before/after evidence for meaningful design fixes using synthetic screenshots or reproducible steps. Distinguish visual inspection, automated accessibility checks and actual assistive-technology testing.

## 6. Security, infrastructure and reliability

Use defensive verification within authorized disposable local fixtures. Review server-side identity, active membership, recent-auth checks, business scoping, nested references and sensitive response handling. Test two owners with real restricted-role PostgreSQL connections and context reuse after commit and rollback. Inspect composite keys, forced policies, privileged function scope, runtime startup grant checks and worker separation. Verify authorization before receipt replay and no data or account state leaks through errors, caches, logs or telemetry.

Test concurrent publication, plan save versus correction, review versus target change, duplicate intake, worker retry and closure versus writes. Check atomic rollback, deadlock handling, idempotency and bounded resource use. Verify parser timeout, cleanup, one PDF child per process, busy response and recovery using benign synthetic documents. Check formula-safe spreadsheet output without changing signed amounts. Review rate limits, dependency warnings, lockfiles, container permissions, secrets boundaries, CI credentials and deployment rollback. No hosted testing or provider authorization.

Run scripts/benchmark.py with comparable conditions to the Phase 4 fixes. Separate the overview API from its additional insights call. Include high-cardinality histories, combined page load, repeated previews and bounded export memory. Record dataset, concurrency, warm-up, p95 and limitations. Investigate significant regressions with evidence. Prior local timings are context, not portable release thresholds. Review cloud cost drivers, connection limits, retries, observability and failure recovery without changing live infrastructure.

## 7. Verification and documentation

- Test fresh migrations and a populated upgrade from 005 through 006 and any new head. Use archived fixtures or isolated historical code. Verify existing totals, stored engine responses and previously recorded reviews before and after. Add forward migrations only when necessary. Never edit applied history.
- Run repository formatters as directed in AGENTS.md. Run make contracts twice and verify stable tracked output. Inspect openapi.json, apps/web/src/api/types.ts, apps/web/src/api/catalog.json and apps/web/public/sample.json. Run make migration-check, make check test build, make e2e and make smoke with isolated dependencies. Exercise scripts/drill.py under documented fencing and scripts/benchmark.py. Verify non-root image invoice parsing, SPA fallback, cache headers and API errors.
- Run focused regressions after each fix and repeat the complete relevant gates on the final tree. Attempt reasonable local remedies for setup issues. Record exact failures, skipped environments and remaining risk. Never report a previous session's results as this session's evidence.
- Review README, AGENTS.md, architecture, examples, API contracts, setup commands, maintenance procedures, pilot checklist and cross-links. Fix inaccuracies in current documentation and make clean setup reproducible. Keep immutable source specs and historical phase records intact. Document current deviations separately. Clearly distinguish working functionality, fixture-only providers and deferred work.

## 8. Required deliverables and verdict

Leave the repository with implemented fixes, focused regression tests, updated current documentation and **docs/final-review-and-hardening.md**. Keep that report concise and useful to the next maintainer. Include:

1. Reviewed commit, starting worktree, scope and environment. Summarize what changed and the highest remaining risk.
2. P1–P8 and F1–F6 matrix with concrete evidence and status for each. Include operational, UX and maintainability coverage separately.
3. Findings ordered by severity with affected paths, reproduction, owner impact, root cause, fix, regression evidence and remaining limitations. Distinguish fixed, open, deferred and unverified. Record material design changes with reasons.
4. Verification ledger with commands, observed counts, failures, skips, migration, restore and performance evidence. Describe what could not be exercised locally.
5. Separate decisions for **synthetic demonstration readiness**, **readiness to pause development** and **real-customer pilot readiness**. Use Ready, Blocked or Verification incomplete for each and explain the decisive evidence. Name outstanding gates and what would close each one.

Treat cross-tenant disclosure, irrecoverable loss and restoration of deleted accounts as critical. Treat incorrect financial results, silently altered history, broken core workflows and material export or retention failures as high. Fix confirmed in-scope defects across severities where safe. Do not bury unresolved critical or high issues under passing test counts. Do not claim pilot readiness from synthetic tests. Retain unresolved Phase 3 pilot requirements for hosted recovery, deletion evidence custody, real identity, privacy terms, provider retention, accessibility, accounting review and owner validation.

End the Codex session with the three verdicts, highest-impact fixes, remaining blockers and the report path. Do not stop after diagnosis, a proposed plan or the first successful test run.
