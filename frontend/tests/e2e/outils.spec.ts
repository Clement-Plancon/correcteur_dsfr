import { expect, test } from "@playwright/test";

test("conjugaison et synonymes", async ({ page }) => {
  await page.goto("/outils");
  await page.getByLabel("Verbe à l’infinitif").fill("finir");
  await page.getByRole("button", { name: "Conjuguer" }).click();
  await expect(page.getByText("nous finissons")).toBeVisible();
  await page.getByRole("tab", { name: "Synonymes" }).click();
  await page.locator(".fr-tabs__panel--selected").getByLabel("Mot", { exact: true }).fill("rapide");
  await page.getByRole("button", { name: "Chercher des synonymes" }).click();
  await expect(page.locator(".tag-list li").first()).toBeVisible();
});
