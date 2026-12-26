# Margin · Phase 3 implementation plan

**Outcome review, data portability and pilot readiness** · Implementation handoff

## 1. What the owner should be able to do

Open a saved decision when its target month closes. See how reported operating profit compares with the exact expectation saved at the time. Understand the largest differences, record whether the decision was implemented and download a report for a bookkeeper. From Settings, retrieve all account data or close the account with clear confirmation and an accurate explanation of retention.

Complete PRD P8 and harden P1–P7. Preserve the existing synthetic-data policy. Deliver a locally verifiable release candidate and an evidence-based list of remaining pilot gates. Do not deploy, provision remote resources, onboard real owners or operate on shared data. A separate session will review the changes.

| Required in Phase 3 | Deferred |
|---|---|
| Published actuals versus saved versions, review history, CSV and full-account export, account closure and purge, retention, restoration rehearsal, usability and reliability | Cash forecasts, POS/accounting sync, billing, third-party analytics, AI, bookkeeper logins, multiple locations, new planning models |

## 2. Establish the actual starting point

Start with git status --short. Read AGENTS.md, README.md, this plan, the four MARGIN project specs under docs/, both phases’ implementation notes, independent reviews and review-fix notes. Inspect the current checkout and CI before coding. Preserve unrelated edits and original specifications. Update the active phase in AGENTS.md and keep the existing safety rules. Record decisions and deviations in docs/phase-3-implementation.md.

The reviewed Phase 2 snapshot used Alembic head 004 and planning-1.0.1. Verify the current head. The later review fixes supersede earlier pending-review notes. Retain old snapshot readers, including plans without origin metadata. Never recompute an old projection with a new engine or mutate an existing actual, plan or receipt to add outcome data.

- Extend the current Python domain, application commands, parameterized SQL gateway, FastAPI contracts and React features. Keep the existing stack and generated client. Do not replace the authorization or transaction design.
- Actuals are immutable revisions. Plans have immutable versions with baseline_id, target_month, mode, engine and frozen preview. Use preview.result for projected amounts. EffectLine.ref links to frozen components within a single snapshot. It is not a cross-month key.
- Current history lists use offset pagination. For exports and review selection use pinned IDs and a consistent read. Never assemble a full archive by walking changing UI pages.
- Start from a clean, disposable restricted-role PostgreSQL setup. Check migration state before running tests. Capture existing test failures. Never reset an existing developer database to obtain a pass.

## 3. Increment A · Compare expected and reported results

Build and test a pure typed domain function taking one saved version and one authorized target revision. Return a structured outcome with provenance, signed deltas, explanations, warnings and unavailable reasons. Expose it through an application read using a consistent database snapshot.

### Selection and comparability

1. Resolve the exact saved version, even when a later version exists. Default to the current published revision for its local target month. A draft or missing target is a waiting state with a link to the appropriate statement workflow. Never substitute the latest available month.
2. Validate business, location, reporting month, currency and compatible known accounting basis. Preserve Phase 1 scope rules. Identify self-reported inputs. Explain blocked comparisons without disclosing foreign IDs. Show plan version, baseline month and revision, target month and revision, source status, engine and review date.
3. Distinguish a superseded baseline, a newer plan version and a corrected target. None rewrites an earlier review. Offer to inspect the latest target alongside the previously reviewed pair. Do not silently rebase. Flag retrospective comparisons when the plan was saved after the target was published. Avoid presenting these as advance predictions.
4. Let the owner record Implemented, Partly implemented, Not implemented or Unsure. Default to unanswered. Save only on an explicit action. Keep an append-only review referencing the exact plan version and target revision with status, timestamp and outcome calculation version. Preserve historical result values or a versioned deterministic reader. No free-text financial notes are needed.

### Financial semantics

- Define variance as reported minus planned. For revenue, profit effect equals actual minus planned. For expenses, profit effect equals planned minus actual. Use signed cents and Decimal. Compare operating profit to operating profit. Show margin movement in percentage points only when both denominators are valid. Label baseline change separately from plan variance.
- **Full month.** Show expected, reported and signed difference for net sales, operating costs, operating profit and margin. Build the bridge from frozen projected values and reported categories. Include new costs, removed lines, recurring components, signed adjustments and credits once. Exclude subtotals, draws, principal and below-operating items. Reconcile all effects to the profit gap exactly. Rank the largest favorable and unfavorable effects and expose the rest. Use a labeled category or unallocated planned amount when a valid projected cost lacks line attribution. Never invent a match or use a balancing entry to hide an error.
- Permit line drill-down only with unambiguous provenance. Respect the Phase 2 rules for stable original keys, category, origin, label, sign and recurring identity. For ambiguous lines show category totals and source details. If only the stored summary is reliable, show that summary and explain why detail is unavailable. Flag internal inconsistencies for investigation.
- **Incremental decision.** Compare whole-month operating profit with the saved resulting operating profit. Show assumed new sales, costs, displacement and expected incremental profit separately. A monthly statement cannot isolate the realized contribution from a new shift. Do not assign the whole gap to that decision, infer its return or fabricate projected category amounts. Baseline-to-actual context, if shown, must be distinctly labeled.
- Use language such as “Operating profit was $300 above plan. Other changes during the month may have contributed.” Avoid causal or tax conclusions. Never treat missing input as zero.

