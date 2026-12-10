# Feuille de route

Légende : ✅ fait et testé · 🔶 en cours / partiel · ⬜ à faire · ⏸ reporté

Orientation (2026-12-09, ADR 0018) : correcteur complet et autonome **sans IA générative**,
moteur linguistique propre ; l'IA locale reste un module expérimental facultatif. Les cibles
précision 0,95 / rappel 0,90 sont des cibles de recherche, suivies et publiées.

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
- ✅ Mesure des données n-grammes (ADR 0006 : +1 détection sur 878 erreurs du `dev`, facultatives)
- ✅ Versions récentes des moteurs évaluées (ADR 0011)
- ✅ Corpus d'évaluation élargi : 1 332 erreurs (dev 659, test 673), mesure publiée (historique ; test actuel : 1 100 erreurs dont 296 phrases réelles)
- ✅ Erreurs humaines réelles (WiCoPaCo, CC BY-SA) : nouveau test gelé, mesuré une fois le 2026-12-07
- 🔶 Cible de recherche précision 0,95 / rappel 0,90 : non atteinte (0,894 / 0,851 sur le test, mesure unique du 2026-12-09 après gel du moteur propre) ; voir phase 10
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

## Phase 8 — IA locale optionnelle (module expérimental, jamais requis)
- ✅ Service facultatif `ia` (llama.cpp), relecture des fautes validée une à une (ADR 0008)
- ✅ Banc d'évaluation et mesure de trois modèles (Qwen3-4B recommandé, Lucie-7B, Mistral-7B)
- ✅ Reclassement des suggestions des moteurs par le modèle (1ʳᵉ suggestion 0,817 → 0,889)
- ✅ Relecture du style par modèle de langue étudiée : mesurée nuisible, non livrée

## Phase 9 — Consolidation et finalisation (second audit du 2026-12-07)
- ✅ GitHub Actions supprimé ; validation locale obligatoire : `scripts/validate.sh`
  (`--quick`, `--full`, `--release`), hooks Git versionnés, `scripts/setup-dev.sh`, `AGENTS.md`
- ✅ Essais Docker sans risque pour un hôte partagé : pile de test dédiée (projet, réseaux,
  volumes, port, images `validation.local/…`), installation vierge dans un démon Docker isolé
  sans réseau, nettoyage vérifié en cas d'échec et d'interruption
- ✅ Audit des vulnérabilités des images (paquets Debian, bibliothèques Java) par la base OSV ;
  inventaire des licences ; contrôles des versions et de la documentation
- 🔶 Réconciliation de la documentation avec l'état réel (backlog, limites, critères, état)
- 🔶 Vulnérabilités des images : bibliothèques Java de LanguageTool 6.6 remplacées, OpenSSL mis à jour
  (critère S5, à confirmer par la validation de publication)
- 🔶 Qualité linguistique (taxonomie faite ; modèle masqué et dépendances étudiés, non intégrés ;
  niveaux de confiance mesurés ; objectif non atteint, arbitrage du mainteneur) : taxonomie des erreurs, approches générales (analyse morphologique et
  syntaxique, modèles non génératifs, classement contextuel), fiabilité par règle et par moteur,
  niveaux de confiance calibrés, protocole d'évaluation enrichi (nouveau test indépendant)
- ⏸ IA locale : vérification ciblée, documents importés (module expérimental ; hors priorité, ADR 0018)
- ✅ Style : règles déterministes facultatives (phase 10)
- ✅ Documents (2026-12-09) : modifications suivies DOCX ; débordements PPTX mesurés avec des polices
  métriquement compatibles ; grille Excel parcourue par pages ; commentaires XLSX, PPTX et
  OpenDocument analysés et corrigés ; tables des matières EPUB et ODT synchronisées, sommaire Word
  mis à jour à l'ouverture ; métadonnées EPUB ; limites restantes dans `docs/LIMITATIONS.md`
- 🔶 Revue UX/UI et accessibilité (contrôles automatisés, `docs/ACCESSIBILITE.md` ; audit humain à faire) ; ⏸ authentification (révocation, préférences synchronisées)
- 🔶 Sécurité (témoins réseau, documents piégés ; Debian 13 réel à vérifier), performances (4 vCPU mesuré)
- ✅ Licences (P3 atteint), audit final et `docs/RELEASE_REPORT_1.0.0.md` (2026-12-10 : `--release` réussie d'un seul tenant sur 66f8cf0, 37 contrôles) ; installation rapide, cahier de recette, grille de conformité
- 🔶 Profils de déploiement : stack Portainer essayée ; registre d'entreprise (Artifactory, Harbor) non essayé

## Phase 10 — Moteur linguistique propre et produit complet sans IA générative (ADR 0018)
- ✅ Protocole : corpus `test2` d'erreurs grammaticales réelles relu et figé avant le
  développement ; intervalles de confiance par rééchantillonnage ; mesure par source ; gains
  confirmés sur `test` et `test2` après gel des optimisations (`docs/BENCHMARKS.md`, critère M3)
- ✅ Lexique morphologique libre (Grammalecte / Dicollecte 7.7, MPL-2.0), base SQLite
- ✅ Segmentation et désambiguïsation grammaticale (étiqueteur perceptron contraint par le lexique)
- ✅ Règles d'accord (groupe nominal, sujet-verbe, participes), homophones, infinitif / participe,
  subjonctif, impératif et locutions (règles G1–G25 figées le 2026-12-09 ; limite connue : le
  participe après « l' », qui demande le genre de l'antécédent, voir `docs/LIMITATIONS.md`)
- ✅ Classifieurs de confusion contextuels sans modèle génératif, avec abstention
- ✅ Réduction des faux positifs et arbitrage entre les trois moteurs : politiques P1–P9 (P8 :
  indices de contexte des mots inconnus ; P9 : cascades du moteur propre), fusion normalisée des
  apostrophes et espaces ; test : précision 0,894, rappel 0,851 (configuration livrée)
- ✅ Règles stylistiques déterministes facultatives (répétitions, pléonasmes, phrases longues,
  voix passive, jargon administratif)
- ✅ Dictionnaires administratifs, scientifiques et techniques enrichis (administratif 219,
  informatique 175, juridique 58, scientifique 64 entrées ; enrichissement continu sur retours
  d'usage)
- ✅ Documents : export DOCX en modifications suivies
- ✅ Documents : amélioration du traitement PDF (cellules et colonnes séparées, césures tranchées
  par le lexique)
- ✅ Préférences synchronisées et gestion des sessions (instances avec authentification)
- ✅ Paquet séparé des sources correspondantes des composants tiers (critère P3) : 414 sources
  jointes, 0 manquante (validation `--release` du 2026-12-10)
