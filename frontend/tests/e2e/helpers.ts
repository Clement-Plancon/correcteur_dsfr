import { type Page, expect } from "@playwright/test";
import { readFileSync } from "node:fs";
import { createRequire } from "node:module";

const require = createRequire(import.meta.url);
const AXE = readFileSync(require.resolve("axe-core/axe.min.js"), "utf-8");

/** Enregistre toute requête sortant de l'origine testée (l'application doit fonctionner hors ligne). */
export function trackExternal(page: Page, baseURL: string) {
  const origin = new URL(baseURL).origin;
  const external: string[] = [];
  page.on("request", (r) => {
    const u = r.url();
    if (!u.startsWith(origin) && !u.startsWith("data:") && !u.startsWith("blob:")) external.push(u);
  });
  return external;
}

export async function axeViolations(page: Page) {
  // Évaluation directe : n'exige pas d'assouplir la politique CSP de la page.
  await page.evaluate(AXE);
  const res = await page.evaluate(async () => {
    // @ts-expect-error axe injecté dans la page
    const r = await window.axe.run(document, { runOnly: { type: "tag", values: ["wcag2a", "wcag2aa", "wcag21a", "wcag21aa"] } });
    return r.violations.map((v: { id: string; impact: string; nodes: { target: string[] }[] }) => ({
      id: v.id,
      impact: v.impact,
      targets: v.nodes.slice(0, 3).map((n) => n.target.join(" ")),
    }));
  });
  return res as { id: string; impact: string; targets: string[] }[];
}

export async function typeInEditor(page: Page, text: string) {
  await page.locator(".cm-content").click();
  await page.keyboard.insertText(text);
}

export async function waitForAnalysis(page: Page) {
  await expect(page.getByText("Analyse en cours…").first()).toBeHidden({ timeout: 30_000 });
  await page.waitForTimeout(200);
}
