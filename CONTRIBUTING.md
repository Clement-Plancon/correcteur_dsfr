# Contribuer

Merci de votre intérêt ! Les contributions (signalements, corrections, règles,
corpus, documentation, traductions) sont bienvenues.

## Principes non négociables

1. **Aucune ressource distante à l'exécution** : ni CDN, ni police, ni API, ni
   télémétrie, ni téléchargement automatique.
2. **Aucun texte d'utilisateur** dans les journaux, la base ou les messages d'erreur.
3. **Pas de fonctionnalité factice** : un bouton qui ne fait rien, un format annoncé
   mais partiellement pris en charge, un chiffre non mesuré sont refusés. Toute
   limite est documentée dans `docs/FORMAT_SUPPORT.md` ou `docs/LIMITATIONS.md`.
4. **Benchmarks** : tout chiffre publié provient de `evaluation/results/*.json` ; le
   corpus `test` ne sert jamais à ajuster les règles ou les politiques.
5. **Licences** : `services/grammalecte/` (GPL) n'est jamais importé par l'API ;
   toute nouvelle dépendance est ajoutée à `THIRD_PARTY_LICENSES.md`.
6. **Positions** : points de code en interne, UTF-16 aux frontières.

## Mise en place

Prérequis : Python 3.13+ et [uv](https://docs.astral.sh/uv/), Node.js 22, Docker.

Moteurs pour le développement, lancés localement depuis les archives officielles
(Java 17+ requis pour LanguageTool). Télécharger d'abord les archives dans
`services/*/vendor/` (adresses `LT_URL` / `GRAMMALECTE_URL` et empreintes SHA-256
dans les `Dockerfile` correspondants ; ces fichiers ne sont pas versionnés), puis :

```bash
unzip -q services/languagetool/vendor/LanguageTool-6.6.zip -d /tmp/lt && (cd /tmp/lt/LanguageTool-6.6 && java -Xmx1500m -cp languagetool-server.jar org.languagetool.server.HTTPServer --config "$OLDPWD/services/languagetool/server.properties" --port 8081 &)
```

```bash
unzip -q services/grammalecte/vendor/Grammalecte-fr-v2.3.0.zip -d /tmp/gl && GRAMMALECTE_PATH=/tmp/gl GL_PORT=8082 python3 services/grammalecte/server.py &
```

API :

```bash
cd backend && LANGUAGETOOL_URL=http://127.0.0.1:8081 GRAMMALECTE_URL=http://127.0.0.1:8082 DATA_DIR=/tmp/cw/data WORK_DIR=/tmp/cw/work uv run python -m correcteur.main
```

Interface (mandataire vers l'API sur le port 8000) :

```bash
cd frontend && npm ci && npm run dev
```

## Tests

```bash
cd backend && uv run pytest -q && uv run ruff check correcteur tests
```

Les tests de reconnaissance de caractères (`tests/test_ocr.py`) sont ignorés si
Tesseract et les données françaises ne sont pas installés (`apt install
tesseract-ocr tesseract-ocr-fra`).

```bash
cd frontend && npm run build && npm test
```

Tests de bout en bout (navigateur Chromium ; `PW_CHROMIUM_PATH` si le navigateur
n'est pas celui de Playwright) :

```bash
cd frontend && npx playwright test
```

Benchmark (moteurs démarrés) :

```bash
cd backend && uv run python ../evaluation/benchmark.py --split dev
```

Les tests documentaires qui ouvrent les fichiers corrigés avec LibreOffice sont
ignorés si `soffice` est absent.

## Proposer une modification

- Une branche par sujet, des commits atomiques au message explicite (en français).
- Ajouter ou mettre à jour les tests ; vérifier l'accessibilité (axe est exécuté
  par les tests Playwright) et le rendu en mode sombre.
- Mettre à jour `CHANGELOG.md` (section « Non publié »), et la documentation
  concernée.
- Décision structurante : rédiger un ADR dans `docs/adr/`.

## Corpus d'évaluation

Les phrases ajoutées doivent être originales ou sous licence compatible, sans
donnée personnelle. Les ajouts au corpus `test` se font en lot, **avant** toute
mesure, et sont figés ensuite. Voir `evaluation/`.

## Code de conduite

Voir [CODE_OF_CONDUCT.md](CODE_OF_CONDUCT.md).
