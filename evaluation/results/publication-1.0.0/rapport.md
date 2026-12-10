# Validation release — ÉCHEC

- Commit : `1bf1dbac23dd55bb9a1d8afb4feda0c7fd6c49c4` (arbre `935d9c457880c0611259661a54d2966b694aa2d1`, source `HEAD`)
- Date : 2026-12-10T09:28:30+00:00 ; durée totale : 3614 s
- Machine : Linux-6.18.44-fc-v1478-x86_64-with-glibc2.39, 4 processeurs, 15.7 Go, Docker 29.9.3
- Configuration testée : {"BASE_IMAGE": "mirror.gcr.io/library/debian:trixie-slim", "NODE_IMAGE": "mirror.gcr.io/library/node:22-trixie-slim", "OCR_ENABLED": "true", "VERSION": "1.0.0", "WEB_PORT": "38031", "REGISTRY": "validation.local/935d9c457880/", "COMPOSE_PROFILES": "conversion", "CONVERTER_ENABLED": "true", "COMPOSE_COMPLEMENTS": ""}
- Totaux : 35 réussis, 1 en échec, 1 non exécutés

## Contrôles bloquants

- Installation vierge (démon isolé sans réseau), parcours, formats, sauvegarde, restauration, redémarrage, désinstallation : échec
- Mise à jour depuis la version précédente et retour arrière : non exécuté (installation vierge en échec)

## Étapes

