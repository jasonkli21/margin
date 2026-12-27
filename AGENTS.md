# Working on Margin

Read the current phase plan and all four companion specifications under `docs/` before changing product behavior. Start with `git status --short`. Preserve user changes and the five original specifications. Record new decisions in a separate implementation note. The current release boundary is Phase 4, P1–P8 and F1–F6, including forecasts, budgets, cash, insights, menu costing, reviewed intake and the full account lifecycle. Keep accounting, cash and theoretical consumption separate. Preserve the Phase 4 plan and all prior release evidence. Use synthetic fixtures for providers unless approved sandbox access is available. Keep maintenance privileges separate from the service. Never add empty navigation for future phases.

## Boundaries

- Keep planning and actuals arithmetic, normalization, coverage, controls and attribution in pure typed Python under `apps/api/src/margin/domain`. Never use binary floats for money. JSON amounts are signed integer cents encoded as strings. All percentages come from unrounded totals. A blank is unknown.
- Application commands own business rules and the transaction. The gateway accepts parameterized SQL. Bind the business explicitly even with forced row security. Verify the Firebase identity before checkout, set subject and authorized scope transaction-locally and deny missing context. Never expose a role or subject setter as a client parameter.
- Keep migration credentials out of the service. Use new forward-compatible Alembic revisions, composite tenant foreign keys, restrictive grants, forced read and write policies, and an isolated real-Postgres test for every new tenant table.
- Keep publication shared across all sources. Lock, check the request receipt and original version, recompute, freeze lines and outputs, advance the pointer and audit in one transaction. Never update a revision or reinterpret a published amount. Version changes to financial semantics and preserve a reader for old snapshots.
- React components belong in `apps/web/src/features`. Use generated transport schemas, labeled inputs, keyboard-accessible dialogs, visible focus and text equivalents for graphics. Show signed changes and status in words. Check 375 px and desktop. Scope query keys by business and revision. Keep private edits in memory only and clear on sign-out.
- No real data in development, tests, logs, screenshots, CI or sample fixtures. Never log uploads, labels, amounts, tokens, query payloads or database URLs. Keep local env files ignored. Do not run deployment or destructive database commands without an explicit request.

## Change checklist

1. Follow [README](README.md) for local services. Use one root uv project and pnpm workspace. Update the corresponding lock when dependencies change.
2. Add independent expected outcomes or regression tests at the changed boundary. Check exact cents, reversals, stale writes, replay and foreign IDs where applicable. Do not replace real database tests with SQLite.
3. Run `make contracts` after schema, category, sample or domain changes. Review and include `openapi.json`, `apps/web/src/api/types.ts`, `apps/web/src/api/catalog.json` and `apps/web/public/sample.json`. Never hand-edit generated outputs.
4. Run `make check test build` and `make e2e` with supporting services running. Run `make smoke` for packaging changes. Format with `.venv/bin/ruff format apps/api scripts` and `pnpm exec prettier --write apps/web/src --ignore-path .prettierignore`.
5. Document observed results, unverified paths and residual risks. Keep implementation notes separate from independent review. Do not claim production readiness from a local demo.
