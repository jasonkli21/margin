# Margin · Phase 1 implementation plan
Financial reporting foundation · Handoff for the implementation session

## Outcome

An owner can enter or import a monthly statement, reconcile it, publish it, understand profit and changes, and safely correct a mistake. Deliver a runnable application with real persistence, a usable interface, tests and local setup. Work through the checkpoints in one session. Keep the branch working after each checkpoint.

## Read the repository first

Locate the following files by basename anywhere in the checkout. Read applicable AGENTS.md, inspect existing code, CI and uncommitted work, then read the four project documents in full. Reuse existing conventions and preserve unrelated edits. Bootstrap missing pieces if the repository contains only docs.

| Source | Authority for this phase |
|---|---|
| MARGIN_PRD.md | P1–P4, owner journey, sample and relevant parts of P7 |
| MARGIN_ARCHITECTURE.md | Stack, service boundaries, environment separation, security, delivery |
| MARGIN_FINANCIAL_MODEL.md | Actual statement definitions, signs, precision, comparisons and relevant fixtures |
| MARGIN_DATA_API.md | Tenancy, persistence, import protocol, HTTP behavior and implementation order |

These documents describe a larger pilot. Use this plan for the phase boundary. For ambiguities choose the simplest safe, reversible behavior, document it and test it. Do not silently weaken financial rules or overwrite the source specifications. Resolve ordinary engineering and UX decisions yourself.

**In scope** — P1–P4 including the two-month historical comparison, P7 mapping reuse, recurring draft suggestions, corrections and superseded history. Include a clearly separated sample, local and CI infrastructure, deployable container and an owner walkthrough.

**Later** — P5–P6 targets, planning and scenarios, P7 plan warnings, P8 outcomes, account exports and deletion, billing, integrations, OCR, AI, cash forecasting and multi-location UI. Leave no dead navigation or empty feature modules. Document outstanding retention, deletion, recovery and deployment obligations before onboarding real owners. Use synthetic data locally. This phase requires no remote provisioning or production credentials.

## 1 · Establish a working baseline

- Set up the React/Vite TypeScript web app, FastAPI Python service, SQLAlchemy, Alembic, PostgreSQL and Firebase Auth emulator per architecture. Prefer one workspace per language with lockfiles. Keep money and aggregation in the Python domain. Generate TypeScript transport types from OpenAPI.
- Provide documented commands for clean bootstrap, database startup/migration, auth emulator, dev servers, checks, contract generation, browser tests and container smoke test. Supply safe example environment variables. Fail closed outside local/test when emulator flags or credentials are invalid.
- Build a minimal shell with Overview, Statements and Settings. Support signed-out, initial loading, empty, recoverable failure and session-expired states. Make a fictional sample accessible before registration. Generate its static report from approved synthetic fixtures using the same domain logic. Keep sample and private state separate.
- Prove the web client reaches the real API locally. Serve hashed assets and SPA routing from the single production image. Keep missing API routes JSON 404s. Never bake secrets into assets.

**Exit:** A clean checkout can launch locally without a paid service. CI can validate the stack on disposable infrastructure.

## 2 · Secure ownership and model actuals

- Implement identity verification, /me, atomic business bootstrap, one location, time zone and reporting defaults. Bind ownership to verified identity. Handle duplicate setup submissions. Restrict business edits to the owner. Use one transaction per use case.
- Migrate only Phase 1 entities. Include immutable statement snapshots, mapping versions, receipts and audits now. Use separate migration and runtime roles, composite tenant keys and forced row policies with both read and write checks. Verify a real restricted PostgreSQL connection. Explicitly test bootstrap, missing scope and pooled context reset.
- Keep month boundaries local to the business. Snapshot basis, scope, category, sign treatment and source references at publication. Treat changes to defaults as prospective. Make unknown basis visible.
- Build pure typed normalization, statement aggregation and change attribution. Cover operating and below-operating items, reversals and excluded transactions. Preserve cents as strings at the transport boundary. Use explicit unavailable reasons for undefined ratios. Do not derive money from rendered values.

**Exit:** Fixture A in the model produces $125,000 sales, $107,500 operating costs and $17,500 operating profit. A second owner cannot read or mutate the first owner's data, even through direct SQL with the restricted role.

## 3 · Ship the manual workflow end to end

