# Margin

Margin turns one restaurant’s monthly USD income statements into a profit report, a comparison with another month and a revision history. Use manual entry or a flat CSV, then model hiring, changes in price or volume, a lease and sales targets. Compare up to three saved versions, review outcomes against published results, and keep original decisions and reviews through corrections. Download reports or take a full account archive from Settings. Build a twelve-month operating forecast, publish a budget and check daily cash over thirteen weeks. Review invoices, price recipes and compare item sales with theoretical costs. Margin does not provide tax advice or run a general ledger.

**Use synthetic data only.** See the [final review and verification](docs/final-review-and-hardening.md), [implementation decisions](docs/hardening-implementation.md), [operator runbook](docs/phase-3-operations.md) and [open pilot gates](docs/phase-3-pilot.md). The [Phase 4 plan](docs/MARGIN_PHASE_4_IMPLEMENTATION.md) defines the release boundary. Earlier plans, delivery notes, independent reviews and follow-up evidence remain in [docs](docs/).

## Run locally

Install Git, Make, uv, standard Node.js 24, pnpm 11.25.0 and Docker with Compose v2. Use `npm install -g pnpm@11.25.0` if needed. uv installs Python 3.13. The workspace includes the Firebase CLI. No Firebase login, cloud project, service key or paid service is needed.

From the repository root, start the database and apply migrations.

