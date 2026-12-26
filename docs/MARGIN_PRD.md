# Margin | Product requirements
Draft 0.1 · December 2026 · Proposed pilot, pending owner interviews

## Product decision

Help an independent restaurant owner decide whether a change in price, hours or staffing will pay for itself. Start with the owner's existing monthly profit and loss statement. Within one session they should be able to reproduce the reported result, explain what changed and save a decision with its assumptions.

**First customer.** A US owner-operator with a single restaurant or café, USD accounts, a monthly income statement and no dedicated analyst. Their bookkeeper prepares the numbers. The owner needs to know what to do next. A spreadsheet plus a conversation with that bookkeeper is the baseline to beat.

**Pilot hypothesis.** The owner will return each month if importing a new statement preserves their mappings and immediately shows how actual results compare with a decision they made earlier. Test a $49 per location monthly offer manually. Pricing and demand remain unvalidated.

## First session

1. Try the fictional sample without connecting accounts. Show a persistent Sample data banner, keep sample state separate and offer Start my restaurant. Never copy sample amounts to actuals.
2. Sign in, name the restaurant and choose local time zone and reporting basis (cash, accrual or unknown). Explain where to find last month's statement. Offer a CSV template and manual entry.
3. Map each line to a category. Show source totals alongside Margin totals and the unexplained difference. Resolve errors before publishing. Retain reusable mappings for the next month.
4. Open Overview. Select any amount to see the contributing accounts and any adjustments. If this is the first month, offer a decision instead of an empty trend chart.
5. Choose “Can I afford more staff?” Enter fully loaded monthly cost, expected additional sales and incremental costs. Show required sales and profit change together. Save conservative, expected and optimistic variants.
6. Next month, show actual versus planned profit and the largest line differences. Explain that other changes also affected the result. Ask whether the owner acted on the plan.

## Pilot scope and acceptance

| ID | Owner need | Release test |
|---|---|---|
| P1 | Establish the business | One owner, one location, USD calendar months. Reporting basis, period and status visible on every report and export. No shared logins. |
| P2 | Bring in a statement | Manual entry and flat monthly CSV support the same accounts. Preview shows totals, ignored rows with reasons, duplicates and row errors. A canceled import changes no actuals. |
| P3 | See the whole business | Show net sales, COGS, gross profit, loaded labor, occupancy, other overhead, operating profit, below-operating items and net result. Separate depreciation, interest, income tax and owner compensation. Flag omissions, distinguish unknown from zero. |
| P4 | Explain the change | Compare two published months on the same basis. Rank favorable and adverse dollar impacts. The bridge reconciles exactly. Show percentages of sales and percentage-point movement. No inferred causes. |
| P5 | Know the sales target | Confirm cost behavior, operating days and optional average check. Show monthly and daily break-even, checks per day and target-profit sales. Explain unavailable results and limits of capacity. |
| P6 | Evaluate a decision | Edit rent, loaded payroll, input costs, sales volume and price independently. Compare up to three saved variants against a named baseline. Show assumptions, monthly delta and margin. Changing a plan never edits actuals. |
| P7 | Repeat and correct | Reuse account mappings, carry recurring expenses into drafts for review, replace an incorrect month with a new revision and retain earlier plans. Show a warning when their baseline is superseded. |
| P8 | Review outcomes and share | Select a target month for a plan. Compare with its published result. Export a CSV containing basis, revisions, assumptions, amounts and differences. Permit account export and deletion. |

## Screen behavior

**Overview** opens on the most recent published month. Lead with sales, operating profit, operating margin and change versus prior month. Follow with a compact income statement, then a ranked change explanation. A small trend appears with three or more months. Gaps stay blank. Keep incomplete drafts out of comparisons. On mobile, collapse category details and stack comparisons.

**Statements** shows a month list with Draft, Published and Superseded states. A mapping preview keeps source names visible beside category selectors. Offer bulk confirm for exact prior matches. Show missing coverage inline. Provide a review checklist for rent, wages, employer costs, ingredients, utilities and other expenses. Require explicit confirmation of zero or included elsewhere. Never silently estimate an actual.

