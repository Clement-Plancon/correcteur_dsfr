# Limites connues

Ce document recense honnêtement ce que l'application ne fait pas, ou fait
partiellement. Il est mis à jour à chaque lot de travail.

## Qualité linguistique

- **Objectif de qualité non atteint** (cible de recherche précision 0,95, rappel 0,90). Mesure
  unique du 2026-12-09, après gel du moteur propre, sur le corpus `test` (725 éléments, 1 100
  erreurs : 429 éléments synthétiques et 296 phrases réelles WiCoPaCo ;
  `evaluation/results/test.json`), produit livré (LanguageTool, Grammalecte, moteur propre,
  politique) : précision 0,894, rappel 0,851, F0.5 0,885, 111 faux positifs, 164 erreurs
  manquées. Sur les erreurs humaines réelles seules : précision 0,842, rappel 0,808 ; sur le
  corpus indépendant `test2` (698 phrases réelles, 995 erreurs) : précision 0,755, rappel 0,748.
  Rappel par catégorie (test) : orthographe 0,915, conjugaison 0,867, typographie 0,833,
  **grammaire 0,768** (accords à distance, homophones grammaticaux, participes passés).
- Ces scores indiquent une tendance sur un corpus annoté pour le projet, pas une garantie sur
  tous les textes ; les corpus `test` et `test2` sont mesurés une fois par version et n'ont servi
  à ajuster aucune règle.
  Les anciens résultats (corpus synthétique seul, 673 erreurs en test) sont conservés à titre
  historique dans `evaluation/results/historique/`.
- Aucun score de confiance chiffré n'est affiché : les moteurs n'en fournissent pas de
  calibré. Chaque signalement porte seulement un niveau de fiabilité (« Étayé » ou « À
  vérifier »), dont la précision mesurée est publiée (`docs/BENCHMARKS.md`).
- Données n-grammes de LanguageTool (confusions de mots) : facultatives ; mesurées sur le corpus
  `dev`, elles n'ajoutent qu'une détection sur 878 erreurs (`evaluation/results/dev_ngrams.json`,
  ADR 0006).
- Le style (répétitions, phrases longues, tournures) reste limité aux règles des moteurs
  (LanguageTool, Grammalecte, règles S1 à S3 du moteur propre).
  La relecture du style par un modèle de langue local a été évaluée et écartée : les trois
  modèles mesurés modifiaient des phrases correctes (ADR 0008).
- Variantes orthographiques (mesure sur 30 paires, `docs/BENCHMARKS.md`) : l'option
  « toutes » n'en signale aucune ; « classique » signale 22 formes rectifiées sur 30 et
  « rectifiée » 26 formes traditionnelles sur 30. Seul Grammalecte applique cette option
  (LanguageTool accepte les deux graphies). Non signalées notamment : « boite » (aussi
  forme du verbe *boiter*), « évènement », « ognon », « nénufar », « relai »,
  « vingt-et-un », et en mode rectifié « porte-monnaie », « chauve-souris », « vingt et un ».

## Outils linguistiques

- Définitions et antonymes : **facultatifs**, à partir du Wiktionnaire (CC BY-SA 4.0),
  converti par l'administrateur (`scripts/construire-lexique.py`, voir ADR 0013) ; sans
  lexique monté, l'interface ne propose pas ces onglets. La couverture et la qualité sont
  celles du Wiktionnaire : sens parfois trop rares ou trop techniques, antonymes souvent absents,
  pas de distinction automatique du sens d'après le contexte.
- Synonymes : thésaurus de Grammalecte uniquement.

## Documents

Voir `docs/FORMAT_SUPPORT.md` pour le détail par format. En résumé :

- Formats pris en charge : TXT, Markdown, CSV, DOCX, PPTX, XLSX, ODT, ODP, ODS ; DOC,
  XLS, PPT et RTF par conversion (service facultatif), le fichier corrigé étant alors
  fourni au format moderne ; HTML (texte visible) ; EPUB sans DRM ; courriels EML
  (objet et corps) ; PDF à texte natif (copie annotée, ou correction directe
  lorsqu'elle est fiable) ; images et pages de PDF numérisées par OCR local
  (Tesseract, si activé). Tous les autres sont **refusés** (archives, messages
  Outlook `.msg`, EPUB protégés par DRM…).
- EPUB : la table des matières ne reçoit la correction d'un titre que si l'entrée
  reprend exactement l'ancien titre ; seuls le titre et la description parmi les
  métadonnées sont analysés ; textes alternatifs non analysés.
- Courriels : texte cité, pièces jointes et en-têtes autres que l'objet non analysés ;
  dans un message à deux versions, une correction de la version HTML n'est reportée
  dans la version texte que si le paragraphe y est identique ; la signature
  (S/MIME, OpenPGP, DKIM) n'est plus valide après correction.
- PDF : paragraphes reconstitués d'après la mise en page (tableaux et colonnes
  imparfaits) ; en-têtes et pieds de page répétés écartés. Correction directe du
  texte seulement lorsqu'elle est fiable (ADR 0012) : restent annotés les passages
  répartis sur plusieurs opérations de texte (changement de mise en forme dans un
  mot, glyphes placés un à un), les caractères absents de la police incorporée
  (fréquent dans les titres), les remplacements dont la largeur change trop, le
  texte lu par OCR.
