# Feuille de route

Légende : ✅ fait et testé · 🔶 en cours / partiel · ⬜ à faire

## Phase 1 — Recherche et architecture
- ✅ Étude des moteurs, des bibliothèques documentaires et des licences (`docs/ARCHITECTURE.md`)
- ✅ ADR 0001 à 0008
- ✅ Corpus de référence (développement / test séparés)
- ✅ Stratégie de sécurité (`docs/SECURITY.md`)

## Phase 2 — Moteur linguistique
- ✅ Intégration LanguageTool 6.6 (serveur officiel, `pipelineCaching`)
- ✅ Service Grammalecte 2.3.0 sans état (GPL, conteneur dédié)
- ✅ Normalisation, catégories unifiées, positions Unicode/UTF-16
- ✅ Orchestration : fusion, divergences, chevauchements, mode dégradé
- ✅ Benchmarks reproductibles (`docs/BENCHMARKS.md`)
- ✅ Politique P1–P6 de réduction des faux positifs ; règles complémentaires R1–R11
- ✅ Mesure des données n-grammes (ADR 0006 : sans gain, facultatives)
- ✅ Versions récentes des moteurs évaluées (ADR 0011)
- ✅ Corpus d'évaluation élargi : 1 332 erreurs (dev 659, test 673), mesure publiée
- ✅ Erreurs humaines réelles (WiCoPaCo, CC BY-SA) : nouveau test gelé, mesuré une fois le 2026-12-07
- 🔶 Objectif précision 0,95 / rappel 0,90 : **non atteint** (0,865 / 0,840 sur le test)
- ✅ Variantes orthographiques : mesure classique / rectifiée (30 paires)

## Phase 3 — Application web
- ✅ Interface DSFR, éditeur CodeMirror, navigation, filtres, statistiques
- ✅ Dictionnaire personnel (navigateur) et dictionnaires d'instance
- ✅ Profils de correction
- ✅ Outils linguistiques (conjugaison, synonymes, informations grammaticales, lisibilité ;
  définitions et antonymes facultatifs depuis le Wiktionnaire, ADR 0013)
- ✅ Thème neutre complet (`UI_THEME=neutre` : ni Marianne ni bloc-marque)

## Phase 4 — Documents Office
- ✅ Architecture des adaptateurs, isolation par sous-processus, file de tâches
- ✅ TXT, Markdown, CSV (réinjection exacte)
- ✅ DOCX (limites : `docs/FORMAT_SUPPORT.md`)
- ✅ PPTX : zones, tableaux, notes, graphiques (et classeur incorporé), SmartArt, masques et dispositions, estimation des débordements (limites : `docs/FORMAT_SUPPORT.md`)
- ✅ XLSX (cellules de texte uniquement ; limites : `docs/FORMAT_SUPPORT.md`)
- ✅ ODT, ODP, ODS (limites : `docs/FORMAT_SUPPORT.md`)
- ✅ HTML (réécriture des seuls caractères corrigés)
- ✅ EPUB sans DRM (chapitres XHTML) et courriels EML (objet, corps texte et HTML, seule la partie corrigée ré-encodée)
- ✅ Formats historiques via LibreOffice (DOC, XLS, PPT, RTF), conteneur dédié facultatif (ADR 0009)
- 🔶 Tests de fidélité : parties inchangées identiques octet pour octet, ouverture par LibreOffice
- ✅ Tests de fidélité avec rendu visuel avant/après (DOCX, PPTX, XLSX, ODT : seule la zone corrigée change)

## Phase 5 — PDF et OCR
- ✅ Extraction avec coordonnées (pypdfium2), paragraphes, en-têtes et pieds de page écartés
- ✅ PDF annoté (surlignage et commentaires), rapport, texte corrigé (ADR 0010)
- ✅ Visualisation PDF.js avec repérage des suggestions (PDF, et rendu LibreOffice des formats bureautiques)
- ✅ Classeurs : vue en grille par feuille et par cellule
- ✅ OCR local Tesseract : images (PNG, JPEG, TIFF, WebP) et pages de PDF numérisées
- ✅ Prétraitement des numérisations : orientation, redressement, contraste et fond irrégulier
- ✅ PDF hybrides (images des pages à texte natif) et texte des images des documents bureautiques (lecture seule)
- ✅ Correction directe lorsque fiable (ADR 0012), copie annotée pour le reste
- ✅ Comparaison des modèles OCR (Tesseract fast/best, OnnxTR) : `fast` par défaut, `best` en option (ADR 0015)

## Phase 6 — Consolidation
- ✅ Test de charge reproductible (`scripts/charge.py`, résultats dans `docs/ADMINISTRATION.md`)
- ✅ Accessibilité : axe sur toutes les pages (thèmes clair et sombre), parcours clavier testés
- ✅ Tests de sécurité (XXE, archives piégées, macros, chiffrement, HTML actif, confidentialité)
- ✅ Authentification OIDC / LDAP facultative (ADR 0014)

## Phase 7 — Distribution
- ✅ Docker Compose durci, compatible Portainer
- ✅ Bundle airgap et scripts (construction, export, installation, mise à jour, vérification, sauvegarde, restauration)
- ✅ Fichiers de publication (README fr/en, CONTRIBUTING, code de conduite, NOTICE,
  licences tierces, publiccode.yml, modèles de tickets)
- ✅ SBOM CycloneDX (Python, npm, images) produit par `build.sh`, inclus dans le paquet hors ligne
- 🔶 Version 1.0.0 : périmètre rouvert par l'audit du 2026-12-07 (`docs/RELEASE_CRITERIA.md`, section 7)
- ✅ Périmètre rouvert traité (P0, P1 documents et OCR, P2, clôture Z1 : audit, paquet final,
  installation vierge) ; reste l'objectif chiffré de qualité linguistique, bloquant pour la 1.0.0

## Phase 8 — IA locale optionnelle
- ✅ Service facultatif `ia` (llama.cpp), relecture des fautes validée une à une (ADR 0008)
- ✅ Banc d'évaluation et mesure de trois modèles (Qwen3-4B recommandé, Lucie-7B, Mistral-7B)
- ✅ Reclassement des suggestions des moteurs par le modèle (1ʳᵉ suggestion 0,817 → 0,889)
- ✅ Relecture du style par modèle de langue étudiée : mesurée nuisible, non livrée
