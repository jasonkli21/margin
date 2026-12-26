# Margin | System architecture
Draft 0.1 · Proposed decisions for the [pilot](MARGIN_PRD.md)

## Recommendation

Use a Python modular monolith with a responsive React application. Build the web bundle in a Node stage and ship it with the API in a single Cloud Run container. The product's critical path is a short transaction over a few hundred financial lines. One deployment keeps web and API releases compatible, avoids cross-origin configuration and gives a solo developer one service to operate.

Reuse the FastAPI, SQLAlchemy and PostgreSQL pattern from [travel-app](https://github.com/jasonkli21/travel-app) and the Firebase Auth and Neon choices from [pottery-app](https://github.com/jasonkli21/pottery-app). Keep Margin independent of their runtime, user pools and data.

| Layer | Decision | Why and tradeoff |
|---|---|---|
| Web | React, strict TypeScript, Vite, React Router, TanStack Query and Table | Authenticated screens need fast filtering and editing. Vite removes the Next.js server runtime. Consider separate static marketing pages if discovery becomes important. |
| UI | Tailwind, accessible Radix primitives, React Hook Form, Zod, Recharts | Compact tables and validated forms. Include table equivalents. Use generated API types for transport, Zod for local form feedback only. |
| API | Python 3.13, uv, FastAPI, Pydantic 2, Uvicorn | Typed contracts, straightforward CSV handling and Decimal arithmetic. Go remains viable but brings little benefit for this workload. |
| Persistence | SQLAlchemy 2 synchronous sessions, psycopg 3, Alembic, Neon PostgreSQL | Relational constraints and atomic publication. Use synchronous route handlers for blocking database work. No ORM entities in calculation code. |
| Identity | Firebase Authentication web SDK and Admin SDK | Google sign-in for pilot. Firebase establishes identity, PostgreSQL owns authorization. Expand providers only when needed. |
| Infrastructure | GCP Cloud Run, Artifact Registry, Secret Manager, Logging and Monitoring | Scale to zero for intermittent usage. Neon adds a second provider and possible network latency. Benchmark before committing to a region. |
| Delivery | GitHub Actions, Workload Identity Federation, Terraform, pnpm, uv | Reproducible environments, short-lived CI credentials and locked dependencies. |
| Quality | Ruff, mypy, pytest, Hypothesis, real PostgreSQL, Vitest, Testing Library, Playwright | Financial invariants and tenant boundaries require database and browser coverage. |

Pin supported compatible releases at implementation and commit lockfiles. No Redis, warehouse, task queue, object storage, LLM or separate analytics service for the pilot. Process bounded uploads in memory and retain normalized rows only. Add infrastructure on a demonstrated need.

## Request path

1. Browser loads hashed assets and index from Cloud Run. Firebase handles sign-in. The browser sends an ID token to same-origin /api/v1 endpoints.
2. FastAPI verifies the token with the Admin SDK, resolves active membership and creates a scoped database transaction. Never trust an organization ID alone.
3. Application services load a revision, convert rows into immutable typed domain inputs and invoke the pure calculation engine. The engine has no network, clock, database or web dependencies.
4. Return values, units, warnings, assumption IDs and source references. Writes save snapshot, audit event and idempotency receipt atomically. No background work after response.
5. React keeps edits locally and requests debounced previews. Cancel stale requests and ignore responses for old input versions. Save recalculates server-side. Keep financial arithmetic in one implementation.

Serve /api and /health before the SPA fallback. Unknown API paths return JSON 404. Cache fingerprinted assets immutably, revalidate index and set private financial responses to no-store. Do not persist query caches or finance data in browser storage. Clear on sign-out or business switch.

## Code layout and ownership

| Path | Responsibility |
|---|---|
| apps/web/src/features | onboarding, statements, overview, decisions, settings |
| apps/web/src/api | OpenAPI-generated TypeScript contracts, auth transport, query keys prefixed by business and revision |
| apps/api/src/margin/domain | Money, periods, categories, statement aggregation, scenario models, change attribution, version registry |
| apps/api/src/margin/application | Use cases, permissions, transaction scope, repositories as interfaces |
| apps/api/src/margin/adapters | PostgreSQL mappings, CSV parsing, Firebase verification, export formatting |
| apps/api/src/margin/http | Routes, validation, errors, request IDs |
| apps/api/migrations | Alembic revisions and role policies |
| tests/fixtures | Synthetic input files, approved expected outputs and replay cases |
| infra | Terraform modules and separate environment definitions |

Dependencies point inward. Restrict cross-feature writes to application services. Share contracts through generated OpenAPI clients, verified against drift in CI. Use a small set of make targets for bootstrap, dev, lint, test, contracts and migrate. Local development uses Docker PostgreSQL, Firebase emulator and a Vite API proxy. Production startup rejects emulator or test-auth settings.

## Access and data protection

- Separate GCP projects, Firebase projects and Neon environments for staging and production. Use synthetic fixtures outside production. Keep pooled database credentials in Secret Manager. A separate migration identity alone receives direct DDL access.
- Verify issuer, audience, expiry and revocation for ID tokens. Require recent authentication for deletion and full export. Authorize every read and write. Use a non-owner runtime database role without BYPASSRLS. Enable and force row security on business tables. See [API contract](MARGIN_DATA_API.md) for transaction scope.
- Require TLS with host verification to Neon. No wildcard CORS. Use an explicit content security policy compatible with the chosen Firebase sign-in flow. Reject oversized files, limit requests by identity and return bounded errors. Never log bearer tokens, query payloads, account labels, source rows or financial amounts.
- Store aggregated financial data only. Reject payroll rosters, customer data and credential uploads. Warn that labels can contain personal data. No third-party session replay. Audit publication, corrections, mapping changes, saves, exports and deletion requests.
- Proposed retention: delete abandoned drafts after 30 days with advance warning. Keep published history until owner deletion. Disable access immediately on verified deletion, purge tenant data within seven days and document provider backup expiry before taking pilot data. Reapply deletions before exposing restored data.

## Deployment and operations

Start with one Uvicorn process, 1 vCPU, 1 GiB, concurrency 8, min 0, nominal max 3 instances. Choose a nearby US Cloud Run and Neon region pair after measuring warm and cold reads. Set a local SQLAlchemy pool of 4, zero overflow and short checkout timeout. Nominally 12 pooled client connections at steady cap. Allow rollout overlap and autoscaling overshoot. Reserve headroom for operational connections. Use Neon pooled URL for traffic and direct URL for migrations. Avoid session state across transactions. Load-test before increasing concurrency.

**Service targets.** For a warm pilot at 10 simultaneous users, p95 overview under 750 ms, scenario preview under 400 ms and 2,000-row import preview under 5 seconds. Measure cold login separately with both providers idle. If cold latency harms activation, measure the cost of warm capacity first. Monitor latency, errors, pool timeouts, stale-write conflicts, rejected imports and reconciliation failures without payloads. Page on confirmed isolation failures or widespread 5xx. Add billing alerts and track spend per active business. Budget alerts do not cap spending.

**Release.** CI builds a single digest after lint, typing, contract checks, domain tests, migrations, integration and browser tests. Run an isolated Cloud Run migration job with an advisory lock. Expand schema first, deploy staging, smoke test publish and replay, then promote the same digest with production configuration. Inject public Firebase config at runtime. Roll back traffic to the previous compatible revision on failure. Remove old columns only after the rollback window.

**Recovery.** Before production, verify the selected Neon plan's restore window and perform a restore into isolation. Proposed pilot objectives are ≤24 hours data loss and ≤8 hours recovery. If plan retention falls short, add encrypted scheduled exports to private GCS with separate restore credentials and lifecycle rules. Test recovery quarterly including tenant policies, deletion replay, statement totals and scenario hashes. On model errors, disable saves, preserve original results and publish a versioned correction with explicit user review.

## Evolution triggers

Move parsing to a private Cloud Run worker with Cloud Tasks, private GCS and a database outbox when larger files or provider retries outlive interactive requests. Use idempotent jobs and short raw-file lifetimes. Add an accounting adapter behind the same draft interface. Keep external IDs and sync cursors separate from the domain. Reconsider Cloud SQL if cross-cloud latency, network policy or operational requirements outweigh Neon's convenience. Add AI only for optional explanations with source references and explicit data handling controls.

## Official references

[Cloud Run concurrency](https://docs.cloud.google.com/run/docs/about-concurrency) · [Neon pooling](https://neon.com/docs/connect/connection-pooling) · [Firebase token verification](https://firebase.google.com/docs/auth/admin/verify-id-tokens) · [PostgreSQL row security](https://www.postgresql.org/docs/current/ddl-rowsecurity.html)
