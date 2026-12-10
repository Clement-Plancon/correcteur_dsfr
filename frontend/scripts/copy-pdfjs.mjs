// Copie locale des ressources de PDF.js (Apache-2.0) : tables de caractères, polices standard,
// décodeurs d'images et profils de couleur. L'aperçu des PDF ne charge rien depuis Internet.
import { cpSync, mkdirSync, rmSync } from "node:fs";
import { createRequire } from "node:module";
import { dirname, join } from "node:path";

const require = createRequire(import.meta.url);
const src = dirname(require.resolve("pdfjs-dist/package.json"));
const dest = new URL("../public/pdfjs/", import.meta.url).pathname;
rmSync(dest, { recursive: true, force: true });
mkdirSync(dest, { recursive: true });
for (const d of ["cmaps", "standard_fonts", "iccs"]) cpSync(join(src, d), join(dest, d), { recursive: true });
// Décodeurs JBIG2 et JPEG 2000 ; l'interpréteur JavaScript (quickjs) n'est pas copié : les scripts
// des PDF ne sont jamais exécutés.
cpSync(join(src, "wasm"), join(dest, "wasm"), { recursive: true, filter: (p) => !p.includes("quickjs") });
cpSync(join(src, "LICENSE"), join(dest, "LICENSE"));