### Independent acceptance fixture

All values below are synthetic dollars. Use the same basis and location, and confirm unlisted costs are zero.

| Measure | January baseline | February full plan | February reported | Profit effect vs. plan |
|---|---:|---:|---:|---:|
| Net sales | 10,000 | 11,000 | 10,800 | −200 |
| Ingredients | 3,000 | 3,300 | 3,180 | +120 |
| Loaded payroll | 3,500 | 3,500 | 3,700 | −200 |
| Rent | 1,500 | 1,500 | 1,560 | −60 |
| Marketing | 0 | 0 | 100 | −100 |
| **Operating profit** | **2,000** | **2,700** | **2,260** | **−440** |

Generate the full plan with volume +10%, unchanged price, volume-linked ingredients and fixed payroll and rent. Actual profit rose $260 from January yet fell $440 short of plan. Margin was 20.93% versus 24.55%, a decline of 3.62 percentage points calculated before display rounding. Correct February rent upward $100. New profit is $2,160 and the gap is −$540. Reopen the first review and reproduce −$440.

Separately model $4,000 new sales at 60% contribution and $3,000 fixed cost against January. Expected incremental delta is −$600, resulting profit $1,400. Original February is $860 above that expectation. The decision’s actual incremental effect remains unknown.

## 4. Increment B · Wire outcomes into the owner journey

Keep existing saved-plan comparisons working. Under /api/v1/businesses/{business_id}, extend POST /comparisons with an optional exact target revision for compatible saved versions or use a dedicated outcome read if needed for compatibility. Document the choice. Add a scoped review command and history read. For writes use existing authorization, tenant keys, idempotency, safe replay, audit and transaction conventions. Detect a correction racing a review. Show the new revision and require explicit selection before recording a different pair.

- In Decisions, show Awaiting statement, Ready to review, Reviewed or Updated actuals on saved versions. Link from a newly published statement to relevant decisions. Avoid a new top-level reporting dashboard. Batch status lookups to prevent one query per card.
- Default to one readable comparison. Preserve the existing three-version limit and same-baseline, mode and target restrictions for side-by-side views. Keep server outputs authoritative. Offer a concise bottom line, then assumptions and details. Display history and source links.
- Keep sample data separate from owner records. Add a synthetic worked outcome to the sample or walkthrough without creating a private identity. Improve first-run guidance from statement to saved decision to review. Handle no data, expired auth, stale tabs, loading, error and retry states.
- Keep the neutral visual hierarchy. Check 375 px, desktop, zoom, keyboard, visible focus, screen-reader names, long labels and negative amounts. Provide readable text/table equivalents. Preserve private query scoping, clear on sign-out and ignore late responses after account switches.

## 5. Increment C · Export useful reports and complete account data

Implement the scoped GET /export contract and contextual UI. Reuse the same authorized read models and pinned versions shown on screen. No browser-side recalculation.

| Export | Required contents |
|---|---|
| Statement CSV | Period, basis, revision, source status, normalized lines, adjustments, exclusions and reasons, subtotals clearly distinguished, totals |
| Comparison CSV | Exact saved versions, baseline and target references, engine, assumptions with units, projected amounts, reported values where available, signed differences, warnings and review status. Support saved alternatives before actuals exist. |
| Account ZIP | Versioned manifest with counts, capture time and file descriptions. Include owner-visible settings, mappings, rules, current drafts, historical statements and lines, plan versions, assumptions, results and reviews. Include machine-readable data sufficient to preserve nested structure. |

Require recent authentication for full export. Exclude credentials, tokens, internal access controls, other tenants, transient receipts and private operational logs. Document omissions. Avoid persistent server copies. Use a bounded, consistent snapshot and stream with deterministic ordering. Fail before offering an incomplete archive if a size limit is reached. Release database resources on disconnect. Use fixed safe filenames, explicit attachment types, no-store and no sensitive URL parameters.

Use a standards-compliant CSV writer. Neutralize spreadsheet formulas in untrusted text including leading whitespace and control characters. Preserve actual signed numeric fields and original text in the machine-readable archive. Test Unicode, commas, quotes, newlines, missing values, very long labels, duplicate names, malicious text, negative amounts and archived versions. Parse generated files in tests and reconcile totals and manifest counts. Audit successful preparation separately from client download completion.

**Exit:** A corrected target never changes a CSV requested for an earlier pair. Creating a new plan during export cannot cause skipped or duplicated versions. Exported figures agree with the UI to the cent.

## 6. Increment D · Account closure, retention and recovery

Design the data lifecycle before implementing destructive operations. Test exclusively against disposable synthetic tenants. Add forward migrations, composite tenant references, forced read and write policies, minimal grants, startup checks and real database tests for each new table. Keep the ordinary runtime role unable to delete arbitrary immutable records.