- OCR : erreurs de lecture possibles (faux signalements) ; écriture manuscrite, texte
  incliné de plus de 8° et pages courbes non pris en charge ; petites images et
  images vectorielles non lues ; le texte d'une image est signalé mais jamais corrigé
  dans l'image ; images des formats historiques (DOC, PPT…) non lues.
- Word : graphiques, SmartArt et objets incorporés non analysés ; champs (sommaire,
  numéros, dates) jamais modifiés (après correction d'un titre, Word propose de mettre
  à jour le sommaire à l'ouverture ; LibreOffice ne le fait pas automatiquement) ; une correction couvrant plusieurs mises en forme
  prend celle du début du passage (avertissement), comme dans PowerPoint.
- PowerPoint : graphiques, SmartArt, masques et dispositions analysés et corrigés
  (voir `docs/FORMAT_SUPPORT.md`) ; graphiques de type récent, catégories à plusieurs
  niveaux et objets incorporés autres que les classeurs de graphiques non analysés ;
  le débordement d'une zone après correction est une **estimation** : chaque
  paragraphe est mesuré avec une police libre aux métriques de sa police (Arial,
  Helvetica, Times New Roman, Courier New, Calibri, Cambria) ; une autre police est
  mesurée avec Liberation Sans, et l'interlignage, le crénage et les puces ne sont pas
  modélisés.
- Excel : seules les cellules de texte sont analysées ; chaque cellule est corrigée
  séparément, même si son texte figure dans d'autres cellules ; commentaires et notes
  analysés (la copie de compatibilité d'un commentaire en fil n'est corrigée que si
  le texte d'origine y figure une seule fois) ; formes et graphiques non analysés.
- OpenDocument : un paragraphe contenant des espaces non normalisés dans le fichier
  est analysé mais non modifiable ; les espaces multiples codés ne sont jamais
  modifiés ; index générés non analysés (seule l'entrée de table des matières qui
  reprend exactement un titre corrigé reçoit la correction).
- Modifications suivies : disponibles pour Word (DOCX, et DOC converti) seulement ; non
  essayées dans Microsoft Word (vérifiées par lecture LibreOffice). PPTX, XLSX et
  OpenDocument : corrections appliquées directement.
- Un document signé numériquement perd la validité de sa signature après
  correction (avertissement affiché).
- Aperçu de mise en page : pour les formats bureautiques, il s'agit du rendu de
  LibreOffice (service de conversion facultatif), qui peut différer de celui de
  Microsoft Office ; les passages absents du rendu (texte masqué, notes, cellules hors
  zone d'impression) ne sont pas localisés sur la page. Sans service de conversion,
  seuls les PDF ont un aperçu de mise en page. La grille des classeurs affiche les
  valeurs brutes (sans format de nombre), par pages de 500 lignes et 60 colonnes ;
  au-delà de 100 000 valeurs non analysées par classeur, les suivantes n'y figurent
  pas (les cellules analysées y figurent toujours).

## Accessibilité

- Aucun audit RGAA n'a été réalisé : l'application est déclarée **non conforme**.
  Des contrôles automatiques (axe, clavier, affichage à 320 px, espacement du texte, titres)
  sont exécutés dans les tests de bout en bout, ce qui ne remplace pas un audit ; le détail des
  points vérifiés et de ceux qui exigent un examen humain (lecteurs d'écran notamment) est dans
  `docs/ACCESSIBILITE.md`.

## Exploitation

- L'authentification des utilisateurs (OIDC ou LDAP) est facultative ; sans elle,
  l'application est prévue pour un réseau interne, derrière le mandataire de l'organisation.
  Les sessions sont révocables (par l'utilisateur, ou par l'administrateur qui peut aussi
  désactiver un compte) ; en revanche un retrait du groupe d'administration dans l'annuaire ou
  chez le fournisseur ne prend effet qu'à la reconnexion (fermer les sessions du compte pour
  l'imposer), et la déconnexion n'est pas propagée au fournisseur OIDC. SAML et Kerberos ne
  sont pas pris en charge.
- Relecture par modèle de langue (facultative, expérimentale) : le modèle n'est pas fourni
  (l'administrateur le télécharge et le monte) ; plusieurs secondes par phrase sur processeur,
  une seule relecture à la fois par instance, 3 000 caractères par demande. Le modèle peut se
  tromper : chaque proposition est soumise à l'utilisateur. Les modifications touchant un
  nombre, un nom propre probable ou la seule typographie sont écartées, ce qui peut masquer
  une correction légitime. Pas de relecture des documents importés (texte saisi seulement).
- Pas de relecture du style par modèle de langue : avec les trois modèles locaux évalués
  (Qwen3-4B, Lucie-7B, Mistral-7B), elle trouvait moins de tours critiqués que les règles des
  moteurs et modifiait des phrases correctes (ADR 0008). Le style reste traité par les règles.
- Les préférences et le dictionnaire personnel ne suivent l'utilisateur d'un poste à l'autre
  que sur une instance avec authentification et s'il active la synchronisation ; sinon ils
  restent dans le navigateur. En cas de modifications simultanées sur deux postes, la dernière
  enregistrée l'emporte (pas de fusion).
- Test de charge réalisé sur une seule machine (voir `docs/ADMINISTRATION.md`) :
  les chiffres sont à refaire sur le serveur cible.
