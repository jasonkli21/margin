import { expect, it } from "vitest";
import { convert } from "./fields";
import type { Schema } from "../../api/client";

it("round trips a dollar price without scaling the ingredient quantity", () => {
  const recipe: Schema["Recipe"] = {
    kind: "recipe",
    name: "Toast",
    portions: "1",
    effective: "2026-01-01",
    price: "1200",
    packaging: "0",
    ingredients: [{ ingredient: "Milk", amount: "0.25", unit: "l" }],
  };
  const edit = convert(recipe);
  expect(edit.price).toBe("12.00");
  expect(edit.ingredients[0].amount).toBe("0.25");
  expect(convert(edit, true)).toEqual(recipe);
});
it("distinguishes zero, blank and signed monthly overrides", () => {
  const budget: Schema["MonthlyPlan"] = {
    kind: "budget",
    method: "manual",
    name: "Goals",
    as_of: "2026-02",
    basis: "cash",
    fixed: { sales: "10000.10", cogs: "0", labor: "" },
    edits: [
      { mode: "once", month: "2026-03", group: "other", amount: "-1.15" },
    ],
  };
  const data = convert(budget, true);
  expect(data.fixed).toEqual({ sales: "1000010", cogs: "0" });
  expect(data.edits?.[0].amount).toBe("-115");
});
