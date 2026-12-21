import { expect, test } from "@playwright/test";

test("home -> picks -> activity -> tick a slot -> progress", async ({ page }) => {
  await page.goto("/");
  await page.getByPlaceholder("Your RSN").fill("Test Player");
  await page.getByRole("button", { name: "Open" }).click();
  await expect(page.locator(".syncbar .sync-text")).toContainText("Synced", { timeout: 30_000 });

  // Tonight: a pick opens its activity over the page; Escape closes it again
  await page.locator(".pick-link").first().click();
  const sheet = page.getByRole("dialog");
  await expect(sheet.locator(".item").first()).toBeVisible();
  await page.keyboard.press("Escape");
  await expect(sheet).toHaveCount(0);

  // "Not interested" takes the activity out of the picks, and Undo brings it back
  const first = await page.locator(".pick.quick .pick-item").textContent();
  await page.locator(".pick.quick").getByRole("button", { name: "Not interested" }).click();
  await expect(page.locator(".pick.quick .pick-item")).not.toHaveText(first ?? "");
  await page.getByRole("button", { name: "Undo" }).click();
  await expect(page.locator(".pick.quick .pick-item")).toHaveText(first ?? "");

  await page.getByRole("link", { name: "Activities", exact: true }).click();
  await expect(page.locator("table.activities tbody tr")).toHaveCount(7);

  // filters survive moving between pages
  await page.getByLabel("Search activities").fill("sire");
  await expect(page.locator("table.activities tbody tr")).toHaveCount(1);
  await page.getByRole("link", { name: "Log", exact: true }).click();
  await page.getByRole("button", { name: "Table" }).click();

  const row = page.locator("table.slots tbody tr", { hasText: "Abyssal orphan" });
  const box = row.getByRole("checkbox", { name: "I have Abyssal orphan" });
  // The toggle updates optimistically after an async step, so click and then poll rather than check().
  await box.click();
  await expect(box).toBeChecked();
  await expect(row).toContainText("Done");

  await page.getByRole("link", { name: "Activities", exact: true }).click();
  await expect(page.getByLabel("Search activities")).toHaveValue("sire");

  await page.getByRole("link", { name: "Progress" }).click();
  await expect(page.locator("h2.overall")).toContainText("3 /");
});

test("phone: tapping a row shows its detail on screen", async ({ browser }) => {
  const page = await browser.newPage({ viewport: { width: 390, height: 844 } });
  await page.goto("/browse");
  await page.locator("table.activities tbody tr").last().click();
  await expect(page.getByRole("dialog")).toBeInViewport();
  const tooWide = await page.evaluate(() => document.documentElement.scrollWidth > innerWidth);
  expect(tooWide).toBe(false);
  await page.goBack();
  await expect(page.getByRole("dialog")).toHaveCount(0);
});