1. **Recent sign-in.** Verify server-side time since authentication for account export and closure, using Firebase auth_time rather than token refresh time. Document a short configurable window and test missing, stale and future claims. Let the owner reauthenticate without accidentally submitting a destructive action.
2. **Owner confirmation.** Separate closure from normal settings. Explain the single-owner business scope, access loss, deletion timeframe and backup limits. Offer export first. Require explicit confirmation identifying the business. Cancel must have no effect. Never close an account from a GET request or a client-only state change.
3. **Immediate disablement.** DELETE the scoped business per the data contract. Atomically authorize, serialize competing writes, disable access, persist a minimal deletion job and return 202 with a receipt. Make retries safe without exposing data to a disabled account. Reject existing sessions, stale jobs and further exports. Clear private client state and coordinate Firebase revocation and identity removal with retry handling. Prevent unintended recreation from an old token.
4. **Purge.** Implement a narrowly privileged, idempotent maintenance command isolated from the web role. Include claims, retry/backoff, crash recovery, dry-run counts and failure alerts. Cover all business data, duplicate snapshots, plan previews, audit payloads, normalized imports, receipts and user links. Handle the single-owner identity only after confirming it has no other active scope. Retain only minimal deletion evidence. Target purge within seven days. Supply scheduling instructions and an overdue check. Never depend on work continuing in a response process.
5. **Retention.** Implement 30-day abandoned draft expiry based on last meaningful edit, advance in-app warning and a way to retain an active draft. Document warning lead time and rollout handling for existing old drafts. Recheck eligibility under lock to protect concurrent saves and publication. Expire receipts after their documented 24-hour replay window, including frozen copies. Keep live published history intact. Test clocks around boundaries.
6. **Restore safety.** Maintain deletion evidence independently of the backup being restored. Rehearse backup, closure, purge and isolated restore of a pre-deletion snapshot. Reapply deletion evidence before enabling access. Fail closed if evidence is missing or stale. Verify the deleted owner remains inaccessible and the control tenant's totals, plans, permissions and reviews still match. Record elapsed recovery and snapshot age against the 8-hour recovery and 24-hour loss objectives. Provider retention and hosted drills remain external gates until actually verified.

Document a data inventory, minimal maintenance credentials, operational commands, failure handling and retry procedures. Distinguish automated local evidence from operator actions still required. Keep production scheduling and credentials out of the local walkthrough.

## 7. Increment E · Pilot measurement and release verification

Use a minimal first-party event interface for setup_started, preview_ready, published, scenario_saved, outcome_reviewed and export_completed. Capture pseudonymous identifiers, timings and event type only. Never send amounts, raw text, tokens, email or uploaded content. Deduplicate retries, separate the sample and document retention and deletion. No external provider required. Record definitions for time to first reconciled month, assistance, second-month return and owner decision review. Paid interest and owner interviews remain manual.

| Boundary | Evidence required |
|---|---|
| Domain | Fixture above, zero or negative sales, rounding, credits, adjustments, duplicated and changed keys, unknown basis, old engines and unavailable details |
| Database | Fresh setup and populated upgrade from Phase 2, restricted roles, isolation after commit/rollback, idempotency, concurrent correction, closure racing a write, purge retries and restore replay |
| API and files | Unauthorized and foreign IDs, recent-auth challenges, pinned revisions, safe error bodies, parsed CSV/ZIP and no private cache or log leakage |
| Browser | Sign in, publish, plan, publish target, review, export, correct, reopen historical pair, reauthenticate, cancel closure, close a disposable account, prove second owner unaffected |
| Operations | Local image smoke, migration head check, health, SPA navigation, synthetic large histories, archive resource bounds, recovery evidence, keyboard and phone walkthrough |

Follow AGENTS.md for formatting and generated assets. Run make contracts, make migration-check against the disposable upgraded database, make check test build, make e2e and make smoke. Use the documented SMOKE_NETWORK override when needed. Rerun affected checks after fixes. Record environment, commands, actual observations, skipped paths and precise blockers. Keep regressions focused on behavior. Preserve Phase 1 and 2 suites.

Measure local warm overview and preview performance and the 2,000-row import. Report concurrency, dataset, timing method and p95 alongside architecture targets. Separate cold starts and hosted unknowns. Do not infer cloud readiness from a local run.

## 8. Handoff and release decision

Update README with an end-to-end synthetic walkthrough. Write docs/phase-3-implementation.md with scope, design decisions, schema and role changes, API examples, P1–P8 evidence, review fixture results and unresolved risks. Add a concise operations runbook and pilot checklist covering retention jobs, identity, backup expiry, deletion replay, incident response, deployment rollback and remaining owner/bookkeeper validation. Link them from the implementation note.

Give separate verdicts for **ready for independent review** and **ready for real customer data**. The second remains blocked until hosted controls, provider retention, accounting review, privacy terms, real authentication, usability checks and restore evidence are verified. Name each unverified gate and how to close it. Preserve the independent review as a separate task.

Stop release for unexplained financial differences, history mutation, tenant exposure, unauthorized downloads, deletion bypass, false completion receipts or restored access to deleted data. Complete all safe local work before reporting remaining blockers.
