import { expect, test } from "@playwright/test";
import { readFile } from "node:fs/promises";
import { axeViolations, trackExternal } from "./helpers";

test("document texte : dépôt, analyse, décision et export fidèle", async ({ page }) => {
  await page.goto("/documents");
  const content = "Premier paragraphe avec une erreurr.\r\n\r\nLes enfant jouent dehors.\r\n";
  await page.locator('input[type="file"]').setInputFiles({
    name: "essai.txt",
    mimeType: "text/plain",
    buffer: Buffer.from(content, "utf-8"),
  });
  await expect(page.getByText("Prêt")).toBeVisible({ timeout: 60_000 });
  await page.getByRole("button", { name: /^Ouvrir/ }).click();
  await expect(page.getByRole("heading", { name: "essai.txt" })).toBeVisible();
  await page.getByRole("button", { name: /erreurr/ }).click();
  await page.locator(".detail-card .repl-list button").first().click();
  const [download] = await Promise.all([
    page.waitForEvent("download"),
    page.getByRole("button", { name: /Document corrigé/ }).click(),
  ]);
  const out = await readFile(await download.path(), "utf-8");
  // Seul le mot corrigé change ; les fins de ligne CRLF sont conservées.
  expect(out).toBe(content.replace("erreurr", "erreur"));
});

test("PDF : analyse du texte natif et copie annotée", async ({ page }) => {
  await page.goto("/documents");
  await page.locator('input[type="file"]').setInputFiles(new URL("./exemple.pdf", import.meta.url).pathname);
  await expect(page.getByText("Prêt")).toBeVisible({ timeout: 60_000 });
  await page.getByRole("button", { name: /^Ouvrir/ }).click();
  // Aperçu de mise en page (PDF.js) par défaut : page dessinée, signalement placé sur le mot.
  await expect(page.locator(".pdf-page canvas").first()).toBeVisible({ timeout: 30_000 });
  const mark = page.locator(".pdf-mark", { hasText: "" }).and(page.getByRole("button", { name: /^effectués/ }));
  await expect(mark).toBeVisible();
  const box = (await mark.boundingBox())!;
  const pageBox = (await page.locator(".pdf-page").first().boundingBox())!;
  expect(box.x).toBeGreaterThan(pageBox.x);
  expect(box.y).toBeGreaterThan(pageBox.y);
  expect(box.width).toBeGreaterThan(20);
  await mark.click();
  await page.locator(".detail-card .repl-list button").first().click();
  await expect(mark).toHaveClass(/is-decided/);
  await page.screenshot({ path: "test-results/pdf-apercu.png", fullPage: true });
  // Vue « Texte extrait » : segments et mention de la copie annotée.
  await page.getByRole("button", { name: "Texte extrait" }).click();
  await expect(page.getByText("Page 1, paragraphe 2").first()).toBeVisible();
  await expect(page.getByText(/les corrections retenues y sont surlignées et commentées/)).toBeVisible();
  await page.screenshot({ path: "test-results/pdf-document.png", fullPage: true });
  const [download] = await Promise.all([
    page.waitForEvent("download"),
    page.getByRole("button", { name: /Copie annotée/ }).click(),
  ]);
  // Nom du fichier vérifié par les tests de l’API (Chromium sans interface nomme « download » les blobs).
  const pdf = await readFile(await download.path(), "latin1");
  expect(pdf.startsWith("%PDF-")).toBe(true);
  expect(pdf).toContain("/Highlight");
  // Correction directe : le texte du PDF est remplacé là où c'est fiable, bilan affiché.
  const [direct] = await Promise.all([
    page.waitForEvent("download"),
    page.getByRole("button", { name: /PDF corrigé \(correction directe\)/ }).click(),
  ]);
  expect((await readFile(await direct.path(), "latin1")).startsWith("%PDF-")).toBe(true);
  await expect(page.getByText(/appliquée\(s\) directement dans le texte du PDF/)).toBeVisible();
  await page.locator("aside").filter({ hasText: "Exporter" }).screenshot({ path: "test-results/pdf-correction-directe.png" });
});

