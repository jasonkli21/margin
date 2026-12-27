# Margin operations · Phases 3 and 4

Use disposable, synthetic identities and isolated databases. This is a runbook for operators. Nothing here schedules a job or configures a provider automatically.

## Roles and inventory

Apply Alembic through 007 with the direct migration identity. Verify head with `make migration-check`. Fresh local initialization provisions `margin_maintenance`. On a preexisting installation have the database administrator create a separate LOGIN without superuser, bypass, role memberships, database creation, schema creation or table privileges before migration. Provision a unique secret privately. If created after migration, the migration owner must grant only the following functions.

```sql
GRANT EXECUTE ON FUNCTION retention(boolean), claim_deletion(),
  finish_deletion(uuid) TO margin_maintenance;
```

The web role needs its existing scoped access and functions plus the column grants in 006 and 007. Never give it worker, migration or Firebase delete privileges. The migration identity owns fixed-search-path functions and has explicit maintenance policies across the protected tables. Guard it as an all-tenant administrator. Use verified TLS outside local tests.

| Records | Lifecycle |
| --- | --- |
| Firebase subject, user, membership, restaurant and location | Inactive membership on closure. Revoke refresh tokens and delete identity after confirming no active scope. Remove links on successful purge. |
| Account keys, mapping versions, recurring rules, period pointers, revisions, normalized lines, adjustments, frozen inputs and results, plans and outcome reviews | Keep published history until purge. No original CSV files. ZIP includes all these owner-facing records plus saved drafts. |
| Forecasts, budgets, cash occurrences, tracking snapshots, price and recipe history, reviewed invoice and sales batches, dismissed evidence | Keep immutable `workspace_versions` until membership purge. Owner ZIP includes all versions without author credentials. The membership foreign key cascades inside guarded purge and recovery replay. Unconfirmed queues are memory-only. |
| Draft headers and lines | 30 days from creation or explicit save. Last seven days flagged. Existing drafts at upgrade get at least seven days from migration. Announce the upgrade before scheduling. Old clients must reload. |
| Receipts and frozen responses | 24-hour replay window. Expired keys cleaned under the owner lock on keyed writes and by maintenance. A recent reupload receipt can outlive its draft until its own expiry. |
| Audit entries, including preparation and closure | Keep through tenant purge. No export files stored. Browser completion means bytes received and save requested. It cannot prove a file was written to disk. |
| Pilot events | 90 days or purge, whichever comes first. Only business and object UUIDs, event type and time. |
| Deletion evidence | Keep the business UUID, subject fingerprint, random receipt and retry key, timestamps and attempt state outside tenant history to guard against recreation and restore. Treat these as pseudonymous private data. No restaurant name, raw UID or financial payload. Review the indefinite tombstone policy before launch. |

The archive omits authentication, membership, access control, transaction IDs, audit, telemetry, deletion evidence and receipts. Clients own downloaded copies. Coordinate secure deletion of operator copies, logs and backups under an approved policy. Provider expiry has not been established.

## Routine maintenance

Use a dedicated job environment with `APP_ENV`, `MAINTENANCE_URL`, Firebase project and web key, and worker credentials limited to provider identity lookup, revocation and deletion. Local tests require the demo emulator variables from README. Keep service and migration URLs out. From a locked checkout with the venv active and `PYTHONPATH=apps/api/src`, run

```sh
python -m margin.maintenance
python -m margin.maintenance --apply
```

The first invocation only counts due drafts, receipts, events, pending and overdue closures. Schedule apply every 15 minutes and a separate hourly dry run. Alert on nonzero exit, missing heartbeats, persistent backlog, or any overdue job. Escalate unresolved deletion failures the same day. Target completion within seven days. Dry counts can exceed deletions if a busy owner is skipped. Expiry takes owner locks and checks eligibility again. Publication and explicit renewals serialize with it.

The worker processes at most 100 claims per run. A committed, exclusive random claim expires after 5 minutes initially, then doubles up to 6 hours. Lost claims are retried. A missing provider identity is safe to retry. A provider error leaves data inaccessible and queued. Purge requires a live claim, matching subject fingerprint and disabled membership. A single SQL transaction removes all tenant records including duplicate snapshots and finishes the evidence record. Never mark a job successful by hand. On failure check restricted grants, provider project and outage status, restore permissions and rerun after the lease. Investigate unexpected membership changes in isolation. Do not log identities, connection strings, request contents or provider exceptions.

## Recovery and deletion evidence

