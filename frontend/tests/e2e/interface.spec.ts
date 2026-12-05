import { expect, test } from "@playwright/test";

/**
 * Audit de l'interface : chaque bouton ou lien visible a un nom accessible et un libellé
 * entièrement affiché (aucun libellé tronqué, aucune icône seule par accident), et chaque lien
 * interne mène à une page existante.
 */
const PAGES = ["/", "/documents", "/outils", "/dictionnaires", "/parametres", "/aide", "/a-propos", "/accessibilite", "/administration"];

for (const path of PAGES) {
  test(`boutons et liens lisibles : ${path}`, async ({ page }) => {
    await page.goto(path);
    await page.waitForLoadState("networkidle");
    const problems = await page.evaluate(() => {
      const out: string[] = [];
      const els = document.querySelectorAll<HTMLElement>("button, a[href], label.fr-btn, [role=button]");
      for (const el of els) {
        const r = el.getBoundingClientRect();
        // Élément non affiché (onglet inactif, fenêtre fermée…).
        if (r.width === 0 || r.height === 0 || !el.checkVisibility({ visibilityProperty: true })) continue;
        const text = (el.innerText || "").trim();
        const name = text || el.getAttribute("aria-label") || el.getAttribute("title") || "";
        if (!name && !el.querySelector("img[alt]:not([alt=''])")) out.push(`sans nom : ${el.outerHTML.slice(0, 120)}`);
        // Libellé présent mais masqué par la mise en forme (bouton réduit à son icône).
        if (text && el.classList.contains("fr-btn") && el.scrollWidth > el.clientWidth + 1) {
          out.push(`libellé tronqué : « ${text} »`);
        }
      }
      return out;
    });
    expect(problems).toEqual([]);
  });
}

test("liens internes valides", async ({ page, request }) => {
  const seen = new Set<string>();
  for (const path of PAGES) {
    await page.goto(path);
    await page.waitForLoadState("networkidle");
    const hrefs = await page.$$eval("a[href]", (as) => as.map((a) => (a as HTMLAnchorElement).href));
    for (const h of hrefs) {
      const u = new URL(h);
      if (u.origin !== new URL(page.url()).origin || seen.has(u.pathname)) continue;
      seen.add(u.pathname);
    }
  }
  for (const p of seen) {
    const r = await request.get(p);
    expect(r.status(), p).toBeLessThan(400);
  }
  // Chaque route de l'application affiche un titre de page (pas de page blanche ni d'erreur).
  for (const p of [...seen].filter((p) => !p.startsWith("/api"))) {
    await page.goto(p);
    await expect(page.locator("main h1"), p).toBeVisible();
  }
});