1. Create a period draft, add/edit/remove lines, identify exclusions, set coverage and save for later. Distinguish blank from zero. Support basis and source controls, and clearly label self-reported manual actuals. Let the owner review all included amounts and acknowledge omissions. Preserve unsaved edits on validation errors.
2. Add reusable recurring rules with effective months. Insert once per eligible manual draft, require review, expose origin and allow override. An edit to a rule must never rewrite a published period.
3. Publish through a single application service shared by CSV and manual flows. Lock the period, check version and expected baseline, reconcile again server-side, write the snapshot, pointer, audit and idempotency receipt atomically. Support the concurrent creation of the first period without duplicate rows.
4. Display the persisted statement and source drill-down. Start corrections from a published snapshot with explicit parent revision. Do not reinject recurring lines. Show the delta before replacement. Keep the prior statement accessible and immutable. For imported corrections retain source controls and adjustments, or replace with a fully reviewed new import.
5. Implement stale edit recovery with a clear reload or review choice. Never silently retry a write against a newer revision. Publish retries with the original key and identical request must return the original authorized result even if the initial ETag is now stale.

**Exit:** Publish January, reload, correct rent and reopen both versions. Demonstrate repeat submission, stale edits and rollback on an injected failure.

## 4 · Add bounded CSV import and reconciliation

Follow the data contract limits and canonical template. Provide a downloadable sample template and a concise explanation of the supported flat format. A typical exported statement may contain headings and subtotals. Help owners explicitly exclude those rows. Keep raw upload bytes out of storage and telemetry.

- Preview account, source value, sign convention, normalized amount, mapping, inclusion and reason side by side. Link summary errors to editable rows. Preserve valid work across corrections. Explain unsupported formats without exposing server details.
- Reuse only confirmed mappings by stable key. Flag changed labels, ambiguous signs, repeated keys, likely totals and duplicate uploads. Permit legitimate duplicates after review. Never double count an imported amount and a recurring suggestion.
- Show two separate checks for net sales and bottom line. Compare each independently supplied control to source-derived amounts before adjustments. Display exact gaps and then a separate adjustment bridge. Block mismatches even when offsetting errors leave profit unchanged. Validate coverage on the server.
- Make draft replacement explicit and cancellation lossless. Persist mappings only on confirmed action. Existing revisions remain reproducible after remapping. Use the same publication command as manual entry.

**Exit:** Import the canonical $10,000 example. Show $2,000 operating profit after coverage and controls. Reject a one-cent mismatch. Repeat in a second month with mapping reuse. Verify cancellation and exact reupload do not append lines.

## 5 · Complete the owner experience

- Lead with the latest published month, basis, sales, operating profit, operating margin and change. Expose gross profit, loaded labor, prime cost, occupancy, all other expense groups and net result in an expandable statement. Provide direct navigation to contributing source rows.
- Compare two compatible published periods with a signed change bridge. Rank favorable and unfavorable effects, label which profit measure the bridge explains and reconcile exactly. Handle disappearing categories and negative values. Show dollar changes even when percentage growth is undefined. Never present a guessed cause.
- Give first-time owners an actionable entry point. With one month offer another statement. With two enable comparisons. With three or more show a trend with missing months visibly blank. Disable incompatible comparisons with a specific explanation.
- Use neutral colors, legible typography, right-aligned tabular figures and restrained emphasis. Review narrow mobile and desktop states with long labels, large amounts and deficits. Preserve keyboard flow, visible focus, labeled controls, status announcements and accessible alternatives to charts. No meaning conveyed by color alone.

**Exit:** An owner can follow a changed profit number to a source row and revise a mistake without losing the original month.

## 6 · Verify and hand off

Run the meaningful checks below, repair failures and rerun affected suites. Keep fixtures synthetic. Avoid trivial snapshots and tests that duplicate production formulas.

| Boundary | Minimum evidence |
|---|---|
| Domain | Independently specified model fixtures, sign and reversal cases, no float drift, zero sales, order invariance and exact bridge |
| Database | Fresh migrations, restricted role isolation after commit/rollback, tenant foreign keys, immutability, atomic failure and concurrent publication |
| HTTP | Missing/invalid identity, foreign IDs, malformed CSV, controls, retries, stale ETags, changed key payload and response schema |
| Browser | Sample to empty owner, manual publish, imported second month, comparison, correction/history and sign-out. Inspect desktop and mobile |
| Packaging | Lint, type checks, generated contract drift, CI, single-image build, health, SPA deep link and API 404 |

Update README with one clean start path, a synthetic walkthrough, test commands and troubleshooting. Write docs/phase-1-implementation.md with P1–P4/P7 traceability, important design choices, migration and runtime role setup, verification outcomes, residual risks and concrete prerequisites for real data. Record unavailable checks with the exact blocker. Leave the independent review report for the reviewer.

Finish with a concise summary of changes, commands run and unresolved issues. Do not mark incomplete flows as passed or require cloud deployment to demonstrate local functionality.
