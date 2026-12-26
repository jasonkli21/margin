# Phase 1 review fixes

This note records changes following the [independent review](phase-1-independent-review.md). The five source specifications are unchanged.

## Implementation decisions

- Migration 003 narrows runtime updates to the columns used by the service and checks the next revision against the previous pointer, sequence and current transaction. It puts temporary objects last in function lookup. Startup rejects additional role privileges. Apply with `make migrate` under the migration identity before using the updated service. Restart previously running API processes to load code changes. The review used a separate disposable database and left the existing Compose database at its prior schema.
- CSV sales must come from the file, even for a zero-sales month. Keep adjustment components separate from source subtotals and show signed net impacts from the Python domain. Blank category codes still allow mapping. An unrecognized nonblank code now requires correction or clearing. Original keys participate in duplicate and recurring checks. Validation limits extra-field disclosure and screens more sensitive column names.
- No booked amount, aggregation formula or stored snapshot changed. Engine 1.0.0 remains readable. The optional adjustment impact map defaults to empty on earlier reviews. Stable-key comparisons use sets of included classifications. Trend records include engine and zone, and incompatible records are filtered out. The browser hides the current trend in historical views and rejects unavailable selections.
- Settings and rules retain the version originally edited. Replacement consent resets when the target changes. Editing an included group clears its previous omission declaration. Token refresh failures allow retry and a previous session's 401 cannot sign out the current identity.
- The Terraform lock now includes signed package hashes for Linux AMD64 and macOS ARM64 at the existing Google provider version. Playwright accepts a base URL override for isolated local runs.

## Verification

| Check | Observed result |
| --- | --- |
| Fresh PostgreSQL 16 and Auth emulator | Migrated empty database to 002, ran baseline tests, upgraded populated database to 003, repeated migration and verified head. Restricted-role period changes and backward publication failed as expected. |
| `make contracts` | Repeated generation matched all four checksums. OpenAPI and TypeScript changed. Category catalog and sample stayed identical. |
| `make check test build` | Passed Ruff, formatting, mypy, lint, TypeScript, Prettier, 35 Python tests, 2 Vitest tests and production build. Starlette TestClient deprecation and Rollup annotation warnings remain. |
| `PW_CHANNEL=chrome make e2e` | 4 passed against the compiled SPA served by the updated API on local port 18082, using the isolated database and existing demo Auth emulator. Includes two-tab stale-write recovery. Screenshots inspected at desktop and phone widths. |
| `make smoke` | Built and started the local image on the Compose network. Health, deep link, immutable JavaScript and JSON 404 passed after startup retries. |
| Infrastructure | actionlint 1.7.9 passed both workflows. Terraform 1.13.5 formatting, backend-disabled read-only initialization and validation passed after locking both platforms. No apply or deployment. |

Regression evidence includes `test_period_identity_and_forward_publication`, `test_excluded_import_cannot_be_replaced_by_adjustments`, `test_adjustment_to_source_total_is_not_a_component`, `test_split_keys_do_not_invent_reclassification`, `test_trend_scope_and_foreign_revision`, `test_signed_reversals_and_below_operating`, `test_reject_sensitive_headers_and_unknown_mapping` and `test_bounded_errors`.

Header screening is heuristic. The browser suite does not simulate every token-refresh failure, replacement change or screen-reader interaction. No real data, production identity, hosted CI or cloud release was used. Keep the [pre-pilot gates](phase-1-implementation.md#before-real-data) in force.
