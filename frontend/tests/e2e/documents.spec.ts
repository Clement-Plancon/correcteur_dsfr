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
