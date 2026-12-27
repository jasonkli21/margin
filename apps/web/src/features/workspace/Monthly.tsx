import { useState } from "react";
import { Link } from "react-router-dom";

import { type Schema } from "../../api/client";
import { money, percent, shift } from "../../ui";
import { groups, Check, Field, Pick, Rows, type FormProps } from "./fields";

export function Monthly({
  p,
  set,
  lib,
  b,
  pinned,
}: FormProps<Schema["MonthlyPlan"]> & { pinned?: Schema["Closed"][] }) {
  const changes = p.edits ?? [];
  const valid = /^[1-9]\d{3}-\d{2}$/.test(p.as_of);
  const months = Array.from({ length: 12 }, (_, i) =>
    valid ? shift(p.as_of, i + 1) : "",
  );
  const available =
    pinned ??
    lib.published.filter((r) => r.basis === p.basis && r.zone === b.zone);
  const history = Array.from({ length: 12 }, (_, i) =>
    available.find((r) => valid && r.month === shift(p.as_of, -i)),
  );
  const baseline = history
    .slice(0, p.method === "prior" ? 12 : 3)
    .filter((r, i) => r && history.slice(0, i).every(Boolean));
  const manual = p.method === "manual";
  const methods: Record<string, string> = {
    mean: "Recent average",
    manual: "Enter amounts",
    ...(p.method === "prior" || history.every(Boolean)
      ? { prior: "Same month last year" }
      : {}),
    ...(p.source ? { copy: "Pinned version" } : {}),
  };
  return (
    <>
      <div className="gridform">
        <Field
          label="Plan name"
          value={p.name}
          on={(name) => set({ ...p, name })}
        />
        <Field
          label="As of month"
          type="month"
          value={p.as_of}
          on={(as_of) =>
            set({
              ...p,
              as_of,
              provisional: false,
              edits: changes.map((e) => ({ ...e, additional: false })),
            })
          }
        />
        <Pick
          label="Reporting basis"
          value={p.basis}
          options={{ cash: "Cash", accrual: "Accrual" }}
          on={(basis) =>
            set({
              ...p,
              basis,
              provisional: false,
              edits: changes.map((e) => ({ ...e, additional: false })),
            })
          }
        />
        <Pick
          label="Starting point"
          value={p.method}
          options={methods}
          on={(method) =>
            set({
              ...p,
              method,
              edits: changes.map((e) => ({ ...e, additional: false })),
              source: null,
              fixed: {},
              ratios: {},
              provisional: false,
            })
          }
        />
      </div>
      {p.method === "copy" ? (
        <small>
          Amounts start from the selected saved version. Overrides apply once,
          with no further growth.
        </small>
      ) : (
        <>
          {!manual && (
            <div className="note">
              Consecutive statements through {p.as_of} ·{" "}
              {baseline.map((r) => r?.month + " v" + r?.sequence).join(", ") ||
                "None. Enter amounts or publish a compatible statement."}
              {baseline.length > 0 && baseline.length < 3 && (
                <Check
                  value={p.provisional}
                  on={(provisional) => set({ ...p, provisional })}
                >
                  Use this provisional baseline
                </Check>
              )}
            </div>
          )}
          <div className="gridform">
            <Field
              label="Monthly sales growth (%)"
              type="decimal"
              value={p.monthly_growth}
              on={(monthly_growth) => set({ ...p, monthly_growth })}
            />
            <small>
              Growth compounds from month one. Expenses stay flat unless you set
              a ratio or monthly change.
            </small>
          </div>
          <details open={manual}>
            <summary>
              {manual
                ? "Starting amounts · enter zero for known zeros"
                : "Set fixed expenses or sales ratios"}
            </summary>
            {Object.entries(groups)
              .filter(([g]) => manual || g !== "sales")
              .map(([g, label]) => (
                <div className="gridform" key={g}>
                  <Field
                    label={label}
                    type="money"
                    value={p.fixed?.[g]}
                    on={(v) => set({ ...p, fixed: { ...p.fixed, [g]: v } })}
                  />
                  {g !== "sales" && (
                    <Field
                      label={label + " (% of sales)"}
                      value={p.ratios?.[g]}
                      type="decimal"
                      on={(v) => {
                        const ratios = { ...p.ratios, [g]: v };
                        if (!v) delete ratios[g];
                        set({ ...p, ratios });
                      }}
                    />
                  )}
                </div>
              ))}
          </details>
        </>
      )}
      {p.kind === "budget" && valid && (
        <details>
          <summary>Edit monthly cells</summary>
          <small>
            Blank cells follow the starting plan. Use the changes below to copy
            values or set recurring amounts.
          </small>
          <div className="scroll">
            <table aria-label="Budget overrides in dollars">
              <thead>
                <tr>
                  <th>Month</th>
                  {Object.values(groups).map((label) => (
                    <th key={label}>{label}</th>
                  ))}
                </tr>
              </thead>
              <tbody>
                {months.map((m) => (
                  <tr key={m}>
                    <th>{m}</th>
                    {(Object.keys(groups) as Schema["Group"][]).map((group) => {
                      const e = changes.find(
                        (c) => c.month === m && c.group === group,
                      );
                      return (
                        <td key={group}>
                          {e && e.mode !== "override" ? (
                            e.mode
                          ) : (
                            <input
                              style={{ width: 105 }}
                              inputMode="decimal"
                              aria-label={groups[group] + " " + m + " ($)"}
                              value={e?.amount ?? ""}
                              placeholder="Plan"
                              onChange={(event) => {
                                const amount = event.target.value;
                                const edits = changes.filter(
                                  (c) => c.month !== m || c.group !== group,
                                );
                                if (amount)
                                  edits.push({
                                    group,
                                    month: m,
                                    mode: "override",
                                    amount,
                                  });
                                set({ ...p, edits });
                              }}
                            />
                          )}
                        </td>
                      );
                    })}
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </details>
      )}
      <h3>Monthly changes</h3>
      <small>
        Use a signed change for new costs or sales. An override replaces the
        whole amount for that month. Sales overrides also update ratio-based
        costs.
      </small>
      <Rows<Schema["Change"]>
        title="Change"
        items={changes}
        add={{ group: "sales", amount: "", mode: "override", month: months[0] }}
        on={(edits) => set({ ...p, edits })}
      >
        {(e, patch) => (
          <>
            <div className="gridform">
              <Pick
                label="Line"
                value={e.group}
                options={groups}
                on={(group) => patch({ group, additional: false })}
              />
              <Pick
                label="Month"
                value={e.month}
                options={Object.fromEntries(
                  [...new Set([e.month, ...months])].map((m) => [m, m]),
                )}
                on={(month) => patch({ month, additional: false })}
              />
              <Pick
                label="Action"
                value={e.mode}
                options={{
                  override: "Override",
                  once: "One-time change",
                  recurring: "Change from this month",
                }}
                on={(mode) => patch({ mode, additional: false })}
              />
              <Field
                label="Amount"
                type="money"
                value={e.amount}
                on={(amount) => patch({ amount, additional: false })}
              />
            </div>
            {e.mode === "recurring" && (
              <Check
                value={e.additional}
                on={(additional) => patch({ additional })}
              >
                This recurring change is additional to the baseline
              </Check>
            )}
            {e.mode === "override" && (
              <CopyOverride
                key={e.group + "/" + e.month + "/" + p.as_of}
                {...{ e, months, changes }}
                on={(edits) => set({ ...p, edits })}
              />
            )}
          </>
        )}
      </Rows>
    </>
  );
}

export function MonthlyReport({
  r,
  plan,
}: {
  r: Schema["Horizon"];
  plan: Schema["MonthlyPlan"];
}) {
  return (
    <>
      <h2>
        {money(r.annual.profit)} operating profit · {percent(r.annual.margin)}{" "}
        margin
      </h2>
      <small>
        {plan.kind === "budget" ? "Budget" : "Forecast"} · {r.months[0].month} –{" "}
        {r.months.at(-1)!.month} · {plan.basis} basis ·{" "}
        {money(r.annual.lines.sales)} net sales
      </small>
      <small>
        {r.retrospective ? "Retrospective reconstruction · " : ""}
        {r.baseline.length === 0
          ? "Manual baseline"
          : r.baseline.length < 3
            ? "Provisional baseline"
            : "Source statements"}{" "}
        {r.baseline.map((row) => (
          <Link
            className="sourceLink"
            key={row.revision}
            to={"/?revision=" + row.revision}
          >
            {row.month} v{row.sequence}{" "}
          </Link>
        ))}
      </small>
      <div className="scroll">
        <table aria-label="Operating forecast in USD">
          <thead>
            <tr>
              <th>Month</th>
              <th>Sales</th>
              <th>Gross</th>
              <th>Profit</th>
              <th>Margin</th>
            </tr>
          </thead>
          <tbody>
            {[...r.months, r.annual].map((row) => (
              <tr key={row.month}>
                <th>
                  <details>
                    <summary>{row.month}</summary>
                    {Object.entries(groups).map(([key, label]) => (
                      <small key={key}>
                        {label} {money(row.lines[key])}
                      </small>
                    ))}
                  </details>
                </th>
                <td>{money(row.lines.sales)}</td>
                <td>{money(row.gross)}</td>
                <td>{money(row.profit)}</td>
                <td>{percent(row.margin)}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <small>
        Expand a month for costs. Other operations includes utilities. Margin
        needs positive sales.
      </small>
    </>
  );
}

function CopyOverride({
  e,
  months,
  changes,
  on,
}: {
  e: Schema["Change"];
  months: string[];
  changes: Schema["Change"][];
  on: (edits: Schema["Change"][]) => void;
}) {
  const [through, copy] = useState("");
  return (
    <div className="actions">
      <Pick
        label="Copy through"
        value={through}
        options={{
          "": "Choose end month",
          ...Object.fromEntries(
            months.filter((m) => m > e.month).map((m) => [m, m]),
          ),
        }}
        on={copy}
      />
      <button
        disabled={!through || through <= e.month}
        onClick={() => {
          const fill = months.filter(
            (m) =>
              m > e.month &&
              m <= through &&
              !changes.some((c) => c.group === e.group && c.month === m),
          );
          on([...changes, ...fill.map((month) => ({ ...e, month }))]);
          copy("");
        }}
      >
        Copy to unedited months
      </button>
    </div>
  );
}
