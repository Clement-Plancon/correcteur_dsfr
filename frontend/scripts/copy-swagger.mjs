// Copie locale de Swagger UI (Apache-2.0) : la documentation de l'API ne charge rien depuis Internet.
import { copyFileSync, mkdirSync } from "node:fs";
import { createRequire } from "node:module";
import { dirname, join } from "node:path";

const require = createRequire(import.meta.url);
const src = dirname(require.resolve("swagger-ui-dist/package.json"));
const dest = new URL("../public/api-docs/vendor/", import.meta.url).pathname;
mkdirSync(dest, { recursive: true });
for (const f of ["swagger-ui-bundle.js", "swagger-ui.css", "LICENSE", "NOTICE"]) copyFileSync(join(src, f), join(dest, f));
