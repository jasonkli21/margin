import { test, expect, type Page } from "@playwright/test";

async function start(page: Page) {
  await page.goto("/");
  for (const label of ["Start my restaurant", "Continue locally"])
    await page.getByText(label).click();
  await page.getByLabel("Restaurant name").fill("Synthetic Kitchen");
  await page.getByLabel("Reporting basis").selectOption("cash");
  await page.getByText("Create restaurant").click();
  await page.getByRole("link", { name: "Decisions" }).click();
  await page.getByText("Create a statement").click();
  await page.getByText("Enter manually").click();
  await page.getByLabel("Statement month").fill("2026-01");
  await page.getByText("Create draft").click();
  for (const [i, label, amount, category] of [
    [0, "Sales", "10000", "sales"],
    [1, "Rent", "8000", "occupancy"],
  ] as const) {
    await page.getByText("Add line").click();
    await page.getByLabel("Account", { exact: true }).nth(i).fill(label);
    await page.getByLabel("Amount ($)", { exact: true }).nth(i).fill(amount);
    await page
      .getByLabel("Category", { exact: true })
      .nth(i)
      .selectOption(category);
  }
  for (const field of await page.locator(".coverage select").all())
    await field.selectOption("zero");
  await page.getByText("I reviewed all").click();
  await page.getByText("Publish statement").click();
  await page.getByText("Model a decision").click();
}
async function widths(page: Page, name: string) {
  for (const width of [1360, 375]) {
    await page.setViewportSize({ width, height: 920 });
    await page.evaluate(() => document.fonts.ready);
    expect(
      await page.evaluate(() => document.documentElement.scrollWidth),
    ).toBe(width);
    await page.screenshot({
      path: "test-results/" + name + width + ".png",
      fullPage: false,
    });
  }
}
test("shift alternatives, delayed preview, recovery and correction", async ({
  page,
}) => {
  await start(page);
  await widths(page, "questions");
  await page.getByText("Should I add a shift?").click();
  const field = (s: string) => page.getByLabel(s, { exact: true });
  const save = page.getByText("Save decision", { exact: true });
  await field("Decision name").fill("Expected");
  await field("Loaded monthly cost ($)").fill("3000");
  await field("New monthly sales ($)").fill("2000");
  await field("Share of new sales kept (%)").fill("60");
  await field("Open days").fill("31");
  await expect(page.getByRole("alert")).toContainText("28 days");
  await expect(save).toBeDisabled();
  await field("Open days").fill("25");
  await page.getByText("Capacity & staffing limits").click();
  await field("Before more staff").fill("4");
  await field("Planned net check ($)").fill("32");
  await expect(page.getByText("7 checks/day")).toBeVisible();
  await page.route(
    "**/previews",
    async (route) => {
      const response = await route.fetch();
      await new Promise((resolve) => setTimeout(resolve, 900));
      await route.fulfill({ response });
    },
    { times: 1 },
  );
  const pending = page.waitForRequest("**/previews");
  await field("New monthly sales ($)").fill("3000");
  await pending;
  await field("New monthly sales ($)").fill("4000");
  await expect(save).toBeDisabled();
  await expect(page.locator(".impact")).toHaveText("−$600");
  await page.waitForTimeout(1000);
  await expect(page.locator(".impact")).toHaveText("−$600");
  await widths(page, "shift");
  await page.getByRole("link", { name: "Settings" }).click();
  await page.getByText("Keep editing").click();
  await page.route(
    "**/plans",
    async (route) => {
      await route.fetch();
      await route.abort();
    },
    { times: 1 },
  );
  await save.click();
  await expect(page.getByRole("alert")).toBeFocused();
  await save.click();
  await expect(
    page.getByRole("heading", { name: "Expected · v1" }),
  ).toBeVisible();
  await page.reload();
  await expect(
    page.getByText("$1,400 planned", { exact: false }),
  ).toBeVisible();
  for (const [name, sales] of [
    ["Low", "3000"],
    ["High", "7000"],
  ]) {
    await page.getByText("Edit or save alternative").click();
    await field("Decision name").fill(name);
    await field("New monthly sales ($)").fill(sales);
    await page.getByText("Save as alternative").click();
    await expect(
      page.getByRole("heading", { name: name + " · v1" }),
    ).toBeVisible();
  }
  await page.getByText("All decisions").click();
  await expect(page.getByRole("checkbox")).toHaveCount(3);
  for (const c of await page.getByRole("checkbox").all()) await c.check();
  await page.getByText("Compare selected").click();
  await expect(page.getByText("+$1,200")).toBeVisible();
  await expect(page.getByText(/requires another staffing step/)).toHaveCount(2);
  await widths(page, "comparison");
  await page.getByRole("link", { name: "Overview" }).click();
  await page.getByText("Correct statement").click();
  await page.getByText("Start correction").click();
  await field("Amount ($)").nth(1).fill("8100");
  await page.getByText("I reviewed all").click();
  await page.getByText("Publish correction").click();
  await expect(page.getByText("Published · v2")).toBeVisible();
  await page.getByText("Model a decision").click();
  await expect(page.getByText(/Superseded baseline/)).toHaveCount(3);
  await page.getByText("Expected · v1").click();
  await page.getByText("Review correction", { exact: true }).click();
  await expect(page.getByText(/Planned profit .*1,400.*1,300/)).toBeVisible();
  await expect(page.getByText("Save new version")).toBeDisabled();
  await page.getByText("I reviewed the baseline").click();
  await page.getByText("Save new version").click();
  await expect(page.getByText(/Lower profit · \$1,300 planned/)).toBeVisible();
  await page.getByText(/v1 · Expected/).click();
  await expect(page.getByText(/Lower profit · \$1,400 planned/)).toBeVisible();
  await page.getByText("All decisions").click();
  await expect(page.getByText(/Superseded baseline/)).toHaveCount(2);
  await page.getByRole("button", { name: "Sign out" }).click();
  await expect(page.getByText("Sample data")).toBeVisible();
});
test("full month mixed cost, target and saved change", async ({ page }) => {
  await start(page);
  await page.getByText("What sales do I need?").click();
  await page.getByLabel("Decision name").pressSequentially("Lease");
  await page.keyboard.press("Tab");
  await expect(page.getByLabel("Target month")).toBeFocused();
  await page.getByLabel("Target operating profit").fill("1000");
  await page.getByLabel("Cost behavior").selectOption("mixed_volume");
  await page.getByLabel("Fixed portion").fill("4000");
  await page.getByLabel("Volume change (%)", { exact: true }).fill("25");
  await page.getByLabel("I confirm").check();
  await expect(page.locator(".impact")).toHaveText("+$1,500");
  await expect(page.getByText("$6,666.67")).toBeVisible();
  await widths(page, "full");
  await page.getByText("Save decision", { exact: true }).click();
  await page.getByText("Edit or save alternative").click();
  await page.getByLabel("Then add").fill("100");
  await page.getByLabel("I confirm").check();
  await page.getByText("Save new version").click();
  await expect(page.getByRole("heading", { name: "Lease · v2" })).toBeVisible();
  await expect(page.locator(".impact")).toHaveText("+$1,400");

  const saved = page.url();
  await page.getByRole("link", { name: "Overview" }).click();
  await page.getByText("Correct statement").click();
  await page.getByText("Start correction").click();
  await page.getByLabel("Amount ($)", { exact: true }).nth(1).fill("8100");
  await page.getByText("I reviewed all").click();
  await page.getByText("Publish correction").click();
  await expect(page.getByText("Published · v2")).toBeVisible();
  await page.goto(saved);
  await page.getByText("Review correction", { exact: true }).click();
  await expect(page.getByLabel("Cost behavior")).toHaveValue("");
  await page.getByText("Reset to baseline").click();
  await page.getByLabel("Volume change (%)", { exact: true }).fill("25");
  await expect(page.getByLabel("Cost behavior")).toHaveValue("");
  await page.getByLabel("Cost behavior").selectOption("fixed");
  await page.getByLabel("I confirm").check();
  await expect(page.locator(".impact")).toHaveText("+$2,500");
  await page.getByText("I reviewed the baseline").click();
  await page.getByText("Save new version").click();
  await expect(page.getByRole("heading", { name: "Lease · v3" })).toBeVisible();
  await page.getByText("Edit or save alternative").click();
  await page.getByLabel("Decision name").fill("Unsaved draft");
  page.once("dialog", (dialog) => dialog.accept());
  await page.getByRole("button", { name: "Sign out" }).click();
  await page.getByText("Start my restaurant").click();
  await page.getByText("Continue locally").click();
  await page.getByLabel("Restaurant name").fill("Another synthetic owner");
  await page.getByText("Create restaurant").click();
  await expect(page.getByText("Add your first month")).toBeVisible();
  await page.goto(saved);
  await expect(page.getByText("Resource unavailable.")).toBeVisible();
  await expect(page.getByText(/Lease|Unsaved draft/)).toHaveCount(0);
});

