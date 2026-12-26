import type { Schema } from "../../api/client";
import { cents, dollars } from "../Settings";

export type Base = Schema["Baseline"];
export type Preview = Schema["Preview"];
export type Version = Schema["Version"];
export type Scenario = Preview["inputs"];
export const drivers = {
  fixed: "Fixed",
  volume: "Follows volume",
  sales: "Follows sales",
  mixed_volume: "Fixed + volume",
  mixed_sales: "Fixed + sales",
  retain: "Keep fixed credit",
  remove: "Remove one-off credit",
};
type Driver = keyof typeof drivers;

// Percent controls use six fractional digits, equivalent to eight in wire ratios.
export function displayRate(ratio = "1", change = true) {
  const [whole, fraction = ""] = ratio.split(".");
  const units =
    BigInt(whole + fraction.padEnd(8, "0")) - (change ? 100000000n : 0n);
  const digits = String(units).replace("-", "").padStart(7, "0");
  return (
    (units < 0 ? "-" : "") +
    digits.slice(0, -6) +
    ("." + digits.slice(-6)).replace(/\.?0+$/, "")
  );
}
function ratio(text: string, change = true) {
  if (!/^-?\d{1,5}(\.\d{0,6})?$/.test(text))
    throw Error("Use a percentage with up to six decimal places.");
  const [whole, fraction = ""] = text.split(".");
  const units =
    BigInt(whole + fraction.padEnd(6, "0")) + (change ? 100000000n : 0n);
  if (units < 0 || units > (change ? 99999999999n : 100000000n))
    throw Error(
      change
        ? "Changes must be at least −100% and below +99,900%."
        : "Enter the share kept from each sale, from 0 to 100%.",
    );
  const digits = String(units).padStart(9, "0");
  return digits.slice(0, -8) + "." + digits.slice(-8);
}

export function initial(base: Base, old?: Preview) {
  const a = old?.inputs;
  const full = a?.mode === "full" ? a : undefined;
  const shift = a?.mode === "incremental" ? a : undefined;
  const edits = new Map(full?.lines.map((x) => [x.ref, x]));
  const before = old?.baseline.costs ?? [];
  const rebasing = !!old && old.baseline.revision !== base.revision;
  // An account can be split across several components. Never guess which one survived.
  function unique(rows: Base["costs"]) {
    const keys = new Map<string, Base["costs"][number] | null>();
    for (const row of rows)
      if (row.key) keys.set(row.key, keys.has(row.key) ? null : row);
    return keys;
  }
  const prior = unique(before),
    current = unique(base.costs);
  return {
    days: String(a?.open_days ?? ""),
    check: dollars(a?.average_check_cents),
    capacity: String(a?.capacity ?? ""),
    threshold: String(a?.staffing_threshold ?? ""),
    cost: dollars(shift?.fixed_change_cents),
    sales: dollars(shift?.new_sales_cents),
    rate: shift ? displayRate(shift.contribution_rate, false) : "",
    lost: dollars(shift?.lost_contribution_cents),
    price: displayRate(full?.price),
    volume: displayRate(full?.volume),
    added: dollars(full?.added_fixed_cents ?? "0"),
    goal: dollars(full?.desired_profit_cents),
    confirmed: !!full && !rebasing,
    lines: base.costs.map((x) => {
      const match = prior.get(x.key);
      const safe =
        match &&
        current.get(x.key) &&
        x.matchable &&
        match.matchable &&
        !!match.origin &&
        match.origin === x.origin &&
        (x.origin !== "rule" || (!!x.rule_id && match.rule_id === x.rule_id)) &&
        match.category === x.category &&
        match.label === x.label &&
        match.cents.startsWith("-") === x.cents.startsWith("-");
      const edit = edits.get(rebasing && safe ? match.ref : x.ref);
      const driver: Driver | "" =
        edit?.driver ?? (rebasing ? "" : (x.suggestion ?? ""));
      return {
        ref: x.ref,
        driver,
        part: dollars(edit?.fixed_cents),
        multiplier: displayRate(edit?.multiplier),
        change: dollars(edit?.change_cents ?? "0"),
        carried: !!edit,
      };
    }),
  };
}
export function resetForm(base: Base, rate: string, rebase: boolean) {
  const clean = initial(base);
  return {
    ...clean,
    cost: "0",
    sales: "0",
    rate,
    lines: clean.lines.map((line) => ({
      ...line,
      driver: rebase ? ("" as const) : line.driver,
    })),
  };
}
export function monthError(target: string, days: string) {
  if (!/^[1-9]\d{3}-(0[1-9]|1[0-2])$/.test(target))
    return "Choose a target month to save.";
  const [year, month] = target.split("-").map(Number);
  const max = new Date(Date.UTC(year, month, 0)).getUTCDate();
  if (Number(days) > max)
    return "The target month has only " + max + " days. Reduce open days.";
}
export type Form = ReturnType<typeof initial>;
export type Bill = Form["lines"][number];
function amount(text: string, label: string, optional = false) {
  const v = cents(text);
  if (v?.startsWith("-") || (!optional && v === null))
    throw Error("Enter " + label + " as a nonnegative dollar amount.");
  return v;
}
function count(text: string, label: string, max = 1000000) {
  if (!text) return null;
  if (!/^\d+$/.test(text) || Number(text) > max || Number(text) < 1)
    throw Error(
      "Enter " + label + " as a whole number between 1 and " + max + ".",
    );
  return Number(text);
}
export function scenario(base: Base, f: Form, incremental: boolean): Scenario {
  const common = {
    baseline_revision_id: base.revision,
    open_days: count(f.days, "open days", 31),
    average_check_cents: amount(f.check, "average check", true),
    capacity: count(f.capacity, "capacity"),
    staffing_threshold: count(f.threshold, "staffing threshold"),
  };
  if (incremental)
    return {
      ...common,
      mode: "incremental",
      fixed_change_cents: amount(f.cost, "loaded cost")!,
      new_sales_cents: amount(f.sales, "new sales")!,
      contribution_rate: ratio(f.rate, false),
      lost_contribution_cents: amount(f.lost, "lost contribution", true),
    };
  const lines = f.lines.map((item, i) => {
    if (!item.driver)
      throw Error("Choose a cost treatment for line " + (i + 1) + ".");
    const change = cents(item.change);
    if (change === null)
      throw Error("Enter the fixed change or zero on line " + (i + 1) + ".");
    const fixed = item.driver.startsWith("mixed")
      ? amount(item.part, "the fixed portion")!
      : null;
    if (
      fixed !== null &&
      (fixed === "0" || BigInt(fixed) >= BigInt(base.costs[i].cents))
    )
      throw Error(
        "Use a fixed part between zero and the bill amount on line " +
          (i + 1) +
          ".",
      );
    return {
      ref: item.ref,
      driver: item.driver,
      fixed_cents: fixed,
      multiplier: ratio(item.multiplier),
      change_cents: change,
    };
  });
  if (!f.confirmed)
    throw Error(
      "Review and confirm the cost treatments to see your projection.",
    );
  return {
    ...common,
    mode: "full",
    confirmed: true,
    price: ratio(f.price),
    volume: ratio(f.volume),
    added_fixed_cents: amount(f.added, "new fixed costs")!,
    desired_profit_cents: amount(f.goal, "target profit", true),
    lines,
  };
}