1. Keep encrypted backups at least daily with an independent deletion checkpoint outside the backup domain. Run `python scripts/recovery.py capture /protected/unique-checkpoint.json` using an isolated recovery operator with migration access. Protect each new file and place the printed SHA-256 digest and trusted capture metadata in separate immutable custody. Require a trusted source project and an independently verified latest checkpoint. A hash beside its own file does not establish authenticity.
2. Fence all writers, drain requests, record an aware UTC `WRITES_FENCED_AT` from a synchronized clock, finish pending deletions, then capture a final checkpoint. If the original database is lost, require independent evidence covering the last possible write. A periodic copy alone cannot prove this. Keep traffic disabled until gaps and pending provider jobs are resolved. Continuous off-database evidence and its loss scenario are hosted prerequisites.
3. Restore to a new network-isolated database with encrypted transport. Before restoring revoke CONNECT from PUBLIC, runtime and maintenance, grant it only to the recovery administrator and migration role, and verify no established sessions. Keep schedulers and web processes out. Migrate the isolated copy to 007 if needed. Set `MIGRATION_URL` to this isolated database, `FIREBASE_PROJECT_ID` to the source project, `CHECKPOINT_SHA256` to the trusted digest and the fence time above. Run `python scripts/recovery.py replay /protected/unique-checkpoint.json`. This refuses missing, corrupt, pre-fence, future, foreign, unfinished or inconsistent evidence and refuses a target open to runtime or maintenance, or with any other session connected. Close even idle administrator sessions before replay. Keep the network fence in place. It reuses guarded SQL purge without calling Firebase. Failure leaves access disabled. Never move the fence backward to get a pass.
4. Verify no deleted tenant rows or subjects remain. Check a control business, permissions, exact amounts, version hashes and reviews against independent expectations. Allow runtime connectivity only inside isolation for authorization tests. Obtain operator approval before restoring traffic. Record snapshot age and measured recovery time against 24 hours and 8 hours respectively. Rehearse quarterly and after policy changes.

The checkpoint's completion time is authoritative. Replay preserves it. An existing, different completion time blocks replay even if the receipt matches. Quarantine older rehearsal copies that recorded replay time. Verify the source ledger independently and restore a fresh isolated copy. Never alter evidence to make it match.

### Local recovery rehearsal

After `make bootstrap`, start the demo Auth emulator with `make auth`. In another terminal run `make drill` from the repository root with Docker available. [The wrapper](../scripts/local-drill.sh) uses the demo defaults and a fresh PostgreSQL 16 container on a dynamic loopback port. It initializes roles and three databases, denies public connections to both restore targets, migrates the source and runs [the rehearsal](../scripts/drill.py). The container stops on exit. The local temporary checkpoint exercises replay logic only. It provides no evidence of independent custody.

Both owners have corrections, plan and review history, a draft, a recurring rule and all nine workspace kinds. The drill simulates an abandoned claim, processes the emulator deletion, exercises backups from before closure and after purge, rejects inconsistent checkpoints, repeats replay and compares control-owner responses. Never target an existing database or a hosted identity.

## Incidents and rollback

On a cent discrepancy, altered snapshot, isolation failure, unauthorized export or deletion failure, stop affected routes and exports, quarantine access and preserve redacted request IDs and timestamps. Page the operator, determine affected versions, follow incident disclosure procedures and validate corrections on a synthetic copy. Never rewrite old projections or releases. Roll back only to an image that enforces closure and retention. Keep 007 and the deletion worker active. If no compatible image exists, hold traffic and roll forward. A database restore always follows the fenced procedure above.

## Phase 4 operator checks

Migrate before serving the new bundle. Check head 007, the workspace forced policies, the scoped parent and membership keys, and absence of update, delete, trigger or timestamp grants under runtime. The worker still gets execute-only access. A compatible rollback must preserve complete account export and deletion including workspace history. Keep the schema in place and roll forward if necessary.

The Linux image starts a credential-free Python subprocess for text PDFs. Verify the process can run as the unprivileged image user with CPU and address-space limits. Bound concurrency and monitor memory, timeouts and parser failures using counts only. Rehearse a known synthetic document and an unsupported scan after parser changes. Never enable payload logging to debug extraction. The queue has no server spool or draft to recover. Ask the owner to reselect the source after a lost tab. Confirm ZIP size headroom before large imports and use a separately authorized secure support process if the 24 MiB limit is reached.

In quarantine check that the deleted account has zero workspace rows, its control tenant can read frozen versions, and the independent deletion evidence still matches. Use the [Phase 4 verification notes](phase-4-implementation.md) for limits, operational prerequisites and provider status. No provider sync, tokens, webhooks or scheduled extraction workers are configured.
