import { useEffect, useMemo, useRef, useState } from "react";
import { Link, useBlocker, useNavigate } from "react-router-dom";
import {
  prefix,
  request,
  type Business,
  type Schema,
  ApiError,
} from "../../api/client";
import { categories } from "../../api/catalog.json";
import { Modal, money, shift } from "../../ui";
import {
  type Base,
  type Bill,
  type Version,
  type Form,
  type Preview,
  drivers,
  initial,
  scenario,
  resetForm,
  monthError,
} from "./form";
import { Result, SourceLabel, Sources, assumptions } from "./Results";

export const questions = {
  staff: "Can I afford more staff?",
  shift: "Should I add a shift?",
  price: "What if I change prices?",
  rent: "Can I afford this lease?",
  goal: "What sales do I need?",
};
export type Question = keyof typeof questions;

function Field({
  label,
  value,
  onChange,
  slider = false,
}: {
  label: string;
  value: string;
  onChange: (s: string) => void;
  slider?: boolean;
}) {
  return (
    <div>
      <label>
        {label}
        <input
          inputMode="decimal"
          value={value}
          maxLength={20}
          onChange={(e) => onChange(e.target.value)}
        />
      </label>
      {slider && (
        <input
          aria-label={label + " slider"}
          type="range"
          min="-100"
          max="100"
          step="1"
          disabled={
            !/^-?\d+(\.\d*)?$/.test(value) ||
            Number(value) < -100 ||
            Number(value) > 100
          }
          aria-valuetext={value + "%"}
          value={value || "0"}
          onChange={(e) => onChange(e.target.value)}
        />
      )}
    </div>
  );
}

function Cost({
  x,
  item,
  i,
  edit,
  rebasing,
}: {
  x: Schema["Component"];
  item: Bill;
  i: number;
  edit: (value: Partial<Bill>) => void;
  rebasing: boolean;
}) {
  const credit = x.cents.startsWith("-");
  return (
    <section
      className="bill stack"
      aria-label={"Cost " + (i + 1) + " · " + x.label}
    >
      <div>
        <div className="spread">
          <b>
            {i + 1}. {x.label}
          </b>
          <b>{money(x.cents)}</b>
        </div>
        <small>
          {x.key} {categories[x.category as keyof typeof categories]}{" "}
          {x.adjustment ? " · Adjustment" : ""}
        </small>
        {rebasing && (
          <small>
            {item.carried
              ? "Matched account · review carried assumptions"
              : "No settings carried · choose a treatment"}
          </small>
        )}
        <small>
          {x.suggestion &&
            "Suggested treatment · " + drivers[x.suggestion] + ". "}
          {x.reason}
        </small>
      </div>
      <label>
        Cost behavior · {x.label}
        <select
          value={item.driver}
          onChange={(e) => edit({ driver: e.target.value as Bill["driver"] })}
        >
          <option value="">Choose treatment</option>
          {Object.entries(drivers)
            .filter(([k]) => credit === (k === "retain" || k === "remove"))
            .map(([k, v]) => (
              <option key={k} value={k}>
                {v}
              </option>
            ))}
        </select>
      </label>
      {item.driver.startsWith("mixed") && (
        <Field
          label="Fixed portion ($)"
          value={item.part}
          onChange={(part) => edit({ part })}
        />
      )}
      {!credit && (
        <div className="duo">
          <Field
            label="Cost change (%)"
            value={item.multiplier}
            onChange={(multiplier) => edit({ multiplier })}
          />
          <Field
            label="Then add ($)"
            value={item.change}
            onChange={(change) => edit({ change })}
          />
        </div>
      )}
    </section>
  );
}

function usePreview(b: Business, base: Base, form: Form, inc: boolean) {
  const draft = useMemo(() => {
    try {
      return { body: scenario(base, form, inc) };
    } catch (e) {
      return { message: (e as Error).message };
    }
  }, [base, form, inc]);
  const [attempt, retry] = useState(0);
  const [response, set] = useState<{
    draft: typeof draft;
    attempt: number;
    value?: Preview;
    error?: Error;
  }>();
  useEffect(() => {
    if (!draft.body) return;
    const controller = new AbortController();
    const timer = setTimeout(() => {
      request<Preview>(prefix(b) + "/previews", {
        method: "POST",
        body: draft.body,
        signal: controller.signal,
      })
        .then((value) => {
          if (!controller.signal.aborted) set({ draft, attempt, value });
        })
        .catch((error) => {
          if (!controller.signal.aborted) set({ draft, attempt, error });
        });
    }, 320);
    return () => {
      clearTimeout(timer);
      controller.abort();
    };
  }, [draft, b, attempt]);
  const current =
    response?.draft === draft && response.attempt === attempt
      ? response
      : undefined;
  return {
    value: current?.value,
    error: current?.error,
    message: draft.message,
    retry: () => retry((x) => x + 1),
  };
}