test("stale editor preserves edits and can save a separate alternative", async ({
  page,
  context,
}) => {
  await start(page);
  await page.getByText("Can I afford this lease?").click();
  await page.getByLabel("Decision name").fill("Lease");
  await page.getByLabel("I confirm").check();
  await page.getByText("Save decision", { exact: true }).click();
  await page.getByText("Edit or save alternative").click();
  await page.getByLabel("Then add").fill("111.11");
  await page.getByLabel("I confirm").check();
  await expect(page.locator(".impact")).toHaveText("−$111.11");
  const second = await context.newPage();
  await second.goto(page.url());
  await second.getByLabel("Then add").fill("200");
  await second.getByLabel("I confirm").check();
  await second.getByText("Save new version").click();
  await expect(
    second.getByRole("heading", { name: "Lease · v2" }),
  ).toBeVisible();
  await second.close();
  await page.getByText("Save new version").click();
  await expect(page.getByRole("alert")).toBeFocused();
  await expect(page.getByRole("link", { name: "Review latest" })).toBeVisible();
  await expect(page.getByLabel("Then add")).toHaveValue("111.11");
  await page.getByLabel("Decision name").fill("Alternative");
  await page.getByText("Save as alternative").click();
  await expect(
    page.getByRole("heading", { name: "Alternative · v1" }),
  ).toBeVisible();
  await expect(page.locator(".impact")).toHaveText("−$111.11");
});