```sh
make bootstrap
make db
make migrate migration-check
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

## Model a decision

For existing installations, check the [role prerequisites](docs/phase-3-operations.md) before migrating. Confirm head 007, restart the service and reload open tabs. Plans saved with planning-1.0.0 keep their original results. Choose **Review model upgrade** before saving a new version with planning-1.0.1. When correcting an older plan, choose cost treatments again if its source identity cannot be verified. The public sample stays read-only. Use the private synthetic business above.

1. In **Overview**, choose February 2026, the template month with $10,000 in sales and $2,000 in profit. Choose **Model a decision → Should I add a shift?** Name it Expected and use March as the target. No March statement is required.
2. Enter 3000 loaded monthly cost, 4000 new monthly sales and 60 for the share kept after extra variable expenses. Enter 25 open days and 32 for the planned net check. A shift needs $5,000 in new sales, or $200 per day. That averages 6.25 checks. Aim for 7 whole checks. At $4,000 of sales, profit falls $600 to $1,400. Try 300 lost contribution and check that required sales rise to $5,500. Clear that field and **Save decision**.
3. Choose **Edit or save alternative**, set sales to 3000, rename it Low and **Save as alternative**. Repeat for High with 7000 sales. Under **All decisions**, check all three and compare. The monthly profit changes are −$1,200, −$600 and +$1,200. **Save new version** keeps changes under the same decision instead.
4. For a sales target choose February and **What sales do I need?** Leave price and volume at zero change. Confirm Ingredients follows volume and the $3,500 payroll and $1,500 rent stay fixed. With $5,000 fixed and 70% contribution, break-even is $7,142.86. A $2,000 profit goal requires $10,000. Change rent using its percentage or dollar field. For a mixed bill enter its fixed part before applying changes. The net check should already include planned price changes.
5. To try a correction on editable manual lines, create a separate month with $10,000 sales and $8,000 rent. Confirm all other groups zero. Publish and save the same Expected shift against that month. Correct rent to $8,100 and publish. The saved result still reads $1,400 with a supersession warning. Choose **Review correction**, inspect both statements, confirm the preview and **Save new version**. The new result is $1,300. Open v1 to see the original again.

Keep the original editor open after a network error. Retrying the same save without edits reuses its request key. For a stale version, open **Review latest** in a separate tab to check the saved record before reapplying edits. Unsaved inputs last only in this tab.

## Review a decision and take your data

Use the saved March shift above. To see a worked example without signing in, expand **Worked example** below the sample report.

1. Open Expected in **Decisions**. Choose **Add the March 2026 statement**. Use the same cash basis. Enter sales of 10800, ingredients of 3180, wages of 3700, rent of 1560 and marketing of 100 under Other operating costs. Confirm employer costs included elsewhere and utilities zero. Attest and publish.
2. From Overview choose **Review Expected**. March profit of $2,260 is $860 above the $1,400 expectation. Profit rose $260 from the baseline. The shift’s own contribution is unknown. Choose **Partly implemented** and **Save review**. Export the comparison CSV.
3. To see category effects, model February again with **What sales do I need?** Choose March, enter a 10% volume increase and leave price unchanged. Confirm volume-linked ingredients and fixed payroll and rent. Save. The comparison is retrospective. Profit was $440 below the $2,700 plan. The margin fell 3.62 percentage points versus plan. Record a review.
4. Correct March rent to 1660. The gap is now −$540. Under **Review history** select statement v1 to see −$440 again. The statement link opens the exact source revision. **Download statement CSV** in Overview includes controls, lines and exclusions. Monetary columns use cents.
5. In Settings choose **Verify sign-in**, then **Download account ZIP**. Check the manifest and open the JSON locally. Keep downloads private. Choose **Review closure**, then **Cancel**. Only on a disposable test identity, reopen the dialog, type the restaurant name and confirm closure. Keep the receipt. Access ends immediately. A separate [maintenance job](docs/phase-3-operations.md) must run for purge.
6. Drafts expire 30 days after the last save. **Save draft** renews that period even when unchanged. The Statements list warns during the last seven days. Opening or previewing a draft does not keep it.

## Plan the year and check cash

Use a fresh synthetic restaurant on the migrated database. The sample remains read-only. The Forecast and Menu workspaces store reviewed versions. Choose **Edit or refresh** to preview changes. Saving under the same name creates a successor after review. Previous versions remain available under **Saved versions**. A sales batch uses its batch name as identity. An invoice uses supplier and invoice number. Edits and pending files last only in this tab.

1. Publish January 2026 with $11,000 sales and $8,800 rent. Confirm all other costs zero for this example. Under **Forecast → Monthly**, confirm the provisional baseline and preview. Flat monthly profit is $2,200 and twelve-month profit is $26,400. Expand a month for its lines. Save and choose **Create budget**. In **Edit monthly cells**, override March occupancy to $8,900. Preview and publish.
2. Publish February with $10,600 sales and $8,800 rent. In **Forecast → Compare**, choose both versions. February is $400 adverse. Save and download the workspace CSV. On narrow screens expand **Saved versions** to reopen a record. Correct February rent to $8,900. Reopen the comparison to see the original gap. Edit and preview for the new $500 adverse gap. Reopen the forecast, move the as-of month to February, review the two-month baseline and save a successor. The budget stays fixed.
3. Under **Cash**, start March 1 with $5,000 available before the first event and a $2,000 reserve. Add a March 2 payroll payment of $4,200 and a March 5 receipt of $3,500. Preview the $800 low and $1,200 reserve gap. Select week one to check the $4,300 close. Save, choose **Model alternative** and move the receipt to March 1. The new low is $4,300. Reopen the base whenever needed. For a projected deposit, use a saved sales forecast and specify fees, timing and splits. When a settlement arrives, replace its scheduled deposit by date.

## Price a dish and review a delivery

1. In **Menu → Ingredients**, add Tomatoes from Grove Foods on January 1, 2026. One 5 kg pack costs $40 with 80% usable yield. Preview and save. In **Recipes**, create Soup on February 1 with one portion, 150 g Tomatoes, no packaging and a $12 net price. Contribution before labor and overhead is $10.50.
2. Under **Invoices**, choose [the CSV](apps/web/public/invoice.csv) or [the first synthetic PDF](tests/fixtures/invoice-1.pdf). Choose **Review file** and check the source against the fields. Map Tomatoes with 80% yield, approve its price, offer the bill in Cash and check **I verified this invoice is unpaid**. Editing bill details clears the Cash selection. Compare 100 servings. The $48 pack increases theoretical cost from $1.50 to $1.80 and reduces contribution by $30 over 100 servings. Confirm the $52 total including tax and freight. Open **Recipes** and set prices as of March 2. The original saved Soup still opens at $1.50.
3. In **Cash**, start March 14 at $100 with a $75 reserve. In **Add a reviewed invoice**, include the March 15 bill once. Remove any matching estimate. The reserve gap is $27. No purchase or payment changes statement expenses.
4. In **Sales mix**, load [the POS template](apps/web/public/mix.csv) and map BOWL to Soup for this example. Leave SOUP unmapped to see 99 of 119 portions costed. Fix mappings before interpreting full contribution. Use daily aggregate rows, positive refund and discount amounts, and observed net sales after both deductions. A blank net uses list price where available.

For accounting CSV use **Statements → New statement → Import CSV**. For invoices and item sales use the supplied headers and ISO dates. Files are limited to 2 MiB, 100 purchase lines or 500 item rows. Text PDFs support two [documented layouts](docs/phase-4-implementation.md#intake-and-provider-boundaries) up to five pages. Enter unsupported or scanned invoices manually. QuickBooks and Square adapters run against fixtures only. No provider credentials are needed.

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
| `make smoke` | Build the non-root image, parse a synthetic PDF offline and test routing and caching against the local Compose database on port 18081 |
| `make drill` | With Docker and the demo Auth emulator running, create and retire a separate PostgreSQL container for the [recovery rehearsal](docs/phase-3-operations.md#recovery-and-deletion-evidence) |
| `make migration-check` | Require schema head 007 |
| `make migrate` | Apply pending Alembic revisions under the migration role |

For local timing, start the demo API and emulator, then run `PYTHONPATH=apps/api/src:apps/api/tests .venv/bin/python scripts/benchmark.py` on a disposable setup. This creates ten synthetic accounts and import drafts. Set `BENCH_PORT` for a different loopback API port.

## Troubleshooting

- A temporary verification or capacity error leaves the editor open. Retry from that tab. An expired session clears private state. The local emulator creates a new anonymous owner on the next sign-in.
- Account export requires recent sign-in. The ZIP holds ordered JSON files and a manifest. Download individual CSV reports separately. If preparation exceeds 24 MiB the request fails without a partial archive. A complete larger export requires operator assistance, which remains a pilot prerequisite.

- If a port is occupied, check the existing process before changing it. Compose binds only 127.0.0.1 port 55481. The emulator also uses hub ports 4400 and 4500. If Compose is a standalone executable, use `make db COMPOSE=docker-compose`.
- Database roles are created by [local.sql](infra/local.sql) on first initialization. If the API refuses startup, check role names, migration status and the runtime URL. Never point the service at the migration or admin account.
- For native Rollup loading errors on macOS, put a standalone Node 24 installation first on PATH before bootstrap and build. Start the application at the Vite URL, not the API port.
- For a stale edit, review your local changes before reloading the saved version. Reapply changes explicitly. Retry an interrupted publication without editing to reuse its request key.
- If sign-in fails after an emulator restart, sign out and create a new synthetic identity. Never configure the emulator against a live Firebase project.

Upgrading an existing local volume requires the separate maintenance role described in the [runbook](docs/phase-3-operations.md). Never rerun the initialization SQL on an existing installation.

See [working conventions](AGENTS.md), [Phase 1 scope](docs/MARGIN_PHASE_1_IMPLEMENTATION.md) and [delivery notes](docs/phase-1-implementation.md).
