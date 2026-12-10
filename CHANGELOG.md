# Journal des modifications

Format inspiré de [Keep a Changelog](https://keepachangelog.com/fr/1.1.0/) ; versions
selon le [versionnage sémantique](https://semver.org/lang/fr/).

## [Non publié] — 1.0.0 en préparation

La version 1.0.0 n'est pas publiée : elle attend l'autorisation du mainteneur
(`docs/RELEASE_REPORT_1.0.0.md`).

### Ajouté
- Documentation de déploiement et de recette : installation rapide pour un administrateur
  (`docs/INSTALLATION_RAPIDE.md`), cahier de recette fonctionnelle (`docs/RECETTE.md`), grille
  RGAA, sécurité ANSSI et RGPD distinguant contrôles réalisés et restant à faire
  (`docs/CONFORMITE.md`).
- `scripts/cache-construction.py` : inventaire et retrait, entrée par entrée, du cache de
  construction Docker produit par les Dockerfile du projet (jamais celui d'un autre projet) ;
  `validate.sh --release` vérifie d'emblée qu'au moins 20 Go sont libres.
- Validation de publication réussie d'un seul tenant sur `66f8cf0` (37 contrôles) ; empreintes
  des livrables dans `evaluation/results/publication-1.0.0/`.
- Moteur propre figé (2026-12-09) : homophones grammaticaux (ou/où, c'est/s'est, mais/mes,
  accord de « quel »), subjonctif après les locutions et adjectifs qui l'exigent, impératif des
  verbes du premier groupe, locutions figées (G23–G25) ; politique P9 (cascades du moteur propre)
  et fusion insensible aux variantes d'apostrophe et d'espace. Gain confirmé sur `test` et
  `test2` (critère M3).
- Documents : commentaires analysés et corrigés dans Excel (notes et commentaires en fil, copie
  de compatibilité synchronisée), PowerPoint (commentaires modernes et classiques) et
  OpenDocument ; titre et description des EPUB ; titres corrigés reportés dans la table des
  matières EPUB (nav, NCX) et ODT ; sommaire Word mis à jour à l'ouverture après correction d'un
  titre.
- Débordement PowerPoint mesuré avec des polices libres métriquement compatibles (Liberation,
  Carlito, Caladea, installées dans l'image de l'API).
- Grille des classeurs parcourue par pages (500 lignes × 60 colonnes), qui suit la suggestion
  sélectionnée ; jusqu'à 100 000 valeurs par classeur.
- Paquet des sources : archives de dictionnaires sans code jointes telles quelles, archives
  amont des modules LanguageTool sans `-sources.jar`, nouvelles tentatives sur limitation de
  débit.
- Stack Portainer autonome `deploy/portainer/correcteur-stack.yml`, générée depuis
  `deploy/docker-compose.yml` par `scripts/portainer-stack.py` (sans construction ni chemin
  relatif ; variantes avec compléments) et vérifiée par `verifier-configurations.sh`.
- ShellCheck (niveau avertissement) obligatoire pour `validate.sh --release`.
- Contrôle des fausses alertes sur texte correct (`evaluation/texte_correct.py`, documentation du
  dépôt comme texte témoin).
- Accords : « ce qui » + verbe au singulier, adjectif après un adverbe d'intensité, nom après un
  adjectif antéposé pluriel.
- « Ce sont » devant un groupe singulier → « C’est » (« C’est mon frère qui m’a conseillé »).
- « Tout » adverbe accordé devant un adjectif féminin à initiale consonantique
  (« Elles sont toutes surprises »).
- Accord du verbe avec un sujet inversé après un complément de lieu ou de temps
  (« Dans ce répertoire se trouvent les fichiers »).
- Politique P8 : un mot inconnu identifié comme nom propre, terme savant ou mot étranger par son
  contexte (répétition, prénom ou particule qui précède, binôme latin, chiffres, écriture non
  latine) est présenté « à vérifier » et non comme une faute.
- Accords : sujets coordonnés avec un pronom (« Ma collègue et moi sommes »), « chacun des… »
  au singulier, participe passé des verbes pronominaux (« Les parties se sont engagées »), participe après
  « les » (« je les ai lus »).
- Homophones décidés par la structure de la phrase : et/est, ces/ses, s'en/sans, sûr/sur.
- Accord du verbe après un adverbe de quantité (« Beaucoup de gens pense » → « pensent »,
  « La plupart des agents est partie » → « sont »).
- Accord du participe passé avec « avoir » quand le complément d'objet « que » le précède
  (« Les mesures que le gouvernement a annoncé » → « annoncées »).
- Accords sujet–verbe à distance : sujet nominal séparé du verbe par plusieurs compléments
  (« La configuration des différents serveurs de l’infrastructure doivent » → « doit »).
- Dictionnaires enrichis : sigles d'administrations et de dispositifs publics, outils et formats
  informatiques, codes et locutions juridiques, sigles scientifiques (seuls les termes absents du
  lexique ont été ajoutés) ; contrôle automatique des doublons et des termes masquant un mot courant.
- Paquet séparé des sources correspondantes des composants tiers (`scripts/export-sources.py`),
  exigé par la validation de publication ; obligations par licence dans `docs/SOURCES_COPYLEFT.md`.
- PDF : césures par tiret ordinaire recollées d'après le lexique (« exem-ple ») ; cellules de
  tableau et colonnes juxtaposées analysées séparément (elles étaient réunies en un paragraphe).
- Export Word avec modifications suivies : chaque correction retenue devient une suppression
  et une insertion attribuées à « Correcteur », à accepter ou refuser dans le traitement de texte.
- Moteur linguistique propre (ADR 0018), sans IA générative et sans GPU : lexique libre,
  étiqueteur, règles d'accord et d'homophones G1–G13, classifieur de confusions par contexte
  (a/à, et/est, son/sont, ou/où…), politique des mots inconnus ; actif par défaut comme
  troisième source de la fusion.
- Règles de style déterministes : pléonasmes, tours critiqués, anglicismes avec
  recommandation officielle, formules administratives lourdes, répétitions, phrases longues.
- Sessions révocables côté serveur (liste des sessions, fermeture des autres, désactivation
  d'un compte par l'administrateur) et synchronisation facultative des préférences.
- Tests d'accessibilité : affichage à 320 px sans défilement horizontal (RGAA 10.11), espacement
  du texte augmenté (10.12), langue et titre propre à chaque page (8.3, 8.5, 8.6) ;
  `docs/ACCESSIBILITE.md` distingue ces contrôles de l'audit humain restant.
- `verify-airgap.sh` : témoin positif de connexion sortante (conteneur jetable hors des réseaux
  de l'application), pour distinguer l'isolement configuré de l'absence de route de l'hôte.
- Niveau de confiance de chaque signalement : « Étayé » (accord des moteurs, juste à 94 % sur le
  corpus de test) ou « À vérifier » (un seul moteur ou désaccord) ; précision par niveau mesurée
  par le banc (`evaluation/results/fiabilite-*.json`).
- Validation locale sans CI distante : `scripts/validate.sh` (`--quick` avant chaque commit,
  `--full` avant chaque poussée, `--release` avant une publication) avec rapport Markdown et
  JSON (commandes, durées, contrôles réussis, en échec ou non exécutés avec leur raison, commit
  et configuration testés) ; hooks `.githooks/`, `scripts/setup-dev.sh`, `AGENTS.md`.
- Audit des vulnérabilités par la base OSV à partir des SBOM (Python, npm, Java, Debian par
  paquet source), inventaire des licences, détection de secrets, contrôles des versions, des
  configurations et de la documentation.
- Démon Docker privé, vide et sans réseau pour l'installation vierge et la production du paquet
  (`scripts/lib-demon-isole.sh`).
- Relecture facultative par modèle de langue local (service `ia`, llama.cpp,
  `deploy/docker-compose.ia.yml`) : propositions de correction des fautes présentées à part et
  validées une à une, suggestion des moteurs retenue par le modèle placée en tête ; garde-fous
  (réécriture, nombres, noms propres, typographie) ; banc `evaluation/llm_benchmark.py` et
  mesures de trois modèles (ADR 0008). Relecture du style étudiée et non livrée (mesurée
  nuisible).
- OCR : comparaison mesurée des modèles (`evaluation/ocr_benchmark.py`, `evaluation/results/ocr.json`) ;
  modèle Tesseract « best » proposé en option (`deploy/docker-compose.ocr-best.yml`, ADR 0015).
- Authentification facultative des utilisateurs (`AUTH_MODE=oidc` ou `ldap`, fichier
  `deploy/docker-compose.auth.yml`) : OpenID Connect (code + PKCE) ou annuaire LDAP (LDAPS ou
  StartTLS), session par cookie signé sans état, groupe d'administration donnant accès à
  l'administration sans jeton, groupe autorisé facultatif, tentatives limitées (ADR 0014).
- Définitions et antonymes (onglets des outils linguistiques), à partir d'un lexique facultatif
  construit depuis le Wiktionnaire (CC BY-SA 4.0, `scripts/construire-lexique.py`, ADR 0013),
  avec la source et la licence affichées sous chaque résultat.
- OCR : prétraitement des numérisations (orientation par quart de tour, redressement jusqu'à
  8°, contraste, fond irrégulier), positions ramenées sur l'image d'origine ; images des
  pages à texte natif des PDF lues (texte déjà océrisé écarté) ; texte des images des
  documents Word, PowerPoint, Excel et OpenDocument signalé en lecture seule. Réglages
  `OCR_PRETRAITEMENT` et `OCR_IMAGES`.
- EPUB (sans DRM) : chapitres analysés dans l'ordre de lecture et corrigés comme des pages
  HTML, le reste de l'archive recopié octet pour octet. Courriels EML : objet, corps texte et
  HTML ; seule la partie MIME corrigée est ré-encodée, correction de la version HTML reportée
  dans la version texte ; messages chiffrés refusés.
- PowerPoint : graphiques (titres, noms de séries, catégories, corrigés aussi dans le
  classeur incorporé), SmartArt (données et dessin affiché), zones de texte fixes des
  masques et dispositions ; estimation du débordement des zones après correction.
- PDF : export « PDF corrigé (correction directe) » (ADR 0012). Le texte d'une correction
  est remplacé dans la page lorsque c'est fiable (une seule opération de texte, caractères
  déjà présents dans la police incorporée, écart absorbé par les espaces de la ligne) ;
  relecture du résultat par pdfium, page rétablie en cas d'écart ; les autres corrections
  restent surlignées et commentées, avec le bilan des motifs.
- Aperçu de mise en page (PDF.js, servi localement) : PDF d'origine, rendu LibreOffice
  des documents Word, PowerPoint, Excel et OpenDocument ; signalements superposés à leur
  emplacement, atteignables au clavier ; vue « après corrections ».
- Classeurs XLSX et ODS : vue en grille par feuille et par cellule.
- Corpus d'erreurs humaines réelles (WiCoPaCo, Wikipédia, CC BY-SA) : 156 éléments en
  développement, 296 en test, relus ; extraction reproductible (`evaluation/wicopaco.py`).
- Orchestrateur : règles complémentaires R1–R11 (noms composés, « aucuns », « pallier à »,
  négation sans « ne », « quel que », pronominaux, que/dont…) ; politique P1b, P1c, P3, P5, P6.
- Benchmark : résultats par origine des textes (`--sous-corpus`), version des moteurs consignée.
- Données n-grammes de LanguageTool facultatives (`deploy/docker-compose.ngrams.yml`, ADR 0006).
- Confinement Landlock du traitement des documents (fichiers de la tâche seuls, aucune
  connexion TCP, aucun signal vers l'API) ; état affiché dans l'administration.
- Réseaux Docker cloisonnés par usage ; le service web n'a plus d'accès sortant.
- Service Grammalecte 2.3.0 sans état (conteneur dédié, GPL) et service LanguageTool 6.6.
- API FastAPI et orchestrateur multi-moteurs : fusion, divergences, provenance,
  positions Unicode/UTF-16, mode dégradé, politique P1/P2 de réduction des faux positifs.
- Corpus d'évaluation (développement / test séparés) et banc d'évaluation reproductible.
- Interface DSFR : éditeur CodeMirror avec soulignements et navigation au clavier,
  vérification partielle des paragraphes modifiés, comparaison, statistiques,
  outils linguistiques, dictionnaires, paramètres, administration.
- Documents : file de tâches isolée en sous-processus ; TXT, Markdown, CSV ;
  Word (DOCX), PowerPoint (PPTX) et Excel (XLSX, cellules de texte), OpenDocument (ODT, ODP, ODS) avec correction ciblée des nœuds de texte,
  protection des champs, rapport de fidélité, vérification après export.
- HTML : correction du texte visible sans re-sérialiser la page (source identique hors
  corrections, encodage conservé).
- PDF à texte natif : paragraphes reconstitués (césures, sauts de page, en-têtes et
  pieds de page écartés) ; copie annotée où les corrections retenues sont surlignées
  et commentées, sans modification du texte du PDF.
- Reconnaissance de caractères locale (Tesseract) : images PNG, JPEG, TIFF et WebP,
  pages de PDF numérisées (copie annotée comprise) ; désactivable (`OCR_ENABLED`).
- Anciens formats DOC, XLS, PPT et RTF : conversion par un service LibreOffice isolé
  et facultatif (profil Compose `conversion`), fichier corrigé au format moderne.
- Déploiement Docker Compose durci (réseau interne, conteneurs non root en lecture
  seule, CSP stricte) et scripts hors ligne : construction, export, installation,
  mise à jour, vérification, sauvegarde, restauration.
- Documentation : architecture, ADR, benchmarks, formats pris en charge, limites,
  sécurité, installation hors ligne, administration ; fichiers de publication.
- `verify-airgap.sh` vérifie que le texte analysé n'apparaît dans aucun journal.

- Tests d'accessibilité : espace de travail d'un document, administration connectée,
  thème sombre, parcours complets au clavier seul ; déclaration d'accessibilité précisée.

- Nomenclatures logicielles CycloneDX 1.5 (`scripts/sbom.sh`) : dépendances Python et npm,
  contenu de chaque image ; produites par `build.sh`, jointes au paquet hors ligne et à la CI.

- Test de charge reproductible (`scripts/charge.py`) et dimensionnement mesuré.
- `TRUSTED_PROXIES` : adresse réelle du client derrière un mandataire inverse.

- Corpus d'évaluation élargi à 1 332 erreurs (développement 659, test 673) et nouvelle
  mesure : sur le test, la configuration retenue a une F0.5 de 0,901 (LanguageTool seul :
  0,902) et un rappel de 0,859 (0,787). Le gain en F0.5 annoncé sur l'ancien corpus de
  82 erreurs n'est pas confirmé ; documentation corrigée en conséquence.
- `evaluation/benchmark-docker.sh` (mesure sur la pile déployée) et `evaluation/tableaux.py`.

- `install-airgap.sh` : démarrage avec `--pull never` (aucune tentative de téléchargement).

- `scripts/verifier-formats.py` : parcours complet de chaque format sur la pile déployée (CI).

- Tests de fidélité visuelle : rendu LibreOffice avant/après, seule la zone corrigée change.

- Mesure des options d'orthographe classique / rectifiée (`evaluation/variantes.py`).

### Corrigé
- Audit indépendant du 2026-12-10 :
  - LDAP : identifiants comparés sans tenir compte de la casse ; un compte désactivé ne se
    reconnecte plus en changeant la casse de son identifiant ;
  - fichiers déposés mis en attente sur le volume de travail (et non dans le `/tmp` en mémoire
    de 256 Mo, qui débordait avec plusieurs envois de 50 Mo) ;
  - restauration : la clé de session de la sauvegarde est remise avec la base (sinon les
    comptes désactivés étaient réactivés) ; le conteneur de l'API est recréé ;
  - nouvelle analyse d'un document par la file des traitements (concurrence limitée,
    annulation, échec signalé au lieu d'un document bloqué « en analyse ») ;
  - exports d'un même document sérialisés ;
  - option `ocr-best` : `TESSDATA_PREFIX` transmis au sous-processus et lisible sous Landlock ;
  - limites de ressources appliquées dans le sous-processus (plus de `preexec_fn`, non sûr
    dans un processus à plusieurs fils) ; avertissement au démarrage sans Landlock ;
  - en-têtes de sécurité nginx présents sur toutes les réponses (page, ressources, API) ;
    `X-Forwarded-For` et `-Proto` fixés sur toutes les routes de l'API ;
  - `limit` négatif refusé sur la liste des entrées d'un dictionnaire.
- Scripts shell : 16 avertissements ShellCheck corrigés.
- Documentation : moteur propre décrit dans les README, `publiccode.yml` et l'architecture ;
  « interface conforme au DSFR » remplacé par « fondée sur le DSFR » (aucune conformité
  revendiquée sans preuve) ; niveaux de fiabilité et règles de style du moteur propre reflétés
  dans les limites ; variables des compléments ajoutées à `deploy/.env.example`.
- Construction : `scripts/build.sh --no-cache` reconstruit aussi l'image facultative `ia` sans
  cache (sa couche de mises à jour Debian restait celle du cache : glibc en retard d'un
  correctif de sécurité).
- Validation de publication : l'archive des sources est produite après l'installation vierge,
  pour ne pas cumuler leur occupation disque.
- Moteur propre : fausses alertes sur « voir 3.2 », « traits d'union insécables », « mises à jour
  indépendantes », « liste de révocation ».
- Moteur propre : « les » pronom devant un verbe (« ne les traite pas ») et adjectif qualifiant
  le nom tête d'un complément (« l'accord des moteurs stable ») ne sont plus signalés.
- Moteur propre : accord avec l'antécédent de « qui » à tort quand cet antécédent est coordonné
  (« mon frère et ma sœur qui viennent »).
- Hook pre-push : push refusé si la branche a bougé pendant la validation complète (un commit
  créé pendant la validation pouvait partir sans avoir été validé).
- Rapports de validation : les valeurs secrètes passées en variables d'environnement (jeton
  d'administration de la pile de test) sont masquées dans les commandes consignées.
- Validation de publication : l'essai de l'authentification LDAP utilise `ldaps://` (l'API refuse
  à juste titre `ldap://` en clair).
- Retour arrière après mise à jour : `update-airgap.sh` conserve la configuration Compose et les
  scripts de la version en service (`precedent/`), restaurés par le nouveau
  `scripts/retour-arriere.sh` ; auparavant, seul `VERSION` était remis et les anciennes images
  tournaient avec la nouvelle configuration.
- Étiquettes des images des moteurs suffixées par la version du correcteur
  (`languagetool:6.6-1.0.0`, `grammalecte:2.3.0-1.0.0`, `ia:0.3.38-1.0.0`) : une image modifiée
  (bibliothèques remplacées, mises à jour Debian) ne réutilise plus l'étiquette de l'image
  précédente, que la mise à jour écrasait.
- Vulnérabilités des images : bibliothèques Java de LanguageTool 6.6 (Jackson, Guava, Netty,
  Logback, commons-lang3, OpenNLP, org.json, client MariaDB) remplacées par leur version
  corrective, empreintes fixées, résultats identiques sur le corpus `dev` ; paquets Debian mis à
  jour dans chaque image (OpenSSL, zstd, shadow). OGNL intégré à MyBatis : exception justifiée.
- `scripts/test-installation-vierge.sh` arrêtait la pile de développement et supprimait des
  images de force sur l'hôte → essai dans un démon isolé, sans rien toucher sur l'hôte,
  nettoyage garanti en cas d'échec ou d'interruption ; refus (code 77) si les prérequis manquent.
- Audit final : garde-fou des noms propres de la relecture renforcé (un mot à majuscule hors
  début de phrase n'est plus passé en minuscule ; mesures recalculées) ; fichiers texte
  réécrits dans leur encodage exact (UTF-16 gros-boutiste, octets sans caractère en cp1252) ;
  mise à jour hors ligne avec registre interne (images poussées comme à l'installation) ;
  sauvegarde et restauration des secrets d'authentification ; contrôle d'origine sans le port ;
  message d'erreur sans nom de partie du document ; `IA_THREADS` aligné sur `IA_CPUS`.
- Sécurité (revue de l'authentification et de la relecture) : `web` remplace l'en-tête
  `X-Forwarded-For` reçu au lieu de le prolonger (contournement de la limitation des
  tentatives de connexion) ; tentatives aussi limitées par identifiant ; éviction des plus
  anciennes entrées au lieu d'une remise à zéro ; requêtes modifiantes d'un autre site
  refusées avec un cookie de session (CSRF) ; jetons signés typés ; nom affiché borné ;
  connexions LDAP fermées en cas d'échec ; relecture abandonnée et verrou libéré si le client
  se déconnecte ; calcul des différences hors de la boucle d'événements ; point `/slots` de
  llama.cpp désactivé ; répertoire des secrets en 0700 dès sa création ; verbe soumis retiré
  du message d'erreur de la conjugaison.
- XLSX : corriger une cellule dont le texte figurait dans d'autres cellules modifiait
  aussi ces cellules ; ODS : même défaut pour les cellules répétées.
- Corrections incompatibles (recouvrements, insertions au même endroit, positions hors
  du paragraphe) : règle unique, bornes vérifiées par tous les adaptateurs.
- Un document annulé conservait ses fichiers jusqu'à l'expiration.
- Derrière le mandataire inverse recommandé, la limitation de débit par adresse
  s'appliquait au mandataire, donc à tous les utilisateurs ensemble (10 analyses par
  seconde pour toute l'instance) : réglage `TRUSTED_PROXIES`.
- Interface : les boutons à icône des groupes « Sauvegarde des paramètres », import/export
  du dictionnaire personnel et actions d'un signalement s'affichaient réduits à leur
  icône (libellé masqué par le DSFR) ; libellés de nouveau visibles.
- Thème neutre (`UI_THEME=neutre`) : plus aucune utilisation de la police Marianne,
  icône d'onglet sans Marianne, nom de l'instance aligné sur le contenu.
- Import d'un dictionnaire invalide : le message d'erreur ne reprend plus le contenu du fichier.
- nginx : résolution dynamique de l'API ; un conteneur `api` recréé provoquait des
  erreurs 502 jusqu'au redémarrage de `web`.
- Statistiques d'installation de `@scarf/scarf` (dépendance de Swagger UI) désactivées.
- CSV : les cellules d'un seul mot (« Bonjour ») étaient exclues de l'analyse par erreur.
- LanguageTool : les pseudo-suggestions entre parenthèses (« (été) ») ne sont plus proposées.
- Documents : les segments sont séparés par un paragraphe vide afin que LanguageTool
  ne fusionne pas deux paragraphes en une phrase.
- `OCR_PAGE_TIMEOUT_S` n'était pas transmis au sous-processus d'analyse : le délai
  par page restait de 180 s quelle que soit la configuration.
- Documentation : chiffres de qualité, prérequis mémoire, composants réellement
  intégrés (pas de PDF.js, d'OCRmyPDF ni d'IA locale), variables de configuration,
  formats acceptés et limites mis en cohérence avec le code ; page d'aide : limites
  de chaque format affichées.

### Retiré
- Image LanguageTool : modules non chargés par le serveur HTTP (interface graphique, ligne de
  commande, outils, bibliothèques de test), absents de son `Class-Path`. Ils ne sont plus
  livrés, ni donc soumis à la fourniture de leurs sources.
- Intégration continue GitHub Actions (`.github/workflows/ci.yml`) : remplacée par la
  validation locale ; GitHub ne sert plus qu'au versionnage et à la distribution.
- Réglages `LLM_ENABLED` / `LLM_URL` et indicateur `features.llm` de l'API : aucune
  fonction d'IA locale n'existe en 1.0.0, l'option ne doit pas pouvoir l'annoncer.
