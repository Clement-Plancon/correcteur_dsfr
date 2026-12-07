# Consignes pour les agents de développement

Projet : correcteur linguistique français, open source (EUPL-1.2), souverain, airgap,
conforme DSFR. Lire `docs/ARCHITECTURE.md`, `ROADMAP.md` et `docs/adr/` avant toute
décision structurante.

## Règles impératives
- Aucune ressource distante à l'exécution (CDN, polices, API, télémétrie). Aucun
  téléchargement automatique en production.
- Aucun texte ou document utilisateur dans les journaux, la base SQLite ou les messages
  d'erreur. Journaliser méthode, chemin sans paramètres, statut, durée.
- Ne jamais présenter un format comme pris en charge s'il ne l'est que partiellement :
  mettre à jour `docs/FORMAT_SUPPORT.md` et `docs/LIMITATIONS.md`.
- Ne jamais inventer de résultat de benchmark : tout chiffre provient de
  `evaluation/results/*.json`. Le corpus `test` ne sert jamais à ajuster les règles.
- `services/grammalecte/` est sous GPL-3.0-or-later et ne doit pas être importé par l'API.
- Positions : points de code en interne, UTF-16 aux frontières (navigateur, LanguageTool).

## Validation locale (aucune CI distante, voir `AGENTS.md`)
- Une fois par clone : `scripts/setup-dev.sh` (dépendances, hooks `.githooks`).
- `scripts/validate.sh --quick` avant chaque commit (hook pre-commit) ; `--full` avant chaque push
  (hook pre-push, sur les commits poussés) ; `--release` avant une publication.
- Jamais `--no-verify`, jamais de test désactivé parce qu'il échoue, jamais de push en échec.
- Pas de workflow GitHub Actions : GitHub ne sert qu'au versionnage et à la distribution.
- Essais Docker : projet, réseaux, volumes, port et images dédiés ; jamais de `prune` ni de
  suppression d'images d'une autre instance ; installation vierge dans un démon isolé.

## Commandes
- Tests API : `cd backend && uv run pytest -q`
- Lint : `cd backend && uv run ruff check correcteur tests ../scripts ../evaluation`
- Benchmark : moteurs démarrés, puis `cd backend && uv run python ../evaluation/benchmark.py --split dev`
- Frontend : `cd frontend && npm ci && npm run build` ; tests : `npm test`, `npx playwright test`
  (`PW_CHROMIUM_PATH=/opt/pw-browsers/chromium` si le navigateur de Playwright est absent ;
  `E2E_BASE_URL=http://127.0.0.1:8080` pour tester la pile Docker)
- Déploiement : `docker compose -f deploy/docker-compose.yml --env-file deploy/.env up -d`
  ; fonctions facultatives par fichiers complémentaires `deploy/docker-compose.<nom>.yml`
  (`auth`, `ia`, `lexique`, `ngrams`, `ocr-best`), listés dans `COMPOSE_COMPLEMENTS` pour les scripts
- Banc du modèle de langue : `cd backend && uv run python ../evaluation/benchmark.py --split dev
  --signalements S.json` puis `uv run python ../evaluation/llm_benchmark.py --signalements S.json
  --modele NOM --cache C.jsonl` (serveur llama.cpp sur `--url`, voir ADR 0008)
- Vérification d'une installation : `scripts/verify-airgap.sh` ; paquet hors ligne :
  `scripts/build.sh && scripts/export-airgap.sh` (voir `docs/AIRGAP.md`)

## Organisation
- `backend/correcteur/` : API (FastAPI), `orchestrator/`, `engines/`, `documents/`, `jobs/`, `storage/`
- `services/` : images LanguageTool, Grammalecte, convertisseur et ia (llama.cpp)
- `frontend/` : React + Vite + react-dsfr + CodeMirror
- `evaluation/` : corpus, banc d'évaluation, résultats
- `deploy/`, `scripts/` : Docker Compose, bundle airgap

Mettre à jour `WORKLOG.md`, `CHANGELOG.md`, `ROADMAP.md`, `docs/AUTONOMOUS_STATE.md` et
`docs/AUTONOMOUS_BACKLOG.md` à chaque lot de travail.
