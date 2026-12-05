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

test("informations grammaticales et lisibilité", async ({ page }) => {
  await page.goto("/outils");
  await page.getByRole("tab", { name: "Informations grammaticales" }).click();
  const panel = page.locator(".fr-tabs__panel--selected");
  await panel.getByLabel("Mot", { exact: true }).fill("chevaux");
  await panel.getByRole("button", { name: "Analyser" }).click();
  await expect(panel.getByText("figure dans le dictionnaire")).toBeVisible();
  await expect(panel.getByText("cheval")).toBeVisible();
  await panel.getByLabel("Mot", { exact: true }).fill("chevaus");
  await panel.getByRole("button", { name: "Analyser" }).click();
  await expect(panel.getByText("ne figure pas dans le dictionnaire")).toBeVisible();
  await expect(panel.getByText(/Vouliez-vous dire : .*chevaux/)).toBeVisible();

  await page.getByRole("tab", { name: "Lisibilité" }).click();
  await page.locator(".fr-tabs__panel--selected").getByLabel("Texte").fill("Le chat dort. Le chien aboie fort dans la cour.");
  await expect(page.locator(".fr-tabs__panel--selected table")).toBeVisible();
});