function ReviewChange({
  old,
  base,
  preview,
}: {
  old: Version;
  base: Base;
  preview?: Preview;
}) {
  const before = old.preview;
  return (
    <section className="card panel stack">
      <h2>Review the correction</h2>
      <small>
        Original and corrected accounts are shown separately. Only unique,
        unchanged account identities carry settings. Check for missing lines or
        splits.
      </small>
      <div className="duo">
        {[before.baseline, base].map((x, i) => (
          <div key={x.revision}>
            <h3>{i ? "Corrected" : "Original"}</h3>
            <SourceLabel base={x} />
            <div>Sales {money(x.totals.amounts.net_sales)}</div>
            <div>Profit {money(x.totals.amounts.profit)}</div>
            <Sources base={x} preview={i ? preview : before} open />
          </div>
        ))}
      </div>
      <details>
        <summary>Original assumptions</summary>
        {assumptions(before).map(([k, v]) => (
          <div className="spread" key={k}>
            {k}
            <b>{v}</b>
          </div>
        ))}
      </details>
      <div>
        Planned profit {money(before.result.profit_cents)} →{" "}
        {money(preview?.result.profit_cents)}
        <br />
        Profit impact {money(before.result.profit_delta_cents, true)} →{" "}
        {money(preview?.result.profit_delta_cents, true)}
        <br />
        Required sales {money(before.result.required.sales_cents)} →{" "}
        {money(preview?.result.required.sales_cents)}
      </div>
    </section>
  );
}

