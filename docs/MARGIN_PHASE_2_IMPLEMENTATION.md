# Margin · Phase 2 implementation plan
Decision modeling, break-even analysis and saved scenarios · Handoff for one implementation session

## 1. Product outcome and scope

An owner opens a published month, asks whether hiring, raising prices or renewing a lease will pay off, compares up to three alternatives and saves a decision. When the underlying statement changes, the owner can see exactly which numbers were used and deliberately update the plan without losing the original.

| Requirement | Complete when |
|---|---|
| P5 · Sales targets | The owner confirms cost behavior, sees break-even and target operating profit translated into sales and daily checks, and understands missing inputs or capacity limits. |
| P6 · Decisions | Both full-month and incremental models work through server previews, saved versions, reload and side-by-side comparison. Each result exposes its assumptions and cost of the decision. |
| P7 · Corrections | Supersession is visible in lists, details and comparisons. A reviewed rebase creates a new version. Old results and actuals remain intact. |
| P1–P4 · Regression | Sample, onboarding, imports, publication, correction, historical comparison and sign-out still work. |

Store the intended target month now. Phase 3 owns actual-versus-plan outcomes, exports and deletion. Keep cash forecasting, integrations, billing, AI, recipe economics and multi-location features out. Keep the synthetic-data restriction and existing pre-pilot gates. No deployment or remote provisioning.

## 2. Start from the reviewed repository

Start with git status --short. Read AGENTS.md, README.md, this plan and the four original specs in docs/ (MARGIN_PRD, MARGIN_ARCHITECTURE, MARGIN_FINANCIAL_MODEL and MARGIN_DATA_API). Read phase-1-implementation.md, phase-1-independent-review.md and phase-1-review-fixes.md there. Inspect current migrations, runtime privilege checks, gateway, report assembly, API generation and web features before choosing file boundaries.

The P1–P4 boundary in AGENTS.md describes the previous release. Update that statement for this phase, retaining its safety and verification rules. Preserve the five original specifications and unrelated edits. Record new decisions in docs/phase-2-implementation.md. Resolve ordinary implementation and UX details independently. Follow the financial model for arithmetic and the data contract for resource semantics.

**Integration constraints from Phase 1**

- The existing API ends at actuals and overview. Extend the current FastAPI application and generated client. Reuse the Python domain, application commands, parameterized gateway and existing React features. No parallel service, state framework or replacement database layer.
- Published reports include revision ID, sequence, frozen inputs, normalized values, totals, engine and zone. Read the authoritative stored snapshot. The original actuals engine 1.0.0 must remain readable. Version planning separately.
- Migration 003 narrowed grants and startup checks reject excessive privileges. Add a forward migration after the actual head. Update privilege validation, CI database setup and tests together. Avoid broadening any existing actuals permission.

## 3. Build in five working increments

### A. Establish the baseline adapter and pure engine

Create typed planning inputs and outputs under apps/api/src/margin/domain. Keep database reads, current time and network calls outside. Port the planning formulas and golden cases from the financial model into independent tests before connecting UI.

1. Resolve one authorized published revision. Never plan against a draft, the sample as a private revision, or a floating “latest” pointer. Snapshot location, basis, period, local zone, source status, operating lines and totals. Flag unknown basis and self-reported data. Preserve Phase 1 restrictions on incompatible comparisons.
2. Reconcile the planning inputs to frozen net sales and operating profit in cents. Include signed adjustments exactly once. Exclude subtotal rows, ignored rows and below-operating lines from operating drivers. Keep depreciation in operating costs. For mismatches fail closed with a specific diagnostic. Never reconstruct historical actuals using today's mappings.
3. Give every relevant cost component a stable revision-scoped identifier. Phase 1 line labels and account keys can repeat. Use persisted line identity or a deterministic reference to immutable snapshot position and component type. Keep adjustment components distinct. Reject foreign, duplicate, missing or stale references. Never accept client-supplied baseline balances.
4. Represent fixed, volume-linked, sales-linked and mixed costs. Mixed means a fixed amount and a single driver for the remainder. Suggest classifications with reasons, support grouped confirmation and allow line overrides. Require explicit confirmation. Keep exceptional credits visible, with explicit treatment such as retaining a signed fixed credit or removing a one-off in the projection. Preserve the baseline and expose the adjustment separately.
5. Use Decimal and signed integer cents, string amounts and decimal ratios on the wire. Round projected lines once, half up, then sum. Derive percentages from totals. Round required sales upward to cents and whole daily checks upward from unrounded targets. Keep display formatting separate. Never store a float, NaN or infinity.

