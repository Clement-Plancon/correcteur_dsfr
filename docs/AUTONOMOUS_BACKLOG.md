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
| 8 | P0 | Paquet hors ligne : construction, installation vierge, vérification | E1, S4 | ✅ |
| 9 | P0 | Passage en 1.0.0, CHANGELOG, relecture de la documentation | P1, P2 | ✅ |
| 10 | P1 | Tests de fidélité par rendu visuel avant/après (LibreOffice → PNG) | C2 | ✅ |
| 11 | P1 | Mesure orthographe classique / rectifiée | — | ✅ |

## Lot rouvert par l'audit du 2026-12-07

Les anciennes lignes 12 à 15 (P2 « après 1.0 ») sont intégrées ci-dessous : elles font
partie de 1.0.0 (`docs/RELEASE_CRITERIA.md`, section 7).

| # | Priorité | Tâche | Critère | Statut |
|---|---|---|---|---|
| 16 | P0 | XLSX : chaînes partagées, correction limitée à la cellule visée | R1 | ✅ |
| 17 | P0 | Chevauchements et insertions dans tous les adaptateurs | R2 | ✅ |
| 18 | P0 | Isolation réseau (web compris), processus documentaires, fichiers temporaires | R3–R5 | ✅ |
| 19 | P0 | Installation vierge avec le paquet courant | R6 | ✅ |
| 20 | P1 | Nouveau corpus de test indépendant + erreurs humaines réelles | L1 | ⬜ |
| 21 | P1 | n-grammes, moteurs récents, orchestrateur (classement, faux positifs, accords) | L2–L4 | ⬜ |
| 22 | P1 | PDF.js, aperçus Office/ODF, aperçu Excel par cellule | D1, D2 | ⬜ |
| 23 | P1 | Correction directe PDF, PPTX (graphiques, masques), débordements, EPUB/EML | D3–D5 | ✅ |
| 24 | P1 | OCR : orientation, redressement, contraste, PDF hybrides, images Office, modèles | O1–O4 | ⬜ |
| 25 | P2 | OIDC/LDAP, définitions/antonymes, modèles locaux, style | F1–F4 | ⬜ |
| 26 | — | Audit indépendant, paquet final, demande de fusion | Z1 | ⬜ |
