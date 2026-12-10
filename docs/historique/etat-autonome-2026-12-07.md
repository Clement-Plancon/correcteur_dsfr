# État de la boucle autonome — archive au 2026-12-07 (premier audit, avant la consolidation)

> Document historique : preuves des lots P0 à Z1. Les mentions de GitHub Actions décrivent
> l'intégration continue de l'époque, supprimée le 2026-12-07 (voir `AGENTS.md`). État courant :
> `docs/AUTONOMOUS_STATE.md`.

Mis à jour à chaque lot. Les preuves (commandes et résultats) sont consignées ici ;
le détail technique reste dans `WORKLOG.md`.

## Point de reprise
- Branche : `claude/elegant-gates-ot6xq5`. **Audit du 2026-12-07 : périmètre rouvert**
  (`docs/RELEASE_CRITERIA.md`, section 7 ; backlog lignes 16 à 26). La version 1.0.0
  n'est pas publiée (statut bêta).
- Environnement : au redémarrage du poste, le démon Docker ne démarre pas seul
  (fichier `/var/run/docker.pid` périmé) : `rm -f /var/run/docker.pid; dockerd &`.
- Qualité linguistique (L1–L4) terminée et mesurée ; objectif chiffré non atteint.
  Documents : D1–D5 terminés (aperçus PDF.js, grille des classeurs, correction directe
  des PDF, objets PowerPoint, EPUB et EML). OCR : O1–O3 terminés (prétraitement, PDF
  hybrides, images des documents), O4 (comparaison de modèles, ADR 0015) terminés.
  P2 : F1 à F4 terminés (F4 : reclassement contextuel livré ; style par modèle de langue
  mesuré nuisible, non livré, ADR 0008). Z1 terminé : audit indépendant, paquet final,
  installation vierge, demande de fusion. Seul critère ouvert : objectif chiffré de qualité
  linguistique (0,95 / 0,90) non atteint, bloquant pour la publication de la 1.0.0.

## Preuves

### Tâche 1 — Intégration continue (E3)
- `.github/workflows/ci.yml` : jobs `api` (ruff, pytest avec Tesseract et LibreOffice,
  pip-audit), `interface` (npm audit, types, vitest, build), `pile` (build.sh, Compose,
  verify-airgap.sh, Playwright).
- Premier passage (run 47452146852) : `api` ✅, `interface` ✅, `pile` ❌ à la
  construction : `buildx bake` refusait le secret par défaut `/dev/null`
  (« additional privileges requested: fs.read=/dev/null ») → fichier vide
  `deploy/build-ca-vide.pem`.
