# Journal de travail

## 2026-12-03

- Initialisation du dépôt. Téléchargement et essai local de LanguageTool 6.6
  (`sha256 5360050…1631`) et de Grammalecte 2.3.0 (`sha256 aaa42197…0684f`).
- Grammalecte : le serveur fourni (bottle) conserve les options par cookie et dans
  un état global ; un service sans état a été écrit (`services/grammalecte/server.py`).
- LanguageTool : tentative de réduction de l'image en supprimant les ressources des
  autres langues → **échec** au démarrage (`NoClassDefFoundError`
  `ArabicHunspellSpellerRule`) : LanguageTool instancie toutes les langues. Abandonné.
- LanguageTool : **800 ms par requête** sans configuration. Profilage (`jcmd Thread.print`) :
  `PipelinePool.createPipeline` à chaque requête. `pipelineCaching=true` → ~30 ms.
- Orchestrateur, API, gestionnaire de tâches documentaires, adaptateurs TXT/MD/CSV.
- Corpus d'évaluation : dev (206 éléments) et test (111 éléments), le test versionné
  avant toute mesure.
- Benchmark dev : défaut de fusion identifié (« Ces projet ») et corrigé ; politiques
  P1 et P2 retenues après mesure. Évaluation test : F0.5 0,961 (LT seul 0,943).
- Interface DSFR (React 19, react-dsfr, CodeMirror 6) : suggestions en positions UTF-16
  remappées à chaque frappe, vérification partielle des paragraphes modifiés, axe exécuté
  par `page.evaluate` pour garder la CSP stricte. 13 tests Playwright.
- Docker : proxy TLS du bac à sable → secret BuildKit `build_ca` facultatif, jamais copié
  dans les images. Swagger UI de FastAPI chargé depuis un CDN → désactivé, auto-hébergé
  sous `/api-docs/`. Restauration via `docker cp` → base possédée par root, API en
  « readonly database » → écriture par stdin en uid 10001.
- Essai airgap : images supprimées, réinstallation depuis le bundle, `verify-airgap` OK.
- DOCX : `id()` des proxys lxml instable → clé par élément ; `xml:space` ajouté seulement
  si nécessaire ; déclaration XML d'origine conservée. Essai pandoc + LibreOffice : seul
  le texte corrigé diffère.
- LanguageTool fusionnait deux segments consécutifs en une phrase → séparation par
  paragraphe vide. Pseudo-suggestions « (été) » filtrées. Benchmark relancé : scores de
  qualité identiques (dev et test), latences mises à jour.
- PPTX : ordre de présentation (`sldIdLst`) et non ordre des fichiers ; champs et sauts
  de ligne protégés ; notes de l'orateur ; diapositives masquées signalées ; pas de
  `xml:space` (DrawingML). Essai réel pandoc → API → LibreOffice : 6 corrections, seuls
  les `a:t` concernés modifiés.
- CSV : le motif « sigle » `[A-Z0-9_-]{2,}` compilé avec `IGNORECASE` excluait toute
  cellule d'un seul mot → filtre partagé `is_textual_cell`, insensibilité à la casse
  limitée aux booléens.
- XLSX : segment = chaîne partagée (localisée par sa première cellule, correction
  appliquée à toutes les cellules qui la partagent, signalé) ; formules et leurs
  résultats jamais lus ; `rPh` ignoré. Essai LibreOffice → API → LibreOffice : 4
  corrections, montants et codes intacts.
- OpenDocument : un seul moteur pour ODT/ODP/ODS (texte direct et « queues » des
  enfants comme morceaux modifiables ; champs et `text:s` protégés ; notes,
  annotations, cadres exclus du paragraphe). LibreOffice refusait les fichiers de
  test (« source file could not be loaded ») : `styles.xml` absent du manifeste →
  corrigé dans les fixtures. Fichiers réels produits par LibreOffice : un champ seul
  (numéro de page des notes ODP) apparaissait comme segment → paragraphes sans texte
  modifiable ignorés. Aller-retour API + diff LibreOffice : seules les corrections
  diffèrent.