**Full-month mode.** Let owners change net price and volume independently, adjust individual input costs or rent, and add a fixed cost such as fully loaded payroll. Show projected sales, cost breakdown, operating profit, margin, signed change and a bridge that ties to the cent. Include fixed and variable totals, contribution rate, break-even and sales required for a chosen operating profit. Explicitly state constant mix and relevant capacity assumptions. Net price affects sales-linked fees, while ingredients follow volume. Apply a line multiplier before its fixed-dollar adjustment. Reject impossible splits and unintended duplicate changes. Keep unchanged below-operating items separate if displayed.

**Incremental mode.** Make “Can I afford more staff?” and “Should I add a shift?” short workflows. Collect fully loaded cost, truly additional sales, incremental contribution rate and optional displaced contribution. Explain which costs the rate already covers. Show profit delta, resulting operating profit, required new sales and optional checks/day. Avoid forcing a complete cost classification here. Keep this mode independent from full-month adjustments. If the rate is unknown, request it or show clearly labeled sensitivities. Never substitute a default margin silently.

**Edge behavior.** Distinguish missing from zero. Invalid multipliers and rates return field errors. Zero price, nonpositive baseline sales or nonpositive contribution must not produce misleading break-even values. Preserve valid outputs when an optional denominator is absent. Use a scenario-consistent net check and a positive whole number of open days. Avoid applying a price increase twice. Flag targets beyond stated capacity and staffing thresholds. Show unavailable reasons instead of infinite, negative or fabricated targets.

**Exit:** The domain passes all applicable financial fixtures, a no-change scenario exactly reproduces actuals, and every projected delta reconciles.

### B. Expose a working preview before persistence

Add POST /api/v1/businesses/{business_id}/previews. Provide the minimum typed baseline details needed to set up drivers, extending an existing response or adding a scoped read if necessary. Use discriminated mode schemas. Validate bounded payloads, precision, unique references and ownership. Reject irrelevant fields for the selected mode.

The server returns baseline identity and status, normalized inputs, model version, results, source references, warnings, unavailable reasons and preview hash. Follow the data contract's SHA-256 canonicalization. Include all result-affecting inputs, canonical decimal representations, deterministic ordering by stable identifier, revision and model version. Preserve distinctions between omitted and zero values. Verify a fresh hash on save. It does not grant authorization. Preview must have no persistent writes.

Build one complete owner journey now. Start from Overview, pick a published month, model a new shift and inspect the result. Generate transport contracts and use existing authenticated request handling. Debounce edits, cancel superseded requests and ignore responses for prior input generations even if cancellation fails. Disable Save while inputs are stale, invalid or calculating. Do not present old results as current after a failure.

### C. Save immutable versions and handle corrections

Implement plans, immutable plan_versions and required references, constraints and indexes. Keep the plan as a lightweight identity and current-version pointer. Snapshot name, target month, author, baseline ID, assumptions, frozen inputs, outputs, model version, timestamps and hash at version level. Distinguish a new alternative from a revision to the same alternative. A target is a local calendar month and does not need an existing published period.

- Scope all operations by business and active membership. Use composite foreign keys, forced read/write policies and restricted grants. No runtime update or deletion of frozen versions. Protect pointer consistency. Reuse receipt and audit conventions. Ensure the rollout can migrate an existing database with populated Phase 1 history.
- Add POST and GET /plans, GET /plans/{id}, POST /plans/{id}/versions and POST /comparisons under the same business prefix. Return bounded lists and version history with exact version selection. Keep comparisons separate from the existing actuals overview. Compare one to three distinct versions sharing the same baseline revision, mode and target month. Explain incompatible selections and enforce restrictions server-side.
- Under the existing transaction pattern authorize, serialize competing writes, check replay receipts before stale-state failures, verify baseline and plan pointers, recompute and validate preview, then write version, pointer, audit and receipt together. Use consistent lock ordering with publication. Identical authorized retries return the original result, changed payload under the same key returns 409, stale plan ETag returns 412. A correction between preview and save must prompt review rather than silently switching months.
- Compute supersession from the current period pointer. Historical reads use stored results even if mappings, settings or engine versions change. If an engine is retired, preserve read access and require explicit upgrade before recalculation.
- Rebase deliberately. Show old and new baseline amounts, changed lines and classifications, carried assumptions and changed results. Carry only unambiguous matches. Reconfirm missing, split, repeated, added or reclassified costs. Never match by label alone or assume positions survive a correction. Require confirmation and a fresh preview. Save a new version in the same plan with lineage. Cancel leaves both records untouched.

