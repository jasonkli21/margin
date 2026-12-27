import { Link } from "react-router-dom";
import { useQuery } from "@tanstack/react-query";
import { periods, type Schema } from "../../api/client";
import { Failure, money, percent } from "../../ui";
import { Field, Pick, choices, groups, type FormProps } from "./fields";
export function Compare({
  p,
  set,
  b,
  lib,
}: FormProps<Schema["CompareMonths"]>) {
  const q = useQuery({
    queryKey: [b.id, "periods"],
    queryFn: () => periods(b),
  });
  return (
    <>
      <Field
        label="Comparison name"
        value={p.name}
        on={(name) => set({ ...p, name })}
      />
      <div className="gridform">
        {["budget", "forecast"].map((kind) => {
          const ids = choices(lib, kind, "None");
          return (
            <Pick
              key={kind}
              label={kind === "budget" ? "Budget" : "Forecast"}
              options={ids}
              value={p.plans.find((id) => id in ids) ?? ""}
              on={(v) =>
                set({
                  ...p,
                  plans: [
                    ...p.plans.filter((id) => !(id in ids)),
                    ...(v ? [v] : []),
                  ],
                })
              }
            />
          );
        })}
      </div>
      <small>
        Compare with published statements on the same basis. Year-to-date totals
        use only months covered by every selection.
      </small>
      <details>
        <summary>Choose earlier statements</summary>
        <Failure error={q.error} />
        {q.data
          ?.filter((r) => r.history.length > 1)
          .map((r) => (
            <Pick
              label={r.month}
              key={r.month}
              value={p.pins?.find((id) => r.history.includes(id)) ?? ""}
              options={{
                "": "Current",
                ...Object.fromEntries(
                  r.history.map((id, i) => [id, "v" + (r.history.length - i)]),
                ),
              }}
              on={(v) =>
                set({
                  ...p,
                  pins: [
                    ...(p.pins ?? []).filter((id) => !r.history.includes(id)),
                    ...(v ? [v] : []),
                  ],
                })
              }
            />
          ))}
        <small>Only months with corrections appear here.</small>
      </details>
    </>
  );
}

export function Tracking({ r }: { r: Schema["Tracking"] }) {
  return (
    <>
      <h2>Operating profit vs plan</h2>
      <small>
        Reporting basis ·{" "}
        {r.basis ?? r.revisions[0]?.basis ?? "See original plans"}
      </small>
      {Object.entries(r.uncovered).map(
        ([k, months]) =>
          months.length > 0 && (
            <small key={k}>
              Outside {k} · {months.join(", ")}
            </small>
          ),
      )}
      <small>
        Missing or incompatible actuals · {r.missing.join(", ") || "None"}
      </small>
      <div>
        {r.revisions.map((a) => (
          <Link
            className="sourceLink"
            key={a.revision}
            to={"/?revision=" + a.revision}
          >
            {a.month} v{a.sequence}{" "}
          </Link>
        ))}
      </div>
      {[r.monthly, r.ytd].map((set, i) => (
        <div className="stack" key={i}>
          {!!i && <h2>Year to date · shared months</h2>}
          {Object.entries(set).map(([title, rows]) => (
            <div key={title}>
              <h3>{title}</h3>
              {!rows.length && <small>No matching months yet.</small>}
              {rows.map(
                ({ expected: a, observed: b, effects, gap, points }) => (
                  <details key={a.month}>
                    <summary>
                      {a.month} · {money(gap, true)}{" "}
                      {BigInt(gap) > 0n
                        ? "favorable"
                        : BigInt(gap) < 0n
                          ? "adverse"
                          : "on plan"}{" "}
                      · {percent(points, true, true)}
                    </summary>
                    <p>
                      Expected {money(a.profit)} · Compared {money(b.profit)}
                    </p>
                    <div className="scroll">
                      <table aria-label="Profit effects">
                        <thead>
                          <tr>
                            <th>Line</th>
                            <th>Expected</th>
                            <th>Compared</th>
                            <th>Effect</th>
                          </tr>
                        </thead>
                        <tbody>
                          {Object.entries(groups).map(([k, label]) => (
                            <tr key={k}>
                              <th>{label}</th>
                              <td>{money(a.lines[k])}</td>
                              <td>{money(b.lines[k])}</td>
                              <td>{money(effects[k], true)}</td>
                            </tr>
                          ))}
                        </tbody>
                      </table>
                    </div>
                  </details>
                ),
              )}
            </div>
          ))}
        </div>
      ))}
    </>
  );
}
