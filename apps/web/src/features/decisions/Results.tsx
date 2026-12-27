import { money, month, percent } from "../../ui";
import type { Schema } from "../../api/client";
import { categories } from "../../api/catalog.json";
import { type Preview, type Base, displayRate, drivers } from "./form";

export function SourceLabel({ base }: { base: Base }) {
  return (
    <small>
      {month(base.month)} · v{base.sequence} · {base.basis} basis ·{" "}
      {base.imported ? "Reconciled CSV" : "Self-reported"} · {base.zone}
    </small>
  );
}

function Target({ title, t }: { title: string; t: Schema["Target"] }) {
  return (
    <div className="target">
      <small>{title}</small>
      <strong>{money(t.sales_cents)}</strong>
      {t.daily_cents && <div>{money(t.daily_cents)} per open day</div>}
      {t.whole_checks && (
        <div>
          <b>{t.whole_checks} checks/day</b> · {average(t.checks_per_day)} on
          average
        </div>
      )}
      {t.reasons.map((reason) => (
        <small key={reason}>{reason}</small>
      ))}
    </div>
  );
}
function average(value?: string | null) {
  if (!value) return "—";
  const [integer, frac = ""] = value.split(".");
  if (integer === "0" && frac.startsWith("00") && /[1-9]/.test(frac))
    return "<0.01";
  const scaled =
    BigInt(integer + frac.padEnd(2, "0").slice(0, 2)) +
    (frac[2] >= "5" ? 1n : 0n);
  const digits = String(scaled).padStart(3, "0");
  return digits.slice(0, -2) + ("." + digits.slice(-2)).replace(/\.?0+$/, "");
}
export function Result({ preview }: { preview: Preview }) {
  const { result: r, baseline: b, inputs: a } = preview;
  const current = b.totals.amounts;
  const inc = a.mode === "incremental";
  return (
    <section className="card panel stack outcome">
      <div>
        <small>Monthly operating profit change</small>
        <strong className="impact">{money(r.profit_delta_cents, true)}</strong>
        {r.profit_delta_cents === "0"
          ? "No change"
          : r.profit_delta_cents.startsWith("-")
            ? "Lower profit"
            : "Higher profit"}{" "}
        · {money(r.profit_cents)} planned
      </div>
      <Target
        title={
          inc
            ? "New monthly sales to cover this decision"
            : "Monthly break-even sales"
        }
        t={r.required}
      />
      {r.target && a.mode === "full" && (
        <Target
          title={"Sales for " + money(a.desired_profit_cents) + " profit"}
          t={r.target}
        />
      )}
      {r.warnings.map((w, i) => (
        <small key={i}>{w}</small>
      ))}
      <div
        className="matrix"
        role="table"
        aria-label="Decision projection in USD"
      >
        {[
          ["USD", "Actual", "Planned", "Change"],
          [
            "Sales",
            money(current.net_sales),
            money(r.sales_cents),
            money(r.sales_delta_cents, true),
          ],
          [
            inc ? "Costs¹" : "Costs",
            money(current.costs),
            money(r.costs_cents),
            money(r.costs_delta_cents, true),
          ],
          [
            "Profit",
            money(current.profit),
            money(r.profit_cents),
            money(r.profit_delta_cents, true),
          ],
          [
            "Margin",
            percent(b.totals.margin),
            percent(r.margin),
            percent(r.points, true, true),
          ],
        ].map((row, r) => (
          <div key={row[0]} role="row">
            {row.map((v, i) => (
              <span
                key={i}
                role={r === 0 ? "columnheader" : i === 0 ? "rowheader" : "cell"}
              >
                {v}
              </span>
            ))}
          </div>
        ))}
      </div>
      <div>
        <h3>How profit changes</h3>
        <div className="spread">
          Sales impact <b>{money(r.sales_delta_cents, true)}</b>
        </div>
        {inc ? (
          <>
            <div className="spread">
              Extra variable costs <b>{money(r.variable_cents)}</b>
            </div>
            <div className="spread">
              Loaded cost <b>{money(r.fixed_cents)}</b>
            </div>
            <div className="spread">
              Lost contribution <b>{money(a.lost_contribution_cents ?? "0")}</b>
            </div>
            <small>
              ¹ Costs include the profit given up on displaced sales. Subtract
              all three amounts from new sales.
            </small>
          </>
        ) : (
          <>
            <div className="spread">
              Planned fixed costs <b>{money(r.fixed_cents)}</b>
            </div>
            <div className="spread">
              Planned variable costs <b>{money(r.variable_cents)}</b>
            </div>
            <small>
              Subtract {money(a.added_fixed_cents)} in new fixed costs from the
              sales impact and add the signed bill impacts below.
            </small>
          </>
        )}
        <div className="spread">
          Contribution rate <b>{percent(r.contribution_percent)}</b>
        </div>
        <small>
          {inc
            ? "Divide loaded cost plus lost contribution by the share kept from each new dollar."
            : "Divide fixed costs plus the profit goal by the share of sales left after variable costs."}
        </small>
      </div>
      <Sources base={b} preview={preview} />
    </section>
  );
}