| Étape | Catégorie | Résultat | Durée (s) | Commande ou raison |
|---|---|---|---|---|
| Dépendances de l'API (uv.lock) | obligatoire | réussi | 1.0 | `bash -c uv sync --frozen --offline -q 2>/dev/null || uv sync --frozen -q` |
| Dépendances de l'interface (package-lock.json identique, réutilisé) | obligatoire | réussi | 0.3 | `bash -c ln -s "$0/frontend/node_modules" node_modules && npm run -s postinstall <dépôt>` |
| Détection de secrets | obligatoire | réussi | 0.7 | `python3 scripts/detecter-secrets.py --liste <dépôt>/build/validation/release-1bf1dbac23-20261210-082816/fichiers.txt` |
| Configurations (Compose, scripts, JSON) | obligatoire | réussi | 2.5 | `scripts/verifier-configurations.sh` |
| Analyse des scripts shell (shellcheck) | obligatoire | réussi | 1.7 | `bash -c shellcheck -S warning scripts/*.sh .githooks/* evaluation/*.sh services/*/*.sh` |
| Analyse statique Python (ruff) | obligatoire | réussi | 0.1 | `uv run --frozen ruff check correcteur tests ../scripts ../evaluation` |
| Types TypeScript (tsc) | obligatoire | réussi | 3.3 | `npx tsc -b --noEmit` |
| Tests unitaires de l'interface (vitest) | obligatoire | réussi | 0.8 | `npx vitest run` |
| Tests complets de l'API (pytest, sans test ignoré) | obligatoire | réussi | 65.1 | `bash -c uv run --frozen pytest -q -p no:cacheprovider --junitxml="$0/pytest.xml" -rs <dépôt>/build/validation/release-1bf` |
| Aucun test de l'API ignoré (outils requis présents) | obligatoire | réussi | 0.0 | `junit_sans_ignores <dépôt>/build/validation/release-1bf1dbac23-20261210-082816/pytest.xml` |
| Construction de l'interface (vite build) | obligatoire | réussi | 10.7 | `npm run -s build` |
| Audit des dépendances Python et npm (base OSV) | en_ligne | réussi | 1.3 | `bash -c        mkdir -p "$0/sbom" &&       (cd backend && uv export --frozen --no-dev --no-emit-project --format cyclonedx1.5 --preview-feat` |
| Configuration de la pile de test (projet correcteur-val-1bf1dbac23-18475) | obligatoire | réussi | 0.2 | `scripts/lib-pile-test.sh configurer` |
| Construction des images (complète, sans cache) | obligatoire | réussi | 324.1 | `scripts/lib-pile-test.sh construire` |
| Démarrage de la pile et healthchecks | obligatoire | réussi | 12.1 | `scripts/lib-pile-test.sh demarrer` |
| Isolation réseau, confidentialité des journaux, hors ligne (verify-airgap) | obligatoire | réussi | 22.1 | `scripts/verify-airgap.sh` |
| Documents : parcours et fidélité des exports de chaque format | obligatoire | réussi | 31.0 | `uv run --frozen python ../scripts/verifier-formats.py --base http://127.0.0.1:38031 --sortie <dépôt>/build/validation/rel` |
| Parcours de bout en bout (Playwright) | obligatoire | réussi | 61.5 | `env E2E_BASE_URL=http://127.0.0.1:38031 E2E_ADMIN_TOKEN=<masqué> PW_CHROMIUM_PATH=/opt/pw-browsers/chromium npx playwright test --trace off ` |
| Accessibilité automatisée (axe, Playwright) | obligatoire | réussi | 14.5 | `env E2E_BASE_URL=http://127.0.0.1:38031 E2E_ADMIN_TOKEN=<masqué> PW_CHROMIUM_PATH=/opt/pw-browsers/chromium npx playwright test --trace off ` |
| Non-régression linguistique (corpus dev, moteurs réels) | obligatoire | réussi | 71.4 | `scripts/lib-pile-test.sh banc` |
| Test de charge (paliers 5, 10, 20 utilisateurs ; 5 documents) | obligatoire | réussi | 123.3 | `uv run --frozen python ../scripts/charge.py --base http://127.0.0.1:38031 --paliers 5,10,20 --duree 30 --documents 5 --projet correcteur-val` |
| Bancs linguistiques finaux (dev et test, toutes configurations, performances) | obligatoire | réussi | 776.3 | `scripts/lib-pile-test.sh bancs-finaux` |
| Fonction facultative : auth | obligatoire | réussi | 14.3 | `scripts/lib-pile-test.sh option auth` |
| Fonction facultative : lexique | obligatoire | réussi | 13.7 | `scripts/lib-pile-test.sh option lexique` |
| Fonction facultative : ocr-best | obligatoire | réussi | 41.3 | `scripts/lib-pile-test.sh option ocr-best` |
| Fonction facultative : ngrams | obligatoire | réussi | 18.6 | `scripts/lib-pile-test.sh option ngrams` |
| Fonction facultative : ia | obligatoire | réussi | 19.0 | `scripts/lib-pile-test.sh option ia` |
| Paquet hors ligne (démon isolé, noms définitifs, SBOM, sommes de contrôle) | obligatoire | réussi | 62.0 | `scripts/lib-release-paquet.sh <dépôt>/build/validation/release-1bf1dbac23-20261210-082816/paquet` |
| Nomenclatures logicielles présentes (API, interface, chaque image) | obligatoire | réussi | 0.0 | `bash -c ls "$0"/api-python.cdx.json "$0"/web-npm.cdx.json && [ "$(ls "$0"/image-*.cdx.json | wc -l)" -ge 6 ] <dépôt>/buil` |
| Inventaire des licences | obligatoire | réussi | 0.1 | `backend/.venv/bin/python scripts/inventaire-licences.py <dépôt>/build/validation/release-1bf1dbac23-20261210-082816/paque` |
| Audit des images et dépendances livrées (Debian, Java, Python, npm ; base OSV) | en_ligne | réussi | 9.0 | `bash -c python3 scripts/audit-vulnerabilites.py "$0"/*.cdx.json --sortie "$1/audit-images.json" <dépôt>/build/validation/` |
| Installation vierge (démon isolé sans réseau), parcours, formats, sauvegarde, restauration, redémarrage, désinstallation | obligatoire | **ÉCHEC** | 80.2 | `env E2E=1 FORMATS=1 OPERATIONS=1 PAQUET_PRECEDENT=<données>/p` |
| Mise à jour depuis la version précédente et retour arrière | obligatoire | non exécuté | 0 | installation vierge en échec |
| Paquet des sources correspondantes des composants tiers (toutes sources jointes) | obligatoire | réussi | 1804.2 | `python3 scripts/export-sources.py <dépôt>/build/validation/release-1bf1dbac23-20261210-082816/paquet/correcteur-1.0.0/sbo` |
| Cohérence des numéros de version | obligatoire | réussi | 0.1 | `scripts/controle-versions.sh` |
| Documentation (liens, fichiers cités, aucune CI distante) | obligatoire | réussi | 0.1 | `python3 scripts/controle-docs.py --liste <dépôt>/build/validation/release-1bf1dbac23-20261210-082816/fichiers.txt` |
| Aucun workflow d'intégration continue distante | obligatoire | réussi | 0.0 | `bash -c ! ls .github/workflows/* 2>/dev/null | grep -q .` |

Journaux : `journaux/<étape>.log` (données de test synthétiques uniquement).
