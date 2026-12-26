# Margin | Financial model and acceptance fixtures
Draft 0.1 · Companion to [product requirements](MARGIN_PRD.md) · Normative for P3–P8

## What the statement means

One complete calendar month, one location, one reporting basis and USD. Preserve the source convention. A cash-basis statement and an accrual statement can both be displayed but cannot be compared automatically. Unknown basis disables historical comparisons until corrected. Do not convert between bases or interpret a cash-basis income statement as a bank reconciliation.

Amounts use positive magnitudes for ordinary revenue and expenses. Negative amounts reverse the normal effect of that account. Store signed cents as integers. A category supplies the economic direction. Preserve the original source sign separately. Reject ambiguous signs. Never normalize with absolute value.

| Group | Examples | Treatment |
|---|---|---|
| Sales | Food, beverage, catering, other operating sales | Add |
| Contra sales | Returns, discounts | Subtract once, omit if sales already net |
| COGS | Ingredients consumed, beverage costs, packaging if classified here | Subtract from net sales |
| Labor | Wages, salaries, employer taxes, benefits, owner wages already expensed | Subtract after gross profit |
| Occupancy | Rent, common area charges, property costs | Operating expense |
| Other operations | Utilities, merchant fees, delivery, repairs, insurance, marketing, software, permits, professional fees, supplies, other | Operating expense |
| Depreciation and amortization | Booked monthly expense | Operating expense, separate display |
| Below operating | Other income, financing interest, other nonoperating expense, business income tax expense | Add income, subtract expenses |
| Excluded | Subtotals, interaccount transfers, loan principal, owner draws, collected taxes payable, capital acquisitions | Preserve reason and exclude from P&L |

Use source-recognized costs. Purchases alone cannot establish consumption. If using inventory later, reconcile opening inventory + purchases − closing inventory with documented adjustments. Preserve vendor-reported totals for reconciliation. Show a classification bridge when source labor appears inside COGS. Do not double count employer taxes included in a payroll total, withheld amounts already in gross pay, or delivery commissions already netted against sales. If only net payouts are available, flag the limitation and block gross-channel economics.

## Calculations

- Net sales S = operating sales − contra sales. Gross profit = S − COGS.
- Loaded labor = wages + employer taxes + benefits + other employer costs booked separately. Prime cost = COGS + loaded labor.
- Operating profit P = gross profit − loaded labor − occupancy − other operating costs − depreciation and amortization.
- Net result = P + other income − interest − other nonoperating expense − booked income tax. No inferred tax provision. Disclose what the statement includes.
- Margin = P / S. For S ≤ 0 return unavailable. Growth uses a positive prior denominator, otherwise show dollar change only. Margin deltas are percentage points.
- Change bridge = sum of new minus old account amounts multiplied by direction. Use stable categories across months. Show newly appearing and disappearing lines. Block comparisons across incompatible scopes. Display accounting reclassifications separately when known.
- Owner replacement pay is an optional planning adjustment only. Apply only the difference versus pay already expensed. Keep reported actuals intact.

Use Python Decimal with at least 28 significant digits. Parse decimal strings directly. Reject actual inputs with more than two fractional digits. Round projected lines once to cents, half up. Sum rounded lines. Ratios derive from totals and round for display only. Calculate break-even from unrounded assumptions and round required sales up to a cent. Keep a rounding explanation when a projected result differs by cents from a continuous estimate.

## Planning model v1

Snapshot one published revision. Require the owner to classify each operating expense as fixed, volume-linked, sales-linked or mixed. For mixed costs enter a fixed dollar component and one driver for the remainder. Salaried staff might be fixed within the current range. A new shift is a discrete change. Rent can have both base and percentage components. Reject invalid splits. Require explicit handling of exceptional credits before projecting.

Let F, V and R be total fixed, volume-linked and sales-linked baseline dollars. Include all operating costs, including depreciation. Let q be the volume multiplier, p the net price multiplier, and mᵢ a cost multiplier for each line. All default to 1 and cannot be negative.

