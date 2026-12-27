import { test, expect } from "@playwright/test";
test("overview at desktop and phone widths", async ({ page }) => {
  await page.goto("/");
  await expect(page.getByText("$17,500").first()).toBeVisible();
  for (const width of [1440, 390]) {
    await page.setViewportSize({ width, height: 1000 });
    await page.evaluate(() => document.fonts.ready);
    expect(
      await page.evaluate(() => document.documentElement.scrollWidth),
    ).toBe(width);
    await page.screenshot({ path: "test-results/overview-" + width + ".png" });
  }
});
test("sample to manual entry, import, bridge, correction and sign-out", async ({
  page,
}) => {
  const button = (name: string) =>
    page.getByRole("button", { name, exact: true });
  const field = (name: string) => page.getByLabel(name, { exact: true });
  const coverage = async () => {
    await expect(page.getByRole("heading", { name: "Coverage" })).toBeVisible();
    for (const name of [
      "Ingredients",
      "Wages",
      "Employer costs",
      "Rent",
      "Utilities",
      "Other expenses",
    ]) {
      const selector = page.getByRole("combobox", { name, exact: true });
      if (await selector.count())
        await selector.selectOption(
          name === "Employer costs" ? "elsewhere" : "zero",
        );
    }
  };
  const attest = () =>
    page.getByText("I reviewed all", { exact: false }).click();
  await page.goto("/");
  await button("Start my restaurant").click();
  await button("Continue locally").click();
  await field("Restaurant name").fill("Corner Cafe");
  await page
    .getByRole("combobox", { name: "Reporting basis" })
    .selectOption("cash");
  await button("Create restaurant").click();
  await expect(page.getByText("Add your first month")).toBeVisible();
  await expect(page.getByText("$17,500")).toHaveCount(0);
  await button("Enter manually").press("Enter");
  await page.keyboard.press("Escape");
  await expect(button("Enter manually")).toBeFocused();
  await button("Enter manually").click();
  await field("Statement month").fill("2026-01");
  await button("Create draft").click();
  for (const [i, label, amount, category] of [
    [0, "Sales", "9000", "sales"],
    [1, "Rent", "1200", "occupancy"],
  ] as const) {
    await button("Add line").click();
    await field("Account").nth(i).fill(label);
    await field("Amount ($)").nth(i).fill(amount);
    await field("Category").nth(i).selectOption(category);
  }
  await page.goBack();
  await page.getByRole("button", { name: "Keep editing" }).click();
  await expect(field("Amount ($)").nth(1)).toHaveValue("1200");
  await coverage();
  await attest();
  await button("Save draft").click();
  await expect(page.getByText("Draft saved")).toBeVisible();
  await page.reload();
  await button("Publish statement").click();
  await expect(page.getByRole("heading", { name: "Overview" })).toBeVisible();
  await expect(page.getByText("$7,800").first()).toBeVisible();
  await page.getByRole("link", { name: "Statements" }).click();
  await button("New statement").click();
  await button("Import CSV").click();
  await field("Statement month").fill("2026-02");
  await page
    .getByRole("combobox", { name: "Source signs" })
    .selectOption("magnitudes");
  await field("CSV file").setInputFiles("public/template.csv");
  await button("Review CSV").click();
  await coverage();
  await field("Net sales control ($)").fill("9999.99");
  await field("Bottom line control ($)").fill("2000");
  await expect(page.getByText("+$0.01")).toBeVisible();
  await expect(button("Publish statement")).toBeDisabled();
  await field("Net sales control ($)").fill("10000");
  await page
    .getByText("Save confirmed account mappings", { exact: false })
    .click();
  await attest();
  await button("Publish statement").click();
  await expect(page.getByRole("heading", { name: "Overview" })).toBeVisible();
  await expect(page.getByText("−$5,800").first()).toBeVisible();
  await button("View bridge").click();
  await page.getByRole("button", { name: /Occupancy.*300/ }).click();
  await expect(page.getByRole("dialog").getByText("Rent")).toBeVisible();
  await button("Close").click();
  await field("Report month").selectOption({ label: "January 2026" });
  await button("Correct statement").click();
  await button("Start correction").click();
  await field("Amount ($)").nth(1).fill("1400");
  await attest();
  await expect(
    page.getByText("Change from published profit −$200"),
  ).toBeVisible();
  await button("Publish correction").click();
  await expect(page.getByText("Published · v2")).toBeVisible();
  await expect(page.getByText("$7,600").first()).toBeVisible();
  await page.getByRole("link", { name: "Statements" }).click();
  await page.getByText("Revision history").click();
  await page.getByText("Superseded · v1").click();
  await expect(page.getByText("$7,800").first()).toBeVisible();
  await button("Sign out").click();
  await expect(page.getByText("Sample data")).toBeVisible();
});

