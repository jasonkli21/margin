import { useQuery } from "@tanstack/react-query";
import { Link } from "react-router-dom";
import { prefix, request, type Schema, type Business } from "../../api/client";
import { money, Failure, useTask } from "../../ui";
import { preview, confirmVersion } from "./fields";
export function Insights({ b }: { b: Business }) {
  const task = useTask();
  const q = useQuery({
    queryKey: [b.id, "insights"],
    queryFn: () => request<Schema["Findings"]>(prefix(b) + "/insights"),
  });
  const items = Object.entries(q.data?.items ?? {});
  return (
    <section className="card panel stack insights">
      <div className="spread">
        <h2>Current items to review</h2>
        <div className="actions">
          <Link className="link" to="/forecast">
            Forecast sales
          </Link>
          <Link className="link" to="/forecast?tab=cash">
            Check cash
          </Link>
        </div>
      </div>
      <Failure error={q.error ?? task.error} />
      {q.data?.stale_cash && (
        <Link
          className="sourceLink"
          to={"/forecast?tab=cash&id=" + q.data.stale_cash}
        >
          A bill changed. Review the cash schedule before relying on its reserve
          estimate.
        </Link>
      )}
      {!items.length && q.data && !q.data.stale_cash && (
        <small>
          {q.data.enough
            ? "No material exceptions found"
            : "More history needed for unusual expenses · publish five comparable months."}
        </small>
      )}
      {items.map(([key, x]) => (
        <div className="spread" key={key}>
          <div>
            <strong>
              {x.observation} · {money(x.impact, true)}
            </strong>
            <small>
              {x.period} · {x.threshold}
              {(!x.target || x.code === "budget") && (
                <Link className="link" to={"/?revision=" + x.sources[0]}>
                  Statement evidence
                </Link>
              )}
            </small>
          </div>
          <div className="actions">
            <Link
              className="link"
              to={
                x.target
                  ? (x.code === "supplier"
                      ? "/menu?tab=" + x.section
                      : "/forecast?tab=" +
                        (x.code === "reserve" ? "cash" : "budget")) +
                    "&id=" +
                    x.target
                  : "/?revision=" + x.sources[0]
              }
            >
              {x.action}
            </Link>
            <button
              disabled={task.busy}
              onClick={() =>
                task.run(async () => {
                  const v = await preview(b, {
                    kind: "dismiss",
                    evidence: key,
                  });
                  await confirmVersion(b, v, crypto.randomUUID());
                  await q.refetch();
                })
              }
            >
              Dismiss
            </button>
          </div>
        </div>
      ))}
    </section>
  );
}