1. Project sales S′ = S × q × p. Assume constant sales mix and explicit demand response through q. Never infer elasticity.
2. Project each expense i as (Fᵢ + Vᵢ × q + Rᵢ × q × p) × mᵢ + dᵢ. Here dᵢ is a signed fixed-dollar change after the multiplier. Disallow negative fixed components and duplicate edits. Use a new fixed line for additional payroll.
3. Compute P′ from projected operating lines. Delta = P′ − P. Hold below-operating lines constant and disclose that assumption if showing projected net result.
4. For p > 0 and S > 0, the variable cost rate v = Σ[mᵢ × (Vᵢ / (S × p) + Rᵢ / S)]. Adjusted fixed cost = Σ(Fᵢ × mᵢ + dᵢ). Break-even sales = adjusted fixed cost / (1 − v). Target sales = (adjusted fixed cost + desired operating profit) / (1 − v).
5. If 1 − v ≤ 0, show no sustainable positive contribution. If days or average check are missing or nonpositive, suppress dependent targets. Whole checks/day = ceiling(target sales / open days / projected average check). Use net check values consistent with scenario prices. Flag targets above stated capacity and require a fresh cost model beyond staffing thresholds.

**Incremental decisions.** For additional hours or staff, use a separate mode. Profit change = genuinely new sales × incremental contribution rate − new fixed costs − lost contribution from displaced sales. Required new sales = (new fixed costs + lost contribution) / incremental contribution rate. Disclose what the rate includes. Never apply both modes to the same change. If the incremental margin is unknown, show sensitivities labeled as assumptions or request input.

## Golden tests

Fixture A has net sales of $125,000 ($95,000 food, $25,000 beverages, $5,000 other). All omitted lines explicitly zero. Use these exact dollar values.

| Operating cost | Dollars | Driver for test only |
|---|---:|---|
| Ingredients | 36,250 | Volume |
| Wages | 35,000 | Fixed |
| Employer costs | 6,250 | Fixed |
| Rent | 12,000 | Fixed |
| Utilities | 3,500 | Fixed |
| Insurance | 1,500 | Fixed |
| Processing | 3,250 | Sales |
| Delivery | 2,500 | Sales |
| Marketing | 1,500 | Fixed |
| Maintenance | 2,000 | Fixed |
| Software | 750 | Fixed |
| Other | 3,000 | Fixed |

| Input | Expected |
|---|---|
| A unchanged | Gross $88,750, labor $41,250, prime $77,500, total costs $107,500, P $17,500, margin 14%, net $17,500 |
| A drivers | F $65,500, V $36,250, R $5,750, contribution rate 66.4%, break-even $98,644.58 |
| A rent +20%, both labor lines +10% | P $10,975, delta −$6,525 |
| A ingredients +15% | P $12,062.50 |
| A price +10%, volume −10% | Sales $123,750, ingredients $32,625, sales-linked $5,692.50, P $19,932.50 |
| A plus depreciation $500, interest $700, tax expense $300 and loan principal $1,000 | P $17,000, net $16,000, principal excluded |
| Separate B with F $60,000, variable rate 40%, 30 days, $32/check | Break-even $100,000, 105 checks/day, sales for $10,000 profit $116,666.67 |
| Incremental shift $3,000, rate 60%, 25 days, $32/check | Required $5,000, 7 whole checks/day, $4,000 produces −$600 delta |
| $100 gross sales, $10 discount, $25 cost and −$5 cost credit | Net sales $90, P $70 |
| Zero sales or 100% variable rate | No division error, explicit unavailable reason |

Also test row order invariance, exact reconciliation after cent rounding, immutable prior snapshots, identical scenario replay after a mapping edit and rejection of mixed reporting bases. Require a bookkeeper to review classifications against representative redacted statements before a paid launch.
