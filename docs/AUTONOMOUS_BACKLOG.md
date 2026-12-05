# Backlog de la boucle autonome (vers 1.0.0)

Priorité : P0 bloque la version 1.0.0 (voir `docs/RELEASE_CRITERIA.md`), P1 souhaitable,
P2 après 1.0. Statut : ⬜ à faire · 🔶 en cours · ✅ fait (preuve dans `AUTONOMOUS_STATE.md`).

| # | Priorité | Tâche | Critère | Statut |
|---|---|---|---|---|
| 1 | P0 | Intégration continue GitHub Actions (ruff, pytest avec Tesseract, vitest, build) | E3 | ✅ |
| 2 | P0 | Suite de tests de sécurité consolidée + audit des dépendances | S1, S2 | ✅ |
| 3 | P0 | Audit de l'interface (boutons, liens), éléments 🔶 de la phase 3 | C3, C4 | ✅ |
| 4 | P0 | Accessibilité : axe sur l'espace de travail des documents, parcours clavier | A1, A2 | ✅ |
| 5 | P0 | Corpus ≥ 1 000 erreurs, nouvelle mesure, BENCHMARKS.md | Q1, Q2 | ✅ |
| 6 | P0 | Test de charge reproductible et dimensionnement | E2 | ✅ |
| 7 | P0 | SBOM CycloneDX dans build.sh / paquet hors ligne | S3 | ✅ |
| 8 | P0 | Paquet hors ligne : construction, installation vierge, vérification | E1, S4 | ⬜ |
| 9 | P0 | Passage en 1.0.0, CHANGELOG, relecture de la documentation | P1, P2 | ⬜ |
| 10 | P1 | Tests de fidélité par rendu visuel avant/après (LibreOffice → PNG) | C2 | ⬜ |
| 11 | P1 | Mesure orthographe classique / rectifiée | — | ⬜ |
| 12 | P2 | Visualisation PDF.js avec repérage des suggestions | — | ⬜ |
| 13 | P2 | OCR : orientation et redressement (`tesseract-ocr-osd`) | — | ⬜ |
| 14 | P2 | IA locale facultative (ADR 0008) | — | ⬜ |
| 15 | P2 | OIDC / LDAP facultatifs | — | ⬜ |
