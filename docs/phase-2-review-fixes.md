# Phase 2 fixes and local verification

This note follows the [independent review](phase-2-independent-review.md) of `1074f44`. The original specifications, release notes, actuals calculations and stored history are unchanged.

## Decisions

- Use planning-1.0.1 for new previews. The adapter checks each operating category against the frozen totals and rejects nonzero included subtotals, even when their net effect cancels. The projection formulas and rounding are unchanged. The identifier distinguishes the revised eligibility, provenance and capacity warnings. Earlier plans retain their original results. Review the model upgrade to save a new version.
- New components record their source kind and recurring rule ID when applicable. Legacy snapshots with no such metadata still deserialize, and absent fields stay absent on receipt replay. For a correction, require a unique stable key, the same origin, category, label, credit status and matching rule identity where applicable. A CSV needs its original key. Reclassify older plans without origin evidence on rebase. Reset during rebase clears all cost choices. The owner must confirm again.
- A preview can be calculated before selecting a target month. Validate open days against the target calendar when saving and show immediate feedback in the editor. Keep distinctions among omitted denominators, zero and valid inputs. Show cost line numbers on invalid splits. Explain suggestions separately from the selected behavior. Comparisons include engine identity and model warnings. A breached staffing limit still needs an updated cost assumption.
- Order version history by sequence. Keep nonzero offsets subject to the same resource check. Allow selection removal when a history is collapsed. Provide a separate-tab recovery path for a superseded preview. Require forced row security on both planning tables at startup and suppress untrusted validation paths for coverage keys. No new migration or permission grant.
- Smoke accepts an optional `SMOKE_NETWORK`. The default remains `margin_default`. Use a network with a migrated synthetic PostgreSQL service named `db`.

## Verification on macOS

| Check | Observed result |
| --- | --- |
| Fresh and populated PostgreSQL 16 | Empty schema reached 004. On a separate 003 database the API at `2905cfa` published and corrected a synthetic statement. Upgraded to 004, read both revisions and saved a plan with `1074f44`. The updated API read the frozen result, returned the same complete JSON on retry, rejected an unconfirmed upgrade and saved a linked successor after consent. |
| Contracts and formatting | Ran the repository Ruff and Prettier formatters. Two `make contracts` runs matched checksums for all four artifacts. OpenAPI and TypeScript add optional component origin and rule ID. Sample and catalog stayed byte-identical. |
| `make -e migration-check check test build` | Head 004, Ruff, mypy, ESLint, TypeScript, Prettier, 52 Python and five Vitest tests and production build passed. Environment overrides select the isolated database. Python 3.13, Node 24, pnpm 11 and demo Auth emulator. Starlette TestClient deprecation and Rollup annotation warnings remain. |
| Regression evidence | `test_offsetting_subtotals_and_category_mismatch`, `test_capacity_and_order_independent_signed_bridge`, `test_target_calendar_history_and_receipts`, `test_unlinked_version_rejected`, `test_bounded_errors` and the form tests cover the new boundaries. Verified deferred rejection at commit and counts of stored versions, audit entries and receipts after retry. |
| `PW_CHANNEL=chrome make -e e2e` | Seven journeys passed against the compiled SPA on loopback port 18692. Includes P1–P4, both P5–P7 modes, February validation, staffing warnings, rebase reset, delayed previews, interrupted saves, isolation and a two-tab 412 followed by saving an alternative. Checked 1360 and 375 px widths and inspected desktop and phone screenshots. |
| Preview latency | Ten sequential warm requests with 200 synthetic costs through FastAPI TestClient and local PostgreSQL reported 13 ms for the sixth ordered observation. Excludes debounce, rendering, public network and hosted concurrency. |
| Docker build and `make smoke` | OrbStack bundled Docker and Buildx, a separate network and fresh PostgreSQL 16 container at head 004. Health after startup retries, SPA deep link, immutable asset cache and JSON API 404 passed. The pre-existing Compose database was behind head and was left untouched. |

The populated upgrade was a local exercise using archived source from Git, outside the normal CI suite. No deployment, live data, hosted authentication, assistive technology session, non-Chrome browser or hosted load test was used. Keep the [pre-pilot gates](phase-1-implementation.md#before-real-data), including accounting validation, recovery and retention. Large histories still use offset pagination and can shift during concurrent additions. Reopen the list for a fresh view.