- Documentation d'exploitation et de publication. Inventaire des licences produit à
  partir des métadonnées installées : découverte de `@scarf/scarf` (statistiques
  d'installation, via `swagger-ui-dist`) → désactivé (`scarfSettings`) ; l'image
  utilisait déjà `--ignore-scripts`. `opentelemetry-api` (via FastAPI) : API seule,
  aucun envoi.
- `verify-airgap.sh` : ajout du contrôle « texte témoin absent des journaux ». Lors de
  l'essai, le conteneur `api` était arrêté : un `pkill -f correcteur.main` lancé sur
  l'hôte pour l'API de développement avait aussi atteint le processus du conteneur
  (visible depuis l'hôte). Reconstruction : 18/18 contrôles réussis.
- Anciens formats : service `convertisseur` (LibreOffice nogui, image de 811 Mo, profil
  Compose facultatif). Conversions réelles DOC/XLS/PPT/RTF en 0,3 à 0,4 s. Constat : un
  fichier quelconque (même aléatoire) est « converti » par LibreOffice comme du texte →
  l'API identifie d'abord le type par `olefile`, refuse les paquets chiffrés et vérifie
  le type du résultat. Parcours complet sur la pile Docker : 4 formats, corrections
  exportées au format moderne.
- nginx gardait l'adresse IP de l'ancien conteneur `api` après sa recréation (502) :
  résolution dynamique par le DNS de Docker (`resolver 127.0.0.11`, variable dans
  `proxy_pass`). Vérifié : 200 immédiatement après `--force-recreate api`.
- HTML : pas de re-sérialisation (lxml aurait reformaté la page). Relevé des balises par
  `HTMLParser` (positions source), texte = intervalles entre balises, chaque caractère
  affiché relié à son étendue source (entités, espaces normalisés). Test d'égalité
  complète du source après corrections.
- PDF : pdfium pour le texte et les boîtes (pypdfium2), pikepdf pour les annotations.
  Enregistrement incrémental pdfium essayé puis écarté (réécrit polices et contenus).
  Paragraphes : interligne comparé à la médiane de la page, puces, lignes courtes,
  retrait de fin de liste ; en-têtes/pieds répétés au même endroit (±3 pt) écartés ;
  césures U+00AD/U+2010 recollées, tiret ordinaire conservé. Indice global de
  caractère = (page << 24) | indice pdfium, pour les paragraphes sur deux pages.
  Fixtures : LibreOffice (1 page) et Chromium (3 pages, césure, en-tête/pied).
- OCR : Tesseract en sous-processus (TSV, `--psm 3`, `OMP_THREAD_LIMIT=1`), image contrôlée
  et normalisée par Pillow (60 Mpx max, avertissement « bombe » traité comme erreur).
  Lignes OCR converties dans le repère PDF pour réutiliser la reconstitution des
  paragraphes ; indices OCR marqués d'un bit (1 << 23) et boîtes par caractère
  (largeur du mot répartie). Cache par page dans le répertoire de la tâche
  (`OCR_CACHE`) pour éviter une seconde lecture à l'export. Écart mesuré de la boîte
  OCR par rapport au texte natif : < 3 pt (test).

## 2026-12-05 — vers 1.0.0 (CI, sécurité, audit de l'interface)

- CI GitHub Actions : premier passage en échec à la construction (`buildx bake`
  refuse `/dev/null` comme fichier de secret) → fichier vide versionné. Passage suivant
  entièrement vert.
- Tests de sécurité consolidés ; un vrai défaut trouvé : l'import d'un dictionnaire
  invalide renvoyait le contenu du fichier (`input_value` de pydantic) → message générique.
- Audit de l'interface : DSFR réduit à leur icône les `fr-btn` à icône placés dans un
  `fr-btns-group` sans modificateur `--icon-left` (`max-width: 2.5rem; overflow: hidden`).
  Invisible dans les tests fonctionnels (le libellé existe dans le DOM) ; détecté par
  comparaison `scrollWidth > clientWidth`, désormais vérifiée par un test permanent.
- Thème neutre : la police Marianne restait utilisée par les composants qui la
  déclarent directement ; remplacement global (hors code), icône d'onglet propre.
- Accessibilité : axe sur l'espace de travail d'un document, l'administration connectée
  et le thème sombre : aucune violation. Parcours au clavier seul (texte et document)
  automatisés ; Tab sort bien de l'éditeur CodeMirror (pas de piège clavier).
- SBOM : `uv export --format cyclonedx1.5` (expérimental dans uv, sortie vérifiée) et
  `npm sbom` intégrés ; pas d'outil tiers (syft) pour les images : `dpkg-query` exécuté
  dans chaque image sans réseau, jars de LanguageTool copiés hors du conteneur et
  identifiés par leurs `pom.properties` (113 sur 143 archives, le reste par empreinte).
- Test de charge : premier essai prévu depuis une seule adresse → la limite nginx de
  10 req/s par adresse aurait faussé la mesure ; en creusant, même défaut en production
  derrière un mandataire. Correction `TRUSTED_PROXIES` ; le script donne une adresse
  distincte à chaque utilisateur virtuel. LanguageTool sature à ~80 rédacteurs actifs
  (4 cœurs, limites par défaut).
- Corpus élargi (1 332 erreurs). Banc exécuté dans l'image de l'API sur le réseau interne
  (les moteurs n'exposent aucun port) ; premier essai : résultats non écrits (utilisateur
  10001 du conteneur sans droit sur `evaluation/results`), d'où `--user` dans
  `benchmark-docker.sh`. Ancien dev reproduit à l'identique (9 oublis, mêmes identifiants).
- Résultat test : F0.5 équivalente à LanguageTool seul (0,901 / 0,902), rappel +7 points.
  L'avantage mesuré sur 82 erreurs ne tient pas : documentation corrigée. P2 coûte
  du rappel sur le test ; non retouchée (pas d'ajustement sur le test).
- Paquet hors ligne : installation vierge réelle (images supprimées puis rechargées depuis
  le paquet, projet Compose distinct), vérification et tests de bout en bout réussis.
- Relecture documentaire avant 1.0.0 : plusieurs affirmations décrivaient l'architecture
  prévue et non livrée (PDF.js, OCRmyPDF, conteneur d'IA locale) ou des chiffres périmés
  (82 erreurs, 30 ms). Corrigé. Deux défauts de code trouvés au passage : `LLM_ENABLED`
  pouvait annoncer une fonction inexistante (retiré), `OCR_PAGE_TIMEOUT_S` n'atteignait
  pas le sous-processus (environnement réduit) — transmis.
- Version 1.0.0 : images reconstruites, vérifications complètes rejouées sur la pile.

## 2026-12-07

- Audit de l'utilisateur : refus du report de fonctionnalités pour déclarer 1.0.0.
  Périmètre rouvert (RELEASE_CRITERIA section 7), statut ramené à bêta.
- XLSX : la correction d'une chaîne partagée modifiait silencieusement toutes les
  cellules qui l'utilisent. Un segment par cellule, chaîne dupliquée avant correction.
  Même famille de défaut trouvée en ODS (cellules répétées) : dépliage.
- Corrections incompatibles : bornes non vérifiées dans 4 adaptateurs, insertions
  doublées possibles ; règle unique `plan_edits` / `overlaps`.
- Réseau : `internal: true` empêche la publication de ports (essai) ; solution retenue,
  réseau `front` sans traduction d'adresse (essai : sortie bloquée, publication
  possible). Réseaux séparés par usage.
- Landlock disponible (ABI 7) malgré `cap_drop: ALL` et le profil seccomp par défaut de
  Docker : confinement du sous-processus documentaire. Premier essai : tests en échec
  hors conteneur, la liste des chemins autorisés était figée sur l'image ; dérivée de
  `sys.path` et des préfixes Python.
- Démon Docker arrêté après redémarrage du poste (`docker.pid` périmé) : relancé.


- Qualité linguistique (P1, L1–L4). Corpus réel : WiCoPaCo, tirage stable par empreinte,
  relecture ligne à ligne (test : 296 retenus, 114 écartés ; dev : 156 / 84), test gelé
  (empreinte) avant toute mesure. Harmonisation des annotations (espaces insécables avant
  unités abrégées, ordinaux en exposant acceptés) faite avant la mesure.
- n-grammes LanguageTool (4,9 Go) : aucune détection de plus sur dev ; LanguageTool
  6.9-SNAPSHOT : scores identiques à 6.6 ; les archives 6.7 et 6.8 renvoient 404.
- Politique : faux positifs réels dominés par les noms propres et mots étrangers ;
  P1b (variante quasi certaine), P1c, P5, P3. Défaut trouvé : P2 prenait des noms propres
  rétrogradés comme ancres → ancres calculées après P1.
- Règles R1–R11 et P6 : dev R 0,861 → 0,885. Mesure unique du test : P 0,865, R 0,840
  (réel 0,794 / 0,810). Les règles n'apportent rien au test synthétique : ajustement au
  dev, documenté. Performance : deux règles quadratiques (`text[:pos]`) bornées ;
  métriques du test identiques avant et après, vérifiées.

- Documents D1–D2 (aperçus). PDF.js 6.5 copié dans `public/pdfjs` à l'installation (polices
  standard, cartes CMap, wasm) ; aucune ressource distante. Défauts trouvés : option
  `isEvalSupported` supprimée en v6 ; worker `.mjs` servi en `application/octet-stream`
  par nginx (PDF.js retombait sur un faux worker) → type MIME ajouté ; page plus large
  que le panneau tronquée à gauche → ajustement à la largeur ; paquet principal à 1,3 Mo
  → aperçu chargé à la demande. Alignement des segments sur le rendu LibreOffice :
  cellule de tableau PPTX rendue lettre par lettre (« C e l l u l e ») → recherche sans
  espaces en dernier recours. Grille des classeurs : valeurs brutes des cellules non
  textuelles (XLSX : chaînes partagées, booléens, valeurs mémorisées ; ODS : texte
  affiché), plafonnées.

- Documents D3 (correction directe des PDF). Étude sur trois familles (LibreOffice :
  TrueType sous-ensemble sans table Unicode ni codage ; navigateur : CID Identity-H ;
  glyphes placés un à un en Type 3). Premier essai « comparer la suite des glyphes et la
  suite des caractères pdfium » : écarts de comptage (pdfium omet certains espaces) →
  appariement par opération, une opération de texte = un objet texte pdfium (vérifié sur
  les trois familles), opérations non appariées exclues. Codes appris du document.
  Première version : blanc visible après une lettre supprimée (« effectué  de ») →
  répartition de l'écart sur les espaces suivants de la ligne ; deux corrections dans la
  même ligne retombaient sur le blanc → répartition commune ; elle déplaçait aussi le
  début de ligne → seulement après le premier passage. Contrôle après réécriture : texte
  attendu, autres lignes immobiles au centième de point.

- Documents D4 (PowerPoint). Jeu d'essai produit par un script reproductible
  (`tests/fixtures/sources/presentation_riche.py`, python-pptx hors dépendances ; SmartArt
  écrit à la main). Étiquettes de graphique : le cache seul serait écrasé par PowerPoint à
  la prochaine édition des données → correction conjointe de la cellule du classeur
  incorporé par l'adaptateur XLSX. Défauts trouvés : `id()` d'objets lxml éphémères utilisé
  comme clé (deux éléments SmartArt sur trois perdus) → rangs des paragraphes ; la relecture
  des cellules du classeur réécrivait la copie d'origine par-dessus la copie corrigée.
  Débordement : estimation avant/après avec la police intégrée à Pillow (aucune ressource
  externe), alerte seulement si la correction ajoute des lignes dans une zone fixe.

## 2026-12-07 — D5 : EPUB et EML
- EPUB : `epub_adapter.py` lit `container.xml` → OPF → épine ; chaque chapitre passe par
  `html_adapter.parse`/`rewrite` (fonction extraite de l'adaptateur HTML). DRM refusé
  (`encryption.xml` visant un chapitre), entités refusées, correction rendant le XHTML mal
  formé écartée ; seules les parties corrigées sont réécrites dans l'archive.
- EML : découpage MIME sur les octets (frontières), sans re-sérialisation par `email` ;
  seule la partie corrigée est décodée et ré-encodée (QP, base64, 7/8 bits), en-têtes
  `Content-Transfer-Encoding`/`charset` ajustés si nécessaire ; objet réécrit (RFC 2047).
  Défaut trouvé en test : messages en CRLF (politique SMTP) → fins de ligne normalisées au
  décodage et rétablies à l'encodage.

## 2026-12-07 — O1–O3 : prétraitement OCR, PDF hybrides, images des documents
- Prétraitement sans dépendance nouvelle (Pillow seul) : fond divisé par un fond estimé
  (réduction + filtre maximum), contraste étiré, orientation par l'OSD de Tesseract
  (« Rotate: R » = rotation horaire de R°, vérifié empiriquement), inclinaison par profil de
  projection (rangées moyennées par `resize((1, h), BOX)`, variation maximale). Mesure sur
  une page de synthèse dégradée (similarité des mots avec la lecture de la page droite) :
  pivotée 90°/180° 0,00 → 1,00 ; inclinée −6° 0,00 → 1,00 ; ombre 0,19 → 1,00 (première
  version par soustraction du fond : 0,52, remplacée par la division).
- PDF hybrides : images ≥ 4 % de la page rendues et lues, mots recouvrant du texte natif
  écartés (un PDF « interrogeable » produit par Tesseract n'est pas lu deux fois), photos
  écartées (moins de 12 lettres ou confiance < 60). Défaut trouvé : `get_pos` inexistant
  dans pypdfium2 5 (`get_bounds`), masqué par une exception trop large → exception ciblée.
- Images des documents : segments `editable=False` (motif affiché), corrections refusées
  à l'export par le sous-processus avec leur motif. Défaut trouvé en test : appeler
  `sandbox.main` dans le processus de test y applique Landlock → appel en sous-processus.

## 2026-12-07 — F1, F2 : authentification facultative, définitions et antonymes
- Lexique : extraction wiktextract du Wiktionnaire francophone (`raw-wiktextract-data.jsonl.gz`,
  CC BY-SA 4.0) convertie en SQLite : 2 111 987 entrées, 464 Mo, ouverte en lecture seule
  (`immutable=1`), recherche ≈ 0,02 ms. Une forme fléchie renvoie à son lemme. Le fichier
  n'est pas intégré aux images (taille, licence de partage à l'identique) : l'administrateur
  le construit et le monte (`deploy/docker-compose.lexique.yml`).
- Authentification : cookie signé (HMAC-SHA-256) sans stockage serveur ; OIDC par code + PKCE,
  jeton d'identité reçu par TLS du point « token » (signature non vérifiée, conformément à
  OIDC Core § 3.1.3.7 point 6) ; LDAP par `ldap3` (LGPL-3.0), DN échappé (RFC 4514) et filtre
  échappé (RFC 4515). Configuration incomplète → l'API refuse de démarrer. 10 tests
  (`tests/test_auth.py`), dont un annuaire simulé (`ldap3` MOCK_SYNC) et un fournisseur OIDC
  simulé.
- Déploiement : les réseaux du service `api` sont tous internes ; le fichier complémentaire
  ajoute le réseau `identite` et les secrets `session_secret` (créé par `init-secrets.sh`) et
  `auth_secret`.
- Vérification sur la pile Docker (mode LDAP, annuaire injoignable) : `GET /config` →
  `auth.mode = ldap` ; `POST /check` sans session → 401 ; la page de connexion affiche
  « L'annuaire n'est pas joignable pour le moment. » Avec une session : onglets Définitions
  (« aimable » : 3 sens et le prénom) et Antonymes (« grand » : 10 antonymes), source et
  licence affichées.

## 2026-12-07 — O4 : comparaison des modèles OCR
- Banc `evaluation/ocr_benchmark.py` : 28 pages de synthèse (4 polices × 7 états), CER/WER par
  distance de Levenshtein bit-parallèle (Myers), vérifiée contre une programmation dynamique.
- Défauts trouvés : premier passage du modèle `best` à CER 1,0, car son dossier tessdata n'avait
  pas `configs/tsv` (sortie TSV vide) → `configs` et `tessconfigs` copiés depuis le paquet
  Debian. Chargement local d'OnnxTR : `input_shape` en liste refusé → converti en tuple.
- Résultats : prétraitement décisif (pages inclinées, pivotées, ombrées) ; `best` WER 0,023
  contre 0,031 (fast) ; OnnxTR moins bon (alphabet sans ’ « » œ) et plus lent. Durées mesurées
  sur une machine chargée : indicatives.
- `deploy/docker-compose.ocr-best.yml` vérifié sur la pile : `tesseract --list-langs` lit
  `/tessdata`, 21 formats sur 21 analysés (`scripts/verifier-formats.py`).


## 2026-12-07 — Revue de sécurité de l'authentification et de la relecture
- Revue indépendante (lecture seule) des modules `auth`, `api/auth`, `_gate`, `relecture` et
  du service `ia`. Défaut principal confirmé dans le code d'uvicorn et la configuration nginx :
  `forwarded_allow_ips="*"` + `$proxy_add_x_forwarded_for` → l'adresse retenue est la plus à
  gauche, fournie par le client ; la limite de 10 tentatives LDAP était contournable.
  Corrigé côté nginx (`$remote_addr`, déjà résolu par `real_ip` si `TRUSTED_PROXIES`).
- Autres corrections : CSRF depuis un sous-domaine voisin (`Sec-Fetch-Site`/`Origin` vérifiés
  pour les requêtes modifiantes avec cookie), type des jetons, nom tronqué, `unbind` LDAP en
  `finally`, annulation de la relecture à la déconnexion, `mode` non textuel → 400,
  `--no-slots`, permissions de `init-secrets.sh`, verbe retiré d'un message d'erreur.
- Annulation de la relecture vérifiée avec un faux service lent (8 s) : premier essai,
  `request.is_disconnected()` ne voit jamais la déconnexion derrière le middleware HTTP de
  Starlette (portée annulée avant la lecture) ; corrigé en attendant `http.disconnect` dans une
  tâche concurrente. Requête abandonnée à 2 s → 499, la suivante obtient 200 (et non 429).
- Journal de llama.cpp vérifié sur 959 requêtes : aucun texte, seulement durées et jetons.
- Tests ajoutés (`test_auth.py`, `test_relecture.py`) ; 214 tests passent.

## 2026-12-07 — F3/F4 : comparaison des modèles et décision
- Lucie-7B-Instruct v1.1 et Mistral-7B-Instruct v0.3 (Q4_K_M) sur un élément sur quatre du
  corpus `dev` (240) ; Qwen3-4B recalculé sur le même échantillon depuis le cache.
- Modèle seul : Qwen P 0,938 / R 0,704 ; Lucie 0,863 / 0,847 ; Mistral 0,727 / 0,787.
  Reclassement (1ʳᵉ suggestion, moteurs 0,806) : Qwen 0,889 ; Lucie 0,917 ; Mistral 0,894.
- Style (157 éléments) : moteurs 18 corrections exactes et 3 modifications de phrases sans
  erreur ; Qwen 14 et 72 ; Lucie 8 et 30 ; Mistral 4 et 159 → mode style retiré de l'API
  (400) et de l'interface ; conservé dans le banc pour la reproductibilité.
- Qwen3-4B recommandé (meilleure précision propre, plus petit, plus rapide). ADR 0008 réécrit,
  BENCHMARKS, ADMINISTRATION, LIMITATIONS, licences, critères F3/F4.

## 2026-12-07 — Z1 : vérification sur la pile
- Images `api`, `web`, `ia` reconstruites ; pile démarrée avec `docker-compose.ia.yml` et
  Qwen3-4B : `POST /relecture` → 2 propositions en 4,9 s ; mode `style` → 400 ; `/slots` du
  service `ia` → 501 ; journal du service sans texte. Playwright : 38 tests réussis.
- Contrôle visuel : numéros des listes de signalements et de propositions tronqués à gauche
  (le DSFR écrit `ol > li::marker { content: var(--ol-content) }`, la correction précédente ne
  neutralisait que `--ol-type`) → `--ol-content: none` et marqueur vidé ; vérifié à l'écran.
- Exemple réel de proposition fausse du modèle : « qu'il vient » → « qu'ils viennent » (les
  moteurs proposent « vienne ») ; elle reste à part et non reclassée, comme prévu.
- Rejeu de `scripts/build.sh` : l'image facultative `ia` était construite avec
  `debian:trixie-slim` du Docker Hub au lieu du `BASE_IMAGE` de `deploy/.env` (refus 429 du
  registre public) → valeur lue dans `deploy/.env`, comme pour les autres images.
- Paquet final reconstruit (`build.sh`, `export-airgap.sh`) et installation vierge rejouée
  (`E2E=1 FORMATS=1 scripts/test-installation-vierge.sh`) : installation et vérification
  réussies, 38 tests Playwright réussis, 21 formats sur 21 analysés.
- Défauts trouvés au rejeu : la nomenclature (SBOM) omettait l'image facultative `ia` →
  ajoutée, avec llama.cpp (version, empreinte, source) ; `correcteur-X.Y.Z.tar.sha256`
  contenait le chemin absolu du poste de construction, donc `sha256sum -c` échouait sur le
  serveur après transfert (défaut antérieur) → nom relatif, et contrôle ajouté à
  `test-installation-vierge.sh` (empreinte vérifiée dans un autre répertoire).

## 2026-12-07 — Audit indépendant final
- Revue en lecture seule (chiffres, formats, règles de CLAUDE.md, cohérence de la
  documentation, code récent) : 9 défauts confirmés, tous traités.
- Relecture : le garde-fou « nom propre » laissait passer « Paris » → « paris » (seul le cas
  majuscule → majuscule était filtré) → tout mot à majuscule hors début de phrase est protégé.
  Mesures recalculées depuis le cache des réponses (aucun nouvel appel au modèle) : Qwen3-4B
  seul P 0,956 / R 0,673 (au lieu de 0,957 / 0,686), union R 0,941 ; reclassement inchangé
  (0,889) ; Mistral style 159 au lieu de 160. ADR 0008 et BENCHMARKS mis à jour ; écart Lucie
  / Qwen recompté (5 signalements sur 180, et non « environ 7 »).
- TXT : UTF-16 gros-boutiste réécrit petit-boutiste, et octets 0x81/0x8D/0x8F/0x90/0x9D en
  cp1252 lus en « � » (tout export échouait) → encodages exacts (`encode_text`), 4 tests.
- `update-airgap.sh` sans poussée vers le registre interne (`REGISTRY`) → fonction commune
  `push_registry` ; `--pull never`. Sauvegarde : `session_secret` et `auth_secret` ajoutés.
- Contrôle d'origine (CSRF) sans `Sec-Fetch-Site` : comparait `Origin` (avec port) à `Host`
  (sans port, `$host` de nginx) → noms d'hôte comparés.
- OCR : rapports de vitesse et de taille ramenés au seul modèle par défaut (2,2 à 11,3 fois
  plus lents, 149 à 180 fois plus lourds, `ocr.json`). Variables non documentées ajoutées.
- Chiffres non sourcés relevés par l'audit, remesurés (politique actuelle, moteurs lancés à
  part pour le banc) : n-grammes (`dev_ngrams.json`) P 0,910 / R 0,886 contre 0,910 / 0,885
  sans (une erreur de plus, comme avant) ; LanguageTool 6.9-SNAPSHOT (`dev_lt69.json`)
  identique à 6.6 ; politique sans règles R1-R11 (`dev_sans_regles.json`, nouvelle option
  `benchmark.py --sans-regles`) R 0,861, 756 détections contre 777 : le « 0,861 → 0,885,
  21 détections » de BENCHMARKS est confirmé et désormais sourcé. ADR 0006 et 0011 mis à jour.
  Mesure du test du 2026-12-05 restaurée depuis git (`results/historique/`) pour l'ADR 0001.
- Intégration continue : le travail `api` échouait depuis le matin sur
  `test_rendu_apres_correction` (LibreOffice de la CI : « Service des \r\nressources », retour à
  la ligne du rendu dans une zone étroite ; le texte corrigé est juste) → blancs normalisés
  avant la comparaison. Une erreur ruff plus ancienne (c182380) était déjà corrigée.

## 2026-12-07 (second audit : consolidation)

- GitHub Actions supprimé ; protection de branche vérifiée (branche non protégée, aucun
  ensemble de règles, aucun statut exigé). `scripts/validate.sh` à trois modes : la validation
  porte sur un instantané du commit poussé (`git archive`), jamais sur l'arbre de travail ;
  cache des résultats réutilisé seulement si l'arbre, `deploy/.env`, le démon Docker, les images
  de base et les outils sont identiques. Tests lents marqués `lent` (rapide : 177 tests en 6,5 s).
  Mode complet : tout test ignoré fait échouer la validation.
- Interruption : bash diffère les pièges tant qu'une commande au premier plan tourne →
  commandes lancées en arrière-plan suivies de `wait`, descendants tués dans le piège. Vérifié :
  interruption pendant le démarrage de la pile → 0 conteneur, volume, réseau ou image de test
  restant ; conteneur de développement voisin intact.
- Démon isolé : `unshare --net` + `dockerd` à racine, socket et cgroup propres ; `grep` sur
  `/proc/mounts` sous `set -e` interrompait le nettoyage → protégé. Installation vierge du
  paquet 1.0.0 réussie hors ligne dans ce démon.
- Audit OSV : Python et npm sans vulnérabilité corrigeable ; image LanguageTool : 61
  corrigeables (Java de LT 6.6, OpenSSL) → critère S5 ajouté. Les anciens SBOM ne portaient pas
  le paquet source Debian (OpenSSL sous-compté) → propriété ajoutée à `sbom_images.py`.
- Validation complète sur `caf151b` : 19 réussis, 1 facultatif non exécuté (shellcheck), 401 s.
- Documentation réconciliée : ancien état archivé dans `docs/historique/`, nouvel
  `AUTONOMOUS_STATE.md`, backlog (tâches 20-26 faites, 27-47 ajoutées), limites et critères
  alignés sur `test.json`, `publiccode.yml` complété (aucun contact inventé).
- Vulnérabilités de l'image LanguageTool (S5) : 6.6 est la dernière version publiée → jars
  remplacés dans `libs/` (noms sans version, classpath du manifeste inchangé) par la version
  corrective de la même branche (OSV : logback 1.5.34, Jackson 2.18.11, Guava 33.7.2, Netty
  4.1.137, commons-lang3 3.18.0, OpenNLP 1.9.5, org.json 20260719, MariaDB 3.4.5), pris dans
  `vendor/maven/` ou Maven Central, SHA-256 fixées. OGNL est relocalisé dans `mybatis.jar` :
  exception justifiée (aucune base configurée). Réponses brutes de LanguageTool identiques à
  l'image d'origine sur les 959 textes du `dev`. Debian : `apt-get upgrade` dans l'étage final
  de chaque image. Image d'essai : 61 → 0 vulnérabilité corrigeable (150 sans correctif publié).
  Reconstruction complète bloquée pour l'instant : Docker Hub répond 429 à la résolution de
  `debian:trixie-slim` (essai fait sur une image dérivée de l'image locale).
- Qualité, taxonomie du `dev` (étiquettes du corpus) : manques sur erreurs humaines réelles
  (40/220), homophones (29/111, rappel 0,74), accords sujet-verbe (14/61) dont à distance (6/10)
  et collectifs (3/5) ; faux positifs surtout sur les textes encyclopédiques réels (34 sur 77 :
  noms propres, mots rares). Cascade observée : verbe accordé au nom le plus proche, puis
  participe signalé à tort.
- Modèle masqué (CamemBERT base, ADR 0016) : ajout depuis toutes les flexions nuisible (biais
  de longueur de la pseudo-vraisemblance) ; restreint aux homophones et déterminants de même
  nombre de segments : +7 TP / 0 FP (moitié A), +9 / +1 (moitié B), +9 / +2 sur le `test`
  (R 0,840 → 0,848). Filtre sans effet utile. Coût ~14 min pour 200 000 caractères : non intégré.
- Accords sujet-verbe par dépendances (spaCy, ADR 0017) : moitié A +5 TP / 0 FP après
  abstentions, moitié B +3 TP / +4 FP → non retenu, `test` non mesuré.
- Niveaux de confiance (§10) : précision par accord des moteurs stable entre les moitiés du
  `dev` (deux moteurs 0,94 / 0,97 ; un moteur 0,81 / 0,83) ; mesure `dev`/`test` ajoutée au banc
  (`precision_par_accord`, `fiabilite-*.json`) : unanime 0,944, unique 0,682 sur le `test`.
  Badge « Étayé » / « À vérifier » dans la fiche d'un signalement ; rien n'est retiré ni déplacé.

## 2026-12-08

- Reprise après redémarrage de la machine (démon Docker relancé, ressources conservées).
- Qualité : retrait des règles d'un seul moteur peu précises sur la moitié A (2 règles) →
  moitié B −2 FP mais −3 TP : non retenu. Mots à majuscule en milieu de phrase : effectifs trop
  faibles (une dizaine par moitié). Conclusion consignée pour arbitrage (RELEASE_CRITERIA).
- Licences : sources des composants copyleft recensées (`docs/SOURCES_COPYLEFT.md`) ; seules
  celles de Grammalecte sont jointes ; téléchargement du dépôt LanguageTool refusé par la
  politique réseau de l'environnement → critère P3 ouvert, arbitrage (sources jointes ou offre
  écrite, qui exige un contact). Données d'évaluation ajoutées à THIRD_PARTY_LICENSES.
- Consigne du mainteneur : aucune nouvelle fonction ; tâches 35, 36, 37, 42 reportées (⏸).
- Sécurité (tâche 43) : témoin positif ajouté à `verify-airgap.sh` (conteneur jetable de
  l'image de l'API sur le réseau par défaut) ; sur la machine de développement il joint
  Internet, donc les échecs de connexion des services prouvent l'isolement configuré.
- Accessibilité (tâche 41) : tests 10.11 (320 px), 10.12 (espacement), 8.3/8.5/8.6 ajoutés ;
  le premier essai signalait le bouton « Menu » du DSFR, réduit à son icône par conception :
  le test compare désormais avant et après l'espacement. `docs/ACCESSIBILITE.md`.
- UX (tâche 40) : captures de l'espace de correction à 1920, 1280, 768 px, clair et sombre,
  examinées ; aucun défaut constaté.
- Performances (tâche 44) : image LanguageTool corrigée comparée à l'image d'origine (2 cœurs,
  959 textes) : 15,3 s contre 16,7 s, pas de régression. Document de 480 132 caractères :
  analyse 104 s, export 0,6 s, 175 décisions écartées pour chevauchement (prévu). Scripts
  versionnés `evaluation/perf_languagetool.py`, `evaluation/volume_document.py`.
- Tâches 38/39 : comportements PDF multi-opérations, numérisations dégradées, formules et
  signatures déjà testés et documentés ; numérisations réelles non disponibles (aucun document
  confidentiel collecté).
- Exploitation (tâche 45) : deux défauts du retour arrière trouvés en préparant l'essai de
  publication. (1) Les images des moteurs gardaient leur étiquette (`languagetool:6.6`) alors
  que leur contenu avait changé : la mise à jour écrasait l'image précédente. Étiquettes
  désormais suffixées par la version du correcteur. (2) `update-airgap.sh` écrasait la
  configuration Compose et les scripts ; le retour arrière (VERSION seule) relançait les
  anciennes images avec la nouvelle configuration. Configuration précédente conservée dans
  `precedent/`, restaurée par `scripts/retour-arriere.sh` ; `test-installation-vierge.sh`
  l'utilise et vérifie la version de l'API en service. Simulation (docker factice) réussie ;
  essai réel dans la validation de publication.
- Validation de publication (4a37416) : 34 contrôles réussis, 1 échec — option `auth` : le test
  configurait un annuaire en `ldap://`, que l'API refuse au démarrage (mots de passe en clair).
  Défaut du test, corrigé (`ldaps://`). Mise à jour 1.0.0-rc1 → 1.0.0 et retour arrière réussis.
- Validation de publication (0bac50c) : `validate.sh --release` réussie, 35 contrôles réussis,
  0 échec, 1 facultatif non exécuté (shellcheck) ; bancs finaux identiques aux mesures publiées ;
  audit des images : 0 vulnérabilité corrigeable ; installation vierge, mise à jour 1.0.0-rc1 →
  1.0.0 et retour arrière réussis (rc1 = paquet du 2026-12-07 renuméroté, décrit dans le
  rapport). Jeton de la pile de test trouvé en clair dans le rapport : masquage ajouté.
  `docs/RELEASE_REPORT_1.0.0.md`, résultats bruts dans `evaluation/results/publication-1.0.0/`.
  Publication suspendue à l'arbitrage du mainteneur (qualité, sources copyleft).

## 2026-12-08 (suite) — Moteur linguistique propre, style, sessions

- Règles G1–G13 du moteur propre (accords, homophones grammaticaux, attribut après « être »),
  politique P7 des mots inconnus. Faux positifs examinés sur dev et dev2 un par un : inversion
  du sujet, verbes homographes d'adjectifs (« nos concurrents excellent »), « personne » nom,
  antécédent de « qui » après préposition, auxiliaire avant modal → abstentions ajoutées.
- Classifieur de confusions C1 (perceptron moyenné par ensemble, contexte seul, étiquettes
  recalculées en masquant le mot) entraîné sur texte correct (UD train, phrases « après » de
  WiCoPaCo hors corpus d'évaluation) ; seuils par mot calibrés sur un échantillon réservé
  (taux 1/1000, au moins 50 occurrences, sinon jamais signalé). Premier réglage par ensemble
  trop prudent (petits ensembles à seuil nul) → seuils par mot.
- Style déterministe : pléonasmes, tours critiqués, anglicismes (recommandations de la
  Commission d'enrichissement), formules lourdes (`data/style/style-fr.tsv`), répétitions,
  phrases longues. Entrées à risque retirées après examen (« digital », « conséquent », etc.).
- Banc dev et dev2 (`evaluation/results/dev-moteur-propre.json`, `dev2-moteur-propre.json`) :
  configuration complète (LanguageTool, Grammalecte et moteur propre) contre optimisée —
  dev F1 0,907 contre 0,899 (FP 67 contre 72), dev2 F1 0,696 contre 0,663 (FP 184 contre 190).
  Moteur propre seul : P 1,000 R 0,208 (dev), P 0,994 R 0,246 (dev2), 0,6 à 1,4 ms par texte.
  test et test2 non mesurés à ce stade.
- Sessions côté serveur (F7) : révocation, fermeture des autres sessions, comptes désactivés
  par l'administrateur, synchronisation facultative des préférences ; comptes stockés sous
  pseudonyme HMAC uniquement.
- Export Word en modifications suivies (F6) : runs isolés aux bornes du passage, texte d'origine
  placé dans `w:del` (`w:delText`), remplacement dans `w:ins` avec la mise en forme du début du
  passage, au nom de « Correcteur » ; identifiants supérieurs à ceux du document. Mêmes refus
  que la correction directe (champs, tabulations). Vérifié : vues « tout accepter » et « tout
  refuser », relecture LibreOffice (suppressions et insertions reconnues), route d'export.
  Microsoft Word non essayé (pas de licence dans l'environnement).
- PDF (F8) : tiret ordinaire en fin de ligne tranché par le lexique (césure si seul le mot soudé
  est attesté, trait d'union si seul le composé l'est) au lieu d'être toujours conservé dans le
  texte natif ; supprime les fausses alertes « exem-ple » des PDF justifiés.
- Validation complète avant poussée : (1) démon Docker arrêté par le redémarrage du conteneur
  de travail → relancé ; (2) non-régression dev en échec sur `tp` (777 → 775). Cause : P7 classe
  « à vérifier » deux noms propres en minuscules pour lesquels les moteurs proposaient des mots
  sans rapport (« vigipirate » → « viviparité »), en échange de 5 faux positifs retirés.
  Arbitrage accepté et documenté ; référence `dev.json` remplacée par une mesure complète
  (ancienne : `historique/dev-2026-12-07.json`). P7 conserve en outre toute proposition qui ne
  diffère que par la casse.
- Sources correspondantes (P3) : `scripts/export-sources.py` (paquets source Debian, `-sources.jar`
  Maven, archives Java identifiées par SHA-1, sdist PyPI, archives npm, Grammalecte, archive du
  projet ; empreintes vérifiées ; manifeste ; mode strict) et étape `sources` de la validation de
  publication. Essai : Python et npm complets, Maven partiel (limitation de débit du mandataire),
  Debian vérifié sur échantillon (espace disque insuffisant ici pour la collecte complète).
  Obligations par licence documentées dans `docs/SOURCES_COPYLEFT.md`.
- Dictionnaires : +319 entrées (sigles administratifs, outils et formats, codes juridiques et
  locutions latines, sigles scientifiques), retenues seulement si absentes du lexique (sinon sans
  effet) ; termes ambigus avec un mot courant écartés (« Element », « Matrix », « Spring »).
  Nouveau test `test_dictionnaires.py` : il a révélé des défauts antérieurs — doublon « URSSAF »,
  locutions découpées en mots isolés (« in », « Pro », « et » autorisés seuls) — corrigés.
- PDF (F8) : ligne coupée aux grands écarts horizontaux (> 2 cadratins) → chaque cellule de
  tableau ou colonne juxtaposée devient un paragraphe ; avant, tout un tableau LibreOffice 3 × 4
  était réuni avec le paragraphe suivant (fixture `tableau.pdf`, générateur versionné).
- Accords à distance (G9) : le sujet nominal est rattaché au verbe à travers une chaîne de
  compléments (préposition, déterminants, adjectifs, participes épithètes, jusqu'à 14 jetons) ;
  « le nombre / la liste / la série de… » au singulier défini imposent le singulier, les
  collectifs indéfinis (« un grand nombre de… ») et « l'ensemble des… » restent libres (accord
  par le sens admis) ; chaîne non reconnue → abstention. Mesure (moteur propre seul) : dev
  tp 183 → 189, 0 faux positif ; dev2 inchangé (tp 157, 1 FP). Moteur version 4.
- Participe passé avec « avoir » et COD antéposé (G14) : « que » relatif dont l'antécédent est le
  groupe DET NOM qui le précède, sujet pronom ou nominal, auxiliaire avoir, participe d'un verbe
  transitif direct. Abstentions : antécédent complément d'un autre nom (« la liste des agents
  que… »), participe suivi d'un infinitif, d'un objet ou de « à », COD « en », verbes de mesure
  et participes à ellipse (« pu », « dû », « voulu »…). Premier essai : presque rien détecté
  (« fait » exclu à tort, lecture « écrit » au présent, verbe principal suivant pris pour un
  objet, « en compte » pris pour le COD « en ») → corrigé. Mesure (propre seul) : dev tp
  189 → 200, dev2 157 → 158, aucun faux positif. Moteur version 5.
- Adverbes de quantité (G15) : « beaucoup / peu / trop / tant / assez / bon nombre / nombre de »,
  « la plupart des » + nom exclusivement pluriel en tête de proposition, compléments du nom
  franchis comme pour G9, verbe au singulier → pluriel. « Combien » exclu (inversion), nom
  singulier ou indifférent → abstention. Mesure (propre seul) : dev tp 200 → 205, dev2 inchangé,
  aucun faux positif. Moteur version 6.
- Incident de procédure : un `git push` lancé avant les commits G14 et G15 les a envoyés alors que
  le hook pre-push n'avait validé que le commit précédent (avec le transport HTTPS, git relit la
  référence locale après le hook). Les deux commits n'avaient passé que la validation rapide ;
  validation complète relancée sur 26f5055. Correction : le hook refuse désormais le push si une
  branche a bougé pendant la validation (`tests/test_hook_pre_push.py`).
- Homophones structurels (G16) : « et » → « est » dans une phrase sans verbe conjugué ouverte par
  DET NOM (nom sans lecture adjectivale : « Le rouge et noir » reste correct) ; « est » → « et »
  quand la proposition a déjà son verbe et qu'aucun subordonnant, pronom relatif ni signe de
  ponctuation ne précède ; « ces propres » → « ses » ; « ses NOM-ci » → « ces » ; « s'en » + nom
  → « sans » ; « sûr » + déterminant → « sur ». Faux positifs trouvés et corrigés en cours de
  route : relative (« Le rapport qu'il a rédigé est clair »), « quant » fautif pour « quand »
  (dev), flèche « → » dans la documentation. Contrôle complémentaire : 24 000 mots de la
  documentation du projet, aucun signalement G9/G14/G15/G16. Mesure (propre seul) : dev tp
  205 → 214, aucun faux positif ; dev2 inchangé. Moteur version 7.
- G17 : (a) sujets coordonnés par « et » avec « moi », « toi », « nous » ou « vous », chaque
  membre étant un groupe nominal simple, un nom propre ou un pronom tonique → 1re ou 2e personne
  du pluriel ; (b) « chacun / aucun des… » + verbe pluriel → singulier (compléments franchis comme
  pour G9) ; (c) participe d'un verbe pronominal après « se » + être, accordé avec le sujet, sauf
  complément d'objet après le participe (« s'est lavé les mains ») et verbes dont le réfléchi est
  complément indirect (« se sont parlé », « succédé », « demandé si… », « rendu compte »).
  Validation complète de 26f5055 (G14, G15) réussie. Mesure (propre seul) : dev tp 214 → 224,
  aucun faux positif ; dev2 inchangé. Moteur version 8.
- Faux positifs d'orthographe sur dev2 (texte réel) : 159 des 184 faux positifs de la configuration
  complète viennent des mots inconnus (noms propres, latin scientifique, mots étrangers, CJK). P1b
  gardait comme faute un nom propre dont la proposition diffère d'une lettre (« Thuringie » →
  « Thuringe », « Menthon » → « Menton »). Nouvelle politique P8 (indices de contexte, sans IA) :
  chiffre ou écriture non latine, possessif anglais, mot capitalisé répété dans le texte, mot
  capitalisé après un prénom ou un nom propre (directement ou par une particule « de », « von »…),
  binôme latin. Premier essai : perte de « Ville de Mulhpouse » (nom commun capitalisé pris pour un
  prénom) → l'indice exige désormais un mot qui n'est pas un nom commun du lexique. Mesure :
  dev2 complète FP 184 → 169 sans perte ; dev sans changement de vrais positifs ni de faux positifs.
- G18 : participe passé avec « avoir » après le pronom COD « les » (« je les ai lu » → « lus »,
  genre proposé au choix) ; abstention devant un infinitif, « à », « de » ou « que », et pour « l' »
  (genre inconnu). Mesure (propre seul) : dev tp 224 → 225, aucun faux positif ; dev2 inchangé.
  Moteur version 9.
- G19 : sujet inversé après un complément circonstanciel en tête de phrase (« Dans ce répertoire
  se trouve les fichiers » → « trouvent ») ; limité aux verbes précédés de « se », sans emploi
  transitif direct, ou de présence et de position (figurer, rester, exister…), le groupe nominal
  pluriel devant clore la proposition. Faux positif trouvé à l'essai et exclu : impératif suivi
  de son objet (« Dans ce cas, envoie les documents »). Mesure (propre seul) : dev tp 225 → 227,
  aucun faux positif ; dev2 inchangé ; documentation : aucun signalement hors exemples cités.
  Moteur version 10.
- P8 étendue (faux positifs restants de dev2) : mot suivant un nom de langue (« du latin caput,
  capitis »), troisième terme d'un nom scientifique, mot capitalisé en tête de phrase suivi d'un
  verbe conjugué (sujet sans déterminant : « Baker consacre »), mot capitalisé suivi d'un autre
  nom propre (« Rolling Stones »), sauf proposition ne rétablissant que l'accent de l'initiale.
  Premier essai : perte de deux fautes de dev2 (« berger allemand » pris pour un nom de langue) →
  construction explicite exigée (« du latin », « en anglais »…). Mesure : dev complète FP 67 → 64
  (tp 806 → 808) ; dev2 complète FP 169 → 155, sans perte ; références `dev.json` et
  `dev2-moteur-propre.json` remesurées.
- G20 : « tout » adverbe après « être » devant un adjectif ou participe exclusivement féminin à
  initiale consonantique → « toute(s) » ; invariable devant une voyelle, abstention devant « h »
  (muet ou aspiré) et pour les adjectifs épicènes. Mesure (propre seul) : dev tp 227 → 229, aucun
  faux positif ; dev2 inchangé. Moteur version 11.
- G21 : « ce sont » devant un groupe nominal singulier suivi de « qui », « que » ou d'une fin de
  phrase → « c'est » ; abstention dès qu'une coordination ou une virgule suit. En l'essayant, un
  faux positif latent de G9 est apparu sur une phrase correcte (« Ce sont mon frère et ma sœur qui
  viennent » → « vient ») : l'antécédent coordonné de « qui » est désormais exclu. Mesure (propre
  seul) : dev tp 229 → 230, aucun faux positif ; dev2 inchangé. Moteur version 12.