test("review an exact target, recover history and close one owner", async ({
  page,
  browser,
}) => {
  const other = await browser.newPage();
  await start(other);
  await start(page);
  await page.getByText("Should I add a shift?").click();
  for (const [label, value] of [
    ["Decision name", "Late shift"],
    ["Loaded monthly cost ($)", "3000"],
    ["New monthly sales ($)", "4000"],
    ["Share of new sales kept (%)", "60"],
  ])
    await page.getByLabel(label, { exact: true }).fill(value);
  await page.getByText("Save decision", { exact: true }).click();
  await page.getByText("Add the February 2026 statement").click();
  await expect(page.getByLabel("Statement month")).toHaveValue("2026-02");
  await page.getByText("Create draft").click();
  await page.getByText("Add line").click();
  await page.getByLabel("Account", { exact: true }).fill("Sales");
  await page.getByLabel("Amount ($)", { exact: true }).fill("2260");
  await page.getByLabel("Category", { exact: true }).selectOption("sales");
  for (const field of await page.locator(".coverage select").all())
    await field.selectOption("zero");
  await page.getByText("I reviewed all").click();
  await page.getByText("Publish statement").click();
  await page.getByText("Review Late shift").click();
  await expect(page.locator(".review-gap")).toContainText("+$860");
  await page.getByLabel("Did you carry").selectOption("Implemented");
  await page.getByText("Save review").click();
  await expect(page.getByText("Review history")).toBeVisible();
  await widths(page, "outcome");
  await page.getByText("February 2026 · Statement v1").click();
  await page.getByText("Correct statement").click();
  await page.getByText("Start correction").click();
  await page.getByLabel("Amount ($)", { exact: true }).fill("2160");
  await page.getByText("I reviewed all").click();
  await page.getByText("Publish correction").click();
  await page.getByText("Review Late shift").click();
  await expect(page.locator(".review-gap")).toContainText("+$760");
  await page.getByText("Statement v1 · Implemented").click();
  await expect(page.locator(".review-gap")).toContainText("+$860");
  async function download(name: string) {
    const file = page.waitForEvent("download");
    await page.getByText("Download " + name).click();
    expect(await (await file).failure()).toBeNull();
  }
  await download("comparison CSV");
  await page.getByRole("link", { name: "Settings" }).click();
  await page.getByText("Verify sign-in").click();
  await expect(page.getByText(/Verified. Choose/)).toBeVisible();
  await download("account ZIP");
  await page.getByText("Review closure").click();
  await page.getByText("Cancel", { exact: true }).click();
  await page.reload();
  await page.getByText("Review closure").click();
  const close = page.getByText("Permanently close account");
  await expect(close).toBeDisabled();
  await page.getByLabel("Type the restaurant").fill("Synthetic Kitchen");
  await close.click();
  await expect(page.getByText(/Account closed. Purge requested/)).toBeVisible();
  await other.reload();
  await expect(other.getByText("Should I add a shift?")).toBeVisible();
  await other.close();
});