test("Word : aperçu de la mise en page rendu par LibreOffice", async ({ page, baseURL }) => {
  const external = trackExternal(page, baseURL!);
  await page.goto("/documents");
  await page.locator('input[type="file"]').setInputFiles(new URL("./exemple.docx", import.meta.url).pathname);
  await expect(page.getByText("Prêt")).toBeVisible({ timeout: 60_000 });
  await page.getByRole("button", { name: /^Ouvrir/ }).click();
  await expect(page.locator(".pdf-page canvas").first()).toBeVisible({ timeout: 60_000 });
  await expect(page.getByText(/Aperçu de la mise en page produit par LibreOffice/)).toBeVisible();
  const marks = page.locator("button.pdf-mark");
  await expect(marks.first()).toBeVisible();
  // Le signalement sélectionné depuis la liste est mis en évidence dans l'aperçu.
  await page.getByRole("button", { name: "Suivant" }).click();
  await expect(page.locator(".pdf-mark.is-selected").first()).toBeVisible();
  await page.screenshot({ path: "test-results/docx-apercu.png", fullPage: true });
  expect(await axeViolations(page)).toEqual([]);
  expect(external).toEqual([]); // PDF.js, ses polices et tables : servis localement
});

test("Excel : grande feuille parcourue par pages, la grille suit la suggestion choisie", async ({ page }) => {
  await page.goto("/documents");
  await page.locator('input[type="file"]').setInputFiles(new URL("./grande-grille.xlsx", import.meta.url).pathname);
  await expect(page.getByText("Prêt")).toBeVisible({ timeout: 60_000 });
  await page.getByRole("button", { name: /^Ouvrir/ }).click();
  const grid = page.locator("table.sheet-grid");
  await expect(grid).toBeVisible();
  const pager = page.getByRole("navigation", { name: "Parcourir la feuille" });
  await expect(pager).toContainText("Lignes 1 à 500 sur 700, colonnes A à BH sur BZ.");
  await expect(pager.getByRole("button", { name: "Lignes précédentes" })).toBeDisabled();
  await pager.getByRole("button", { name: "Lignes suivantes" }).click();
  await expect(pager).toContainText("Lignes 501 à 700 sur 700");
  await expect(grid.getByRole("rowheader", { name: "700" })).toBeVisible();
  await pager.getByRole("button", { name: "Colonnes suivantes" }).click();
  await expect(grid.getByRole("columnheader", { name: "BZ" })).toBeVisible();
  await pager.getByRole("button", { name: "Lignes précédentes" }).click();
  await pager.getByRole("button", { name: "Colonnes précédentes" }).click();
  await expect(pager).toContainText("Lignes 1 à 500");
  // Aller à la dernière suggestion (ligne 700) ramène la fenêtre sur sa cellule.
  await page.locator(".side-nav").getByRole("button", { name: "Précédent" }).click();
  await expect(pager).toContainText("Lignes 501 à 700");
  await expect(grid.getByRole("button", { name: /^eror/ })).toBeVisible();
  expect(await axeViolations(page)).toEqual([]);
});

test("Excel : grille par feuille et par cellule, puis mise en page", async ({ page }) => {
  await page.goto("/documents");
  await page.locator('input[type="file"]').setInputFiles(new URL("./exemple.xlsx", import.meta.url).pathname);
  await expect(page.getByText("Prêt")).toBeVisible({ timeout: 60_000 });
  await page.getByRole("button", { name: /^Ouvrir/ }).click();
  const grid = page.locator("table.sheet-grid");
  await expect(grid).toBeVisible();
  await expect(page.getByRole("button", { name: "Grille" })).toHaveAttribute("aria-pressed", "true");
  // En-têtes de colonnes et de lignes, valeur non analysée en place, cellule de texte signalée.
  await expect(grid.getByRole("columnheader", { name: "C" })).toBeVisible();
  await expect(grid.locator("tbody tr").nth(0).locator("td").nth(1)).toHaveText("SNCF");
  await expect(grid.locator("tbody tr").nth(0).locator("td").nth(2)).toHaveText("12.5");
  const cellC2 = grid.locator("tbody tr").nth(1).locator("td").nth(2);
  await expect(cellC2).toContainText("Un texte en ligne");
  await cellC2.getByRole("button", { name: /^eror/ }).click();
  await expect(page.locator(".detail-card")).toContainText("eror");
  await page.screenshot({ path: "test-results/xlsx-grille.png", fullPage: true });
  expect(await axeViolations(page)).toEqual([]);
  await page.getByRole("button", { name: "Mise en page" }).click();
  await expect(page.locator(".pdf-page canvas").first()).toBeVisible({ timeout: 60_000 });
  await page.screenshot({ path: "test-results/xlsx-apercu.png", fullPage: true });
});
