import { expect, test } from "@playwright/test";
import { typeInEditor } from "./helpers";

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

/**
 * RGAA 10.11 (affichage sans défilement horizontal à 320 px de large, équivalent d'un zoom de 400 %)
 * et 10.12 (espacement du texte augmenté sans perte de contenu) : contrôles automatisables ; ils ne
 * remplacent pas l'examen humain de la lisibilité.
 */
const ESPACEMENT_RGAA = `* { line-height: 1.5 !important; letter-spacing: 0.12em !important;
  word-spacing: 0.16em !important; } p { margin-bottom: 2em !important; }`;

test.describe("affichage étroit (320 px)", () => {
  test.use({ viewport: { width: 320, height: 640 } });
  for (const path of PAGES) {
    test(`sans défilement horizontal, espacement augmenté : ${path}`, async ({ page }) => {
      await page.goto(path);
      await page.waitForLoadState("networkidle");
      const libellesCoupes = () =>
        page.evaluate(() =>
          [...document.querySelectorAll<HTMLElement>(".fr-btn")]
            .filter((el) => el.checkVisibility() && el.getBoundingClientRect().width > 0)
            .filter((el) => el.scrollWidth > el.clientWidth + 1 && getComputedStyle(el).overflow === "hidden")
            .map((el) => (el.innerText || "").trim()),
        );
      // Boutons réduits à leur icône par le DSFR lui-même (menu mobile) : exclus de la comparaison.
      const avant = new Set(await libellesCoupes());
      await page.addStyleTag({ content: ESPACEMENT_RGAA });
      const debord = await page.evaluate(() => document.documentElement.scrollWidth - document.documentElement.clientWidth);
      expect(debord, "défilement horizontal de la page").toBeLessThanOrEqual(1);
      // Aucun libellé de bouton coupé du fait de l'espacement augmenté.
      const coupes = (await libellesCoupes()).filter((t) => !avant.has(t));
      expect(coupes).toEqual([]);
    });
  }
  test("sans défilement horizontal : correction avec signalements et détail ouvert", async ({ page }) => {
    await page.goto("/");
    await typeInEditor(page, "Les enfant jouent. Il à fini.");
    await page.locator(".sugg-item").first().click({ timeout: 30_000 });
    await page.addStyleTag({ content: ESPACEMENT_RGAA });
    const debord = await page.evaluate(() => document.documentElement.scrollWidth - document.documentElement.clientWidth);
    expect(debord).toBeLessThanOrEqual(1);
  });
});

test("RGAA 8.3, 8.5, 8.6 : langue déclarée et titre propre à chaque page", async ({ page }) => {
  const titres = new Set<string>();
  for (const path of PAGES) {
    await page.goto(path);
    await expect(page.locator("html")).toHaveAttribute("lang", "fr");
    const titre = await page.title();
    expect(titre, path).not.toMatch(/Page introuvable/);
    titres.add(titre);
  }
  expect(titres.size).toBe(PAGES.length);
});