test("full month review explains adverse and favorable effects at zoom", async ({
  page,
}) => {
  await start(page);
  await page.getByText("What sales do I need?").click();
  await page.getByLabel("Decision name").fill("Rent and volume");
  await page.getByLabel("Cost behavior").selectOption("fixed");
  await page.getByLabel("I confirm").check();
  await page.getByText("Save decision", { exact: true }).click();
  await page.getByText("Add the February 2026 statement").click();
  await page.getByText("Create draft").click();
  await page.getByText("Save draft").click();
  await expect(page.getByText("Draft saved")).toBeVisible();
  for (const [i, label, category, amount] of [
    [0, "Sales", "sales", "9900"],
    [1, "Rent", "occupancy", "7800"],
  ] as const) {
    await page.getByText("Add line").click();
    await page.getByLabel("Account", { exact: true }).nth(i).fill(label);
    await page.getByLabel("Amount ($)", { exact: true }).nth(i).fill(amount);
    await page
      .getByLabel("Category", { exact: true })
      .nth(i)
      .selectOption(category);
  }
  for (const field of await page.locator(".coverage select").all())
    await field.selectOption("zero");
  await page.getByText("I reviewed all").click();
  await page.getByText("Publish statement").click();
  await page.getByText("Review Rent and volume").click();
  await expect(page.locator(".review-gap")).toContainText("+$100");
  const table = page.getByRole("table", { name: "Operating results in USD" });
  await expect(table.getByRole("columnheader")).toHaveCount(4);
  await expect(
    table.getByRole("rowheader", { name: "Operating profit" }),
  ).toBeVisible();
  await expect(page.getByText("+$200 · Favorable")).toBeVisible();
  await expect(page.getByText("−$100 · Adverse")).toBeVisible();
  await widths(page, "full-outcome");
  await page.setViewportSize({ width: 1360, height: 920 });
  await page.evaluate(() => {
    document.body.style.zoom = "200%";
  });
  expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBe(
    1360,
  );
  const answer = page.getByLabel("Did you carry");
  await answer.focus();
  await answer.press("i");
  await expect(answer).toHaveValue("Implemented");
  await answer.press("Tab");
  await expect(page.getByText("Save review")).toBeFocused();
  await page.keyboard.press("Enter");
  await expect(page.getByText("Review history")).toBeVisible();
});
