import { test, expect } from "vitest";
import {
  initial,
  scenario,
  displayRate,
  type Base,
  type Preview,
} from "./form";
const row = {
  key: "A",
  ref: "new:0",
  label: "Rent",
  cents: "400",
  category: "occupancy",
  matchable: true,
};
const base = { revision: "new", costs: [row] } as Base;
const old = {
  baseline: { revision: "old", costs: [{ ...row, ref: "old:1" }] },
  inputs: {
    mode: "full",
    lines: [
      {
        ref: "old:1",
        driver: "mixed_sales",
        fixed_cents: "100",
        multiplier: "1.25000001",
        change_cents: "-1",
      },
    ],
  },
} as Preview;
test("only unique stable identities carry edits, always subject to confirmation", () => {
  const f = initial(base, old);
  expect(f.confirmed).toBe(false);
  expect(f.lines[0]).toMatchObject({
    ref: "new:0",
    part: "1.00",
    driver: "mixed_sales",
    multiplier: "25.000001",
    change: "-0.01",
  });
  expect(() => scenario(base, f, false)).toThrow(/confirm/);
  for (const patch of [
    { key: "" },
    { matchable: false },
    { category: "other" },
    { label: "Base rent" },
    { cents: "-100" },
  ]) {
    expect(
      initial({ ...base, costs: [{ ...base.costs[0], ...patch }] }, old)
        .lines[0].driver,
    ).toBe("");
  }
  expect(
    initial(
      { ...base, costs: [...base.costs, ...base.costs] },
      old,
    ).lines.every((x) => !x.carried),
  ).toBe(true);
});
test("wire rates survive exact percent controls", () => {
  const form = { ...initial(base, old), confirmed: true };
  for (const ratio of [
    "0.00000001",
    "1.00000000",
    "9.99999999",
    "0.99550000",
  ]) {
    const output = scenario(
      base,
      { ...form, price: displayRate(ratio) },
      false,
    );
    expect(output.mode === "full" && output.price).toBe(ratio);
  }
});
