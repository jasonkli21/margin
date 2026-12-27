import { useEditGuard } from "./useEditGuard";
import { useEffect, useRef, useState } from "react";
import { useParams, useNavigate, useLocation } from "react-router-dom";
import { useQuery } from "@tanstack/react-query";
import { Plus, Trash2 } from "lucide-react";
import {
  cache,
  prefix,
  request,
  type Inputs,
  type Business,
  type Schema,
  type Line,
} from "../api/client";
import { Basis, Failure, Loading, month, money, useTask } from "../ui";
import { Category, cents, dollars } from "./Settings";
import { coverage, categories } from "../api/catalog.json";

type Draft = Schema["Draft"];
function formOf(d: Draft) {
  const lines = d.inputs.lines.map((x) => ({
    ...x,
    source: dollars(x.source),
  }));
  return {
    ...d.inputs,
    lines,
    sales_control: dollars(d.inputs.sales_control),
    net_control: dollars(d.inputs.net_control),
  };
}
type Form = ReturnType<typeof formOf>;
function serialize(form: Form): Inputs {
  return {
    ...form,
    sales_control: cents(form.sales_control, true),
    net_control: cents(form.net_control, true),
    lines: form.lines.map((x) => ({ ...x, source: cents(x.source) })),
    coverage: Object.fromEntries(
      Object.entries(form.coverage || {}).filter(
        ([k]) => !form.lines.some((x) => x.included && x.category === k),
      ),
    ),
  };
}

