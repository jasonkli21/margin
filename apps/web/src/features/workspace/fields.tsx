import type { ReactNode } from "react";
import { request, prefix, type Business, type Schema } from "../../api/client";
import { cents, dollars } from "../Settings";

export type Work = Schema["Work"];
export type Library = Schema["Library"];
export type Version = Schema["WorkPreview"];
export type FormProps<T> = {
  p: T;
  set: (value: T) => void;
  lib: Library;
  b: Business;
};
export const names = {
  forecast: "Monthly",
  budget: "Budget",
  tracking: "Compare",
  cash: "Cash",
  ingredient: "Ingredients",
  recipe: "Recipes",
  mix: "Sales mix",
  invoice: "Invoices",
};
export type Kind = keyof typeof names;
export const groups = {
  sales: "Net sales",
  cogs: "Cost of goods",
  labor: "Loaded labor",
  occupancy: "Occupancy",
  other: "Other operations",
  depreciation: "Depreciation",
};
export const units = {
  kg: "kg",
  g: "g",
  oz: "oz",
  lb: "lb",
  ml: "ml",
  l: "L",
  each: "each",
};
const monetary = new Set([
  "amount",
  "opening",
  "reserve",
  "cost",
  "price",
  "packaging",
  "refunds",
  "discounts",
  "net",
  "tax",
  "freight",
  "fees",
  "credits",
  "total",
  "unit_price",
]);
// Keep partial dollar strings editable. Convert only at the transport boundary.
export function convert<T extends Work>(p: T, toWire = false): T {
  return JSON.parse(
    JSON.stringify(p, (key, v) => {
      if (key === "fixed")
        return Object.fromEntries(
          Object.entries(v as Record<string, string>)
            .filter(([, s]) => s !== "")
            .map(([k, s]) => [k, toWire ? cents(s) : dollars(s)]),
        );
      if (
        (key === "amount" && p.kind === "recipe") ||
        !monetary.has(key) ||
        typeof v !== "string"
      )
        return v;
      return toWire ? cents(v) : dollars(v);
    }),
  );
}
export function read(b: Business, id: string) {
  return request<Version>(prefix(b) + "/workspace/" + id);
}
export function preview(b: Business, p: Work) {
  return request<Version>(prefix(b) + "/workspace/previews", {
    method: "POST",
    body: convert(p, true),
  });
}
export function confirmVersion(b: Business, v: Version, key: string) {
  const { inputs, preview_hash, previous_id } = v;
  return request<Version>(prefix(b) + "/workspace", {
    method: "POST",
    body: { inputs, preview_hash, previous_id },
    version: v.sequence - 1,
    key,
  });
}
export function Field({
  label,
  value,
  on,
  type = "text",
  list,
}: {
  label: string;
  value?: string | number | null;
  on: (v: string) => void;
  type?: string;
  list?: string;
}) {
  const numeric = type === "decimal" || type === "money";
  return (
    <label>
      {label}
      {type === "money" ? " ($)" : ""}
      <input
        value={value ?? ""}
        type={numeric ? "text" : type}
        inputMode={numeric ? "decimal" : undefined}
        list={list}
        onChange={(e) => on(e.target.value)}
      />
    </label>
  );
}
export function Pick<T extends string>({
  label,
  value,
  on,
  options,
}: {
  label: string;
  value?: T | null;
  on: (v: T) => void;
  options: Record<string, string>;
}) {
  return (
    <label>
      {label}
      <select value={value ?? ""} onChange={(e) => on(e.target.value as T)}>
        {Object.entries(options).map(([k, v]) => (
          <option key={k} value={k}>
            {v}
          </option>
        ))}
      </select>
    </label>
  );
}
export function Check({
  children,
  value,
  on,
}: {
  children: ReactNode;
  value?: boolean;
  on: (v: boolean) => void;
}) {
  return (
    <label className="check">
      <input
        type="checkbox"
        checked={!!value}
        onChange={(e) => on(e.target.checked)}
      />
      {children}
    </label>
  );
}
export function choices(
  lib: Library,
  kind: string,
  empty = "Choose a version",
) {
  return {
    "": empty,
    ...Object.fromEntries(
      lib.versions
        .filter((v) => v.kind === kind)
        .map((v) => [
          v.id,
          v.title + " · v" + v.sequence + (v.current ? "" : " · earlier"),
        ]),
    ),
  };
}
export function Rows<T>({
  title,
  items,
  add,
  on,
  children,
}: {
  title: string;
  items: T[];
  add: T;
  on: (items: T[]) => void;
  children: (item: T, patch: (v: Partial<T>) => void, i: number) => ReactNode;
}) {
  return (
    <div className="stack">
      {items.map((item, i) => (
        <div className="entry stack" key={i}>
          <div className="spread">
            <strong>
              {title} {i + 1}
            </strong>
            <button
              type="button"
              onClick={() => on(items.filter((_, j) => j !== i))}
            >
              Remove
            </button>
          </div>
          {children(
            item,
            (v) => on(items.map((x, j) => (j === i ? { ...x, ...v } : x))),
            i,
          )}
        </div>
      ))}
      <div>
        <button type="button" onClick={() => on([...items, add])}>
          Add {title.toLowerCase()}
        </button>
      </div>
    </div>
  );
}

export function url(k: Kind, id?: string) {
  return (
    (["ingredient", "recipe", "invoice", "mix"].includes(k)
      ? "/menu"
      : "/forecast") +
    "?tab=" +
    k +
    (id ? "&id=" + id : "")
  );
}
