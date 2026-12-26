# Margin

Margin turns one restaurant’s monthly USD income statements into a profit report, a comparison with another month and a revision history. Phase 1 supports manual actuals and flat CSV files. It does not forecast cash, provide tax advice or run a general ledger.

**Use synthetic data only.** Review the [implementation and release gates](docs/phase-1-implementation.md) before connecting any live owner accounts.

## Run locally

Install Git, Make, uv, standard Node.js 24, pnpm 11.25.0 and Docker with Compose v2. Use `npm install -g pnpm@11.25.0` if needed. uv installs Python 3.13. The workspace includes the Firebase CLI. No Firebase login, cloud project, service key or paid service is needed.

From the repository root, start the database and apply migrations.

```sh
make bootstrap
make db
make migrate
```

Bootstrap creates `.env` from [.env.example](.env.example) once and installs the locked dependencies. The bundled credentials work only with the development database. Run these in three terminals and keep them open.

| Command | Service |
| --- | --- |
| `make auth` | Auth-only emulator for `demo-margin` at 127.0.0.1 port 9099 |
| `make api` | FastAPI at [localhost health](http://127.0.0.1:8000/health) |
| `make web` | Vite at [Margin](http://127.0.0.1:5173), with a same-origin API proxy |

Start the emulator before signing in. Local sign-in creates an anonymous emulator identity. Refreshing the same browser preserves the session. Signing out creates a fresh start on the next login. Stopping the emulator can invalidate local identities. The Compose volume retains PostgreSQL data across restarts. Stop the three foreground processes with Ctrl+C and use `docker compose stop` to stop PostgreSQL.

## Walk through a synthetic business

1. Open [Overview](http://127.0.0.1:5173). The **Sample data** label identifies Juniper Kitchen. June shows $125,000 net sales and $17,500 operating profit. Choose **View bridge** or select an amount to inspect its sources.
2. Choose **Start my restaurant → Continue locally**. Create Corner Cafe, choose its time zone and cash basis. You start with no statements.
3. Choose **Enter manually** for January 2026. Add Sales for 9000 under Operating sales and Rent for 1200 under Occupancy. For this fictional example confirm all missing groups as zero. Attest, save, reload and publish. Operating profit is $7,800. Manual actuals stay self-reported.
4. In **Statements**, download the [template](apps/web/public/template.csv). Choose **New statement → Import CSV**, February 2026, cash basis and positive expenses. The payroll line includes employer costs. Mark those included elsewhere, utilities and other expenses zero. Try a sales control of 9999.99 and a bottom line of 2000. The one-cent gap blocks publication. Correct sales to 10000, opt in to saving mappings, review the rows and publish.
5. February profit is $2,000, down $5,800. Open the bridge and select Occupancy to inspect Rent. Select January, then **Correct statement → Start correction**. Change rent to 1400, review the $200 decrease and publish. Under **Statements → Revision history** reopen v1. It still shows $7,800.
6. Add a rent suggestion in **Settings** with a start month of March. New eligible manual drafts require review. CSV imports never inject rules. To try mapping reuse, import the same template for another month with the category column removed. Confirm prior matches and supply both source controls.

## Input conventions

Use a single local calendar month per file, UTF-8, comma delimiters, a header row, up to 2 MiB, 2,000 data rows and 12 columns. The default columns are `account_key,label,amount,category`. Label and amount columns are required. Rename headers in the import dialog. Keys are stable, case-sensitive identifiers. Use only aggregate account rows. Remove personal details, credentials and formula columns.

Enter dollars without currency symbols. Quoted thousands groups and parenthetical negatives are supported. Use at most two decimal places. Choose the source sign convention explicitly. Manual lines and adjustments use positive expense magnitudes, negative credits. Exclude headings, duplicate totals, owner draws, principal and other non-P&L rows with reasons. Enter net sales and bottom line from the original statement independently. Source controls must match before adjustments. Blank amounts cannot be included.

## Verification

| Command | Purpose |
| --- | --- |
| `make contracts` | Regenerate OpenAPI, web types, category catalog and static synthetic reports |
| `make check` | Ruff, mypy, ESLint, TypeScript and Prettier |
| `make test` | Domain, HTTP, real PostgreSQL and web component tests. Requires migrated DB and emulator |
| `pnpm --filter web exec playwright install chromium` | One-time browser install |
| `make e2e` | Playwright against all three running processes. Use `PW_CHANNEL=chrome make e2e` for installed Chrome |
| `make build` | Type-check and build production web assets |
| `make smoke` | Build and run the image against the local Compose database. Check port 18081 and stop the test container |
| `make migrate` | Apply pending Alembic revisions under the migration role |

## Troubleshooting

- If a port is occupied, check the existing process before changing it. Compose binds only 127.0.0.1 port 55481. The emulator also uses hub ports 4400 and 4500. If Compose is a standalone executable, use `make db COMPOSE=docker-compose`.
- Database roles are created by [local.sql](infra/local.sql) on first initialization. If the API refuses startup, check role names, migration status and the runtime URL. Never point the service at the migration or admin account.
- For native Rollup loading errors on macOS, put a standalone Node 24 installation first on PATH before bootstrap and build. Start the application at the Vite URL, not the API port.
- For a stale edit, review your local changes before reloading the saved version. Reapply changes explicitly. Retry an interrupted publication without editing to reuse its request key.
- If sign-in fails after an emulator restart, sign out and create a new synthetic identity. Never configure the emulator against a live Firebase project.

See [working conventions](AGENTS.md), [Phase 1 scope](docs/MARGIN_PHASE_1_IMPLEMENTATION.md) and [delivery notes](docs/phase-1-implementation.md).