export function Sources({
  base,
  preview,
  open = false,
}: {
  base: Base;
  preview?: Preview;
  open?: boolean;
}) {
  const a = preview?.inputs;
  const edits = new Map(
    a?.mode === "full" ? a.lines.map((x) => [x.ref, x]) : [],
  );
  const impacts = new Map(preview?.result.effects.map((x) => [x.ref, x]));
  return (
    <details open={open}>
      <summary>Source lines &amp; assumptions</summary>
      {[...base.sales, ...base.costs].map((x) => {
        const e = edits.get(x.ref),
          impact = impacts.get(x.ref);
        return (
          <div key={x.ref} className="bill">
            <b>
              {x.label} · {money(x.cents)}
            </b>
            <small>
              {x.key} {categories[x.category as keyof typeof categories]}{" "}
              {x.adjustment ? " · Adjustment" : ""}
            </small>
            {e && <small>{describe(e)}</small>}
            {impact && (
              <div>
                {money(impact.projected_cents)} planned ·{" "}
                {money(impact.impact_cents, true)} profit impact
              </div>
            )}
          </div>
        );
      })}
    </details>
  );
}
function describe(e: Schema["Allocation"]) {
  return (
    drivers[e.driver] +
    (e.fixed_cents ? " (" + money(e.fixed_cents) + " fixed)" : "") +
    " · " +
    displayRate(e.multiplier) +
    "% then " +
    money(e.change_cents, true)
  );
}
export function assumptions(p: Preview): [string, string][] {
  const a = p.inputs;
  const rows: [string, string][] =
    a.mode === "incremental"
      ? [
          ["Loaded cost", money(a.fixed_change_cents)],
          ["Additional sales", money(a.new_sales_cents)],
          ["Share kept", displayRate(a.contribution_rate, false) + "%"],
          ["Displaced contribution", money(a.lost_contribution_cents)],
        ]
      : [
          ["Net price change", displayRate(a.price) + "%"],
          ["Volume change", displayRate(a.volume) + "%"],
          ["Added fixed cost", money(a.added_fixed_cents)],
          ["Profit goal", money(a.desired_profit_cents)],
        ];
  rows.push(
    ["Open days", String(a.open_days ?? "—")],
    ["Planned net check", money(a.average_check_cents)],
    ["Daily capacity", String(a.capacity ?? "—")],
    ["Staffing threshold", String(a.staffing_threshold ?? "—")],
  );
  if (a.mode === "full") {
    const byRef = new Map(a.lines.map((l) => [l.ref, l]));
    p.baseline.costs.forEach((c, i) =>
      rows.push([i + 1 + ". " + c.label, describe(byRef.get(c.ref)!)]),
    );
  }
  return rows;
}

export function Comparison({ versions }: { versions: Schema["Aligned"][] }) {
  const first = versions[0];
  const hasGoal = versions.some((v) => v.preview.result.target);
  const values = versions.map((v) => {
    const p = v.preview,
      r = p.result;
    return [
      money(r.profit_delta_cents, true),
      money(r.profit_cents),
      ...(first.outcome
        ? [
            v.outcome?.blocked ||
              money(v.outcome?.summary?.[0]?.difference, true),
          ]
        : []),
      money(r.sales_cents),
      money(r.costs_cents),
      percent(r.margin),
      money(r.required.sales_cents),
      r.required.whole_checks ?? "—",
      ...(hasGoal
        ? [money(r.target?.sales_cents), r.target?.whole_checks ?? "—"]
        : []),
      v.engine + (v.retired ? " · Retired" : ""),
      (v.outcome?.warnings ?? r.warnings).join(" ") || "None",
      [...new Set([...r.required.reasons, ...(r.target?.reasons ?? [])])].join(
        " ",
      ) || "No target warnings",
      ...assumptions(p).map((x) => x[1]),
    ];
  });
  const rows = [
    "Profit change",
    "Planned profit",
    ...(first.outcome ? ["Reported profit vs. plan"] : []),
    "Sales",
    first.mode === "full" ? "Operating costs" : "Costs incl. displacement",
    "Margin",
    first.mode === "full" ? "Break-even" : "New sales needed",
    "Whole checks/day",
    ...(hasGoal ? ["Profit goal sales", "Goal checks/day"] : []),
    "Planning model",
    "Model warnings",
    "Target notes",
    ...assumptions(first.preview).map((x) => x[0]),
  ];
  return (
    <section className="card panel stack">
      <h2>
        {month(first.target_month)} ·{" "}
        {first.mode === "full" ? "Full month" : "Extra staff or shift"}
      </h2>
      <SourceLabel base={first.preview.baseline} />
      <div>
        Baseline profit {money(first.preview.baseline.totals.amounts.profit)} ·
        Rows marked “Different” vary across versions.
      </div>
      {first.outcome && (
        <div className="note">
          Reported operating profit ·{" "}
          {money(first.outcome.actual.totals.amounts.profit)} · v
          {first.outcome.actual.sequence} · {first.outcome.actual.basis} ·{" "}
          {first.outcome.actual.imported ? "Reconciled CSV" : "Self-reported"}.
          Other changes may have contributed.
        </div>
      )}
      {first.baseline_id !== first.current_revision && (
        <div className="note">
          Superseded baseline · All figures use the original statement.
        </div>
      )}
      <div
        className="alternatives"
        style={{
          gridTemplateColumns: "repeat(" + versions.length + ", minmax(0,1fr))",
        }}
      >
        {versions.map((v, i) => (
          <section key={v.id} style={{ gridRow: "span " + (rows.length + 1) }}>
            <h3>
              {v.name} · v{v.sequence}
            </h3>
            {rows.map((label, j) => (
              <div
                key={j}
                className={
                  values.some((row) => row[j] !== values[0][j])
                    ? "different"
                    : ""
                }
              >
                <small>
                  {label}
                  {values.some((row) => row[j] !== values[0][j])
                    ? " · Different"
                    : ""}
                </small>
                <b>{values[i][j]}</b>
              </div>
            ))}
          </section>
        ))}
      </div>
    </section>
  );
}
