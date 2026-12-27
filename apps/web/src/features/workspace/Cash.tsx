import { useState } from "react";
import { useQuery } from "@tanstack/react-query";
import {
  LineChart,
  Line,
  ReferenceLine,
  ResponsiveContainer,
  XAxis,
  YAxis,
} from "recharts";
import { type Business, type Schema } from "../../api/client";
import { Failure, money } from "../../ui";
import { dollars } from "../Settings";
import { Field, Pick, Rows, read, choices, type FormProps } from "./fields";

export function Cash({ p, set, b, lib }: FormProps<Schema["Cash"]>) {
  const [bill, select] = useState("");
  const [replace, chooseEstimate] = useState("");
  const estimates = p.events
    .map((e, i) => ({ e, i }))
    .filter(
      ({ e }) =>
        e.flow === "payment" &&
        e.status === "estimated" &&
        e.frequency === "once",
    );
  const q = useQuery({
    queryKey: [b.id, "workspace", bill],
    queryFn: () => read(b, bill),
    enabled: !!bill,
  });
  const v = q.data;
  const invoices = lib.versions.filter(
    (x) => x.current && x.kind === "invoice",
  );
  return (
    <>
      <div className="gridform">
        <Field
          label="Schedule name"
          value={p.name}
          on={(name) => set({ ...p, name })}
        />
        <Field
          label="First day"
          value={p.start}
          type="date"
          on={(start) =>
            set({ ...p, start, opening: "", opening_status: "estimated" })
          }
        />
        <Field
          label="Opening balance"
          value={p.opening}
          type="money"
          on={(opening) => set({ ...p, opening })}
        />
        <Pick
          label="Opening status"
          value={p.opening_status}
          options={{ confirmed: "Confirmed balance", estimated: "Estimate" }}
          on={(opening_status) => set({ ...p, opening_status })}
        />
        <Field
          label="Minimum reserve"
          value={p.reserve}
          type="money"
          on={(reserve) => set({ ...p, reserve })}
        />
      </div>
      <small>
        Use available cash before the first day’s events. Dates include
        weekends. Monthly items return to the original day after short months.
      </small>
      <h3>Receipts & payments</h3>
      <Rows<Schema["Event"]>
        items={p.events}
        title="Event"
        add={{
          day: p.start,
          label: "",
          amount: "",
          flow: "payment",
          status: "confirmed",
          frequency: "once",
        }}
        on={(events) => {
          chooseEstimate("");
          set({ ...p, events });
        }}
      >
        {(e, patch) => (
          <>
            <div className="gridform">
              <Field
                label="Description"
                value={e.label}
                on={(label) => patch({ label })}
              />
              <Field
                label="Event date"
                type="date"
                value={e.day}
                on={(day) => patch({ day })}
              />
              {e.invoice ? (
                <strong>Reviewed bill · {e.amount} USD</strong>
              ) : (
                <>
                  <Pick
                    label="Direction"
                    value={e.flow}
                    options={{ payment: "Payment", receipt: "Receipt" }}
                    on={(flow) => patch({ flow, replaces: null })}
                  />
                  <Field
                    label="Amount"
                    value={e.amount}
                    type="money"
                    on={(amount) => patch({ amount })}
                  />
                  <Pick
                    label="Certainty"
                    value={e.status}
                    options={{
                      confirmed: "Confirmed",
                      estimated: "Estimate",
                      paid: "Already in opening cash",
                    }}
                    on={(status) => patch({ status })}
                  />
                  <Pick
                    label="Repeat"
                    value={e.frequency}
                    options={{
                      once: "Once",
                      weekly: "Weekly",
                      biweekly: "Every two weeks",
                      monthly: "Monthly",
                    }}
                    on={(frequency) =>
                      patch({ frequency, until: null, replaces: null })
                    }
                  />
                  {e.frequency !== "once" && (
                    <Field
                      label="Repeat through (optional)"
                      type="date"
                      value={e.until}
                      on={(v) => patch({ until: v || null })}
                    />
                  )}
                  {e.flow === "receipt" && e.frequency === "once" && (
                    <Field
                      label="Replaces deposit on (optional)"
                      type="date"
                      value={e.replaces}
                      on={(v) => patch({ replaces: v || null })}
                    />
                  )}
                </>
              )}
            </div>
            {((!e.invoice && !e.replaces) || !!e.exceptions?.length) && (
              <details>
                <summary>Skip or move dates</summary>
                <Rows<Schema["ExceptionDate"]>
                  title="Exception"
                  items={e.exceptions ?? []}
                  add={{ scheduled: e.day }}
                  on={(exceptions) => patch({ exceptions })}
                >
                  {(x, update) => (
                    <div className="gridform">
                      <Field
                        label="Scheduled date"
                        type="date"
                        value={x.scheduled}
                        on={(scheduled) => update({ scheduled })}
                      />
                      <Field
                        label="Move to (blank to skip)"
                        type="date"
                        value={x.move_to}
                        on={(d) => update({ move_to: d || null })}
                      />
                    </div>
                  )}
                </Rows>
              </details>
            )}
          </>
        )}
      </Rows>
      {invoices.length > 0 && (
        <details>
          <summary>Add a reviewed invoice</summary>
          <Pick
            label="Invoice"
            value={bill}
            options={choices({ ...lib, versions: invoices }, "invoice")}
            on={(id) => {
              select(id);
              chooseEstimate("");
            }}
          />
          <Failure error={q.error} />
          {v &&
            v.inputs.kind === "invoice" &&
            v.result.kind === "prices" &&
            (v.result.payable ? (
              <>
                <p>
                  Due {v.inputs.due} · {money(v.result.payable)}. Remove any
                  matching recurring estimate for that date.
                </p>
                {estimates.length > 0 && (
                  <Pick
                    label="Replace a one-time payment estimate"
                    options={{
                      "": "Separate bill",
                      ...Object.fromEntries(
                        estimates.map(({ e, i }) => [
                          String(i),
                          e.label + " · " + e.day,
                        ]),
                      ),
                    }}
                    value={replace}
                    on={chooseEstimate}
                  />
                )}
                <button
                  onClick={() => {
                    if (v.inputs.kind === "invoice")
                      set({
                        ...p,
                        events: [
                          ...p.events.filter(
                            (_, i) =>
                              !estimates.some(
                                (x) => x.i === i && String(i) === replace,
                              ),
                          ),
                          {
                            invoice: v.id,
                            label: v.title.slice(0, 160),
                            day: v.inputs.due!,
                            flow: "payment",
                            amount: dollars(v.inputs.total),
                            frequency: "once",
                            status: "confirmed",
                          },
                        ],
                      });
                    select("");
                    chooseEstimate("");
                  }}
                >
                  Include bill once
                </button>
              </>
            ) : (
              <small>No approved obligation on this version.</small>
            ))}
        </details>
      )}
      <details open={!!p.deposits?.length}>
        <summary>Estimate card deposits from projected sales</summary>
        <p>
          Assumes all projected sales settle by card. Split net proceeds over
          equal calendar intervals, then apply the delay. Only deposits inside
          the 91 days count.
        </p>
        <Rows<Schema["Deposits"]>
          title="Deposit schedule"
          items={p.deposits ?? []}
          add={{
            forecast: "",
            month: p.start.slice(0, 7),
            fee_percent: "",
            delay: 0,
            splits: 1,
          }}
          on={(deposits) => set({ ...p, deposits })}
        >
          {(d, patch) => (
            <div className="gridform">
              <Pick
                label="Sales forecast"
                value={d.forecast}
                options={choices(lib, "forecast")}
                on={(forecast) => patch({ forecast })}
              />
              <Field
                label="Sales month"
                type="month"
                value={d.month}
                on={(month) => patch({ month })}
              />
              <Field
                label="Processing fee (%)"
                type="decimal"
                value={d.fee_percent}
                on={(fee_percent) => patch({ fee_percent })}
              />
              <Field
                label="Delay (days)"
                type="number"
                value={Number.isNaN(d.delay) ? "" : d.delay}
                on={(n) => patch({ delay: n === "" ? NaN : Number(n) })}
              />
              <Field
                label="Deposits per month"
                type="number"
                value={d.splits}
                on={(n) => patch({ splits: Number(n) })}
              />
            </div>
          )}
        </Rows>
      </details>
    </>
  );
}

