import { defineConfig } from "@playwright/test";

/**
 * Tests de bout en bout. Prérequis : l'API et les moteurs démarrés (docker compose ou services locaux),
 * l'API étant joignable par le proxy de `vite preview` (127.0.0.1:8000), ou E2E_BASE_URL pointant vers
 * une instance complète (par exemple http://127.0.0.1:8080 avec docker compose).
 */
export default defineConfig({
  testDir: "tests/e2e",
  timeout: 60_000,
  retries: 0,
  workers: 1,
  reporter: [["list"]],
  use: {
    baseURL: process.env.E2E_BASE_URL ?? "http://127.0.0.1:4173",
    locale: "fr-FR",
    trace: "off",
    // Navigateur préinstallé éventuel (environnements sans téléchargement) : PW_CHROMIUM_PATH=/chemin/chrome
    launchOptions: process.env.PW_CHROMIUM_PATH ? { executablePath: process.env.PW_CHROMIUM_PATH } : {},
  },
  webServer: process.env.E2E_BASE_URL
    ? undefined
    : { command: "npx vite preview --port 4173 --strictPort", port: 4173, reuseExistingServer: true },
});
