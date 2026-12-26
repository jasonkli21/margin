# Margin | Data model and API contract
Draft 0.1 · Implements [P1–P8](MARGIN_PRD.md) using the [financial model](MARGIN_FINANCIAL_MODEL.md) and [system architecture](MARGIN_ARCHITECTURE.md)

## Persistence model

Every tenant row has business_id and a UUID id. Reference parents with (business_id, parent_id) composite foreign keys. Store timestamps in UTC, business months as first-of-month local DATE values and USD amounts as signed BIGINT cents. Store multipliers as NUMERIC(18,8). Expose cents and decimal ratios as strings in JSON. Format for display only. Use versioned JSONB for immutable model inputs and outputs, relational rows for accounts, actuals and permissions.

| Table | Main fields and constraints |
|---|---|
| users, businesses, memberships | Unique Firebase subject, business name, zone, currency, active status, role. Unique membership pair and one active owner per pilot business |
| locations | Business, name, zone. Unique business during pilot |
| accounts, mapping_versions | Stable account key, display label, category, sign convention, cost behavior defaults, mapping version. Unique key in business. Retire instead of deleting referenced accounts |
| recurring_rules | Account, amount, start and optional end month. Unique draft insertion per rule and month |
| periods | Location, month, current_revision_id, lock_version. Unique location and month. Pointer must reference same period |
| drafts, draft_lines | Period, basis, source hash, mapping version, source totals, validation state, base_revision_id, lock_version. Per-row source index, label, cents, inclusion decision, reason and origin |
| revisions, statement_lines | Period, sequence, basis, author, published_at, replaces_id, engine_version, source hash and totals. Immutable normalized lines with category and source label snapshots. Unique period and sequence |
| plans, plan_versions | Name, target period, baseline revision, version number, mode, normalized assumptions, frozen inputs, engine_version, results, content hash. Immutable versions. Comparison selects at most three compatible versions |
| audit_events | Actor, action, object type and ID, timestamp, request ID, previous and new revision IDs. Append only during normal operation |
| write_receipts | Actor, operation, idempotency key, request hash, result ID, expiry. Unique per business, actor, operation and key |

Current published version is determined by the period pointer. Older versions become superseded without modifying their contents. A new revision cannot cascade into historical plan results. To rebase a plan, create a new version, show the before/after difference and ask the owner to confirm changed mappings. Never silently replay with a newer formula. Preserve old outputs and their engine identifier. Disable recalculation for retired versions until explicitly upgraded.

## Isolation

For each request, verify identity before opening a transaction. Set verified subject using transaction-local set_config. Membership policy restricts rows to the verified subject. Resolve the requested active membership, then set transaction-local business ID. Apply both USING and WITH CHECK policies requiring matching business and active membership. Missing settings deny access. Keep membership policy independent of business table policies to avoid recursion. Bootstrap through a narrowly granted atomic create-business operation deriving the owner from verified identity. No public role writes membership or permissions directly.

Scope every repository operation explicitly even with row policies. Do not share ORM sessions between requests. A report reads immutable revision IDs captured in one query or repeatable-read transaction. Validate isolation with two businesses using the same pooled connection in succession after both commit and rollback. Test direct SQL using the runtime role, including cross-business references and attempts to change business_id.

## Import protocol

Accept a single calendar month per draft. Start with UTF-8 CSV up to 2 MiB, 2,000 data rows and 12 columns. Reject binary files, malformed quoting, unsupported encodings, duplicate headers, ambiguous numeric formats and nonfinite values. Bound field lengths. Do not execute formulas. Map source columns to this canonical format.

```csv
account_key,label,amount,category
4000,Food sales,10000.00,sales
5000,Ingredients,3000.00,cogs
6000,Loaded payroll,3500.00,labor
7000,Rent,1500.00,occupancy
```

With remaining costs explicitly confirmed zero, expected sales $10,000 and operating profit $2,000. Account key and category may be mapped during preview. Label and amount are required. Require explicit source sign convention. Parse quoted thousands separators and parenthetical negatives only when unambiguous. Report errors by row, column and reason. Do not include untrusted raw content in logs.

1. Stream with a hard byte cap. Hash bytes, normalize rows in memory, discard original file. Detect exact reuploads by business, month and hash. Return the existing matching draft or revision with a review action. Never append automatically.
2. Apply previously confirmed mappings by stable account key. Changed labels require review. Repeated keys, similar rows, recurring-rule collisions and suspected totals require explicit resolution. No automatic deletion of legitimate repeated amounts.
3. Recurring rules propose lines in manual drafts only. CSV imports replace draft content after confirmation. If a rule also appears in source, choose a single authoritative line or document the split. Manual additions to a source statement require an explicit adjustment bridge.
4. Reconcile source net sales and bottom line to independent source totals entered by the owner or selected from excluded totals rows. Require exact cent agreement before adjustments. Display each adjustment and adjusted total separately. Manual-only drafts without controls require owner attestation and carry a Self-reported label. Never count them as reconciled imports.
5. Block publish on unresolved mappings, missing coverage, unknown amount, total mismatch, stale revision or unreviewed duplicate. Missing accounts are unknown until confirmed zero or covered elsewhere. A category total cannot coexist with its component rows unless one side is excluded.
6. On publish, lock the period, compare the draft's original revision and version, revalidate, insert immutable rows, update pointer and save audit and receipt in one transaction. On any failure roll back all changes. Preserve prior published views until commit.

