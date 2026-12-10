# Backlog de la boucle autonome

Priorité : P0 bloque la version 1.0.0 (voir `docs/RELEASE_CRITERIA.md`), P1 souhaitable,
P2 complément. Statut : ⬜ à faire · 🔶 en cours · ✅ fait · ⛔ bloqué (raison indiquée) · ⏸ reporté
(consigne du mainteneur du 2026-12-08 : aucune nouvelle fonction, finalisation et stabilisation).
Preuves : `docs/AUTONOMOUS_STATE.md` (état courant) et `docs/historique/etat-autonome-2026-12-07.md`
(lots antérieurs), détail technique dans `WORKLOG.md`.

## Lots terminés (2026-12-05 et premier audit du 2026-12-07)

| # | Priorité | Tâche | Critère | Statut |
|---|---|---|---|---|
| 1 | P0 | Intégration continue (GitHub Actions à l'époque ; remplacée par la validation locale, ligne 27) | E3 | ✅ |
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
| 16 | P0 | XLSX : chaînes partagées, correction limitée à la cellule visée | R1 | ✅ |
| 17 | P0 | Chevauchements et insertions dans tous les adaptateurs | R2 | ✅ |
| 18 | P0 | Isolation réseau (web compris), processus documentaires, fichiers temporaires | R3–R5 | ✅ |
| 19 | P0 | Installation vierge avec le paquet courant | R6 | ✅ |
| 20 | P1 | Nouveau corpus de test indépendant + erreurs humaines réelles (WiCoPaCo) | L1 | ✅ |
| 21 | P1 | n-grammes, moteurs récents, orchestrateur (classement, faux positifs, accords R1–R11) | L2–L4 | ✅ |
| 22 | P1 | PDF.js, aperçus Office/ODF, aperçu Excel par cellule | D1, D2 | ✅ |
| 23 | P1 | Correction directe PDF, PPTX (graphiques, masques), débordements, EPUB/EML | D3–D5 | ✅ |
| 24 | P1 | OCR : orientation, redressement, contraste, PDF hybrides, images Office, modèles | O1–O4 | ✅ |
| 25 | P2 | OIDC/LDAP, définitions/antonymes, modèles locaux, style (étudié, non livré) | F1–F4 | ✅ |
| 26 | — | Audit indépendant, paquet final, demande de fusion | Z1 | ✅ |

## Consolidation et finalisation (second audit du 2026-12-07)

| # | Priorité | Tâche | Critère | Statut |
|---|---|---|---|---|
| 27 | P0 | Suppression de GitHub Actions ; `scripts/validate.sh` (quick, full, release), hooks, `setup-dev.sh`, `AGENTS.md` | E3, E4 | ✅ (E4 : release réussie sur 66f8cf0) |
| 28 | P0 | Essais Docker sûrs sur hôte partagé : pile de test dédiée, installation vierge en démon isolé | R6, E4 | ✅ |
| 29 | P0 | Réconciliation de la documentation (backlog, limites, critères, état, publiccode) | P2 | ✅ |
| 30 | P0 | Vulnérabilités des images (bibliothèques Java de LanguageTool, OpenSSL) | S5 | ✅ 0 corrigeable dans l'audit de la release du 2026-12-10 ; 1 exception justifiée (OGNL, à revoir avant le 2027-06-30) |
| 31 | P0 | Qualité : taxonomie des erreurs du `dev`, homophones grammaticaux, accords | Q (objectif) | ✅ taxonomie ; objectif non atteint → arbitrage |
| 32 | P0 | Qualité : approches générales évaluées (morphologie, dépendances, modèles masqués, classifieur) | Q (objectif) | 🔶 (modèle masqué : ADR 0016, non intégré ; dépendances : ADR 0017, non retenu) |
| 33 | P1 | Orchestrateur : fiabilité par règle/moteur, niveaux (étayée, à vérifier, style), confiance calibrée | Q | 🔶 (niveaux par accord des moteurs) |
| 34 | P1 | Protocole : appariement individuel, exactitude des remplacements, intervalles de confiance, validation séparée | Q | ✅ appariement par élément, intervalles de confiance à 95 % par rééchantillonnage (`evaluation/benchmark.py`), test2 figé et mesuré séparément |
| 35 | P1 | IA locale : vérification ciblée, documents importés (asynchrone, progression, annulation) | F3 | ⏸ module expérimental facultatif (orientation du 2026-12-09 : produit principal sans IA générative) |
| 36 | P1 | Style : suggestions localisées et facultatives (répétitions, pléonasmes, phrases longues…) | F4 | ✅ `linguistique/style.py`, filtré par profil (F5) |
| 37 | P1 | Documents : DOCX en modifications suivies, PPTX polices réelles, grande grille Excel, ODF, EPUB, EML | C2 | ✅ DOCX en modifications suivies (F6) ; polices métriquement compatibles (PPTX) ; grille Excel par pages ; commentaires XLSX, PPTX, ODF ; tables des matières EPUB et ODT, sommaire Word ; métadonnées EPUB (2026-12-09) |
| 38 | P1 | PDF et OCR : corrections multi-opérateurs, numérisations réalistes | D3, O | 🔶 multi-opérations annotées (testé) ; numérisations dégradées synthétiques testées ; numérisations réelles hors corpus (aucun document confidentiel collecté) |
| 39 | P1 | Fidélité documentaire avancée (documents volumineux, formules, signatures) | C2 | ✅ volume mesuré ; formules et signatures : comportement testé et documenté |
| 40 | P1 | Revue UX/UI complète (Playwright, résolutions, plusieurs documents) | C3 | ✅ 320 px testé ; 768–1920 px, clair/sombre revus (2026-12-08) |
| 41 | P1 | Accessibilité : vérifications manuelles, critères RGAA vérifiés / à auditer | A1, A2 | ✅ `docs/ACCESSIBILITE.md` ; audit humain hors de portée de la boucle |
| 42 | P1 | Authentification : révocation, désactivation, préférences et dictionnaire synchronisés | F1 | ✅ sessions côté serveur, désactivation, synchronisation facultative (F7) |
| 43 | P1 | Sécurité : confinement sur Debian 13, documents malveillants, témoins réseau positifs/négatifs | S1, R3 | 🔶 témoins réseau et documents piégés faits ; Debian 13 réel à vérifier sur hôte |
| 44 | P1 | Performances : 4 vCPU / 8 Go, profils standard, conversion, OCR, IA | E2 | 🔶 4 vCPU mesuré, image LT corrigée sans régression, document de 480 000 caractères ; 8 Go borné par les limites, non mesuré |
| 45 | P1 | Profils de déploiement, Portainer, Artifactory, opérations testées | E1 | 🔶 installation, mise à jour, retour arrière, sauvegarde, restauration essayés en démon isolé (2026-12-08) ; Portainer CE 2.45.5 essayé réellement le 2026-12-10 (stack autonome déployée par l'API de Portainer, 5 services sains, analyse et administration vérifiées : `scripts/essai-portainer.sh`) ; Artifactory non essayé (aucune instance disponible) |
| 46 | P1 | Licences et publication (LGPL, GPL, corpus, modèles, DSFR, polices), procédure de release locale | P2, P3 | ✅ paquet de sources séparé : 414 sources jointes, 0 manquante (2026-12-10) |
| 47 | — | Audit final, `validate.sh --release`, `docs/RELEASE_REPORT_1.0.0.md` | E4, Z2 | ✅ réussie d'un seul tenant sur 66f8cf0 (2026-12-10 : 37 réussis, 0 échec, 0 non exécuté) ; livrables et empreintes produits ; publication suspendue à l'accord du mainteneur |
| 48 | P0 | Moteur propre : lexique, segmentation, étiqueteur, règles G1–G13, P7 (ADR 0018) | M1, M2 | ✅ en service ; couverture à étendre |
| 49 | P0 | Classifieur de confusions contextuel sans modèle génératif, avec abstention | M2 | ✅ C1 (perceptron, seuils calibrés sur échantillon réservé) |
| 50 | P1 | Accords complexes : participe passé avec avoir, accords à distance, sujets inversés | M2 | ✅ G9, G14–G19 et G23–G25 (2026-12-09) ; limite documentée : participe après « l' » (genre de l'antécédent) |
| 51 | P1 | PDF : cellules de tableau et colonnes séparées ; césures par le lexique | F8 | ✅ |
| 52 | P1 | Dictionnaires administratifs, scientifiques et techniques | M | 🔶 +319 termes, contrôle automatique |
| 53 | P0 | Mesure unique test2 et test après développement du moteur (M3) | M3 | ✅ mesure unique du 2026-12-09 après gel : test +17 VP / +1 FP, test2 +14 VP / +6 FP (`docs/BENCHMARKS.md`) |
| 54 | P1 | Homophones décidés par la structure (et/est, ces/ses, s'en/sans, sûr/sur) | M2 | ✅ G16 |