- G22 « ce qui » + verbe pluriel → singulier ; G2 franchit un adverbe d'intensité (« des
  propriétés très utile ») ; G1 traite « DET ADJ NOM » quand l'adjectif est exclusivement pluriel
  et étiqueté adjectif (« les jeunes fille »). Faux positif à l'essai (« les incidents grâce à »)
  → nom suivi de « à » ou « de » exclu. Contrôle sur la documentation : trois faux positifs
  antérieurs révélés et corrigés — G1 sur « ne les traite pas » (« les » pronom devant un verbe),
  G2 sur « l'accord des moteurs stable » (l'adjectif peut qualifier le nom tête du complément) ;
  ce dernier garde-fou coûte une détection sur dev2 (« interstellaire »), arbitrage retenu.
  Reste : « Docker les monte » (« docker » est un nom commun du lexique). Mesure (propre seul) :
  dev tp 230 → 231, aucun faux positif ; dev2 tp 158 → 160. Moteur version 13.
- Protocole : `evaluation/texte_correct.py`, texte témoin sans faute (documentation française du
  dépôt, 25 575 mots, citations « … » exclues). Quatre fausses alertes de règles antérieures
  révélées et corrigées : G12 « voir » devant un nombre ou un sigle (« voir 3.2 ») — sauf entre deux
  nombres (« deux voire trois ») ; G8 nom tête d'une locution (« traits d'union insécables »,
  « mises à jour indépendantes ») cherché dans tout le lexique ; G7 « liste de révocation »
  (« liste » n'est plus une quantité). Résultat : 0 signalement ; dev et dev2 inchangés (propre
  dev tp 231, dev2 tp 160). Moteur version 14.

