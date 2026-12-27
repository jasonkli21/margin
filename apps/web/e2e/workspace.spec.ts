import { test, expect, type Page } from "@playwright/test";
const button = (p: Page, name: string) =>
  p.getByRole("button", { name, exact: true });
const link = (p: Page, name: string) =>
  p.getByRole("link", { name, exact: true });
const field = (p: Page, name: string) => p.getByLabel(name, { exact: true });
async function start(p: Page) {
  await p.goto("/");
  for (const name of ["Start my restaurant", "Continue locally"])
    await button(p, name).click();
  await field(p, "Restaurant name").fill("Grove Kitchen");
  await p
    .getByRole("combobox", { name: "Reporting basis", exact: true })
    .selectOption("cash");
  await button(p, "Create restaurant").click();
  await expect(p.getByText("Add your first month")).toBeVisible();
}
async function inspect(p: Page, name: string) {
  for (const width of [1360, 375]) {
    await p.setViewportSize({ width, height: 920 });
    await p.waitForTimeout(350);
    expect(await p.evaluate(() => document.documentElement.scrollWidth)).toBe(
      width,
    );
    await p.screenshot({ path: "test-results/" + name + width + ".png" });
  }
}
async function statement(p: Page, month: string, sales: string) {
  if (month === "2026-01") await button(p, "Enter manually").click();
  await field(p, "Statement month").fill(month);
  await button(p, "Create draft").click();
  for (const [i, label, amount, category] of [
    [0, "Sales", sales, "sales"],
    [1, "Rent", "8800", "occupancy"],
  ] as const) {
    await button(p, "Add line").click();
    await field(p, "Account").nth(i).fill(label);
    await field(p, "Amount ($)").nth(i).fill(amount);
    await field(p, "Category").nth(i).selectOption(category);
  }
  for (const f of await p.locator(".coverage select").all())
    await f.selectOption("zero");
  await p.getByText("I reviewed all").click();
  await button(p, "Publish statement").click();
  await expect(p.getByText("Model a decision")).toBeVisible();
}
async function save(p: Page, kind: string, action = "Save " + kind) {
  await button(p, "Preview " + kind).press("Enter");
  await button(p, action).click();
  await expect(button(p, "Edit or refresh")).toBeVisible();
}
test("forecast to immutable budget, close month and export", async ({
  page: p,
}) => {
  await start(p);
  await statement(p, "2026-01", "11000");
  await link(p, "Forecast").click();
  await button(p, "Preview forecast").click();
  await expect(p.getByRole("alert")).toContainText("provisional");
  await p.getByText("Use this provisional baseline").click();
  await save(p, "forecast");
  await expect(
    p.getByText("$26,400 operating profit", { exact: false }),
  ).toBeVisible();
  await p.evaluate(() => window.scrollTo(0, 0));
  await inspect(p, "forecast");
  await link(p, "Create budget").click();
  await p.getByText("Edit monthly cells").click();
  await field(p, "Occupancy 2026-03 ($)").fill("8900");
  await save(p, "budget", "Publish budget");
  await link(p, "Statements").click();
  await button(p, "New statement").click();
  await statement(p, "2026-02", "10600");
  await link(p, "Forecast").click();
  await link(p, "Compare").click();
  await p
    .getByRole("combobox", { name: "Budget", exact: true })
    .selectOption({ index: 1 });
  await p
    .getByRole("combobox", { name: "Forecast", exact: true })
    .selectOption({ index: 1 });
  await save(p, "comparison");
  await expect(
    p.getByText("2026-02 · −$400 adverse", { exact: false }).first(),
  ).toBeVisible();
  const download = p.waitForEvent("download");
  await button(p, "Download workspace CSV").click();
  expect((await download).suggestedFilename()).toBe("margin-workspace.csv");
  await expect(p.getByText("Reporting basis · cash")).toBeVisible();
  const original = p.url();
  await link(p, "Overview").click();
  await button(p, "Correct statement").click();
  await button(p, "Start correction").click();
  await field(p, "Amount ($)").nth(1).fill("8900");
  await p.getByText("I reviewed all").click();
  await button(p, "Publish correction").click();
  await expect(p.getByText("Published · v2")).toBeVisible();
  await p.goto(original);
  await expect(
    p.getByText("A statement has been corrected.", { exact: false }),
  ).toBeVisible();
  await button(p, "Edit or refresh").click();
  await button(p, "Preview comparison").click();
  await expect(
    p.getByText("2026-02 · −$500 adverse", { exact: false }).first(),
  ).toBeVisible();
  await p
    .getByText("I reviewed the previous version", { exact: false })
    .click();
  await button(p, "Save comparison").click();
  await expect(
    p.getByRole("heading", { name: "Performance · v2" }),
  ).toBeVisible();
  await link(p, "Forecast").click();
  await p.getByRole("link", { name: /Rolling forecast · v1/ }).click();
  await button(p, "Edit or refresh").click();
  await field(p, "As of month").fill("2026-02");
  await p.getByText("Use this provisional baseline").click();
  await button(p, "Preview forecast").click();
  await p
    .getByText("I reviewed the previous version", { exact: false })
    .click();
  await button(p, "Save forecast").click();
  await expect(
    p.getByRole("heading", { name: "Rolling forecast · v2" }),
  ).toBeVisible();
});
test("supplier invoice changes a recipe and cash alternative", async ({
  page: p,
}) => {
  await start(p);
  await link(p, "Menu").click();
  for (const [name, value] of Object.entries({
    Ingredient: "Tomatoes",
    Product: "Plum",
    Supplier: "Grove",
    "Effective date": "2026-01-01",
    "Size per pack": "5",
    "Total pack cost ($)": "40",
    "Usable yield (%)": "80",
  }))
    await field(p, name).fill(value);
  await save(p, "ingredient");
  await link(p, "Recipes").click();
  for (const [name, value] of Object.entries({
    "Dish name": "Soup",
    "Effective date": "2026-02-01",
    "Net price per serving ($)": "12",
    Ingredient: "Tomatoes",
    "Batch quantity": "150",
  }))
    await field(p, name).fill(value);
  await save(p, "recipe");
  await expect(p.getByText("$10.50 contribution per serving")).toBeVisible();
  await link(p, "Invoices").click();
  await field(p, "Choose files").setInputFiles(
    "../../tests/fixtures/invoice-1.pdf",
  );
  await button(p, "Review file").click();
  await field(p, "Ingredient (optional)").fill("Tomatoes");
  await field(p, "Usable yield (%)").fill("80");
  await p.getByText("Approve this ingredient price").click();
  await p.getByText("Offer this bill", { exact: false }).click();
  await field(p, "Servings to compare").fill("100");
  await save(p, "invoice", "Confirm invoice");
  await expect(
    p.getByText("−$30 at selected volume", { exact: false }),
  ).toBeVisible();
  await link(p, "Plan payment in Cash").click();
  await field(p, "First day").fill("2026-03-14");
  await field(p, "Opening balance ($)").fill("100");
  await field(p, "Minimum reserve ($)").fill("75");
  await p.getByText("Add a reviewed invoice").click();
  await p
    .getByRole("combobox", { name: "Invoice", exact: true })
    .selectOption({ index: 1 });
  await button(p, "Include bill once").click();
  await save(p, "cash");
  await expect(
    p.getByText("$27 maximum reserve gap", { exact: false }),
  ).toBeVisible();
  await p.evaluate(() => window.scrollTo(0, 0));
  await inspect(p, "cash");
  await link(p, "Model alternative").click();
  await button(p, "Add event").click();
  await field(p, "Description").last().fill("Settlement");
  await p
    .getByRole("combobox", { name: "Direction", exact: true })
    .selectOption("receipt");
  await field(p, "Amount ($)").fill("100");
  await save(p, "cash");
  await expect(p.getByText("Reserve covered")).toBeVisible();
  await expect(p.getByText("Base · Base case", { exact: false })).toBeVisible();
  await link(p, "Menu").click();
  await link(p, "Recipes").click();
  await field(p, "Prices as of").fill("2026-03-02");
  await expect(p.getByText("$10.20")).toBeVisible();
  await inspect(p, "menu");
  await link(p, "Sales mix").click();
  await field(p, "Choose files").setInputFiles("public/mix.csv");
  await button(p, "Review file").click();
  await p
    .getByRole("combobox", { name: "Recipe for this ID" })
    .first()
    .selectOption("Soup");
  await save(p, "mix");
  await expect(p.getByText("99 of 119 net portions costed")).toBeVisible();
  await expect(p.getByText(/Incomplete coverage/)).toBeVisible();
  await button(p, "Sign out").click();
  await expect(p.getByText("Sample data")).toBeVisible();
});
