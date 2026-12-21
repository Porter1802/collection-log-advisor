import { expect, test } from "@playwright/test";

test("home -> activities -> slots override -> stats", async ({ page }) => {
  await page.goto("/");
  await page.getByPlaceholder("Your RSN").fill("Test Player");
  await page.getByRole("button", { name: "Open" }).click();

  await expect(page.locator(".syncbar .sync-text")).toContainText("Synced", { timeout: 30_000 });
  await expect(page.locator("table.activities tbody tr")).toHaveCount(7);

  await page.goto("/rsn/Test%20Player/slots");
  const row = page.locator("table.slots tbody tr", { hasText: "Abyssal orphan" });
  const box = row.getByRole("checkbox", { name: "Override Abyssal orphan" });
  // The toggle updates optimistically after an async step, so click and then poll rather than check().
  await box.click();
  await expect(box).toBeChecked();
  const sourceCol = await page.locator("table.slots thead th").allTextContents().then((h) => h.indexOf("Source"));
  expect(sourceCol).toBeGreaterThanOrEqual(0);
  await expect(row.locator("td").nth(sourceCol)).toHaveText("override");

  await page.goto("/rsn/Test%20Player/stats");
  await expect(page.locator("h2.overall")).toContainText("3 /");
});
