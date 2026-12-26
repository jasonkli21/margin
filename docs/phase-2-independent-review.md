# Phase 2 independent review

Reviewed `1074f443b69ef102da18d92b288e6121560e6444` from a clean tree. I used the [Phase 2 plan](MARGIN_PHASE_2_IMPLEMENTATION.md), [product requirements](MARGIN_PRD.md), [financial model](MARGIN_FINANCIAL_MODEL.md), [data contract](MARGIN_DATA_API.md), [architecture](MARGIN_ARCHITECTURE.md), README, AGENTS and both phases’ implementation notes. These findings concern the original commit. See [fixes and verification](phase-2-review-fixes.md) for the revised behavior.

**Hold the original build.** The original 48 Python and four web tests passed locally. They left material gaps in baseline eligibility, correction review and the interpretation of targets.

## Financial and workflow findings

| Priority | Finding at the reviewed commit | Consequence |
| --- | --- | --- |
| High · P5/P6 | In `domain/planning.py::baseline`, included subtotals are skipped before reconciliation. A positive subtotal in one category and equal credit in another can cancel. Similarly, moving a cent between categories preserves all three checked totals. | The owner can see the right starting profit while losing a driver or a credit choice. The projection can diverge as soon as volume changes. Check each frozen category and reject contributing subtotals explicitly. |
| High · P7 | `Modeler` resets via `initial(base)` during correction review. A previously blank unmatched treatment becomes a suggestion accepted by the group checkbox. The saved component also lacks the source kind and recurring rule identity. A CSV key supplied later can appear stable even if the file had no key. | A different cost can inherit a driver, multiplier or dollar change. Require positive identity evidence for carry and preserve the need to classify after reset. |
| Medium · P5 | A target for February 2026 accepts 31 open days on both client and save. At $5,500 and $32 per check that shows 6 whole checks per day instead of 7 over 28 days. | Daily targets can be understated even when the monthly math is exact. The service knows the target month at save time. |
| Medium · P5/P6 | `Results.Comparison` only includes target reasons. A sales estimate can cross a staffing step while the break-even point fits. The comparison omits the estimate warning and model identity. Conversely, zero volume with both denominators supplied prompts the owner to supply them again. | A saved alternative can appear feasible outside its cost range. Show the model warnings alongside the target reasons. |
| Medium · P7 | History sorts by transaction timestamp before sequence. PostgreSQL records the transaction start before the command obtains the business lock. The archive then drops the first element by position. | An older version can be hidden or the current version duplicated. Use the immutable sequence and select older records explicitly. |
| Medium · privacy | Validation error locations can include a client-supplied coverage dictionary key. The existing extra-field test exercises a different path. Startup checks active row security but would also accept a table without forced row security for a non-owner. | Avoid reflecting arbitrary keys and detect policy configuration drift. No cross-tenant disclosure was observed. |
| Low · API and UX | A missing plan can return an empty history at nonzero offset. Out-of-range sliders show their endpoint, overridden bills still display the original suggestion as fact and collapsed histories can hide selected versions. Stale preview errors only offer retry. | Use consistent missing-resource errors, distinguish suggestions, keep selections removable and provide a route to the corrected record while retaining edits. |

## What held up

- Rechecked Fixture A, the mixed bill, signed adjustments, incremental displacement and exact ceilings. For the price and volume case, sales of $123,750 less $65,500 fixed, $32,625 volume and $5,692.50 sales-linked costs give $19,932.50. The shift leaves $2,400 before the $3,000 fixed step. With $300 displaced the shortfall is $900. I found no need to change the core formulas.
- Traced token verification ahead of checkout, local scope, parameter binding, forced policies and composite references in 004. The owner lock precedes receipt lookup. A genuine retry precedes the version and live baseline checks. Preview and comparison transactions are read-only. Tests cover competing saves, correction races, rollback, foreign IDs and pooled context reset. The original tests simulated model retirement with a patched constant and did not independently exercise the previous binary’s receipt.
- The prior smoke failure was an environment finding. OrbStack includes Docker tools outside the default PATH. The existing Compose database did not pass the head check. Verification used isolated databases to preserve that installation.

The review covers synthetic P1–P7 workflows. Recovery, retention, production identity, owner and bookkeeper validation, and Phase 3 remain separate gates.