- Passage du commit `ffad6cf` (run 47452740576) : `api` ✅, `interface` ✅, `pile` ✅
  (construction des 5 images, Compose `--wait`, `verify-airgap.sh`, Playwright). **E3 validé.**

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
Tâche 3 (C3, C4), 2026-12-05, pile Docker locale (http://127.0.0.1:8080).

Méthode : inventaire automatisé de chaque bouton et lien des 9 pages (texte, nom
accessible, largeur et propriétés CSS calculées, état désactivé), captures d'écran,
puis vérification manuelle des cas suspects. L'inventaire est devenu un test
permanent : `frontend/tests/e2e/interface.spec.ts` (bouton ou lien visible sans nom,
libellé tronqué, lien interne en erreur, route sans titre `h1`).

Constats et suites :
| Constat | Cause | Suite |
|---|---|---|
| Paramètres → « Exporter / Importer / Tout réinitialiser » réduits à un carré de 40 px, libellé invisible | DSFR : dans `fr-btns-group`, un `fr-btn` à icône sans `fr-btns-group--icon-left` est rendu en icône seule | `fr-btns-group--icon-left` ajouté ; corrigé |
| Dictionnaires → import/export du dictionnaire personnel ; actions d'un signalement | idem | corrigé |
| Outils → deux boutons « sans texte » | boutons des onglets inactifs (masqués) | faux positif ; le test ignore les éléments non affichés |
| Paramètres → interrupteurs collés au champ suivant | marge manquante | `fr-mb-3w` |
| Exports du dictionnaire personnel désactivés | dictionnaire vide | comportement voulu (rien à exporter) |
| Thème neutre : police Marianne encore chargée, icône d'onglet Marianne, nom décalé | règles partielles | corrigé, vérifié par capture et axe sous `UI_THEME=neutre` |

Aucun bouton inopérant trouvé : chaque bouton actif déclenche une action vérifiée par
un test de bout en bout (texte, documents, outils dont informations grammaticales et
lisibilité, dictionnaires, paramètres) ou un test d'API (administration).

Éléments 🔶 de la phase 3 (C4) : interface, dictionnaires, profils, outils et thème neutre
passés à ✅ ; restent hors périmètre, documentés dans `docs/LIMITATIONS.md` : définitions
et antonymes (aucune source libre intégrée).

Résultat : `npx playwright test` 25 tests réussis sur la pile Docker (2026-12-05).

### Tâche 4 — Accessibilité (A1, A2)
- `frontend/tests/e2e/accessibilite.spec.ts` :
  - axe (WCAG 2.1 A/AA) sur la liste des documents et l'espace de travail d'un document
    avec un signalement ouvert ; sur l'administration connectée ; en thème sombre sur
    6 pages (les 9 pages en thème clair restent couvertes par `texte.spec.ts`) ;
  - parcours au clavier seul : lien d'évitement → éditeur (atteint par Tab) → saisie →
    F8 → Alt+1 → sortie de l'éditeur par Tab → « Télécharger » (fichier vérifié) ;
    document : « Ouvrir » → signalement → proposition → « Document corrigé » (fichier
    identique à l'original hors correction).
- Déclaration d'accessibilité mise à jour : mesures réellement testées, limites
  (couverture partielle du RGAA, aucun essai avec lecteur d'écran, copie annotée PDF).
  Statut maintenu à « non conforme » (aucun audit RGAA).
- Résultat : `npx playwright test` 35 tests réussis sur la pile Docker (2026-12-05).

### Tâche 7 — SBOM (S3)
- `scripts/sbom.sh` (+ `scripts/sbom_images.py`, bibliothèque standard seule) appelé par
  `scripts/build.sh` ; copié dans le paquet par `export-airgap.sh` ; artefact `sbom` de la CI.
- Exécution locale (2026-12-05, 13 s) : `api-python` 26 composants, `web-npm` 23,
  images : api 163, convertisseur 262, grammalecte 93 (dont Grammalecte 2.3.0 et son
  SHA-256), languagetool 267 (dont 113 bibliothèques Maven), web 114.

### Tâche 6 — Test de charge (E2)
- `scripts/charge.py` ; `cd backend && uv run python ../scripts/charge.py --paliers 5,10,20,40,80
  --duree 60 --documents 10 --sortie ../evaluation/results/charge.json` (pile lancée avec
  `TRUSTED_PROXIES=172.16.0.0/12`). Aucune erreur jusqu'à 80 utilisateurs ; p95 0,34 s à
  40, 1,23 s à 80 ; LanguageTool limitant. Dimensionnement de `docs/ADMINISTRATION.md` réécrit
  à partir de ces mesures.
- Défaut trouvé en préparant le test : limitation de débit par adresse inopérante
  derrière un mandataire (tous les utilisateurs partageaient la limite) → `TRUSTED_PROXIES`
  (`set_real_ip_from`, validé : configuration nginx testée, valeur invalide refusée).

### Tâche 5 — Corpus et mesure (Q1, Q2)
- Corpus : dev 803 éléments / 659 erreurs objectives ; test 429 éléments / 673 erreurs
  objectives (total 1 332). Extensions rédigées par quatre agents sans accès aux moteurs ;
  extension de test relue par deux agents indépendants (22 corrections), versionnée au
  commit `58d5a3b` avant toute mesure.
- Dev : contrôle des faux positifs sur les nouveaux éléments ; 2 annotations corrigées
  (passage mal délimité, dg2-196, dg2-220). Aucune règle modifiée.
- Mesure : `evaluation/benchmark-docker.sh` → `evaluation/results/{dev,test}.json`
  (2026-12-05, deux exécutions identiques). Test : configuration retenue P 0,912,
  R 0,859, F0.5 0,901 ; LanguageTool seul F0.5 0,902. Résultat moins favorable que
  l'ancienne mesure : publié tel quel dans `docs/BENCHMARKS.md`, ADR 0001 et
  ARCHITECTURE révisés.

### Tâche 8 — Paquet hors ligne (E1, S4)
- 2026-12-05 : `scripts/build.sh` (images + nomenclatures), `scripts/export-airgap.sh` →
  `correcteur-0.1.0.tar` (751 Mo, empreinte vérifiée par `sha256sum -c`).
- Installation vierge : pile de développement arrêtée, **les 5 images supprimées**
  (`docker rmi`), paquet extrait dans un répertoire vide, `scripts/install-airgap.sh`
  sous un autre nom de projet (aucun volume existant réutilisé) : sommes de contrôle,
  chargement des images, `.env` et jeton créés, démarrage en 35 s, `verify-airgap.sh`
  20 vérifications réussies (dont réseau interne sans sortie, échec effectif d'une
  connexion sortante, uid ≠ 0, aucune ressource distante, texte témoin absent des journaux).
- `npx playwright test` sur cette installation : 35 tests réussis.
- Amélioration : `install-airgap.sh` démarre avec `--pull never` (échec explicite plutôt
  qu'une tentative de téléchargement si une image manquait).

### Critère C2 — Parcours de chaque format sur la pile
- `scripts/verifier-formats.py` (ajouté à la CI) : pour chaque format déclaré, dépôt,
  analyse, acceptation d'une proposition, export, téléchargement, contrôle (correction
  présente, archive et XML valides, ouverture par LibreOffice).
- 2026-12-05, pile locale : 19 formats sur 19 réussis (`evaluation/results/formats.json`) :
  txt, md, csv, docx, pptx, xlsx, odt, odp, ods, html, pdf (copie annotée), png, jpeg,
  tiff, webp (texte corrigé), doc→docx, xls→xlsx, ppt→pptx, rtf→docx.
- Formats refusés (docm, pptm, xlsm, chiffrés) : `tests/test_security.py`, `tests/test_api.py`.

### Tâche 10 — Fidélité visuelle (P1)
- `tests/test_rendu.py` : DOCX, PPTX, XLSX, ODT ; original et fichier corrigé convertis
  en PDF par LibreOffice, rendus à 100 ppp ; même nombre de pages, une seule page
  modifiée, pixels différents dans une bande < 8 % de la hauteur. 4 tests réussis.
- La fixture PPTX n'avait pas de géométrie (zones de largeur nulle, texte rendu hors
  de la diapositive) : géométrie explicite ajoutée.

### Tâche 11 — Orthographe classique / rectifiée (P1)
- `evaluation/variantes.py`, 30 paires ; résultats `evaluation/results/variantes.json` :
  toutes 0/0, classique 0 trad. / 22 rect. signalées, rectifiée 26 trad. / 0 rect. ;
  uniquement Grammalecte. Consigné dans BENCHMARKS et LIMITATIONS.

### Tâche 9 — Publication 1.0.0 (C1, P1, P2)
- Numéros de version 1.0.0 (`pyproject.toml`, `__init__.py`, `package.json`, Compose,
  `.env.example`, `publiccode.yml` « stable ») ; `CHANGELOG.md` section `[1.0.0] — 2026-12-05`.
- Relecture documentaire indépendante (lecture seule, 30 constats confrontés au code) :
  tous traités. Affirmations fausses corrigées (PDF.js, OCRmyPDF, conteneur d'IA locale,
  chiffres du corpus, tests de charge « non réalisés », prérequis mémoire, CSP,
  isolement), variables manquantes documentées, formats `.dot/.xlt/.pot/.pps/.markdown`
  ajoutés ; dans le code : réglages LLM sans fonction retirés, `OCR_PAGE_TIMEOUT_S`
  désormais transmis au sous-processus ; page d'aide : limites de chaque format.
- Vérification finale sur images 1.0.0 reconstruites (`scripts/build.sh`, 2026-12-05) :
  `ruff` propre, `pytest` 95 réussis, `vitest` 4 réussis, `verify-airgap.sh` réussi,
  `verifier-formats.py` 19/19 formats (`evaluation/results/formats.json`),
  `npx playwright test` 35 réussis. **C1 validé.**
- Paquet `correcteur-1.0.0.tar` (751 Mo) exporté, empreinte et `SHA256SUMS` vérifiés.
  L'installation vierge (E1) a été faite avec le paquet 0.1.0 produit par les mêmes
  scripts ; elle n'a pas été rejouée avec le paquet 1.0.0.
- Point restant non bloquant : `publiccode.yml` déclare `maintenance: community` sans
  contact ; le standard en exige un. Le nom et l'adresse d'un contact relèvent du
  mainteneur et n'ont pas été inventés.

## Lot rouvert (audit du 2026-12-07)

### R1 — Chaînes partagées XLSX, cellules répétées ODS
- Constat : une chaîne de `sharedStrings.xml` utilisée par plusieurs cellules formait un
  seul segment ; la corriger modifiait toutes ces cellules. Même défaut en ODS pour les
  cellules et lignes répétées (`number-columns-repeated`, `number-rows-repeated`).
- Correction : XLSX, un segment par cellule ; la chaîne est dupliquée avant correction et
  seule la cellule visée pointe vers la copie. ODS, cellules de texte répétées dépliées
  (au-delà de 1 000, analysées mais non modifiables, signalé).
- Preuves : `test_xlsx.py` (A2 corrigée, B3 qui partage la chaîne inchangée ; corrections
  différentes sur les deux cellules ; ouverture LibreOffice), `test_odf.py` (A2 corrigée,
  B2/A3/B3 inchangées ; répétition de 5 000 lignes non modifiable).

### R2 — Corrections incompatibles
- Constat : DOCX, PPTX, XLSX et ODF ne vérifiaient pas les bornes des positions ; deux
  insertions au même endroit étaient toutes deux appliquées ; l'interface et l'API ne
  suivaient pas la même règle pour une insertion dans un passage remplacé.
- Correction : `plan_edits` (API) et `overlaps` (interface), mêmes règles partout.
- Preuves : `test_chevauchements.py` (règles + 8 formats modifiables),
  `frontend/src/lib/overlaps.test.ts`.

### R3 — Isolation réseau
- Constat : le service `web` était sur un réseau avec traduction d'adresse (sortie
  Internet possible) et partageait le réseau `interne` avec les moteurs et le
  convertisseur.
- Essai : un réseau `internal` ne publie aucun port (curl : échec) ; un réseau sans
  traduction d'adresse publie le port et bloque la sortie (témoin sur réseau normal :
  connexion vers 1.1.1.1:443 réussie ; sans traduction : délai dépassé).