## 2026-12-09 (suite) — Gel du moteur propre, mesures finales, documents

- Moteur propre : G23 (homophones grammaticaux), G24 (subjonctif), G25 (impératif, locutions),
  G16 « et » pour « est » ; politique P9 et normalisation de la fusion. Optimisations figées sur
  dev / dev2, puis mesure unique de `test` et `test2` (résultats archivés et régénérés) :
  test complet P 0,894 / R 0,851 (+17 VP, +1 FP par le moteur propre), test2 0,755 / 0,748
  (+14 VP, +6 FP). Coût M5 : 0,361 s au démarrage, 105 355 caractères/s, 77,7 Mo.
- Documents : commentaires XLSX (notes, fils), PPTX et ODF ; EPUB (métadonnées, nav et NCX
  synchronisés) ; table des matières ODT synchronisée ; `w:updateFields` pour le sommaire Word ;
  débordement PPTX mesuré avec Liberation / Carlito / Caladea (ajoutées à l'image de l'API) ;
  grille Excel par pages (test de bout en bout sur une feuille de 700 lignes et 78 colonnes).
  Le test de rendu ODT écarte désormais les titres, dont la correction modifie aussi la table
  des matières (deuxième zone, vérifiée dans `test_odf`).
- Sources (P3) : identification des archives Java par SHA-1 ; les dictionnaires sans
  `-sources.jar` sont joints tels quels (archives de données sans code compilé). Les modules
  `languagetool-standalone`, `-commandline` et `-tools` n'ont pas de `-sources.jar` ; leur
  archive amont (étiquette v6.6 sur GitHub) est refusée ici par le mandataire (HTTP 403, deux
  essais) : à joindre sur le poste de publication.


