# Independent review of Phase 4

Reviewed commit `88a108ab02fbfc9893456fb8b9ce4e6b520e9ec2` against the [Phase 4 plan](MARGIN_PHASE_4_IMPLEMENTATION.md), [PRD](MARGIN_PRD.md), [architecture](MARGIN_ARCHITECTURE.md), [financial model](MARGIN_FINANCIAL_MODEL.md), [data contract](MARGIN_DATA_API.md), README, AGENTS and [delivery evidence](phase-4-implementation.md). The findings below describe the submitted commit. [Corrections and rerun evidence](phase-4-review-fixes.md) are separate.

**Disposition at review** — Hold the submitted version. Two independent examples violate the one-cent release gate. A cash schedule can omit unpaid obligations. The earlier publication, decision and account paths require regression coverage alongside the new workflows.

## Findings

| Priority | Boundary | Observation and consequence |
| --- | --- | --- |
| High | F4 · domain/menu.py, cost and sales_mix | A one-cent pack of 26 at full yield, 13 units per serving, produced zero cents. Even 80-digit division before multiplication can shift a half-cent below the rounding boundary. Three servings should allocate 1, 0, 1 cents. Independently rounding the supplier delta can also contradict the two displayed serving costs. |
| High | F1 · domain/forecast.py, forecast | Sales of 3, 3 and 4 cents at 65% monthly growth should produce 5.5 cents rounded to 6. Dividing before compounding gave 5. Planning also accepted a statement from a future local calendar month as observed history. |
| High | F2 · domain/cash.py, schedule | Marking a recurring event already paid skipped every occurrence. A January payment reflected in opening cash could erase February and March rent. Changing an estimate list after choosing a replacement could remove a different payment at the same array index. |
| High | F3 · application/workspace.py, findings | Opening one cent below reserve followed by a 501-cent payment three days later put the 502-cent gap on the wrong day. Correcting the invoice to paid left the old schedule eligible for current warnings. A superseded recipe could also keep generating a supplier observation. |
| Medium | F1, F4 · WorkEditor, Monthly, Compare, Food | Saved assumptions read live statement history after corrections. Comparisons lacked a frozen basis when no actuals matched. Newly closed months and corrected mix references lacked refresh cues. Changes to an item ID, unit or recurring assumption could retain an unrelated mapping, conversion or confirmation. Earlier invoices offered an obsolete payment link. |
| Medium | F5 · adapters/intake.py and providers.py | A stray quote in an unquoted ID passed strict CSV parsing. Numeric dates could become Unix timestamps. A malformed supported PDF item could disappear beside valid lines. Malformed provider fixtures raised raw exceptions, and duplicate Square lines or excessive discounts could reach the review batch. |
| Medium | F5, F6 · resource limits | Concurrent PDF children could together exceed the proposed container memory. Cash validation materialized up to 100 full invoice results with nested recipes for a simple payable check. Repeated sales caused repeated full catalog scans. These costs occur before the output-size guard. |
| Medium | F6 · exports and database tests | UUID ordering loses the price tie-break order in the account archive. The foreign insert test omitted required fields and accepted any database failure, leaving the exact denial unproven. |
| Low | F3 · domain/insights.py | The earliest supported January attempted an out-of-range prior month. Share threshold comparisons used intermediate division despite the exact two-point rule. |

## Controls and remaining gates

Traced identity verification, business and subject scope, owner locking, receipt replay, preview recomputation, version insertion, audit and membership purge through the HTTP layer, gateway, workspace commands and migration 006. No unauthorized tenant access was demonstrated. The migration uses forced row policies and a composite predecessor constraint. The service has no workspace update or delete grant. Keep the runtime and worker separate.

The scope includes regression checks for P1–P8. Provider exercises use local fixtures. The review cannot establish hosted identity, production database policies, provider reconciliation, accessibility with assistive technology or financial suitability for real restaurants. Retain the [pilot gates](phase-3-pilot.md) and [operations requirements](phase-3-operations.md).