- Correction : réseaux `front` (sans traduction), `liaison_api`, `moteurs`, `conversion`.
- Preuve : `verify-airgap.sh`, 2026-12-07 : réseaux de chaque service, échec effectif
  d'une connexion sortante depuis les 5 conteneurs, web ne joint ni les moteurs ni le
  convertisseur, témoin positif web → api.

### R4 — Isolation des processus documentaires
- Constat : le sous-processus (même compte que l'API) pouvait lire les autres documents
  en cours (`/work`), la base, le jeton d'administration et joindre les moteurs.
- Correction : confinement Landlock (`documents/confinement.py`, ABI 7 sur le serveur de
  développement), mode `SANDBOX_CONFINEMENT`, état affiché dans l'administration.
- Preuves : `test_confinement.py` (tentatives réelles : lecture d'une autre tâche, /tmp,
  TCP et signal refusés ; exécution de programme autorisée) ; `verify-airgap.sh` (jeton et
  base inaccessibles depuis un processus confiné dans le conteneur) ;
  `verifier-formats.py` : 19/19 formats, OCR compris, sous confinement.

### R5 — Fichiers temporaires
- Constat : un document annulé gardait ses fichiers jusqu'à expiration ; pas de masque.
- Correction : suppression à l'annulation, `umask 077`, balayage testable (`sweep`).
- Preuves : `test_fichiers_temporaires.py` (droits 0700/077, suppression à la demande,
  échec, annulation pendant le traitement, expiration, orphelins, redémarrage) ;
  inspection de `/tmp` et `/work` des 5 conteneurs après le parcours des formats : aucun
  fichier de document résiduel.

### R6 — Installation vierge avec le paquet courant
- 2026-12-07 : `scripts/build.sh` puis `scripts/export-airgap.sh` →
  `correcteur-1.0.0.tar` (751 Mo, sha256 `aa68b549…a506ec`), contenant les
  corrections R1 à R5.
- `E2E=1 FORMATS=1 scripts/test-installation-vierge.sh airgap-bundle/correcteur-1.0.0.tar`
  (script ajouté, rejouable) : pile arrêtée, **5 images supprimées** et absence
  contrôlée, paquet extrait dans un répertoire vide, sommes de contrôle, chargement,
  démarrage sous le projet `correcteur-vierge` ; `verify-airgap.sh` réussi (réseaux
  cloisonnés, sortie bloquée depuis les 5 conteneurs, confinement) ; Playwright
  35 réussis ; 19/19 formats ; désinstallation (aucun conteneur ni volume restant).
- À rejouer sur le paquet final (critère Z1).


### L1–L4 — Qualité linguistique
- Corpus réel gelé : `sha256sum evaluation/corpus/test/reel_wicopaco.txt` →
  `72a82f06…72012` (identique au gel, vérifié avant la mesure).
- Mesure unique du test (2026-12-07) : `evaluation/benchmark-docker.sh --split test
  --perf --output /out/test.json` → configuration retenue P 0,865, R 0,840, F0.5 0,860 ;
  réel P 0,794, R 0,810 ; synthétique P 0,915, R 0,859.
- Aucun faux positif imputable aux règles R1–R11 en dev ni en test (`false_positives`).
- Relance pour les temps seuls après correctifs de performance : métriques identiques
  (comparaison programmatique des deux fichiers, latences exclues).
- `uv run pytest -q` : 150 réussis ; `ruff check` : aucun défaut.

### D1–D2 — Aperçus de mise en page
- `uv run pytest -q tests/test_zones.py tests/test_legacy.py` : zones du PDF natif, alignement
  sur le rendu LibreOffice (docx, pptx, xlsx, odt), API d'aperçu avec et sans convertisseur.
- `E2E_BASE_URL=http://127.0.0.1:8080 npx playwright test documents` : PDF (marque placée
  sur le mot), Word, Excel (grille puis mise en page) ; axe sans défaut ; aucune requête
  externe. Captures d'écran relues (PDF, DOCX, XLSX).

### D3 — Correction directe des PDF
- `uv run pytest -q tests/test_pdf_direct.py` : 6 réussis (remplacements et lignes
  intactes, mode annotation inchangé, corrections non fiables annotées avec motifs,
  polices CID et insertion, glyphes placés un à un non réécrits, API `mode_pdf`).
- Rendus avant/après comparés visuellement (PDF LibreOffice et PDF de navigateur).
- Playwright `documents` : 4 réussis, dont l'export « PDF corrigé (correction directe) ».

### D4 — PowerPoint
- `uv run pytest -q tests/test_pptx_objets.py tests/test_pptx.py` : extraction de tous les
  objets, corrections dans chacun (seules les parties concernées changent, octet pour octet),
  cache incohérent et dessin désynchronisé refusés, débordement estimé, rendu LibreOffice
  après correction contrôlé (texte corrigé présent, ancien texte absent).
- Rendu avant/après relu visuellement (graphique, SmartArt, mention du masque).

### D5 — EPUB et EML
- `uv run pytest -q tests/test_epub.py tests/test_eml.py` : 13 réussis (épine OPF, DRM
  refusé, parties non corrigées identiques octet pour octet, `mimetype` en tête ; courriels
  en quoted-printable, base64, 8 bits, objet RFC 2047, report HTML → texte, chiffrement
  refusé, pièce jointe intacte).

### O1–O3 — OCR
- `uv run pytest -q tests/test_ocr_pretraitement.py tests/test_image_text.py tests/test_ocr.py` :
  pages pivotées (90°, 180°), inclinée (4°), terne : texte identique au texte natif et
  surlignage sur l'encre de la page numérisée ; PDF hybride (texte natif intact, image lue,
  annotation dans l'image, correction directe du natif) ; PDF déjà océrisé non relu ; photo
  ignorée ; DOCX avec image de texte, photo et petite image (seule la première lue, correction
  refusée avec motif, image intacte).

### F3/F4 — Modèles de langue locaux (2026-12-07)
- Service `ia` (llama.cpp 0.3.38, image construite hors ligne depuis une archive vérifiée),
  `POST /api/v1/relecture`, panneau dans l'interface, reclassement des suggestions.
- Banc `evaluation/llm_benchmark.py` ; résultats `evaluation/results/llm-dev-*.json` :
  Qwen3-4B sur 959 éléments (reclassement 1ʳᵉ suggestion 0,817 → 0,889) ; Qwen3-4B, Lucie-7B,
  Mistral-7B sur 240 éléments ; mode style mesuré sur 157 éléments pour les trois.
- Décision : Qwen3-4B recommandé ; mode style retiré de l'API et de l'interface (ADR 0008).
- Revue de sécurité indépendante de l'authentification et de la relecture : 1 défaut moyen
  (adresse client falsifiable → limitation des tentatives contournable) et 10 mineurs,
  corrigés et testés (`WORKLOG.md`).

### Z1 — Clôture (2026-12-07)
- Audit indépendant en lecture seule : 9 défauts confirmés (chiffres non sourcés, garde-fou des
  noms propres, encodages TXT, registre interne à la mise à jour, sauvegarde des secrets,
  contrôle d'origine, chiffres OCR), tous corrigés ; variantes remesurées
  (`dev_ngrams.json`, `dev_lt69.json`, `dev_sans_regles.json`).
- Paquet final : `scripts/build.sh && scripts/export-airgap.sh` ; défauts trouvés au rejeu
  (image `ia` construite sans le miroir, absente du SBOM, empreinte du .tar à chemin absolu)
  corrigés. `E2E=1 FORMATS=1 scripts/test-installation-vierge.sh` : empreinte vérifiée hors du
  poste, installation et vérification réussies, 38 tests Playwright, 21 formats sur 21.
- Intégration continue : test de rendu PowerPoint corrigé (retours à la ligne du rendu).
- Tests : 218 (API), 14 (interface), 38 (bout en bout).