export function Modeler({
  b,
  base,
  question,
  old,
}: {
  b: Business;
  base: Base;
  question: Question;
  old?: Version;
}) {
  const inc = question === "staff" || question === "shift";
  const rebase = !!old && old.baseline_id !== base.revision;
  const [form, set] = useState(() => initial(base, old?.preview));
  const [name, rename] = useState(old?.name ?? "");
  const [target, changeTarget] = useState(
    old?.target_month ?? shift(base.month, 1),
  );
  const [review, confirm] = useState<Preview>();
  const [dirty, mark] = useState(false);
  const [busy, saving] = useState(false);
  const [error, fail] = useState<Error>();
  const errorBox = useRef<HTMLDivElement>(null);
  const receipt = useRef<{ payload: string; key: string } | undefined>(
    undefined,
  );
  const done = useRef(false);
  const navigate = useNavigate();
  const blocker = useBlocker(() => dirty && !done.current);
  useEffect(() => {
    function leave(e: BeforeUnloadEvent) {
      if (dirty && !done.current) e.preventDefault();
    }
    function signOut(e: Event) {
      if (
        busy ||
        (dirty &&
          !window.confirm("Discard unsaved decision edits and sign out?"))
      )
        e.preventDefault();
    }
    window.addEventListener("before-sign-out", signOut);
    window.addEventListener("beforeunload", leave);
    return () => {
      window.removeEventListener("beforeunload", leave);
      window.removeEventListener("before-sign-out", signOut);
    };
  }, [dirty, busy]);
  useEffect(() => {
    if (error) errorBox.current?.focus();
  }, [error]);
  const {
    value: p,
    message,
    error: previewError,
    retry,
  } = usePreview(b, base, form, inc);
  function update(change: Partial<Form>) {
    set({ ...form, ...change });
    mark(true);
    fail(undefined);
  }
  function field(
    key: Exclude<keyof Form, "lines" | "confirmed">,
    label: string,
    slider = false,
  ) {
    return (
      <Field
        label={label}
        slider={slider}
        value={form[key]}
        onChange={(s) => update({ [key]: s })}
      />
    );
  }
  const calendarError = monthError(target, form.days);
  const canSave =
    p &&
    !busy &&
    name.trim() &&
    !calendarError &&
    (!(rebase || old?.retired) || review === p);
  async function save(revise: boolean) {
    if (!canSave || !p) return;
    const body: Schema["SavePlan"] = {
      inputs: p.inputs,
      preview_hash: p.preview_hash,
      target_month: target,
      name,
      rebase_from: revise && rebase ? old?.id : null,
      upgrade_from: revise && old?.retired ? old.engine : null,
    };
    const path =
      prefix(b) + "/plans" + (revise ? "/" + old!.plan_id + "/versions" : "");
    const payload = JSON.stringify([path, body]);
    if (receipt.current?.payload !== payload)
      receipt.current = { key: crypto.randomUUID(), payload };
    saving(true);
    fail(undefined);
    try {
      const v = await request<Version>(path, {
        method: "POST",
        key: receipt.current.key,
        body,
        version: revise ? old?.sequence : undefined,
      });
      done.current = true;
      navigate("/decisions?plan=" + v.plan_id + "&version=" + v.id, {
        replace: true,
      });
    } catch (e) {
      fail(e as Error);
    } finally {
      saving(false);
    }
  }
  return (
    <>
      <fieldset disabled={busy} className="stack">
        {old?.retired && (
          <div className="note">
            Review the change from {old.engine}
            {p && " to " + p.engine_version}. The saved version still shows{" "}
            {money(old.preview.result.profit_cents)} in planned profit and{" "}
            {money(old.preview.result.required.sales_cents)} in required sales.
            Saving creates a new version.
          </div>
        )}
        <div className="spread">
          <div>
            <h1>
              {rebase
                ? "Update baseline"
                : old
                  ? "Edit decision"
                  : questions[question]}
            </h1>
            <SourceLabel base={base} />
          </div>
          <div className="actions">
            <Link
              className="link"
              to={old ? "/decisions?plan=" + old.plan_id : "/decisions"}
            >
              Cancel
            </Link>
            <button
              onClick={() => {
                set(resetForm(base, form.rate, rebase));
                mark(true);
                fail(undefined);
              }}
            >
              Reset to baseline
            </button>
          </div>
        </div>
        {rebase && (
          <ReviewChange
            old={old}
            base={base}
            preview={calendarError ? undefined : p}
          />
        )}
        <div className="workspace">
          <div className="stack">
            <section className="card panel stack">
              <div className="duo">
                <label>
                  Decision name
                  <input
                    maxLength={160}
                    placeholder="Expected case"
                    value={name}
                    onChange={(e) => {
                      rename(e.target.value);
                      mark(true);
                    }}
                  />
                </label>
                <label>
                  Target month
                  <input
                    type="month"
                    value={target}
                    onChange={(e) => {
                      changeTarget(e.target.value);
                      confirm(undefined);
                      fail(undefined);
                      mark(true);
                    }}
                  />
                </label>
              </div>
              {inc ? (
                <>
                  <h2>What would this add each month?</h2>
                  <small>
                    Include wages, employer taxes and benefits. Count only
                    genuinely new orders.
                  </small>
                  <div className="duo">
                    {field("cost", "Loaded monthly cost ($)")}
                    {field("sales", "New monthly sales ($)")}
                  </div>
                  {field("rate", "Share of new sales kept (%)")}
                  <small>
                    After ingredients, fees and other costs per order, how much
                    of each dollar stays? If 40¢ goes to these costs, enter 60.
                    Leave the new payroll out of this rate.
                  </small>
                  {field(
                    "lost",
                    "Lost contribution from displaced sales ($, optional)",
                  )}
                  <small>
                    Enter the profit you give up when an existing shift loses
                    orders. Blank assumes no displacement.
                  </small>
                </>
              ) : (
                <>
                  <h2>
                    {question === "goal"
                      ? "Set a profit goal"
                      : "Plan the whole month"}
                  </h2>
                  <small>
                    Keep the same mix of products. Enter the change in orders
                    you expect separately from net price. Sliders cover −100% to
                    +100%. Type larger increases directly.
                  </small>
                  <div className="duo">
                    {field("price", "Net price change (%)", true)}
                    {field("volume", "Volume change (%)", true)}
                  </div>
                  <div className="duo">
                    {field("added", "New fixed costs ($)")}
                    {field("goal", "Target operating profit ($)")}
                  </div>
                  <small>
                    Include fully loaded new payroll here. Change an existing
                    bill below.
                  </small>
                </>
              )}
              <h3>Daily targets · optional</h3>
              <div className="duo">
                {field("days", "Open days")}
                {field("check", "Planned net check ($)")}
              </div>
              <small>
                Use the check after price changes.{" "}
                {inc ? "Enter days for the extra work." : ""}
              </small>
              <details>
                <summary>Capacity &amp; staffing limits</summary>
                <small>
                  Checks per day{inc ? " above current business" : ""}. Beyond
                  these limits, review staffing before relying on the target.
                </small>
                <div className="duo">
                  {field("capacity", "Daily capacity")}
                  {field("threshold", "Before more staff")}
                </div>
              </details>
            </section>
            {!inc && (
              <section className="card panel stack">
                <h2>Which bills change with sales?</h2>
                <small>
                  {question === "rent"
                    ? "Find your occupancy bill and enter the change in rent. "
                    : ""}
                  Fixed stays level. Volume follows orders. Sales follows both
                  orders and net price. For a mixed bill, split off the fixed
                  dollars first. Use each change once.
                </small>
                {form.lines.map((item, i) => (
                  <Cost
                    key={item.ref}
                    x={base.costs[i]}
                    i={i}
                    item={item}
                    rebasing={rebase}
                    edit={(patch) =>
                      update({
                        confirmed: false,
                        lines: form.lines.map((line, j) =>
                          i === j ? { ...line, ...patch } : line,
                        ),
                      })
                    }
                  />
                ))}
                <label className="check">
                  <input
                    type="checkbox"
                    checked={form.confirmed}
                    onChange={(e) => update({ confirmed: e.target.checked })}
                  />
                  I confirm how all costs behave within this range.
                </label>
              </section>
            )}
          </div>
          <div className="stack summary-pane">
            {p && !(calendarError && target) ? (
              <Result preview={p} />
            ) : (
              <section className="card panel stack">
                <h2>Monthly profit impact</h2>
                <small>
                  Published profit {money(base.totals.amounts.profit)}
                </small>
                {previewError ? (
                  <>
                    <div role="alert">{previewError.message}</div>
                    {previewError instanceof ApiError &&
                      previewError.code === 409 && (
                        <a
                          className="link"
                          target="_blank"
                          rel="noreferrer"
                          href={
                            old
                              ? "/decisions?plan=" + old.plan_id
                              : "/decisions"
                          }
                        >
                          Review latest in a new tab
                        </a>
                      )}
                    <button onClick={retry}>Retry preview</button>
                  </>
                ) : (
                  <div>
                    {message ??
                      (target ? calendarError : undefined) ??
                      "Calculating…"}
                  </div>
                )}
                <Sources base={base} />
              </section>
            )}
            <div className="card panel stack save-panel">
              {(rebase || old?.retired) && (
                <label className="check">
                  <input
                    type="checkbox"
                    disabled={!p || !!calendarError}
                    checked={!!p && review === p}
                    onChange={(e) => confirm(e.target.checked ? p : undefined)}
                  />
                  I reviewed the {old?.retired ? "engine upgrade and " : ""}
                  baseline, cost treatments and new results.
                </label>
              )}
              {calendarError && <div role="alert">{calendarError}</div>}
              {!name.trim() && (
                <small>Give your decision a name to save it.</small>
              )}
              {error && (
                <div tabIndex={-1} role="alert" ref={errorBox}>
                  <b>{error.message}</b>
                  {error instanceof ApiError &&
                  [409, 412].includes(error.code) ? (
                    <div>
                      Open the latest record in a separate tab to check changes.
                      Your edits remain here.
                      <a
                        target="_blank"
                        rel="noreferrer"
                        className="link"
                        href={
                          old ? "/decisions?plan=" + old.plan_id : "/decisions"
                        }
                      >
                        Review latest
                      </a>
                    </div>
                  ) : (
                    <small>
                      Retry without editing to recover an interrupted save.
                    </small>
                  )}
                </div>
              )}
              <div className="actions">
                <button
                  className="primary"
                  disabled={!canSave}
                  onClick={() => save(!!old)}
                >
                  {busy
                    ? "Saving…"
                    : old
                      ? "Save new version"
                      : "Save decision"}
                </button>
                {old && !rebase && !old.retired && (
                  <button disabled={!canSave} onClick={() => save(false)}>
                    Save as alternative
                  </button>
                )}
              </div>
            </div>
          </div>
        </div>
      </fieldset>
      {blocker.state === "blocked" && (
        <Modal title="Leave this decision?" close={() => blocker.reset()}>
          <p>Your unsaved edits will be lost.</p>
          <div className="actions">
            <button onClick={() => blocker.reset()}>Keep editing</button>
            <button disabled={busy} onClick={() => blocker.proceed()}>
              Discard edits
            </button>
          </div>
        </Modal>
      )}
    </>
  );
}
