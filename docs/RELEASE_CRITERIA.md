# Critères de publication de la version 1.0.0

Chaque critère est vérifiable par une commande ou un fichier du dépôt. Un critère
n'est coché que lorsque la preuve existe (commande exécutée, résultat consigné dans
`docs/AUTONOMOUS_STATE.md`). Aucun chiffre n'est inventé : les mesures proviennent
de fichiers de résultats versionnés.

## 1. Fonctionnalités
- [x] C1 — Correction de texte : deux moteurs en parallèle, fusion, mode dégradé ;
  tests API et e2e verts (`uv run pytest -q`, `npx playwright test`).
- [x] C2 — Documents : chaque format déclaré dans `docs/FORMAT_SUPPORT.md` a un
  adaptateur, des tests automatisés et un parcours vérifié sur la pile Docker.
- [x] C3 — Aucun bouton ni lien inopérant : audit de l'interface consigné
  (`docs/historique/etat-autonome-2026-12-07.md`, section « Audit de l'interface »).
- [x] C4 — Éléments 🔶 de la phase 3 de `ROADMAP.md` terminés ou explicitement
  reportés après 1.0 avec justification.

## 2. Qualité linguistique
- [x] Q1 — Corpus annoté d'au moins 1 000 erreurs (développement + test), séparation
  stricte, licence libre, provenance indiquée.
- [x] Q2 — Mesure sur le corpus `test` publiée (`evaluation/results/test.json`) et
  reportée sans retouche dans `docs/BENCHMARKS.md` ; aucune règle ajustée sur `test`.

## 3. Sécurité et confidentialité
- [x] S1 — Tests de sécurité automatisés : XXE, bombe ZIP, chemins `..`, macros,
  documents chiffrés, image géante, HTML actif non exécuté, absence de texte
  utilisateur dans les journaux et la base.
- [x] S2 — Audit des dépendances (Python et npm) sans vulnérabilité connue non
  traitée ; résultat consigné.
- [x] S3 — SBOM CycloneDX des composants Python et npm (et des images) produit par
  `scripts/build.sh` et inclus dans le paquet hors ligne.
- [x] S4 — `scripts/verify-airgap.sh` réussi sur la pile construite.
- [x] S5 — Audit des images livrées (paquets Debian, bibliothèques Java de LanguageTool) sans
  vulnérabilité corrigeable non traitée ou non justifiée (`scripts/audit-vulnerabilites.py`,
  base OSV). Validation de publication du 2026-12-08 : 376 composants, 0 corrigeable, 1 exception
  justifiée, 335 vulnérabilités Debian sans correctif publié
  (`evaluation/results/publication-1.0.0/audit-images.json`).

## 4. Accessibilité
- [x] A1 — Analyse axe sans violation sur toutes les pages, y compris l'espace de
  travail d'un document avec signalements.
- [x] A2 — Parcours clavier complet testé (navigation, choix d'une suggestion,
  export) ; déclaration d'accessibilité à jour et honnête.

## 5. Exploitation
- [x] E1 — Paquet hors ligne construit, installé dans un répertoire vierge avec
  `install-airgap.sh` (images rechargées), vérifié.
- [x] E2 — Test de charge reproductible (script versionné) et résultats mesurés
  publiés ; dimensionnement de `docs/ADMINISTRATION.md` fondé sur ces mesures.
- [x] E3 — Validation locale obligatoire, sans intégration continue distante (GitHub Actions
  supprimé le 2026-12-07) : `scripts/validate.sh --quick` (hook pre-commit) et `--full` (hook
  pre-push, sur les commits poussés) : lint, tests API et interface, construction, pile Docker de
  test indépendante, isolation, Playwright, axe, non-régression linguistique ; voir `AGENTS.md`.
- [ ] E4 — `scripts/validate.sh --release` réussi d'un seul tenant sur le commit final.
  Réussi sur `0bac50c` (2026-12-08, 35 contrôles, 0 échec). Sur le commit final `1bf1dba`
  (2026-12-10) : 35 réussis, installation vierge en échec par manque d'espace disque sur l'hôte
  de validation partagé, retour arrière non exécuté ; le même script d'installation vierge,
  exécuté seul sur le paquet produit, réussit (mise à jour depuis 1.0.0-rc2, sauvegarde,
  restauration, retour arrière). À rejouer sur un hôte disposant d'au moins 20 Go libres
  (`docs/RELEASE_REPORT_1.0.0.md`).

## 6. Publication
- [x] P1 — Version 1.0.0 dans `pyproject.toml`, `package.json`, `publiccode.yml`,
  `deploy/.env.example`, images ; `CHANGELOG.md` avec une section 1.0.0.
- [x] P2 — Documentation cohérente (README fr/en, FORMAT_SUPPORT, LIMITATIONS,
  ADMINISTRATION, AIRGAP, SECURITY) ; limites restantes listées.
- [x] P3 — Sources correspondantes des composants copyleft livrés (LanguageTool, bibliothèques
  Java LGPL/EPL, paquets Debian, ldap3) : paquet de sources séparé (orientation du 2026-12-09),
  produit par `scripts/export-sources.py`, exigé par l'étape `sources` de `validate.sh --release`.
  Validation `--release` du 2026-12-10 (commit `d5475c7`) : 415 composants, 414 sources jointes,
  0 manquante, 1 sans objet (archive vide) ; les modules LanguageTool sans source publiée sur
  Maven Central ne sont plus livrés (`docs/SOURCES_COPYLEFT.md`).

## 7. Périmètre rouvert par l'audit du 2026-12-07

Les sections 1 à 6 ont été cochées le 2026-12-05 après qu'une partie du cahier des
charges eut été déplacée « hors périmètre ». L'audit du 2026-12-07 refuse ce report :
les éléments ci-dessous font partie de la version 1.0.0. Un élément ne peut être
écarté que par une **impossibilité technique démontrée** (essai, mesure, preuve
consignée dans `docs/AUTONOMOUS_STATE.md`), jamais par simple report.

### P0 — Sécurité et intégrité
- [x] R1 — XLSX : une correction individuelle ne modifie jamais plusieurs cellules
  partageant une chaîne (`sharedStrings.xml`).
- [x] R2 — Décisions qui se chevauchent (insertions comprises) : rejet explicite ou
  application exacte, tests pour chaque adaptateur.
- [x] R3 — Isolation réseau de tous les conteneurs, `web` compris.
- [x] R4 — Isolation renforcée des processus documentaires.
- [x] R5 — Fichiers temporaires : emplacement, droits et suppression vérifiés par test.
- [x] R6 — Installation vierge réalisée avec le paquet de la version publiée.

### P1 — Qualité linguistique (objectif : précision 0,95, rappel 0,90)
- [x] L1 — Nouveau corpus de test indépendant, constitué **avant** toute mesure des
  optimisations ; corpus d'erreurs humaines réelles sous licence compatible
  (WiCoPaCo, CC BY-SA : 296 éléments en test, 156 en dev, gelés, empreinte dans
  `evaluation/corpus/reel/LISEZMOI.md`).
- [x] L2 — Données n-grammes françaises de LanguageTool évaluées (ADR 0006 : +1 détection
  sur 878 erreurs du corpus `dev`, facultatives, `deploy/docker-compose.ngrams.yml`).
- [x] L3 — Versions récentes des moteurs évaluées (ADR 0011 : LanguageTool
  6.9-SNAPSHOT sans gain, Grammalecte 2.3.0 est la dernière version).
- [x] L4 — Orchestrateur : classement des suggestions, réduction des faux positifs
  (politique P1–P6), accords complexes (règles R1–R11) ; gains mesurés sur `dev`,
  mesurés une seule fois sur le nouveau `test` le 2026-12-07.
- [ ] **Cible de recherche** (depuis l'ADR 0018 du 2026-12-09, ne bloque plus la publication ;
  remplacée pour la publication par les critères M de la section 8). **Objectif chiffré non atteint** : précision 0,894 et rappel 0,851 sur le test
  pour le produit livré (mesure unique du 2026-12-09 après gel du moteur propre ; 0,865 et 0,840
  le 2026-12-07 ; `evaluation/results/test.json`, `docs/BENCHMARKS.md`). Les modèles de langue locaux
  (F3) ont été évalués sur `dev` : ils n'atteignent pas l'objectif non plus (union : rappel
  0,941 mais précision 0,891 ; modèle seul : précision 0,956, rappel 0,673). Piste restante :
  homophones grammaticaux. Toute nouvelle règle doit être évaluée sur un nouveau corpus de
  test, le test actuel ayant été mesuré.
  Méthodes générales évaluées ensuite (2026-12-07/08, seuils réglés sur une moitié du `dev`,
  vérifiés sur l'autre) : modèle masqué sur les homophones (ADR 0016 : rappel test 0,840 →
  0,848, précision inchangée, coût ~14 min pour 200 000 caractères, non intégré), accord par
  analyse en dépendances (ADR 0017 : non généralisable), retrait de règles peu fiables ou des
  mots à majuscule (gain sur A non confirmé sur B). Conclusion : avec les deux moteurs et un
  post-traitement par règles, l'objectif n'est pas atteignable sans suradaptation au corpus.
  **Arbitrage du mainteneur** : publier en bêta avec les mesures publiées, investir dans un
  modèle de correction plus lourd (service facultatif, coût mesuré) ou dans un corpus
  d'erreurs réelles plus large ; l'objectif lui-même n'a pas été modifié.

### P1 — Documents
- [x] D1 — PDF.js intégré : affichage du PDF avec sa mise en page, corrections
  synchronisées avec les zones du document.
- [x] D2 — Aperçus Word, PowerPoint, OpenDocument (rendu fidèle) ; aperçu Excel par
  feuille et cellule.
- [x] D3 — Correction directe des PDF lorsque techniquement fiable (ADR 0012).
- [x] D4 — PowerPoint : graphiques, masques, objets textuels ; détection des
  débordements de texte ; fidélité des exports.
- [x] D5 — EPUB et EML étudiés (intégrés ou impossibilité démontrée).

### P1 — OCR
- [x] O1 — Orientation automatique, redressement, amélioration du contraste.
- [x] O2 — PDF hybrides (texte natif + pages ou zones numérisées).
- [x] O3 — OCR des images intégrées aux documents Office.
- [x] O4 — Évaluation comparative des modèles OCR (ADR 0015, `evaluation/results/ocr.json`).

### P2 — Fonctions avancées
- [x] F1 — Authentification OIDC / LDAP facultative (ADR 0014, `tests/test_auth.py`).
- [x] F2 — Définitions et antonymes à partir de ressources libres (Wiktionnaire, ADR 0013, `tests/test_lexique.py`).
- [x] F3 — Modèles linguistiques locaux évalués, intégration facultative (ADR 0008, trois
  modèles mesurés, `evaluation/results/llm-dev-*.json`, service `ia`, `tests/test_relecture.py`).
- [x] F4 — Correction contextuelle améliorée : reclassement des suggestions par le modèle
  (1ʳᵉ suggestion exacte 0,817 → 0,889 sur `dev`). Volet stylistique par modèle de langue :
  étudié et mesuré sur trois modèles, tous moins bons que les moteurs et modifiant des phrases
  correctes ; non livré, impossibilité documentée (ADR 0008, `docs/LIMITATIONS.md`).

### Clôture
- [x] Z1 — Audit indépendant complet (2 revues, défauts corrigés, `WORKLOG.md`), paquet de
  distribution final reconstruit et installé à vierge (38 tests de bout en bout, 21 formats),
  demande de fusion vers `main`. (Historique : la publication était alors suspendue à
  l'objectif chiffré de qualité linguistique ; depuis l'ADR 0018, section 8, il ne la bloque
  plus. Dernière installation vierge : 50 tests de bout en bout, `docs/RELEASE_REPORT_1.0.0.md`.)

## 8. Orientation du 2026-12-09 : produit complet sans IA générative (ADR 0018)

Le produit principal doit être complet et de qualité sans aucun modèle génératif. Les cibles
précision 0,95 / rappel 0,90 restent des cibles de recherche, mesurées et publiées à chaque
version ; elles ne bloquent plus la publication.

### Moteur linguistique propre
- [x] M1 — Corpus `test2` d'erreurs grammaticales réelles, relu et figé avant le développement
  du moteur (empreinte consignée), jamais utilisé pour ajuster les règles. Empreintes SHA-256 dans
  `evaluation/corpus/reel/LISEZMOI.md`, fichiers inchangés depuis le gel (commit a1df62e) ; une seule
  mesure, après le gel du moteur (`evaluation/results/test2.json`, 2026-12-09).
- [x] M2 — Moteur propre intégré (lexique libre, étiquetage, règles, classifieurs de confusion),
  activé par défaut, tests unitaires par règle (exemples positifs et négatifs). Activé dès que la
  requête ne restreint pas les moteurs (`orchestrator.py`) ; règles G1 à G25, C1 et S1 à S3 couvertes
  par `tests/test_linguistique.py` (détection et abstention pour chacune).
- [x] M3 — Gain mesuré du moteur propre sur `test2` et sur le `test` historique, sans baisse de
  précision au-delà de l'intervalle de confiance ; résultats dans `evaluation/results/`. Test :
  rappel 0,836 → 0,851, précision 0,893 → 0,894 ; test2 : rappel 0,734 → 0,748, précision
  0,756 → 0,755 (IC 95 % [0,726 ; 0,788]) ; `test.json`, `test2.json`, `docs/BENCHMARKS.md`.
- [x] M4 — Aucune fonction ni aucun test du produit principal ne dépend du service `ia`. La
  relecture par modèle de langue n'existe que si `IA_URL` est défini (route `/relecture` : 404
  sinon ; interface : bouton masqué) ; ses tests (`test_relecture.py`, `relecture.spec.ts`)
  simulent le service ; la validation et les bancs s'exécutent sans lui.
