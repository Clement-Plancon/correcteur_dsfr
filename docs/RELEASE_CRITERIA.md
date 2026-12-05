# Critères de publication de la version 1.0.0

Chaque critère est vérifiable par une commande ou un fichier du dépôt. Un critère
n'est coché que lorsque la preuve existe (commande exécutée, résultat consigné dans
`docs/AUTONOMOUS_STATE.md`). Aucun chiffre n'est inventé : les mesures proviennent
de fichiers de résultats versionnés.

## 1. Fonctionnalités
- [ ] C1 — Correction de texte : deux moteurs en parallèle, fusion, mode dégradé ;
  tests API et e2e verts (`uv run pytest -q`, `npx playwright test`).
- [ ] C2 — Documents : chaque format déclaré dans `docs/FORMAT_SUPPORT.md` a un
  adaptateur, des tests automatisés et un parcours vérifié sur la pile Docker.
- [ ] C3 — Aucun bouton ni lien inopérant : audit de l'interface consigné
  (`docs/AUTONOMOUS_STATE.md`, section « Audit de l'interface »).
- [ ] C4 — Éléments 🔶 de la phase 3 de `ROADMAP.md` terminés ou explicitement
  reportés après 1.0 avec justification.

## 2. Qualité linguistique
- [ ] Q1 — Corpus annoté d'au moins 1 000 erreurs (développement + test), séparation
  stricte, licence libre, provenance indiquée.
- [ ] Q2 — Mesure sur le corpus `test` publiée (`evaluation/results/test.json`) et
  reportée sans retouche dans `docs/BENCHMARKS.md` ; aucune règle ajustée sur `test`.

## 3. Sécurité et confidentialité
- [ ] S1 — Tests de sécurité automatisés : XXE, bombe ZIP, chemins `..`, macros,
  documents chiffrés, image géante, HTML actif non exécuté, absence de texte
  utilisateur dans les journaux et la base.
- [ ] S2 — Audit des dépendances (Python et npm) sans vulnérabilité connue non
  traitée ; résultat consigné.
- [ ] S3 — SBOM CycloneDX des composants Python et npm (et des images) produit par
  `scripts/build.sh` et inclus dans le paquet hors ligne.
- [ ] S4 — `scripts/verify-airgap.sh` réussi sur la pile construite.

## 4. Accessibilité
- [ ] A1 — Analyse axe sans violation sur toutes les pages, y compris l'espace de
  travail d'un document avec signalements.
- [ ] A2 — Parcours clavier complet testé (navigation, choix d'une suggestion,
  export) ; déclaration d'accessibilité à jour et honnête.

## 5. Exploitation
- [ ] E1 — Paquet hors ligne construit, installé dans un répertoire vierge avec
  `install-airgap.sh` (images rechargées), vérifié.
- [ ] E2 — Test de charge reproductible (script versionné) et résultats mesurés
  publiés ; dimensionnement de `docs/ADMINISTRATION.md` fondé sur ces mesures.
- [ ] E3 — Intégration continue (GitHub Actions) : lint, tests API, tests et
  construction du frontend.

## 6. Publication
- [ ] P1 — Version 1.0.0 dans `pyproject.toml`, `package.json`, `publiccode.yml`,
  `deploy/.env.example`, images ; `CHANGELOG.md` avec une section 1.0.0.
- [ ] P2 — Documentation cohérente (README fr/en, FORMAT_SUPPORT, LIMITATIONS,
  ADMINISTRATION, AIRGAP, SECURITY) ; limites restantes listées.

## Hors périmètre de 1.0.0 (reporté, justifié)
- IA générative locale (ADR 0008, facultative dans le cahier des charges).
- Authentification OIDC/LDAP (déploiement derrière le mandataire de l'organisation).
- Données n-grammes de LanguageTool (1,8 Go compressés, ~8 Go décompressés, ADR 0006).
- Visualisation PDF.js, redressement des numérisations, correction directe des PDF.