test("long names and deficits remain readable on a phone", async ({ page }) => {
  await page.setViewportSize({ width: 375, height: 860 });
  await page.goto("/");
  await page.getByText("Start my restaurant").click();
  await page.getByText("Continue locally").click();
  await page
    .getByLabel("Restaurant name")
    .fill("Willow Restaurant and Bakery ".repeat(4));
  await page.getByText("Create restaurant").click();
  await page.getByText("Enter manually").click();
  await page.getByText("Create draft").click();
  for (const [i, value, category] of [
    [0, "0", "sales"],
    [1, "9999999999999.99", "other"],
  ] as const) {
    await page.getByText("Add line").click();
    await page
      .getByLabel("Account", { exact: true })
      .nth(i)
      .fill("Aggregate expense ".repeat(7));
    await page.getByLabel("Amount ($)", { exact: true }).nth(i).fill(value);
    await page
      .getByLabel("Category", { exact: true })
      .nth(i)
      .selectOption(category);
  }
  for (const selector of await page.locator(".coverage select").all())
    await selector.selectOption("zero");
  await page.getByText("I reviewed all", { exact: false }).click();
  await expect(page.getByText("−$9,999,999,999,999.99").first()).toBeVisible();
  expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBe(
    375,
  );
  await page.getByText("Publish statement").click();
  await expect(page.getByRole("heading", { name: "Overview" })).toBeVisible();
  await expect(page.getByText("Net sales must be positive.")).toBeVisible();
  expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBe(
    375,
  );
  await page.screenshot({ path: "test-results/deficit.png" });
});

test("a settings refresh preserves unsaved edits and the original version", async ({
  page,
  context,
}) => {
  await page.goto("/");
  await page.getByText("Start my restaurant").click();
  await page.getByText("Continue locally").click();
  await page.getByLabel("Restaurant name").fill("Synthetic Cafe");
  await page.getByText("Create restaurant").click();
  await page.getByRole("link", { name: "Settings" }).click();
  await page.getByLabel("Restaurant name").fill("Local edit");
  const other = await context.newPage();
  await other.goto("/settings");
  await other.getByLabel("Restaurant name").fill("New saved name");
  await other.getByText("Save details").click();
  await expect(other.getByRole("status")).toHaveText("Saved");
  await page.getByText("Save rules").click();
  await expect(page.getByText("New saved name")).toBeVisible();
  await expect(page.getByLabel("Restaurant name")).toHaveValue("Local edit");
  await page.getByText("Save details").click();
  await expect(page.getByText("Reload saved version")).toBeVisible();
  await page.getByText("Reload saved version").click();
  await expect(page.getByLabel("Restaurant name")).toHaveValue(
    "New saved name",
  );
});

test("settings survive an outage and clear on lost authorization", async ({
  page,
}) => {
  await page.goto("/");
  for (const label of ["Start my restaurant", "Continue locally"])
    await page.getByText(label).click();
  const name = page.getByLabel("Restaurant name");
  await name.fill("Winter Garden");
  await page.getByText("Create restaurant").click();
  await page.getByRole("link", { name: "Settings" }).click();
  await name.fill("Unsaved winter details");
  await page.goBack();
  await page.getByText("Keep editing").click();
  const save = page.getByRole("button", { name: "Save details" });
  async function failOnce(status: number) {
    await page.route(
      "**/settings",
      (route) =>
        route.request().method() === "PATCH"
          ? route.fulfill({ status, json: { message: "Sign-in check failed" } })
          : route.continue(),
      { times: 1 },
    );
    await save.click();
  }
  await failOnce(503);
  await expect(page.getByRole("alert")).toContainText("Sign-in check failed");
  await expect(name).toHaveValue("Unsaved winter details");
  await save.click();
  await expect(page.getByText("Saved", { exact: true })).toBeVisible();
  await name.fill("Private edit");
  await failOnce(401);
  await expect(page.getByRole("dialog")).toContainText("Session expired");
  await expect(name).toHaveCount(0);
  await page.getByText("Continue locally").click();
  await expect(name).toHaveValue("");
  await expect(
    page.getByText(/Private edit|Unsaved winter details/),
  ).toHaveCount(0);
});
