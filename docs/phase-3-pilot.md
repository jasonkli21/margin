# Pilot checklist

**Synthetic use only.** No deployment or customer onboarding is authorized by this checklist.

| Gate | Evidence required to close it |
| --- | --- |
| Independent review | Separate reviewer checks P1–P8 and F1–F6, receipt replay, ambiguous attribution, stale clients, concurrent closure, access policies, exports and recovery. Stop on any unexplained cent, silent overwrite, unauthorized access, missing evidence or restored owner. |
| Bookkeeping | Have a bookkeeper review five representative redacted statements, both sign conventions, coverage, tips, subtotals, adjustments, wages and credits. Compare plan assumptions and outcome CSV to independent calculations. |
| Usability | Observe at least three owners making and explaining decisions. Check first session, corrections, disclosure of uncertainty, export comprehension and consent. Test real touch devices, screen readers, keyboard, zoom, contrast and other engines. |
| Identity and access | Exercise real Google sign-in, recent-auth challenge, wrong-account and popup cancellation, token expiry, provider removal and retries in isolated staging. Verify secrets, grants, TLS, CSP, environment boundaries and access-log redaction. |
| Privacy | Approve notices, export handling, support for oversized accounts, incident response, telemetry, abandoned draft warnings, tombstone duration, provider retention and actual backup expiry. Check data minimization and reject sensitive uploads beyond existing heuristics. |
| Reliability | Validate a protected digest, migration and compatible rollback with synthetic tenants. Test pool contention, cold login, regional latency at concurrency ten, maximum memory, abuse controls, monitoring and spend alerts. |
| Lifecycle | Prove independent continuous deletion evidence, fenced recovery even after losing the primary, provider retention, alert delivery, scheduled cleanup and seven-day purge compliance. Run a hosted restore against the 24-hour loss and eight-hour recovery limits. Repeat quarterly. |

## Additional Phase 4 gates

- Validate growth, cost ratios, budget variance and daily cash timing with a bookkeeper and restaurant owners. Check processor timing, credits, returns, invoice exclusions, yields and comparable COGS scope against independent records.
- Review file minimization, parser isolation under concurrent hostile inputs, memory headroom, export limits and retention of derived data. Confirm assistive technology, keyboard and small-screen use with long schedules and item batches.
- Keep provider access hidden until separately approved sandbox tests cover read scopes, OAuth storage, disconnect and revocation, late deliveries, refunds, pagination, retries, throttling and reconciliation. Do not present local fixtures as connected accounts.
- Repeat the fenced restore and independent deletion replay with workspace history before any pilot. All earlier gates still apply.

## Measurement definitions

First-party events contain a business UUID, a resource or preparation UUID, a fixed event name and server time. There are no label, email, value, file, credential or arbitrary property fields. The static sample produces no events. Unique event and resource pairs deduplicate replay. Limit analysis to authorized aggregate reporting. Purge events at 90 days or tenant purge. No external analytics SDK is involved.

- **setup_started** records successful restaurant creation. **preview_ready** records a new or replaced draft with its first preview, including an incomplete manual one. Neither measures time before creation. Observe abandoned sign-ins, time preparing CSV and assistance separately.
- **published** identifies each published revision. Measure elapsed time to first reconciled imported month by joining its scoped revision with a source hash and successful independent controls. Exclude self-reported statements. Record observed active time and pauses separately. A correction of the same month is not a second-month return. Count a distinct subsequent reporting month published within 45 days of the first.
- **scenario_saved** counts immutable decision versions. **outcome_reviewed** counts explicit answers against exact pairs. Count distinct owners and large revision histories separately. An answer does not establish that the modeled action produced the reported profit.
- **export_completed** is the browser acknowledgment of received bytes and download initiation. Preparation has a separate audit action. A closed tab or blocked acknowledgment can undercount. Do not use this event as evidence of durable delivery.

For a proposed ten-owner trial, track seven reconciled publishers with median observed active setup under 20 minutes, five who explain a saved decision without help and four second-month returns. Record assistance whenever someone else explains or performs a step. Collect interview notes and willingness to pay $49 per month manually, with a proposed threshold of three interested owners. These are hypotheses. No trial has run.