export function Editor({ b }: { b: Business }) {
  const { id } = useParams();
  const path = prefix(b) + "/drafts/" + id;
  const q = useQuery({
    queryKey: [b.id, "draft", id],
    queryFn: () => request<Draft>(path),
    gcTime: 0,
    refetchOnReconnect: false,
  });
  if (q.error) return <Failure error={q.error} retry={q.refetch} />;
  if (!q.data) return <Loading />;
  return <Edit key={id} initial={q.data} path={path} />;
}
function Edit({ initial, path }: { initial: Draft; path: string }) {
  const [draft, setDraft] = useState(initial);
  const [form, set] = useState(() => formOf(initial));
  const [preview, update] = useState<Draft | null>(initial);
  const [error, fail] = useState<unknown>();
  const [dirty, mark] = useState(false);
  const [saveMappings, remember] = useState(false);
  const [key, reset] = useState(crypto.randomUUID());
  const [notice, notify] = useState(
    useLocation().state?.repeated
      ? "Already uploaded. Your existing draft is unchanged."
      : "",
  );
  const newAccount = useRef<number | null>(null);
  const [page, go] = useState(0);
  const task = useTask();
  const navigate = useNavigate();
  const { done, dialog } = useEditGuard(dirty, task.busy);
  const result = preview?.review;
  const { imported, version } = draft;
  function change(p: Partial<Form>) {
    const next = { ...form, attested: false, ...p };
    if (p.lines) {
      next.coverage = { ...next.coverage };
      for (const row of p.lines) {
        if (row.included && row.category) delete next.coverage[row.category];
      }
    }
    set(next);
    mark(true);
    fail(undefined);
    notify("");
    update(null);
    reset(crypto.randomUUID());
  }
  function edit(i: number, patch: Partial<Line>) {
    change({
      lines: form.lines.map((x, j) =>
        i === j
          ? {
              ...x,
              reviewed: false,
              ...patch,
              source: patch.source ?? x.source,
            }
          : x,
      ),
    });
  }
  useEffect(() => {
    if (!dirty) return;
    const controller = new AbortController();
    const id = setTimeout(async () => {
      try {
        const data = await request<Draft>(path + "?preview=true", {
          method: "PATCH",
          version,
          body: serialize(form),
          signal: controller.signal,
        });
        if (!controller.signal.aborted) {
          update(data);
          fail(undefined);
        }
      } catch (e) {
        if (!controller.signal.aborted) fail(e);
      }
    }, 300);
    return () => {
      clearTimeout(id);
      controller.abort();
    };
  }, [dirty, form, version, path]);
  async function save(renew = false) {
    if (!dirty && !renew) return draft;
    const saved = await request<Draft>(path, {
      method: "PATCH",
      body: dirty ? serialize(form) : draft.inputs,
      version,
    });
    setDraft(saved);
    set(formOf(saved));
    mark(false);
    update(saved);
    notify("Draft saved");
    fail(undefined);
    return saved;
  }
  function finish(url: string) {
    done.current = true;
    cache.removeQueries({ queryKey: [path.split("/")[2], "periods"] });
    navigate(url, { replace: true });
  }
  function publish() {
    void task.run(async () => {
      const saved = await save();
      const response = await request<Schema["Published"]>(path + "/publish", {
        method: "POST",
        version: saved.version,
        key,
        body: { base: saved.base ?? null, save_mappings: saveMappings },
      });
      finish("/?revision=" + response.id);
    });
  }
  const start = page * 40;
  function jump(i: number) {
    go(Math.floor(i / 40));
    requestAnimationFrame(() => document.getElementById("row" + i)?.focus());
  }
  return (
    <fieldset disabled={task.busy} className="stack">
      {dialog}
      <div className="heading">
        <div>
          <h1>{month(draft.month)}</h1>
          <small>
            {draft.base ? "Correction draft" : "Draft"} ·{" "}
            {imported ? "CSV import" : "Self-reported"} · USD
          </small>
          {draft.expires_at && (
            <small>
              Draft expires {new Date(draft.expires_at).toLocaleDateString()}.
              Save to keep for 30 days.
            </small>
          )}
        </div>
        <div className="actions">
          <span role="status">
            {notice || (dirty ? "Unsaved changes" : "")}
          </span>
          <button
            onClick={() =>
              task.run(async () => {
                await save(true);
              })
            }
          >
            Save draft
          </button>
        </div>
      </div>
      <div className="card panel stack">
        <div className="fields">
          <Basis value={form.basis} onChange={(basis) => change({ basis })} />
          {imported && (
            <label>
              CSV signs
              <select
                value={form.convention}
                onChange={(e) =>
                  change({
                    convention: e.target.value as Inputs["convention"],
                    lines: form.lines.map((x) => ({ ...x, reviewed: false })),
                  })
                }
              >
                <option value="magnitudes">Expenses positive</option>
                <option value="signed">Expenses negative</option>
              </select>
            </label>
          )}
          <label className="check">
            <input
              type="checkbox"
              checked={!!form.net_payouts}
              onChange={(e) => change({ net_payouts: e.target.checked })}
            />
            Net payouts only
          </label>
        </div>
        <div className="spread">
          <h2>Accounts</h2>
          <small>
            {form.lines.length > 40
              ? start +
                1 +
                "–" +
                Math.min(start + 40, form.lines.length) +
                " of "
              : ""}
            {form.lines.length} rows
          </small>
        </div>
        <small>
          {imported
            ? "Review each mapping. Original labels and amounts stay fixed. Enter adjustments separately using positive expenses and negative credits."
            : "Enter ordinary sales and expenses as positive amounts. Use negatives for reversals."}{" "}
          Use aggregate accounts only. Leave out payroll details and personal
          data.
        </small>
        {form.lines.some((x) => x.mapping_id) && (
          <button
            className="link plain"
            disabled={!result}
            onClick={() =>
              change({
                lines: form.lines.map((x, i) =>
                  x.mapping_id && !result?.flags[i]?.length
                    ? { ...x, reviewed: true }
                    : x,
                ),
              })
            }
          >
            Confirm exact prior matches
          </button>
        )}
        {form.lines.slice(start, start + 40).map((x, index) => {
          const i = start + index;
          const csv = x.origin === "csv";
          return (
            <div
              className="entry"
              role="group"
              aria-label={"Account row " + (i + 1)}
              tabIndex={-1}
              id={"row" + i}
              key={i}
            >
              <div className="rowhead">
                <b>
                  {i + 1} · {csv ? "CSV row " + x.row : x.origin}
                </b>
                {x.mapping_id && <small>Prior mapping</small>}
                {result?.flags[i]?.map((f) => (
                  <span key={f} className="flag">
                    {f}
                  </span>
                ))}
                <label className="check ml-auto">
                  <input
                    type="checkbox"
                    checked={x.included}
                    onChange={(e) => edit(i, { included: e.target.checked })}
                  />
                  Include
                </label>
                {!csv && (
                  <button
                    className="plain"
                    aria-label={"Remove row " + (i + 1)}
                    onClick={() => {
                      if (
                        start > 0 &&
                        index === 0 &&
                        start === form.lines.length - 1
                      )
                        go(page - 1);
                      change({ lines: form.lines.filter((_, j) => i !== j) });
                    }}
                  >
                    <Trash2 size={15} />
                  </button>
                )}
              </div>
              {csv && (
                <small>
                  {x.label} ·{" "}
                  {form.convention === "magnitudes"
                    ? "Positive expenses"
                    : "Negative expenses"}
                  {x.source_key && x.source_key !== x.key
                    ? " · Source key " + x.source_key
                    : ""}
                </small>
              )}
              <div className="fields">
                <label>
                  Account
                  <input
                    maxLength={160}
                    readOnly={csv}
                    ref={(input) => {
                      if (input && newAccount.current === i) {
                        newAccount.current = null;
                        input.focus();
                      }
                    }}
                    placeholder="Account name"
                    value={x.label}
                    onChange={(e) => edit(i, { label: e.target.value })}
                  />
                </label>
                <label>
                  Key
                  <input
                    maxLength={64}
                    value={x.key || ""}
                    placeholder="Optional"
                    onChange={(e) => edit(i, { key: e.target.value })}
                  />
                </label>
                <label>
                  {csv ? "Source ($)" : "Amount ($)"}
                  <input
                    className="text-right"
                    readOnly={csv}
                    inputMode="decimal"
                    value={x.source}
                    onChange={(e) => edit(i, { source: e.target.value })}
                  />
                </label>
                <label>
                  Category
                  <Category
                    value={x.category}
                    change={(v) =>
                      edit(i, { category: v, reclassified: false })
                    }
                  />
                </label>
                <div>
                  <small>Normalized</small>
                  <b>{money(result?.normalized[i])}</b>
                </div>
              </div>
              <div className="actions">
                {(!x.included || x.origin === "adjustment") && (
                  <label>
                    Reason
                    <input
                      maxLength={160}
                      value={x.reason || ""}
                      onChange={(e) => edit(i, { reason: e.target.value })}
                    />
                  </label>
                )}
                {x.included && (
                  <>
                    <label className="check">
                      <input
                        type="checkbox"
                        checked={!!x.subtotal}
                        onChange={(e) =>
                          edit(i, { subtotal: e.target.checked })
                        }
                      />
                      Subtotal
                    </label>
                    {["labor", "employer", "owner"].includes(
                      x.category || "",
                    ) && (
                      <label className="check">
                        <input
                          type="checkbox"
                          checked={!!x.reclassified}
                          onChange={(e) =>
                            edit(i, { reclassified: e.target.checked })
                          }
                        />
                        Moved from COGS
                      </label>
                    )}
                    {(!!result?.flags[i]?.length || x.reviewed) && (
                      <label className="check">
                        <input
                          type="checkbox"
                          checked={!!x.reviewed}
                          onChange={(e) =>
                            edit(i, { reviewed: e.target.checked })
                          }
                        />
                        Reviewed
                      </label>
                    )}
                  </>
                )}
              </div>
            </div>
          );
        })}
        <div className="actions">
          {page > 0 && (
            <button onClick={() => go(page - 1)}>Previous rows</button>
          )}
          {form.lines.length > start + 40 && (
            <button onClick={() => go(page + 1)}>Next rows</button>
          )}
          <button
            disabled={form.lines.length >= 2200}
            onClick={() => {
              go(Math.floor(form.lines.length / 40));
              newAccount.current = form.lines.length;
              change({
                lines: [
                  ...form.lines,
                  {
                    label: "",
                    source: "",
                    included: true,
                    origin: imported ? "adjustment" : "manual",
                  },
                ],
              });
            }}
          >
            <Plus size={16} />
            {imported ? "Add adjustment" : "Add line"}
          </button>
        </div>
      </div>
      <section className="card panel stack">
        <h2>Coverage</h2>
        <small>
          Confirm each missing group. Don’t count costs twice if payroll or
          another line already includes them.
        </small>
        <div className="coverage">
          {Object.entries(coverage).map(([k, name]) => (
            <label key={k}>
              {name}
              {form.lines.some((x) => x.included && x.category === k) ? (
                <span className="up pill">Included</span>
              ) : (
                <select
                  value={form.coverage?.[k] || ""}
                  onChange={(e) => {
                    const values = { ...form.coverage };
                    if (!e.target.value) delete values[k];
                    else values[k] = e.target.value as "zero" | "elsewhere";
                    change({ coverage: values });
                  }}
                >
                  <option value="">Confirm…</option>
                  <option value="zero">Zero</option>
                  <option value="elsewhere">Included elsewhere</option>
                </select>
              )}
            </label>
          ))}
        </div>
      </section>
      <section className="card panel stack">
        <h2>Source checks</h2>
        <small>
          {imported
            ? "Both totals must match your source exactly before adjustments."
            : "Optional controls. Manual statements stay self-reported."}{" "}
          Gap = source rows less your control.
        </small>
        {(["sales_control", "net_control"] as const).map((field, i) => {
          const k = i ? "net" : "net_sales";
          return (
            <div key={field} className="fields">
              <label>
                {i ? "Bottom line" : "Net sales"} control ($)
                <input
                  inputMode="decimal"
                  value={form[field]}
                  onChange={(e) => change({ [field]: e.target.value })}
                />
              </label>
              <div>
                <small>Source rows</small>
                {money(result?.source.amounts[k])}
              </div>
              <div>
                <small>Gap</small>
                {money(result?.gaps[k], true)}
              </div>
              <div>
                <small>After adjustments</small>
                {money(result?.totals.amounts[k])}
              </div>
            </div>
          );
        })}
        {form.lines.map(
          (x, i) =>
            x.included &&
            x.origin === "adjustment" && (
              <div className="spread" key={i}>
                Adjustment · {x.label} ({x.category && categories[x.category]}){" "}
                <b>
                  Net result impact{" "}
                  {money(result?.adjustment_impacts?.[i], true)}
                </b>
              </div>
            ),
        )}
        <div className="spread">
          <h2>Operating profit</h2>
          <h2>{money(result?.totals.amounts.profit)}</h2>
        </div>
        {preview?.delta && (
          <div className="note">
            Change from published profit {money(preview.delta.delta, true)}
            <div>
              Net result change {money(preview.delta.changes.net, true)}
            </div>
            {preview.delta.effects
              .filter((e) => e.impact !== "0")
              .map((e) => (
                <div key={e.category}>
                  {categories[e.category as keyof typeof categories]}{" "}
                  {money(e.impact, true)}
                </div>
              ))}
          </div>
        )}
        {result?.warnings.map((w) => (
          <small key={w}>{w}</small>
        ))}
        {imported && (
          <label className="check">
            <input
              type="checkbox"
              checked={saveMappings}
              onChange={(e) => {
                remember(e.target.checked);
                reset(crypto.randomUUID());
              }}
            />
            Save confirmed account mappings for future imports
          </label>
        )}
        <label className="check">
          <input
            type="checkbox"
            checked={!!form.attested}
            onChange={(e) => change({ attested: e.target.checked })}
          />
          I reviewed all included amounts, signs and exclusions. Omitted items
          are zero or covered elsewhere.
        </label>
        <Failure error={task.error || error} />
        <div aria-live="polite">
          {result && result.errors.length > 12 && (
            <small>
              Showing 12 of {result.errors.length} issues. Resolve these to see
              more.
            </small>
          )}
          {result?.errors.slice(0, 12).map((msg) => {
            const row = msg.match(/^Row (\d+)/);
            return row ? (
              <button
                className="plain link"
                key={msg}
                onClick={() => jump(Number(row[1]) - 1)}
              >
                {msg}
              </button>
            ) : (
              <small key={msg}>{msg}</small>
            );
          })}
        </div>
        <div className="spread">
          <button
            className="danger plain"
            onClick={() => {
              if (
                confirm(
                  "Discard this draft and all its edits? Published statements stay unchanged.",
                )
              )
                void task.run(async () => {
                  await request(path, { method: "DELETE", version });
                  finish("/statements");
                });
            }}
          >
            Discard draft
          </button>
          <button
            className="primary"
            disabled={!result || !!result.errors.length}
            onClick={publish}
          >
            {draft.base ? "Publish correction" : "Publish statement"}
          </button>
        </div>
      </section>
    </fieldset>
  );
}
