# Consolidation decisions after Phase 4

This note records the implementation choices for the [final review](final-review-and-hardening.md). The original specifications and phase evidence describe their respective releases.

## Deployment order and stored data

1. Before starting this build, apply the forward migration [007](../apps/api/migrations/versions/007_publication.py) with the separate migration identity. Keep the existing 001–006 files. The new revision changes grants and triggers without changing stored financial rows. Follow the [runbook](phase-3-operations.md) for existing installations and rollback.
2. The runtime may supply statement content. PostgreSQL generates the publication transaction, time, initial period pointer and version, receipt expiry and audit time. The line trigger admits only the next revision before pointer advancement. This matters after a restore where a stored transaction number can coincide with a new one. A deferred constraint checks positive sequence and advancement at commit. Uniqueness per period and the existing one-step pointer trigger enforce the chain.
3. Startup checks in [permissions.py](../apps/api/src/margin/adapters/permissions.py) enumerate the protected relations. When adding a relation, update the inventory, permitted update columns and protected insert columns, and exercise real policy behavior. Role and table metadata checks cannot establish the correctness of policy predicates.
4. Recovery compares completed jobs with independently recorded timestamps and carries those timestamps through replay. A conflicting time stops the transaction. The new local rehearsal creates its own databases and never imports a backup into the application database.

## Computation and compatibility

- Per-line amounts retain 15 digits of cents. Controls can reconcile up to 19 digits, covering 2,000 valid source rows. API money stays signed decimal integer text. The browser converts dollar strings with BigInt. The chart uses numeric coordinates only for drawing. Read the accompanying balances for exact amounts.
- Statement percentage-point changes use a cross product of the two unrounded ratios before division. This updates live comparisons and generated sample bridges. Stored actuals, engine 1.0.0 statement lines and frozen planning and outcome snapshots keep their original values. Planning validates component identities when consuming published totals.
- Newly computed schedules use `cash-1.0.2`. An opening tie retains the first gap date. A linked bill or settlement must be rescheduled on the event itself. Remove the link before skipping. Old snapshots load their stored engine and results, including earlier exception behavior. Editing an old schedule must pass current validation. Entry dates must be local ISO calendar days. No instant-to-date conversion is implicit.
- Archive line arrays follow parent and position. Workspace CSV snapshot rows retain signed numeric fields while free text passes through spreadsheet escaping. Keep the numeric field list in [workspace_csv.py](../apps/api/src/margin/application/workspace_csv.py) current with new result types. Use JSON for full-precision interchange since spreadsheets can round long numbers.

## Editor and service boundaries

The browser guards router transitions, reload and voluntary sign-out for dirty forms. A preview leaves the guard active. A completed save permits navigation. A selected review pins both IDs in the route. Verified loss of identity clears the cache and private UI. Temporary verification and pool failures return a generic 503 and keep edits available for retry. There is no offline copy of private changes.

Invoice payment verification is an explicit browser action. The API still takes a reviewed status and separate obligation choice. Only an eligible unpaid bill can become an explicit cash event. Editing bill details clears the offer, while changing the number of servings does not. Invoice and mix review never post accounting entries.

The shared application command, transaction and scoped SQL gateway remain in place. Draft preview and read now share construction and avoid recomputing the previous preview during edits. The existing version protocol still recomputes at confirmation. The test and recovery rehearsal share the same [synthetic restaurant](../apps/api/tests/test_owner_cycle.py) so the restored data exercises the records owners actually create.
