# État de la boucle autonome

Mis à jour à chaque lot. Les preuves (commandes et résultats) sont consignées ici ;
le détail technique reste dans `WORKLOG.md`.

## Point de reprise
- Branche : `claude/elegant-gates-ot6xq5`.
- Dernier lot validé avant la reprise : `9d255e7` (OCR local, puis retrait de
  `egg-info`). Arbre de travail propre.
- Environnement : le démon Docker était arrêté au redémarrage du poste de
  développement ; relancé, les images 0.1.0 étaient intactes, pile redémarrée
  (5 services sains).

## Preuves

### Tâche 1 — Intégration continue (E3)
- `.github/workflows/ci.yml` : jobs `api` (ruff, pytest avec Tesseract et LibreOffice,
  pip-audit), `interface` (npm audit, types, vitest, build), `pile` (build.sh, Compose,
  verify-airgap.sh, Playwright).
- Premier passage (run 47452146852) : `api` ✅, `interface` ✅, `pile` ❌ à la
  construction : `buildx bake` refusait le secret par défaut `/dev/null`
  (« additional privileges requested: fs.read=/dev/null ») → fichier vide
  `deploy/build-ca-vide.pem`. Nouveau passage : voir ci-dessous.

### Tâche 2 — Sécurité (S1, S2)
- `tests/test_security.py` (12 tests) et `tests/test_api.py` (10 tests) ; suite complète :
  91 tests réussis (2026-12-05).
- Défaut trouvé et corrigé : l'import d'un dictionnaire invalide renvoyait le contenu du
  fichier dans le message d'erreur (`input_value=…` de pydantic).
- Audit des dépendances (2026-12-05) : pip-audit sur les 26 dépendances Python
  d'exécution : aucune vulnérabilité connue ; `npm audit --omit=dev` : 0 ;
  `npm audit` complet : 3 (vitest/tinypool, outils de test uniquement) → vitest 5,
  0 vulnérabilité. Audits ajoutés à la CI.

## Audit de l'interface
(à compléter : tâche 3 du backlog)
