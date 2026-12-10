import { expect, test } from "@playwright/test";
import { axeViolations, trackExternal, typeInEditor } from "./helpers";

test.describe("Correction de texte", () => {
  test("analyse, propositions, application et annulation", async ({ page, baseURL }) => {
    const external = trackExternal(page, baseURL!);
    await page.goto("/");
    await expect(page.getByRole("heading", { name: "Correction de texte" })).toBeVisible();
    // Le correcteur du navigateur est désactivé par défaut.
    await expect(page.locator(".cm-content")).toHaveAttribute("spellcheck", "false");
    await typeInEditor(page, "Les enfant jouent dans le jardin. Il à fini son travail.");
    const items = page.locator(".sugg-item");
    await expect(items.first()).toBeVisible({ timeout: 30_000 });
    expect(await items.count()).toBeGreaterThanOrEqual(2);

    // Navigation clavier entre signalements : la bulle de propositions s'affiche.
    await page.locator(".cm-content").press("Control+End");
    await page.keyboard.press("F8");
    await expect(page.locator(".cm-sugg-tooltip")).toBeVisible();
    // Sélection depuis la liste puis application de la première proposition au clavier.
    await page.locator(".sugg-item", { hasText: "enfant" }).click();
    await page.keyboard.press("Alt+1");
    await expect(page.locator(".cm-content")).toContainText("Les enfants jouent");

    // Annuler rétablit le texte initial.
    await page.getByRole("button", { name: "Annuler", exact: true }).click();
    await expect(page.locator(".cm-content")).toContainText("Les enfant jouent");

    // Comparaison avec la référence.
    await page.getByRole("button", { name: "Rétablir", exact: true }).click();
    await page.getByRole("button", { name: "Comparer avec la référence" }).click();
    await expect(page.locator(".compare ins")).toContainText("enfants");

    expect(external).toEqual([]);
  });

  test("ignorer un mot l'ajoute aux préférences locales", async ({ page }) => {
    await page.goto("/");
    await typeInEditor(page, "Le projet Zorglubix avance bien.");
    const item = page.locator(".sugg-item", { hasText: "Zorglubix" });
    await expect(item).toBeVisible({ timeout: 30_000 });
    await item.click();
    await page.getByRole("button", { name: "Ajouter au dictionnaire personnel" }).click();
    await expect(item).toBeHidden();
    const prefs = await page.evaluate(() => localStorage.getItem("correcteur.preferences.v1"));
    expect(prefs).toContain("Zorglubix");
    await page.goto("/dictionnaires");
    await expect(page.getByRole("cell", { name: "Zorglubix", exact: true })).toBeVisible();
  });

  test("accessibilité (axe) de la page de correction avec signalements", async ({ page }) => {
    await page.goto("/");
    await typeInEditor(page, "Les enfant jouent. Il à fini.");
    await expect(page.locator(".sugg-item").first()).toBeVisible({ timeout: 30_000 });
    const v = await axeViolations(page);
    expect(v, JSON.stringify(v, null, 1)).toEqual([]);
  });
});

for (const path of ["/documents", "/outils", "/dictionnaires", "/parametres", "/aide", "/a-propos", "/accessibilite", "/administration"]) {
  test(`accessibilité (axe) et absence de ressource distante : ${path}`, async ({ page, baseURL }) => {
    const external = trackExternal(page, baseURL!);
    await page.goto(path);
    await page.waitForLoadState("networkidle");
    const v = await axeViolations(page);
    expect(v, JSON.stringify(v, null, 1)).toEqual([]);
    expect(external).toEqual([]);
  });
}