## HTTP contract

Prefix /api/v1. All routes except identity bootstrap and sample data require an authorized business context. Below, B means /businesses/{business_id}. Use opaque UUIDs, ISO months YYYY-MM, bearer authentication and application/json except upload and export. Sample data ships statically.

| Method and route | Contract |
|---|---|
| POST /businesses, GET /me | Create business, location and membership atomically. Return authorized business context |
| GET or PATCH B/settings | Zone, basis defaults and future mapping conventions |
| GET or PUT B/recurring-rules | List or replace versioned future draft rules |
| POST B/drafts | Multipart CSV with month and basis or JSON manual lines. Return preview, version, warnings and validation errors |
| GET or PATCH B/drafts/{id} | Read or edit rows, mapping decisions, controls and coverage. Return refreshed reconciliation and ETag |
| DELETE B/drafts/{id} | Discard unpublished work only |
| POST B/drafts/{id}/publish | Expected draft ETag and base revision. Return revision ID, status, totals and saved mappings |
| GET B/periods | Paginated months, revision history and draft statuses |
| GET B/revisions/{id} | Frozen statement, basis, source breakdown, totals and adjustments |
| GET B/overview?revision=…&compare=… | Variance bridge, coverage and trends with revision IDs |
| POST B/previews | Baseline revision, mode and assumptions. Return normalized inputs, amounts, warnings, break-even and model version. No writes |
| POST B/plans or POST B/plans/{id}/versions | Name, target month and preview inputs. Recompute, verify preview hash and save immutable version |
| GET B/plans or GET B/plans/{id} | List and retrieve versions, outcomes and stale baseline warnings |
| POST B/comparisons | Up to three versions with common baseline and optional target actual revision. Return aligned results |
| GET B/export | Scope statement, comparison or full account. Stream CSV or ZIP with manifest and version metadata |
| DELETE B | Verified recent authentication and explicit confirmation. Return 202 and deletion receipt |

For creates, publication and plan saves require Idempotency-Key. Replay within 24 hours returns the same resource after reauthorization. Changed payload under the same key returns 409. Serialize identical concurrent keys with a unique database constraint. Use If-Match for mutable edits, publication and plan updates. Return 412 on stale ETag, 409 on changed baseline, 413 on size, 422 on invalid input, 401 for invalid authentication and 404 for inaccessible resource IDs. Errors include code, request_id and safe field-level details. Never leak another business's existence.

Example preview request and selected response fields:

```json
{
  "baseline_revision_id": "5d058986-78bd-49f0-966d-41a0147e3f03",
  "mode": "incremental",
  "new_sales_cents": "400000",
  "fixed_change_cents": "300000",
  "contribution_rate": "0.60",
  "lost_contribution_cents": "0",
  "open_days": 25,
  "average_check_cents": "3200"
}
```

```json
{
  "engine_version": "1.0.0",
  "profit_delta_cents": "-60000",
  "required_sales_cents": "500000",
  "required_whole_checks_per_day": 7,
  "warnings": []
}
```

Include a SHA-256 preview hash of canonical inputs, baseline ID and engine version for save verification. Use sorted keys and normalized decimal strings. Hashes detect changes, never authorize access. Sanitize exported text cells against spreadsheet formula interpretation, preserve numeric signs in typed amount columns and test embedded quotes and newlines.

## Implementation order and gates

1. **Statement foundation (P1–P4).** Establish auth, migrations and tenant tests. Build manual entry end to end, then CSV and revisions. Demonstrate the sample above, correction history, duplicate handling and rollback. Compare two months and prove the variance sum.
2. **Decision workflow (P5–P7).** Implement pure engine against golden fixtures first. Build editable drivers, planning presets, previews, saved comparison and rebase. Test a concurrent baseline correction and out-of-order previews.
3. **Pilot readiness (P8 and regression).** Complete next-month outcomes, CSV export, deletion, recovery drill, accessibility and phone review. Run a full browser test from blank account through corrected statement and replay. Verify no financial payload reaches telemetry. Benchmark with synthetic data before onboarding owners.

A release fails on a one-cent unexplained difference, an unauthorized read or write, a lost update, a duplicated publish or a changed historical result. Maintain a trace from each P requirement to at least one behavior test.
