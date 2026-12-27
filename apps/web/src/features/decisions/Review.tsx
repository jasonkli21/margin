import { useState } from "react";
import { Link, useSearchParams } from "react-router-dom";
import { useQuery } from "@tanstack/react-query";
import {
  type Business,
  type Schema,
  cache,
  prefix,
  request,
} from "../../api/client";
import { Failure, Loading, money, month, percent, useTask } from "../../ui";
import { ExportFile } from "../Portability";
import type { Version } from "./form";

function rate(value?: string | null, points = false) {
  if (value == null) return "Unavailable";
  return percent(value, points, points, 2);
}

function Figures({ o, full }: { o: Schema["Outcome"]; full: boolean }) {
  const gap = o.summary?.[0]?.difference;
  if (!gap) return <div className="note">{o.blocked}</div>;
  return (
    <>
      <div className="review-gap">
        <strong>{money(gap, true)}</strong>{" "}
        {gap === "0"
          ? "Operating profit matched plan"
          : gap.startsWith("-")
            ? "Operating profit below plan"
            : "Operating profit above plan"}
      </div>
      <small>
        Reported profit change from baseline · {money(o.baseline_change, true)}
      </small>
      <div
        className="review-grid"
        role="table"
        aria-label="Operating results in USD"
      >
        <div className="review-head" role="row">
          <b role="columnheader">USD</b>
          <b role="columnheader">Expected</b>
          <b role="columnheader">Reported</b>
          <b role="columnheader">Difference</b>
        </div>
        {o.summary?.map((x) => (
          <div className="review-row" role="row" key={x.label}>
            <span role="rowheader">{x.label}</span>
            <span role="cell">{money(x.planned)}</span>
            <span role="cell">{money(x.reported)}</span>
            <b role="cell">{money(x.difference, true)}</b>
          </div>
        ))}
        {full && (
          <div className="review-row" role="row">
            <span role="rowheader">Margin</span>
            <span role="cell">{rate(o.planned_margin)}</span>
            <span role="cell">{rate(o.reported_margin)}</span>
            <b role="cell">{rate(o.points, true)}</b>
          </div>
        )}
      </div>
      {o.effects?.length ? (
        <div>
          <h3>What moved operating profit</h3>
          <small>
            Reported less expected for sales. Lower costs help profit.
            Categories include adjustments and credits.
          </small>
          {o.effects.map((x) => (
            <div key={x.label} className="spread source">
              <div>
                {x.label}
                <small>
                  Expected {money(x.planned)} ·{" "}
                  {x.allowance ? (
                    "Reported costs appear in their own categories"
                  ) : (
                    <>Reported {money(x.reported)}</>
                  )}
                </small>
              </div>
              <b>
                {money(x.impact, true)} ·{" "}
                {x.allowance
                  ? "Allowance offset"
                  : x.impact === "0"
                    ? "Unchanged"
                    : x.impact.startsWith("-")
                      ? "Adverse"
                      : "Favorable"}
              </b>
            </div>
          ))}
        </div>
      ) : null}
    </>
  );
}

function Answer({
  b,
  v,
  revision,
  refresh,
}: {
  b: Business;
  v: Version;
  revision: string;
  refresh: () => void;
}) {
  const [status, choose] = useState("");
  const [key, reset] = useState(() => crypto.randomUUID());
  const task = useTask();
  return (
    <div className="stack">
      <div className="actions">
        <label>
          Did you carry out this decision?
          <select
            value={status}
            onChange={(e) => {
              choose(e.target.value);
              reset(crypto.randomUUID());
            }}
            disabled={task.busy}
          >
            <option value="">Choose a response</option>
            {[
              "Implemented",
              "Partly implemented",
              "Not implemented",
              "Unsure",
            ].map((x) => (
              <option key={x}>{x}</option>
            ))}
          </select>
        </label>
        <button
          className="primary"
          disabled={!status || task.busy}
          onClick={() =>
            task.run(async () => {
              await request<Schema["Entry"]>(prefix(b) + "/reviews", {
                method: "POST",
                key,
                body: { version_id: v.id, revision_id: revision, status },
              });
              choose("");
              reset(crypto.randomUUID());
              void cache.invalidateQueries({ queryKey: [b.id, "decisions"] });
              refresh();
            })
          }
        >
          Save review
        </button>
      </div>
      <Failure error={task.error} />
    </div>
  );
}

