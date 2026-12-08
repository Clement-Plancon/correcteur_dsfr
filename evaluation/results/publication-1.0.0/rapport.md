# Validation release — réussie

- Commit : `0bac50c65b3f9a44b19cbb6b897922121b42884d` (arbre `c5b1ef26fde4c105a36cd46c5459ab8d26948175`, source `HEAD`)
- Date : 2026-12-08T10:06:27+00:00 ; durée totale : 1730 s
- Machine : Linux-6.18.44-fc-v1362-x86_64-with-glibc2.39, 4 processeurs, 15.7 Go, Docker 29.9.3
- Configuration testée : {"BASE_IMAGE": "mirror.gcr.io/library/debian:trixie-slim", "NODE_IMAGE": "mirror.gcr.io/library/node:22-trixie-slim", "OCR_ENABLED": "true", "VERSION": "1.0.0", "WEB_PORT": "43625", "REGISTRY": "validation.local/c5b1ef26fde4/", "COMPOSE_PROFILES": "conversion", "CONVERTER_ENABLED": "true", "COMPOSE_COMPLEMENTS": ""}
- Totaux : 35 réussis, 0 en échec, 1 non exécutés

## Étapes

| Étape | Catégorie | Résultat | Durée (s) | Commande ou raison |
|---|---|---|---|---|
| Dépendances de l'API (uv.lock) | obligatoire | réussi | 0.9 | `bash -c uv sync --frozen --offline -q 2>/dev/null || uv sync --frozen -q` |
| Dépendances de l'interface (package-lock.json identique, réutilisé) | obligatoire | réussi | 0.4 | `bash -c ln -s "$0/frontend/node_modules" node_modules && npm run -s postinstall <racine>` |
| Détection de secrets | obligatoire | réussi | 0.4 | `python3 scripts/detecter-secrets.py --liste build/validation/release-0bac50c65b-20261208-093737/fichiers.txt` |
| Configurations (Compose, scripts, JSON) | obligatoire | réussi | 0.9 | `scripts/verifier-configurations.sh` |
| Analyse des scripts shell (shellcheck) | facultatif | non exécuté | 0 | shellcheck non installé |
| Analyse statique Python (ruff) | obligatoire | réussi | 0.1 | `uv run --frozen ruff check correcteur tests ../scripts ../evaluation` |
| Types TypeScript (tsc) | obligatoire | réussi | 3.9 | `npx tsc -b --noEmit` |
| Tests unitaires de l'interface (vitest) | obligatoire | réussi | 0.9 | `npx vitest run` |
| Tests complets de l'API (pytest, sans test ignoré) | obligatoire | réussi | 66.8 | `bash -c uv run --frozen pytest -q -p no:cacheprovider --junitxml="$0/pytest.xml" -rs build/validation/release-0ba` |
| Aucun test de l'API ignoré (outils requis présents) | obligatoire | réussi | 0.0 | `junit_sans_ignores build/validation/release-0bac50c65b-20261208-093737/pytest.xml` |
| Construction de l'interface (vite build) | obligatoire | réussi | 10.2 | `npm run -s build` |
| Audit des dépendances Python et npm (base OSV) | en_ligne | réussi | 0.6 | `bash -c        mkdir -p "$0/sbom" &&       (cd backend && uv export --frozen --no-dev --no-emit-project --format cyclonedx1.5 --preview-feat` |
| Configuration de la pile de test (projet correcteur-val-0bac50c65b-28653) | obligatoire | réussi | 0.2 | `scripts/lib-pile-test.sh configurer` |
| Construction des images (complète, sans cache) | obligatoire | réussi | 91.7 | `scripts/lib-pile-test.sh construire` |
| Démarrage de la pile et healthchecks | obligatoire | réussi | 12.1 | `scripts/lib-pile-test.sh demarrer` |
| Isolation réseau, confidentialité des journaux, hors ligne (verify-airgap) | obligatoire | réussi | 22.6 | `scripts/verify-airgap.sh` |
| Documents : parcours et fidélité des exports de chaque format | obligatoire | réussi | 32.8 | `uv run --frozen python ../scripts/verifier-formats.py --base http://127.0.0.1:43625 --sortie build/validation/rel` |
| Parcours de bout en bout (Playwright) | obligatoire | réussi | 58.2 | `env E2E_BASE_URL=http://127.0.0.1:43625 E2E_ADMIN_TOKEN=<masqué> PW_CHROMIUM_PATH=/opt/pw-browsers/chromium n` |
| Accessibilité automatisée (axe, Playwright) | obligatoire | réussi | 15.4 | `env E2E_BASE_URL=http://127.0.0.1:43625 E2E_ADMIN_TOKEN=<masqué> PW_CHROMIUM_PATH=/opt/pw-browsers/chromium n` |
| Non-régression linguistique (corpus dev, moteurs réels) | obligatoire | réussi | 70.4 | `scripts/lib-pile-test.sh banc` |
| Test de charge (paliers 5, 10, 20 utilisateurs ; 5 documents) | obligatoire | réussi | 122.9 | `uv run --frozen python ../scripts/charge.py --base http://127.0.0.1:43625 --paliers 5,10,20 --duree 30 --documents 5 --projet correcteur-val` |
| Bancs linguistiques finaux (dev et test, toutes configurations, performances) | obligatoire | réussi | 664.4 | `scripts/lib-pile-test.sh bancs-finaux` |
| Fonction facultative : auth | obligatoire | réussi | 14.4 | `scripts/lib-pile-test.sh option auth` |
| Fonction facultative : lexique | obligatoire | réussi | 13.9 | `scripts/lib-pile-test.sh option lexique` |
| Fonction facultative : ocr-best | obligatoire | réussi | 43.4 | `scripts/lib-pile-test.sh option ocr-best` |
| Fonction facultative : ngrams | obligatoire | réussi | 20.0 | `scripts/lib-pile-test.sh option ngrams` |
| Fonction facultative : ia | obligatoire | réussi | 23.9 | `scripts/lib-pile-test.sh option ia` |
| Paquet hors ligne (démon isolé, noms définitifs, SBOM, sommes de contrôle) | obligatoire | réussi | 70.8 | `scripts/lib-release-paquet.sh build/validation/release-0bac50c65b-20261208-093737/paquet` |
| Nomenclatures logicielles présentes (API, interface, chaque image) | obligatoire | réussi | 0.0 | `bash -c ls "$0"/api-python.cdx.json "$0"/web-npm.cdx.json && [ "$(ls "$0"/image-*.cdx.json | wc -l)" -ge 6 ] buil` |
| Inventaire des licences | obligatoire | réussi | 0.1 | `backend/.venv/bin/python scripts/inventaire-licences.py build/validation/release-0bac50c65b-20261208-093737/paque` |
| Audit des images et dépendances livrées (Debian, Java, Python, npm ; base OSV) | en_ligne | réussi | 5.0 | `bash -c python3 scripts/audit-vulnerabilites.py "$0"/*.cdx.json --sortie "$1/audit-images.json" build/validation/` |
| Installation vierge (démon isolé sans réseau), parcours, formats, sauvegarde, restauration, redémarrage, désinstallation | obligatoire | réussi | 337.1 | `env E2E=1 FORMATS=1 OPERATIONS=1 PAQUET_PRECEDENT=<temporaire> |
| Mise à jour depuis la version précédente et retour arrière | obligatoire | réussi | 0.1 | `true` |
| Cohérence des numéros de version | obligatoire | réussi | 0.1 | `scripts/controle-versions.sh` |
| Documentation (liens, fichiers cités, aucune CI distante) | obligatoire | réussi | 0.1 | `python3 scripts/controle-docs.py --liste build/validation/release-0bac50c65b-20261208-093737/fichiers.txt` |
| Aucun workflow d'intégration continue distante | obligatoire | réussi | 0.0 | `bash -c ! ls .github/workflows/* 2>/dev/null | grep -q .` |

Journaux : `journaux/<étape>.log` (données de test synthétiques uniquement).