- [x] M5 — Coût du moteur propre mesuré (temps, mémoire) sur serveur sans GPU :
  105 000 caractères par seconde sur un cœur, 78 Mo, démarrage 0,36 s
  (`evaluation/results/moteur_propre_cout.json`, `docs/BENCHMARKS.md` § Performances).

### Fonctions rouvertes
- [x] F5 — Règles stylistiques déterministes, facultatives, désactivables par profil
  (`linguistique/style.py`, `data/style/style-fr.tsv`, sous-catégories filtrées par profil).
- [x] F6 — Export DOCX en modifications suivies (révisions Word attribuées), testé
  (`tests/test_docx_suivi.py`, relecture LibreOffice ; Microsoft Word non essayé).
- [x] F7 — Préférences et dictionnaire personnel synchronisés côté serveur (instances avec
  authentification), gestion et révocation des sessions, testées (`tests/test_auth.py`).
- [x] F8 — PDF : traitement amélioré (cellules de tableau et colonnes séparées, césures
  tranchées par le lexique), limites restantes documentées (`docs/FORMAT_SUPPORT.md`).

### Licences
- [x] P3 (voir section 6) — paquet séparé des sources correspondantes des composants tiers,
  obligations de chaque licence vérifiées (`docs/SOURCES_COPYLEFT.md`).
