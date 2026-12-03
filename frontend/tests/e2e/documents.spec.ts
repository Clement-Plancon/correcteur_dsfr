import { expect, test } from "@playwright/test";
import { readFile } from "node:fs/promises";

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
  await expect(page.getByText("Page 1, paragraphe 2").first()).toBeVisible();
  await expect(page.getByText(/les corrections retenues y sont surlignées et commentées/)).toBeVisible();
  await page.getByRole("button", { name: /effectués/ }).first().click();
  await page.locator(".detail-card .repl-list button").first().click();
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