**Exit:** Save, reload and compare three alternatives. Correct rent through Phase 1. Original plans show a warning and unchanged results. Rebase one, inspect both versions and verify the other alternatives remain untouched.

### D. Finish the Decisions experience

- Add a working Decisions destination and a contextual action on a published Overview. When there are no published months, offer a direct path to create a statement. Keep the public sample isolated. Default to the current published revision for the selected month and always display period, revision, reporting status and target month.
- Lead with owner questions about hiring, price changes, rent and sales targets. Reuse the two engines. Reveal advanced assumptions progressively. A first-time owner should not need to understand accounting terminology to try the incremental case.
- Pair sliders with precise labeled inputs. Offer Reset to baseline, a clearly named save action, Save as alternative and explicit new version. Preserve unsaved edits through recoverable errors, warn on accidental navigation and clear all private state on sign-out or owner change. No browser persistence of financial inputs.
- Show current, planned and difference together. Lead with monthly profit impact and required sales. Make drivers, units and source amounts inspectable. Compare alternatives in aligned rows on desktop and stacked sections on phones. Highlight differing assumptions. Keep text equivalents, neutral styling, visible focus, tabular numerals and non-color status cues consistent with Phase 1.
- Test keyboard entry, error focus, slow responses, very large and negative figures, long labels and 375 px layout. Avoid announcing every slider movement. Provide explicit conflict recovery without overwriting an owner's edits.

### E. Verify, document and hand off

Use independent expected numbers. The following supplement the full set in MARGIN_FINANCIAL_MODEL.md.

| Case | Expected result |
|---|---|
| Fixture A unchanged | $17,500 operating profit, 14% margin, $98,644.58 break-even |
| A with price +10% and volume −10% | $123,750 sales, $32,625 volume costs, $5,692.50 sales-linked costs, $19,932.50 profit |
| A rent +20% and loaded labor +10% | $10,975 profit, −$6,525 change |
| $1,000 mixed cost, $400 fixed, rest volume, volume +25%, line multiplier 1.10, then +$50 fixed | $1,315 projected cost |
| Shift costing $3,000, 60% contribution, $4,000 new sales, 25 days, $32 check | −$600 profit change, $5,000 required, 6.25 checks/day, whole target 7 |
| Same shift with $300 displaced contribution | −$900 profit change, $5,500 required |
| January sales $10,000, costs $8,000, then rent corrected upward $100 | Under the first shift assumptions old projected profit stays $1,400. Confirmed rebase gives $1,300. Delta remains −$600. |

**Verification matrix**

- Domain tests cover identity, sensitivity to price versus volume, reversals, order invariance, fixed steps, rounding boundaries, unavailable ratios and exact delta reconciliation.
- Real PostgreSQL tests with the restricted role exercise each new table, fresh and upgraded schema, existing snapshot readability, tenant isolation after pooled commit/rollback, rejected cross-business relationships, immutable records, concurrent version updates, save versus correction, replay after response loss and injected rollback.
- API tests cover invalid/foreign references, contradictory modes, mismatched hashes, same inputs in different order, incompatible comparisons and version-specific reads. No side effects on preview. No sensitive values in errors or telemetry.
- Browser tests follow the exit journeys above plus fast successive edits with delayed responses, failed save recovery, session switch, direct navigation and a Phase 1 regression. Inspect desktop and 375 px. Measure preview latency separately from debounce time using representative synthetic inputs. Report local conditions and avoid claiming hosted targets.
- Follow AGENTS.md formatting instructions. Run make contracts and inspect generated changes, then make check test build and make e2e with dependencies available. Run make smoke for packaging changes. Diagnose and fix failures. Record exact blockers for unavailable checks.

Update README with a reproducible synthetic walkthrough. Write docs/phase-2-implementation.md with requirement-to-test traceability, migration and privilege changes, calculation and compatibility decisions, commands and observed results, limitations and remaining pilot gates. Preserve Phase 1 reports. Leave the independent review for a separate session.

**Completion bar:** A clean local checkout supports both decisions from published actuals through comparison, supersession and confirmed rebase. No silent cent discrepancy, stale save, mutable historical result, tenant leak or regression in actuals is acceptable. Summarize changes and unresolved risks honestly.