export function Review({ b, v }: { b: Business; v: Version }) {
  const [params, navigate] = useSearchParams();
  const selected = params.get("review");
  function openReview(review?: string) {
    // Pin both identifiers. The plan pointer may advance before a reload.
    navigate({ plan: v.plan_id, version: v.id, ...(review ? { review } : {}) });
  }
  const q = useQuery({
    queryKey: [b.id, "outcome", v.id, selected],
    refetchOnReconnect: false,
    queryFn: ({ signal }) =>
      request<Schema["ReviewPage"]>(
        prefix(b) +
          "/outcomes/" +
          v.id +
          (selected ? "?review=" + encodeURIComponent(selected) : ""),
        { signal },
      ),
  });
  if (q.error)
    return (
      <>
        <Failure error={q.error} retry={q.refetch} />
        {selected && (
          <button onClick={() => openReview()}>View current statement</button>
        )}
      </>
    );
  const page = q.data;
  if (!page || q.isFetching) return <Loading />;
  const o = page.outcome;
  const a = o?.actual;
  const reviewed = page.history.find((e) =>
    selected ? e.id === selected : e.revision_id === page.current,
  );
  return (
    <section className="card panel stack review">
      <div className="spread">
        <h2>
          {!o
            ? "Awaiting statement"
            : o.blocked
              ? "Comparison unavailable"
              : selected
                ? "Saved review"
                : reviewed
                  ? "Reviewed"
                  : page.history.length
                    ? "Updated actuals"
                    : "Ready to review"}
        </h2>
        <ExportFile
          b={b}
          scope="comparison"
          versions={[v.id]}
          revision={a?.revision}
          review={
            selected ||
            (reviewed?.engine === o?.engine ? reviewed?.id : undefined)
          }
        />
      </div>
      {v.latest > v.sequence && (
        <Link className="link" to={"/decisions?plan=" + v.plan_id}>
          Newer decision available · v{v.latest}
        </Link>
      )}
      {o && a ? (
        <>
          <div>
            <Link className="link" to={"/?revision=" + a.revision}>
              {month(a.month)} · Statement v{a.sequence}
            </Link>
            <small>
              {a.basis} basis ·{" "}
              {a.imported ? "Reconciled CSV" : "Self-reported"} · {a.zone} ·{" "}
              {a.engine} · {o.engine}
            </small>
          </div>
          {selected && (
            <button onClick={() => openReview()}>
              View current statement · v{page.current_sequence}
            </button>
          )}

          <Figures o={o} full={v.mode === "full"} />
          {!!o.matched_costs?.length && (
            <details>
              <summary>Matched costs within these categories</summary>
              <p>
                Only unique, unchanged account identities are shown. Their
                effects are already in the totals.
              </p>
              {o.matched_costs.map((x) => (
                <div key={x.label} className="spread source">
                  <div>
                    {x.label}
                    <small>
                      Expected {money(x.planned)} · Reported {money(x.reported)}
                    </small>
                  </div>
                  <b>{money(x.impact, true)} profit effect</b>
                </div>
              ))}
            </details>
          )}
          <div>
            {o.warnings.map((w) => (
              <small key={w}>{w}</small>
            ))}
          </div>
          {reviewed && (
            <div className="note" role="status">
              {reviewed.status} · Reviewed{" "}
              {new Date(reviewed.reviewed_at).toLocaleString()} ·{" "}
              {reviewed.engine}
              {reviewed.engine !== o.engine &&
                " · Open review history for the original calculation."}
            </div>
          )}
          {!selected && !o.blocked && (
            <Answer
              key={a.revision}
              b={b}
              v={v}
              revision={a.revision}
              refresh={q.refetch}
            />
          )}
          {page.history.length > 0 && (
            <div>
              <h3>Review history</h3>
              {page.history.map((e) => (
                <div key={e.id}>
                  <button
                    className="link"
                    aria-pressed={selected === e.id}
                    onClick={() => openReview(e.id)}
                  >
                    Statement v{e.sequence} · {e.status} ·{" "}
                    {new Date(e.reviewed_at).toLocaleString()}
                  </button>
                </div>
              ))}
            </div>
          )}
        </>
      ) : (
        <Link
          className="link"
          to={
            page.draft
              ? "/statements/" + page.draft
              : "/statements?month=" + v.target_month
          }
        >
          {page.draft ? "Resume" : "Add"} the {month(v.target_month)} statement
          to review this decision
        </Link>
      )}
    </section>
  );
}
