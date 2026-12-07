import { expect, test } from "@playwright/test";
import { axeViolations, typeInEditor } from "./helpers";

/**
 * Relecture par modèle de langue : le service facultatif est simulé (configuration et réponse de
 * l'API interceptées), l'interface est testée seule, y compris l'accessibilité du panneau.
 */
test("relecture par modèle de langue : proposition appliquée ou ignorée", async ({ page }) => {
  await page.route("**/api/v1/config", async (route) => {
    const r = await route.fetch();
    const cfg = await r.json();
    cfg.features.relecture_ia = true;
    cfg.limits.relecture_ia_max_chars = 3000;
    await route.fulfill({ response: r, json: cfg });
  });
  let mode = "";
  await page.route("**/api/v1/relecture", async (route) => {
    const body = route.request().postDataJSON();
    mode = body.mode;
    const t: string = body.text;
    const mods = [
      ["dossier", "dossiers"],
      ["vient", "vienne"],
    ].map(([o, r]) => ({ start: t.indexOf(o), end: t.indexOf(o) + o.length, original: o, replacement: r }));
    await route.fulfill({ json: { modifications: mods, paragraphes_ignores: 0, modele: "simulé", secondes: 1.2 } });
  });
  await page.goto("/");
  await typeInEditor(page, "Les dossier sont prêts. Il faut qu’il vient demain.");
  const panel = page.getByRole("region", { name: /Relecture par modèle de langue/ });
  await panel.getByText("Style").click();
  await panel.getByRole("button", { name: "Relire le texte ou la sélection" }).click();
  await expect(panel.getByText("2 propositions en 1,2 s.")).toBeVisible();
  expect(mode).toBe("style");

  await panel.getByRole("button", { name: "Appliquer : remplacer « dossier » par « dossiers »" }).click();
  await expect(page.locator(".cm-content")).toContainText("Les dossiers sont prêts.");
  // La seconde proposition reste applicable après le décalage du texte.
  await panel.getByRole("button", { name: "Appliquer : remplacer « vient » par « vienne »" }).click();
  await expect(page.locator(".cm-content")).toContainText("qu’il vienne demain.");
  await expect(panel.getByRole("button", { name: /^Appliquer/ })).toHaveCount(0);

  const violations = await axeViolations(page);
  expect(violations).toEqual([]);
});
