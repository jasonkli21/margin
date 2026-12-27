import { useEditGuard } from "./useEditGuard";
import { Account } from "./Portability";
import { useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { useForm } from "react-hook-form";
import { Plus, Trash2 } from "lucide-react";
import {
  changed,
  prefix,
  request,
  type Business,
  type Schema,
  type Line,
} from "../api/client";
import { categories } from "../api/catalog.json";
import { Basis, Failure, Loading, useTask } from "../ui";

export function Setup({
  b,
  mark,
}: {
  b?: Business;
  mark?: (dirty: boolean) => void;
}) {
  const [version, setVersion] = useState(b?.version);
  const [basis, set] = useState<Business["basis"]>(b?.basis ?? "unknown");
  const {
    register,
    handleSubmit,
    formState: { errors },
  } = useForm<{ name: string; zone: string }>({
    defaultValues: {
      name: b?.name,
      zone: b?.zone || Intl.DateTimeFormat().resolvedOptions().timeZone,
    },
  });
  const task = useTask();
  const [key, reset] = useState(crypto.randomUUID());
  const [saved, notice] = useState(false);
  return (
    <section className={"card panel " + (b ? "" : "setup")}>
      <h2>{b ? "Restaurant details" : "Set up your restaurant"}</h2>
      <p>
        {b
          ? "Changes apply to future reports. Published history stays unchanged."
          : "Use the basis on your monthly profit and loss statement. Choose unknown if you’re unsure."}
      </p>
      <form
        className="stack"
        onChange={() => {
          mark?.(true);
          reset(crypto.randomUUID());
          notice(false);
        }}
        onSubmit={handleSubmit((data) =>
          task.run(async () => {
            const result = await request<Business | Schema["Settings"]>(
              b ? prefix(b) + "/settings" : "/businesses",
              {
                body: { ...data, basis },
                method: b ? "PATCH" : "POST",
                key,
                version,
              },
            );
            if ("business" in result) setVersion(result.business.version);
            mark?.(false);
            await changed();
            notice(true);
          }),
        )}
      >
        <fieldset className="stack" disabled={task.busy}>
          <label>
            Restaurant name
            <input
              autoComplete="organization"
              {...register("name", {
                validate: (v) =>
                  v.trim().length > 0 && Array.from(v.trim()).length <= 160,
              })}
            />
          </label>
          {errors.name && (
            <div role="alert">Enter a name up to 160 characters.</div>
          )}
          <div className="fields">
            <label>
              Time zone
              <select {...register("zone")}>
                {Array.from(
                  new Set([
                    b?.zone || Intl.DateTimeFormat().resolvedOptions().timeZone,
                    "UTC",
                    ...Intl.supportedValuesOf("timeZone"),
                  ]),
                ).map((zone) => (
                  <option key={zone}>{zone}</option>
                ))}
              </select>
            </label>
            <Basis value={basis} onChange={set} />
          </div>
          <Failure error={task.error} />
          <div className="actions">
            <button className="primary" disabled={task.busy}>
              {b ? "Save details" : "Create restaurant"}
            </button>
            {saved && <span role="status">Saved</span>}
          </div>
        </fieldset>
      </form>
    </section>
  );
}
export function Settings({ b }: { b: Business }) {
  const [detailsDirty, markDetails] = useState(false);
  const [rulesDirty, markRules] = useState(false);
  const { dialog } = useEditGuard(detailsDirty || rulesDirty, false);
  const rules = useQuery({
    queryKey: [b.id, "rules"],
    queryFn: () => request<Schema["Rules"]>(prefix(b) + "/recurring-rules"),
  });
  const settings = useQuery({
    queryKey: [b.id, "settings"],
    queryFn: () => request<Schema["Settings"]>(prefix(b) + "/settings"),
  });
  if ((rules.error && !rules.data) || (settings.error && !settings.data))
    return (
      <Failure
        error={rules.error || settings.error}
        retry={() => location.reload()}
      />
    );
  if (!rules.data || !settings.data) return <Loading />;
  return (
    <>
      {dialog}
      <h1 className="mb-6">Settings</h1>
      <Failure error={rules.error || settings.error} />
      <div className="stack">
        <Setup b={settings.data.business} mark={markDetails} />
        <Rules b={b} rules={rules.data} mark={markRules} />
        <section className="card panel">
          <h2>Saved mappings</h2>
          <p>
            Confirm account keys at publication to reuse them on future imports.
          </p>
          {settings.data.mappings.map((x) => (
            <div key={x.id} className="spread source">
              <span>
                {x.key} · {x.label}
              </span>
              <b>
                {categories[x.category]} · {x.convention} · v{x.version}
              </b>
            </div>
          ))}
        </section>
        <Account b={settings.data.business} />
      </div>
    </>
  );
}
export function Category({
  value,
  change,
}: {
  value: Line["category"];
  change: (s: Line["category"]) => void;
}) {
  return (
    <select
      aria-label="Category"
      value={value || ""}
      onChange={(e) => change((e.target.value as Line["category"]) || null)}
    >
      <option value="">Choose category</option>
      {Object.entries(categories).map(([k, v]) => (
        <option key={k} value={k}>
          {v}
        </option>
      ))}
    </select>
  );
}
export function dollars(cents?: string | null) {
  if (!cents) return "";
  const raw = cents.replace(/^-/, "").padStart(3, "0");
  return (
    (cents.startsWith("-") ? "-" : "") + raw.slice(0, -2) + "." + raw.slice(-2)
  );
}
export function cents(text: string, control = false) {
  if (!text.trim()) return null;
  if (
    !/^-?\d{1,17}(\.\d{0,2})?$/.test(text) ||
    (!control && text.replace("-", "").split(".")[0].length > 13)
  )
    throw Error(
      "Enter USD amounts with up to two decimal places, without separators.",
    );
  const [whole, part = ""] = text.split(".");
  return String(BigInt(whole + part.padEnd(2, "0")));
}
function Rules({
  rules,
  b,
  mark,
}: {
  rules: Schema["Rules"];
  b: Business;
  mark: (dirty: boolean) => void;
}) {
  const [version, setVersion] = useState(rules.version);
  const [rows, update] = useState(
    rules.items.map((x) => ({ ...x, cents: dollars(x.cents) })),
  );
  const task = useTask();
  function set(next: typeof rows) {
    mark(true);
    update(next);
  }
  return (
    <fieldset disabled={task.busy} className="card panel stack">
      <h2>Recurring suggestions</h2>
      <small>
        Editing version {version}. Applied once to new manual drafts during the
        selected months. Review before publishing.
      </small>
      {rows.map((x, i) => {
        function edit(p: Partial<typeof x>) {
          set(rows.map((r, j) => (j === i ? { ...x, ...p } : r)));
        }
        return (
          <div className="fields" key={x.id}>
            <label>
              Label
              <input
                value={x.label}
                onChange={(e) => edit({ label: e.target.value })}
              />
            </label>
            <label>
              Account key
              <input
                value={x.key}
                onChange={(e) => edit({ key: e.target.value })}
              />
            </label>
            <label>
              Category
              <Category
                value={x.category}
                change={(v) => edit({ category: v || "other" })}
              />
            </label>
            <label>
              Amount ($)
              <input
                value={x.cents}
                onChange={(e) => edit({ cents: e.target.value })}
              />
            </label>
            <label>
              Starts
              <input
                type="month"
                value={x.starts}
                onChange={(e) => edit({ starts: e.target.value })}
              />
            </label>
            <label>
              Ends
              <input
                type="month"
                value={x.ends || ""}
                onChange={(e) => edit({ ends: e.target.value || null })}
              />
            </label>
            <button
              className="plain"
              aria-label="Remove rule"
              onClick={() => set(rows.filter((r) => r !== x))}
            >
              <Trash2 size={16} />
            </button>
          </div>
        );
      })}
      <Failure error={task.error} />
      <div className="actions">
        <button
          onClick={() =>
            set([
              ...rows,
              {
                id: crypto.randomUUID(),
                key: "",
                label: "",
                category: "occupancy",
                cents: "",
                starts: "",
                ends: null,
              },
            ])
          }
        >
          <Plus size={15} />
          Add rule
        </button>
        <button
          disabled={task.busy}
          onClick={() =>
            task.run(async () => {
              const saved = await request<Schema["Rules"]>(
                prefix(b) + "/recurring-rules",
                {
                  method: "PUT",
                  version,
                  body: {
                    version,
                    items: rows.map((r) => ({ ...r, cents: cents(r.cents) })),
                  },
                },
              );
              setVersion(saved.version);
              mark(false);
              update(
                saved.items.map((x) => ({ ...x, cents: dollars(x.cents) })),
              );
              await changed();
            })
          }
        >
          Save rules
        </button>
      </div>
    </fieldset>
  );
}
