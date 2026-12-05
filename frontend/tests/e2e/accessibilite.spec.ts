import { type Page, expect, test } from "@playwright/test";
import { readFileSync } from "node:fs";
import { axeViolations } from "./helpers";

/** Avance au clavier (Tab) jusqu'à l'élément attendu ; échoue s'il n'est pas atteignable. */
async function tabTo(page: Page, name: RegExp, max = 120) {
  for (let i = 0; i < max; i++) {
    await page.keyboard.press("Tab");
    const label = await page.evaluate(() => {
      const el = document.activeElement as HTMLElement | null;
      return el ? (el.innerText || el.getAttribute("aria-label") || el.getAttribute("title") || "").trim() : "";
    });
    if (name.test(label)) return;
  }
  throw new Error(`élément non atteignable au clavier : ${name}`);
}

const CONTENT = "Premier paragraphe avec une erreurr.\n\nLes enfant jouent dehors.\n";

async function deposer(page: Page) {
  await page.goto("/documents");
  await page.locator('input[type="file"]').setInputFiles({
    name: "clavier.txt",
    mimeType: "text/plain",
    buffer: Buffer.from(CONTENT, "utf-8"),
  });
  await expect(page.getByText("Prêt")).toBeVisible({ timeout: 60_000 });
}

test("axe : espace de travail d'un document avec signalements", async ({ page }) => {
  await deposer(page);
  let v = await axeViolations(page);
  expect(v, JSON.stringify(v, null, 1)).toEqual([]);
  await page.getByRole("button", { name: /^Ouvrir/ }).click();
  await page.getByRole("button", { name: /erreurr/ }).click();
  await expect(page.locator(".detail-card")).toBeVisible();
  v = await axeViolations(page);
  expect(v, JSON.stringify(v, null, 1)).toEqual([]);
});

test("parcours clavier : document déposé, signalement choisi, correction, export", async ({ page }) => {
  await deposer(page);
  await page.locator("body").focus();
  await tabTo(page, /^Ouvrir/);
  await page.keyboard.press("Enter");
  await expect(page.getByRole("heading", { name: "clavier.txt" })).toBeVisible();
  await tabTo(page, /erreurr/);
  await page.keyboard.press("Enter");
  await tabTo(page, /^erreur$/);
  await page.keyboard.press("Enter");
  await tabTo(page, /Document corrigé/);
  const [download] = await Promise.all([page.waitForEvent("download"), page.keyboard.press("Enter")]);
  const { readFile } = await import("node:fs/promises");
  expect(await readFile(await download.path(), "utf-8")).toBe(CONTENT.replace("erreurr", "erreur"));
});

test("parcours clavier : lien d'évitement, saisie, signalement, correction, téléchargement", async ({ page }) => {
  await page.goto("/");
  await page.keyboard.press("Tab");
  await expect(page.locator(":focus")).toHaveText("Contenu");
  await page.keyboard.press("Enter");
  // L'éditeur est atteint au clavier depuis le contenu principal.
  for (let i = 0; i < 40 && !(await page.evaluate(() => document.activeElement?.classList.contains("cm-content"))); i++) {
    await page.keyboard.press("Tab");
  }
  await expect(page.locator(".cm-content")).toBeFocused();
  await page.keyboard.insertText("Les enfant jouent dans le jardin.");
  await expect(page.locator(".sugg-item").first()).toBeVisible({ timeout: 30_000 });
  await page.keyboard.press("Control+Home");
  await page.keyboard.press("F8");
  await expect(page.locator(".cm-sugg-tooltip")).toBeVisible();
  await page.keyboard.press("Alt+1");
  await expect(page.locator(".cm-content")).toContainText("Les enfants jouent");
  await page.locator(".cm-content").focus();
  await tabTo(page, /^Télécharger$/);
  const [download] = await Promise.all([page.waitForEvent("download"), page.keyboard.press("Enter")]);
  const { readFile } = await import("node:fs/promises");
  expect(await readFile(await download.path(), "utf-8")).toContain("Les enfants jouent");
});

// Jeton lu dans deploy/secrets/admin_token (pile Docker) ou E2E_ADMIN_TOKEN ; test ignoré sinon.
const ADMIN_TOKEN = (() => {
  if (process.env.E2E_ADMIN_TOKEN) return process.env.E2E_ADMIN_TOKEN;
  try {
    return readFileSync(new URL("../../../deploy/secrets/admin_token", import.meta.url), "utf-8").trim();
  } catch {
    return "";
  }
})();

test("axe et clavier : administration connectée", async ({ page }) => {
  test.skip(!ADMIN_TOKEN, "jeton d'administration indisponible");
  await page.goto("/administration");
  await page.getByLabel("Jeton d’administration").focus();
  await page.keyboard.insertText(ADMIN_TOKEN);
  await page.keyboard.press("Enter");
  await expect(page.getByRole("button", { name: "Se déconnecter" })).toBeVisible();
  await expect(page.locator("#adm-etat")).toBeVisible();
  const v = await axeViolations(page);
  expect(v, JSON.stringify(v, null, 1)).toEqual([]);
});

test.describe("thème sombre", () => {
  test.use({ colorScheme: "dark" });
  for (const path of ["/", "/documents", "/outils", "/dictionnaires", "/parametres", "/aide"]) {
    test(`axe en thème sombre : ${path}`, async ({ page }) => {
      await page.goto(path);
      await page.waitForLoadState("networkidle");
      await expect(page.locator("html")).toHaveAttribute("data-fr-theme", "dark");
      const v = await axeViolations(page);
      expect(v, JSON.stringify(v, null, 1)).toEqual([]);
    });
  }
});