export function CashReport({
  r,
  p,
  b,
}: {
  r: Schema["Schedule"];
  p: Schema["Cash"];
  b: Business;
}) {
  const [index, choose] = useState(() =>
    Math.max(
      0,
      r.weeks.findIndex(
        (w) =>
          w.day <= (r.gap_day ?? r.low_day) &&
          w.end >= (r.gap_day ?? r.low_day),
      ),
    ),
  );
  const week = r.weeks[index];
  const base = useQuery({
    queryKey: [b.id, "workspace", p.alternative_to],
    queryFn: () => read(b, p.alternative_to!),
    enabled: !!p.alternative_to,
  });
  const old = base.data?.result;
  return (
    <>
      <div className="stack">
        <h2>
          Lowest close · {money(r.low)} on {r.low_day}
        </h2>
        <strong>
          {r.below
            ? money(r.gap) +
              " maximum reserve gap on " +
              r.gap_day +
              " · first below on " +
              r.below
            : "Reserve covered"}
          {r.negative ? " · First negative on " + r.negative : ""}
        </strong>
        <small>
          Opening {money(p.opening)} ({p.opening_status}) · Dashed reserve{" "}
          {money(p.reserve)}. Daily closes cannot show payment order within a
          day.
        </small>
        {!!p.deposits?.length && (
          <small>
            Full sales months {money(r.gross_sales)} less processing fees of{" "}
            {money(r.processing_fees)} before replacements and date limits.
          </small>
        )}
        {!!r.outside.length && (
          <div className="note">
            No occurrence in these 91 days · {r.outside.join(", ")}
          </div>
        )}
        <Failure error={base.error} />
        {old?.kind === "schedule" && (
          <details>
            <summary>
              Base · {base.data?.title} · low {money(old.low)} on {old.low_day}{" "}
              · gap {money(old.gap)}
            </summary>
            {[old, r].map((x, i) => (
              <div key={i}>
                <b>{i ? "Alternative" : "Base"} events</b>
                {x.flows.map((f, j) => (
                  <small key={j}>
                    {f.day} · {f.label} · {money(f.signed, true)}
                  </small>
                ))}
              </div>
            ))}
          </details>
        )}
      </div>
      <div style={{ height: 180, overflow: "clip" }} aria-hidden="true">
        <ResponsiveContainer width="100%" height="100%">
          <LineChart
            data={r.days.map((d) => ({
              balance: Number(d.closing),
              date: d.day.slice(5),
            }))}
            margin={{ top: 10, right: 18, left: 18, bottom: 0 }}
          >
            <XAxis dataKey="date" minTickGap={28} fontSize={11} />
            <YAxis hide domain={["auto", "auto"]} />
            <ReferenceLine
              y={Number(p.reserve)}
              ifOverflow="extendDomain"
              stroke="#946237"
              strokeDasharray="5 4"
            />
            <Line
              dataKey="balance"
              stroke="#215e4c"
              strokeWidth={2}
              isAnimationActive={false}
              dot={false}
            />
          </LineChart>
        </ResponsiveContainer>
      </div>
      <small>
        Choose a week to see daily movements. The tightest week is selected
        first.
      </small>
      <div className="scroll">
        <table aria-label="Weekly cash balances">
          <thead>
            <tr>
              <th>Week</th>
              <th>Low</th>
              <th>Open</th>
              <th>In</th>
              <th>Out</th>
              <th>Close</th>
            </tr>
          </thead>
          <tbody>
            {r.weeks.map((w, i) => (
              <tr key={w.day} className={index === i ? "chosen" : ""}>
                <th>
                  <button
                    aria-pressed={i === index}
                    onClick={() => {
                      choose(i);
                      requestAnimationFrame(() =>
                        document.getElementById("daily")?.focus(),
                      );
                    }}
                  >
                    {w.day}
                    <br />– {w.end}
                  </button>
                </th>
                <td>
                  {money(w.low)}
                  <small>{w.low_day}</small>
                </td>
                <td>{money(w.opening)}</td>
                <td>{money(w.receipts)}</td>
                <td>{money(w.payments)}</td>
                <td>{money(w.closing)}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <h3 id="daily" tabIndex={-1}>
        Week {index + 1} · daily activity
      </h3>
      {r.days.slice(index * 7, index * 7 + 7).map((d) => (
        <div className="entry" key={d.day}>
          <div className="spread">
            <b>{d.day}</b>
            <span>
              {money(d.opening)} → {money(d.closing)}
            </span>
          </div>
          {r.flows
            .filter((f) => f.day === d.day)
            .map((f, i) => (
              <small key={i}>
                {f.estimated ? "Estimate" : "Confirmed"} · {f.label} ·{" "}
                {money(f.signed, true)}
              </small>
            ))}
        </div>
      ))}
      <small>
        Week ends {week.end}. No events listed means no projected movement.
      </small>
    </>
  );
}