## 2026-12-10 — Finalisation 1.0.0 : sources, ShellCheck, audit, Portainer

- Sources (P3) : les trois modules LanguageTool sans source disponible ici
  (`languagetool-standalone`, `-commandline`, `-tools`) ne figurent pas dans le `Class-Path` du
  manifeste de `languagetool-server.jar` ; ils sont retirés de l'image avec les autres archives
  hors de ce `Class-Path` (bibliothèques de test, `jcommander`, `morfologik-tools`,
  `commons-io`, `commons-collections4`, scripts `testrules`). Le retrait échoue à la construction
  si l'une d'elles devient nécessaire au serveur. Image reconstruite et essayée hors réseau :
  saine, « Les enfant mange une pommes. » → deux signalements D_N ; nomenclature : 258 composants,
  plus aucun des trois modules.
- ShellCheck 0.9.0 installé (paquet Debian) : 16 avertissements corrigés (directives de shell des
  bibliothèques, `cd` non protégés, tableau `$d[`, variables lues par `eval`, `ls | grep`).
  Contrôle au niveau avertissement, obligatoire en mode `--release`.
- Audit indépendant du code (relecture sans les conclusions de l'auteur) : 12 constats, tous
  traités (voir CHANGELOG, « Corrigé ») ; tests ajoutés pour chacun sauf la documentation des
  limites d'authentification (docs/SECURITY.md). Suite backend : 487 tests réussis.
- Portainer : `deploy/docker-compose.yml` n'est pas déployable tel quel (contextes de
  construction, chemins relatifs des secrets). `scripts/portainer-stack.py` en dérive
  `deploy/portainer/correcteur-stack.yml` ; `verifier-configurations.sh` vérifie qu'il est à jour
  et valide, seul et avec chaque complément.
