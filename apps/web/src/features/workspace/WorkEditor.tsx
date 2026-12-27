import { useEditGuard } from "../useEditGuard";
import { useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import { useQuery } from "@tanstack/react-query";
import {
  changed,
  prefix,
  request,
  type Business,
  type Schema,
} from "../../api/client";
import { Failure, useTask, money } from "../../ui";
import { ExportFile } from "../Portability";
import { Monthly, MonthlyReport } from "./Monthly";
import { Compare, Tracking } from "./Compare";
import { Cash, CashReport } from "./Cash";
import { Invoice } from "./Invoice";
import { Recipe, Ingredient, Mix, FoodReport } from "./Food";
import {
  url,
  convert,
  read,
  preview,
  confirmVersion,
  type Kind,
  type Library,
  type Work,
  type Version,
} from "./fields";

export function Editor({
  b,
  lib,
  kind,
  v,
  start,
}: {
  b: Business;
  lib: Library;
  kind: Kind;
  v?: Version;
  start: Work;
}) {
  const [initial] = useState(() => (v ? convert(v.inputs) : start));
  const [p, edit] = useState<Work>(initial);
  const [review, show] = useState<Version | undefined>(v);
  const [locked, lock] = useState(!!v);
  const [queue, load] = useState<Schema["Extraction"][]>([]);
  const [evidence, inspect] = useState<Schema["Extraction"]>();
  const [key, resetKey] = useState(() => crypto.randomUUID());
  const task = useTask();
  const navigate = useNavigate();
  const [accepted, accept] = useState(false);
  const [verifiedPayment, verifyPayment] = useState(false);
  const prior = useQuery({
    queryKey: [b.id, "workspace", review?.previous_id],
    queryFn: () => read(b, review!.previous_id!),
    enabled: !!review?.previous_id && !locked,
  });
  const dirty = !locked && (initial !== p || queue.length > 0);
  const { done, dialog } = useEditGuard(dirty, task.busy);
  function set(value: Work) {
    if (
      value.kind === "invoice" &&
      p.kind === "invoice" &&
      (p.status !== value.status ||
        p.number !== value.number ||
        p.supplier !== value.supplier ||
        p.total !== value.total ||
        p.issued !== value.issued ||
        p.due !== value.due)
    )
      verifyPayment(false);
    accept(false);
    edit(value);
    show(undefined);
    resetKey(crypto.randomUUID());
  }
  const props = { lib, b, set };
  const r = review?.result;
  const sources =
    r?.kind === "monthly"
      ? r.baseline
      : r?.kind === "tracking"
        ? r.revisions
        : r?.kind === "sales" && r.recorded
          ? [r.recorded]
          : [];
  const stale = sources.some(
    (s) => !lib.published.some((x) => x.revision === s.revision),
  );
  const newlyPublished =
    r?.kind === "tracking" &&
    lib.published.some(
      (x) =>
        r.missing.includes(x.month) &&
        x.zone === review?.zone &&
        x.basis === (r.basis ?? r.revisions[0]?.basis),
    );
  const title = kind === "tracking" ? "comparison" : kind;
  const replacedBill =
    p.kind === "cash" &&
    p.events.some(
      (e) =>
        e.invoice && lib.versions.some((x) => x.id === e.invoice && !x.current),
    );
  const newer = lib.versions.some(
    (x) =>
      !x.current &&
      ((p.kind === "cash" &&
        (p.events.some((e) => e.invoice === x.id) ||
          p.deposits?.some((d) => d.forecast === x.id))) ||
        (p.kind === "tracking" && p.plans.includes(x.id)) ||
        (p.kind === "budget" && p.source === x.id)),
  );
  const savedAt = lib.versions.find((x) => x.id === v?.id)?.created_at;
  const updatedPrices =
    savedAt &&
    (p.kind === "recipe" || p.kind === "mix") &&
    lib.versions.some(
      (x) =>
        ["invoice", "ingredient", "recipe"].includes(x.kind) &&
        x.created_at > savedAt,
    );

  function save() {
    if (!review) return;
    void task.run(async () => {
      const result = review.duplicate
        ? review
        : await confirmVersion(b, review, key);
      await changed();
      if (queue.length) {
        resetKey(crypto.randomUUID());
        inspect(undefined);
        show(undefined);
        verifyPayment(false);
        edit(initial);
        done.current = false;
        return;
      }
      done.current = true;
      show(result);
      lock(true);
      navigate(url(kind, result.id));
    });
  }
  function upload(files: File[]) {
    void task.run(async () => {
      if (files.length + queue.length > 5)
        throw Error("Review up to five files at once.");
      for (const file of files) {
        const form = new FormData();
        form.set("file", file);
        form.set("kind", kind);
        const data = await request<Schema["Extraction"]>(
          prefix(b) + "/intake/extract",
          { method: "POST", body: form },
        );
        if (data.mix) {
          const mapped = data.mix.sales.map((s) => ({
            ...s,
            recipe: Object.hasOwn(lib.mappings, s.item)
              ? lib.mappings[s.item]
              : null,
          }));
          data.mix = { ...data.mix, sales: mapped };
        }
        load((old) => [...old, data]);
      }
    });
  }
  return (
    <>
      {dialog}
      <datalist id="ingredients">
        {lib.versions
          .filter((x) => x.current && x.kind === "ingredient")
          .map((x) => (
            <option key={x.id}>{x.title}</option>
          ))}
      </datalist>
      {locked && v && (
        <div className="card panel stack">
          <div className="spread">
            <h2>
              {v.title} · v{v.sequence}
            </h2>
            <ExportFile b={b} scope="workspace" versions={[v.id]} />
          </div>
          <small>
            Saved snapshot · {v.zone} · {v.result.engine}
            {lib.versions.some((x) => x.id === v.id && !x.current) &&
              " · Earlier version"}
          </small>
          {replacedBill ? (
            <div className="note" role="status">
              A linked invoice has changed. These balances include the earlier
              bill. Edit the schedule, remove that event and check the latest
              payment status before relying on it.
            </div>
          ) : (
            newer && (
              <div className="note">
                A newer source version is available. This result keeps the
                selected version.
              </div>
            )
          )}
          {updatedPrices && (
            <Link className="sourceLink" to={url("recipe")}>
              Menu records have changed. Check current contribution
            </Link>
          )}
          {newlyPublished && (
            <div className="note">
              New actuals are available. Edit and preview to include them.
            </div>
          )}
          {stale && (
            <div className="note">
              A statement has been corrected. These saved numbers still use the
              earlier revision.
            </div>
          )}
          <div className="actions">
            <button
              className="primary"
              onClick={() => {
                if ((p.kind === "forecast" || p.kind === "budget") && stale) {
                  set({
                    ...p,
                    provisional: false,
                    edits: p.edits?.map((e) => ({ ...e, additional: false })),
                  });
                }
                lock(false);
                show(undefined);
                done.current = false;
              }}
            >
              Edit or refresh
            </button>
            {kind === "forecast" && (
              <Link className="button" to={url("budget") + "&from=" + v.id}>
                Create budget
              </Link>
            )}
            {(kind === "budget" || kind === "forecast") && (
              <Link className="button" to={url("tracking") + "&from=" + v.id}>
                Compare actuals
              </Link>
            )}
            {kind === "cash" && (
              <Link className="button" to={url("cash") + "&from=" + v.id}>
                Model alternative
              </Link>
            )}
            {r?.kind === "prices" &&
              r.payable &&
              lib.versions.some((x) => x.id === v.id && x.current) && (
                <Link className="button" to={url("cash")}>
                  Plan payment in Cash
                </Link>
              )}
          </div>
        </div>
      )}
      {!locked && (kind === "invoice" || kind === "mix") && (
        <div className="card panel stack">
          <div className="spread">
            <h2>Review queue</h2>
            <a className="sourceLink" href={"/" + kind + ".csv"} download>
              Download template
            </a>
          </div>
          <small>
            Synthetic aggregate data only · 2 MiB per file.{" "}
            {kind === "invoice"
              ? "Use CSV or supported text PDFs up to five pages. Enter scans manually."
              : "Use one CSV per month."}{" "}
            Nothing posts to statements.
          </small>
          <label>
            Choose files
            <input
              disabled={task.busy}
              type="file"
              multiple
              accept={kind === "invoice" ? ".csv,.pdf" : ".csv"}
              onChange={(e) => {
                upload(Array.from(e.target.files ?? []));
                e.target.value = "";
              }}
            />
          </label>
          {queue.map((x, i) => (
            <div className="spread" key={i}>
              <span>
                {x.invoice
                  ? x.invoice.supplier + " · " + x.invoice.number
                  : x.mix?.name}
              </span>
              <div className="actions">
                <button
                  disabled={task.busy || !!evidence}
                  onClick={() => {
                    if (
                      initial !== p &&
                      !window.confirm("Replace current inputs with this file?")
                    )
                      return;
                    verifyPayment(false);
                    inspect(x);
                    set(convert((x.invoice ?? x.mix)!));
                    load(queue.filter((y) => y !== x));
                  }}
                >
                  Review file
                </button>
                <button
                  disabled={task.busy}
                  onClick={() => load(queue.filter((y) => y !== x))}
                >
                  Cancel file
                </button>
              </div>
            </div>
          ))}
          {evidence && (
            <details open>
              <summary>Source evidence</summary>
              {evidence.evidence.map((s, i) => (
                <small key={i}>{s}</small>
              ))}
              <p>Verify · {evidence.uncertain.join(", ")}</p>
            </details>
          )}
        </div>
      )}
      <details className="card panel" open={!locked}>
        <summary>{locked ? "Saved assumptions" : "Inputs · " + title}</summary>
        <fieldset className="stack" disabled={locked || task.busy}>
          {p.kind === "forecast" || p.kind === "budget" ? (
            <Monthly
              {...props}
              p={p}
              pinned={locked && r?.kind === "monthly" ? r.baseline : undefined}
            />
          ) : p.kind === "tracking" ? (
            <Compare {...props} p={p} />
          ) : p.kind === "cash" ? (
            <Cash {...props} p={p} />
          ) : p.kind === "recipe" ? (
            <Recipe {...props} p={p} />
          ) : p.kind === "ingredient" ? (
            <Ingredient {...props} p={p} />
          ) : p.kind === "invoice" ? (
            <Invoice {...props} p={p} />
          ) : p.kind === "mix" ? (
            <Mix {...props} p={p} />
          ) : null}
          {!locked && p.kind === "invoice" && (
            <label className="check">
              <input
                type="checkbox"
                checked={verifiedPayment}
                onChange={(e) => verifyPayment(e.target.checked)}
              />
              I verified this invoice is {p.status}
            </label>
          )}
          {!locked && (
            <div className="actions">
              <button
                disabled={p.kind === "invoice" && !verifiedPayment}
                className="primary"
                onClick={() =>
                  task.run(async () => {
                    show(undefined);
                    const result = await preview(b, p);
                    accept(false);
                    show(result);
                  })
                }
              >
                Preview {title}
              </button>
              <button
                onClick={() => {
                  verifyPayment(false);
                  set(initial);
                  inspect(undefined);
                  lock(!!v);
                  show(v);
                }}
              >
                Revert edits
              </button>
            </div>
          )}
        </fieldset>
      </details>
      <Failure error={task.error} />
      {review && r && (
        <div className="card panel stack work-result" key={review.preview_hash}>
          {!locked && (
            <div className="note" role="status">
              {review.duplicate
                ? "Already saved · open the existing version"
                : review.previous_id
                  ? "Review changes to " +
                    review.title +
                    " before saving v" +
                    review.sequence +
                    ". Earlier versions stay available."
                  : "Preview · no records changed"}
            </div>
          )}
          {!locked && review.previous_id && !review.duplicate && (
            <>
              <Failure error={prior.error} />
              {prior.data && (
                <>
                  <a
                    className="sourceLink"
                    target="_blank"
                    rel="noreferrer"
                    href={url(kind, prior.data.id)}
                  >
                    Open previous version in another tab
                  </a>
                  <small>
                    {comparison(prior.data)} → {comparison(review)}
                  </small>
                  <label className="check">
                    <input
                      type="checkbox"
                      checked={accepted}
                      onChange={(e) => accept(e.target.checked)}
                    />
                    I reviewed the previous version and want to save these
                    changes
                  </label>
                </>
              )}
            </>
          )}
          {r.kind === "monthly" &&
          (review.inputs.kind === "forecast" ||
            review.inputs.kind === "budget") ? (
            <MonthlyReport r={r} plan={review.inputs} />
          ) : r.kind === "tracking" ? (
            <Tracking r={r} />
          ) : r.kind === "schedule" && review.inputs.kind === "cash" ? (
            <CashReport b={b} p={review.inputs} r={r} />
          ) : (
            <FoodReport
              v={review}
              superseded={
                locked &&
                lib.versions.some((x) => x.id === review.id && !x.current)
              }
            />
          )}
          {!locked && (
            <div className="actions">
              <button
                disabled={
                  task.busy ||
                  (!review.duplicate && !!review.previous_id && !accepted)
                }
                className="primary"
                onClick={save}
              >
                {review.duplicate
                  ? "Open existing version"
                  : kind === "budget"
                    ? "Publish budget"
                    : kind === "invoice"
                      ? "Confirm invoice"
                      : "Save " + title}
              </button>
            </div>
          )}
        </div>
      )}
    </>
  );
}

function comparison(v: Version) {
  const r = v.result;
  if (r.kind === "monthly") return money(r.annual.profit) + " annual profit";
  if (r.kind === "schedule") return money(r.low) + " low on " + r.low_day;
  if (r.kind === "dish" || r.kind === "sales")
    return money(r.contribution) + " contribution";
  if (r.kind === "tracking") return r.revisions.length + " closed months";
  if (v.inputs.kind === "invoice")
    return money(v.inputs.total) + " · " + v.inputs.status;
  if (v.inputs.kind === "ingredient")
    return money(v.inputs.cost) + " · " + v.inputs.effective;
  return v.title;
}