**Decisions** uses plain-language presets and optional advanced inputs. Pair every slider with a keyboard-accessible numeric field. Show baseline, planned result, difference and the assumptions responsible. Display the required increase in daily checks alongside monthly dollars. A persistent Reset restores baseline. Keep edits in memory until explicitly saved.

**Settings** holds reporting conventions, recurring draft rules, saved mappings, data export and deletion. Show the effect of changing defaults on future periods. Preserve historical conventions.

Use warm neutral surfaces, slate text, one restrained accent, tabular numerals and signed changes with words or icons. Avoid color-only status or unexplained scores. Target WCAG 2.2 AA, keyboard operation and a readable table equivalent for charts. Optimize detailed entry for desktop and review for phones.

## Concrete decision test

An owner considers an extra shift costing $3,000 per month including employer costs. At a 60% incremental contribution rate, it needs $5,000 in additional monthly sales. At $32 a check over 25 days this averages 6.25 additional checks per day. Show 7 as a whole-check daily target. At $4,000 of new sales the shift reduces profit by $600. Explain the effect of sales displaced from existing shifts.

## Deliberate boundaries

- Pilot covers the full income statement. It does not maintain a general ledger, generate tax filings, process payroll or establish the correctness of the source books.
- No bank credentials, employee records, automated recommendations, mandatory integrations, native apps, billing system or live inventory. Use aggregate payroll amounts.
- A monthly statement cannot establish hourly profitability, recipe margin or cash runway. Never label accounting profit as cash available. Keep sales tax liabilities, loan principal, owner draws and capital purchases outside operating expenses.

## Expansion sequence and evidence needed

| Stage | Capability | Prerequisite |
|---|---|---|
| Pilot | P1–P8, manual assisted setup | Review five redacted statements and observe three owners making a real decision |
| Repeat use | Accounting sync, bookkeeper access, rolling budget and forecast | Repeated imports are a measured burden. Confirm provider access and reconciliation rules |
| Cash planning | 13-week cash forecast with weekly low point, obligations and scenarios | Opening bank balances, dated receipts and outflows, tax payments, debt and capex schedules |
| Operations | POS sales mix, recipes, supplier costs, staffing by shift, waste | Reliable item identifiers, units, yields, time clocks and coverage indicators |
| Expansion | Multiple locations, consolidated views, optional explanations | Shared cost allocation, permissions and tested rules for interlocation transfers |

Reorder cash and operations based on paid demand. A cash forecast must reconcile opening cash plus receipts less payments to closing cash each week. Ingredient analysis must distinguish theoretical recipe costs from recorded COGS.

## Pilot scorecard

Recruit ten owners. Count abandonment and assisted sessions. Proposed gates, not forecasts:

- At least seven publish a reconciled month, with median active setup under 20 minutes. Track time spent preparing CSV separately.
- At least five save a decision they can explain without help and four return with the next month's actuals within 45 days.
- At least three agree to pay $49/month after using their own data. Record reasons for declining.
- Zero unexplained reconciliation differences, cross-business exposure or silent overwrites. Stop affected workflows on any such defect.

Measure setup_started, preview_ready, published, scenario_saved, outcome_reviewed and export_completed with pseudonymous IDs and elapsed time only. Collect payment interest and qualitative outcomes separately. If setup dominates, prioritize the most common export adapter. If owners reconcile but never model decisions, revisit the central product premise.

## Questions for interviews

Ask to see the last financial decision, the source statement and the spreadsheet used. Which numbers did the owner distrust? How late did they receive them? Who would maintain mappings? Would access for their accountant be necessary to adopt? Which recurring decision would justify paying each month?

## Companion specifications

[System architecture](MARGIN_ARCHITECTURE.md) defines the stack, trust boundaries and deployment. [Financial model](MARGIN_FINANCIAL_MODEL.md) defines calculations and fixtures. [Data and API](MARGIN_DATA_API.md) defines persistence, workflows and release tests.