- Validation `--release` sur `d5475c7` : sources complètes (415 composants, 414 jointes,
  0 manquante, 1 sans objet), mais audit des images en échec (9 vulnérabilités glibc dans
  l'image `ia`, reconstruite depuis le cache : `build.sh` ne lui transmettait pas `--no-cache`)
  et installation vierge en échec (disque plein). Corrigés : `--no-cache` transmis ; archive
  des sources produite après l'installation vierge.
- Validation `--full` sur `1bf1dba` (hook de push) : 20 réussis, 0 échec, 0 non exécuté.
- Validation `--release` sur `1bf1dba` : 35 réussis (audit des images : 0 corrigeable ;
  sources complètes ; cinq fonctions facultatives) ; installation vierge de nouveau en échec
  par manque de disque (cache de construction Docker de l'hôte partagé : 41 Go, +5 Go par
  reconstruction sans cache, non purgé), retour arrière non exécuté. Le même script
  d'installation vierge, exécuté seul sur le paquet produit, réussit : mise à jour depuis
  1.0.0-rc2, 50 tests de bout en bout, tous les formats, redémarrage, sauvegarde et
  restauration (clé de session comprise), retour arrière, désinstallation
  (`evaluation/results/publication-1.0.0/installation-vierge.log`). E4 non coché d'un seul
  tenant ; rapport réécrit (`docs/RELEASE_REPORT_1.0.0.md`).

## 2026-12-10 — Finalisation 1.0.0 : espace disque, documentation de livraison, release

- Espace disque : le cache de construction BuildKit de l'hôte (41 Go) faisait échouer
  l'installation vierge. `scripts/cache-construction.py` reconnaît les entrées produites par
  les Dockerfiles du projet (instructions RUN/COPY/ADD de l'historique Git) et leurs
  descendantes, puis, avec `--appliquer`, les retire une à une des feuilles vers les racines
  (`docker buildx prune --filter id=…`), sans toucher les entrées partagées ni aucune image,
  aucun volume ou conteneur : 497 entrées retirées, environ 24 Go libérés (8 → 33 Go libres).
  Trois tests (`backend/tests/test_cache_construction.py`). `validate.sh --release` refuse de
  démarrer sous 20 Go libres.
- Documentation : `docs/INSTALLATION_RAPIDE.md`, `docs/RECETTE.md` (cas T, D, O, P, A, U, E, N,
  I et procès-verbal), `docs/CONFORMITE.md` (RGAA, ANSSI, RGPD : vérifié, partiel, à faire,
  déployeur ; aucune conformité déclarée). Revue de cohérence : README, ARCHITECTURE,
  publiccode, LIMITATIONS, ADMINISTRATION, `.env.example` corrigés.
- Validation `--full` sur `66f8cf0` : 20 réussis, 0 échec.
- **Validation `--release` sur `66f8cf0` : 37 réussis, 0 échec, 0 non exécuté (6 129 s)** :
  491 tests de l'API, 40 parcours de bout en bout et 10 analyses axe, bancs finaux identiques,
  cinq fonctions facultatives, audit des images 0 corrigeable, installation vierge avec mise
  à jour depuis 1.0.0-rc2, sauvegarde, restauration et retour arrière (50 tests de bout en
  bout), 414 sources jointes sur 415 composants. E4 coché ; rapport réécrit avec la procédure
  de publication (`docs/RELEASE_REPORT_1.0.0.md`).
- Livrables : `correcteur-1.0.0.tar` (SHA-256 `4d952acb…1170`) et `correcteur-1.0.0-sources.tar`
  (SHA-256 `ea41efd9…1790`). Publication non effectuée : accord du mainteneur attendu.
