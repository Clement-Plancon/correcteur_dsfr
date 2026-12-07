# Limites connues

Ce document recense honnêtement ce que l'application ne fait pas, ou fait
partiellement. Il est mis à jour à chaque lot de travail.

## Qualité linguistique

- Les scores publiés (`docs/BENCHMARKS.md`) proviennent d'un corpus **synthétique**
  rédigé pour le projet (1 332 erreurs annotées, dont 673 en test) : ils indiquent
  une tendance, pas une garantie.
- Sur le corpus de test, la configuration retenue (F0.5 0,901) **ne fait pas mieux
  que LanguageTool seul** (0,902) : elle détecte davantage d'erreurs (rappel 0,859
  contre 0,787) au prix d'une précision plus faible (0,912 contre 0,936).
- Aucun score de confiance n'est affiché : les moteurs n'en fournissent pas de
  calibré, et un chiffre non calibré tromperait l'utilisateur.
- Les données n-grammes de LanguageTool (confusions de mots) ne sont pas installées ;
  leur apport n'a pas encore été mesuré (ADR 0006).
- Le style (répétitions, phrases longues, tournures) reste limité aux règles des
  deux moteurs ; aucune reformulation n'est proposée sans IA locale (phase 8, non
  disponible).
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
- EPUB : table des matières non mise à jour ; métadonnées et textes alternatifs non
  analysés.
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
  numéros, dates) jamais modifiés ; une correction couvrant plusieurs mises en forme
  prend celle du début du passage (avertissement), comme dans PowerPoint.
- PowerPoint : graphiques, SmartArt, masques et dispositions analysés et corrigés
  (voir `docs/FORMAT_SUPPORT.md`) ; graphiques de type récent, catégories à plusieurs
  niveaux et objets incorporés autres que les classeurs de graphiques non analysés ;
  le débordement d'une zone après correction est une **estimation** (police de mesure
  générique).
- Excel : seules les cellules de texte sont analysées ; chaque cellule est corrigée
  séparément, même si son texte figure dans d'autres cellules ; commentaires, formes
  et graphiques non analysés.
- OpenDocument : un paragraphe contenant des espaces non normalisés dans le fichier
  est analysé mais non modifiable ; les espaces multiples codés ne sont jamais
  modifiés ; index générés et commentaires non analysés.
- Les corrections exportées ne sont pas enregistrées comme modifications suivies.
- Un document signé numériquement perd la validité de sa signature après
  correction (avertissement affiché).
- Aperçu de mise en page : pour les formats bureautiques, il s'agit du rendu de
  LibreOffice (service de conversion facultatif), qui peut différer de celui de
  Microsoft Office ; les passages absents du rendu (texte masqué, notes, cellules hors
  zone d'impression) ne sont pas localisés sur la page. Sans service de conversion,
  seuls les PDF ont un aperçu de mise en page. La grille des classeurs affiche les
  valeurs brutes (sans format de nombre) et au plus 500 lignes et 60 colonnes par
  feuille.

## Accessibilité

- Aucun audit RGAA n'a été réalisé : l'application est déclarée **non conforme**.
  Des contrôles automatiques (axe) sont exécutés dans les tests de bout en bout,
  ce qui ne remplace pas un audit.

## Exploitation

- L'authentification des utilisateurs (OIDC ou LDAP) est facultative ; sans elle,
  l'application est prévue pour un réseau interne, derrière le mandataire de l'organisation.
  Une session reste valable jusqu'à son échéance même si le compte est désactivé (pas de
  liste de révocation), et un retrait du groupe d'administration ne prend effet qu'à cette
  échéance ; la déconnexion n'est pas propagée au fournisseur OIDC. SAML et Kerberos ne sont
  pas pris en charge.
- Relecture par modèle de langue (facultative, expérimentale) : le modèle n'est pas fourni
  (l'administrateur le télécharge et le monte) ; plusieurs secondes par phrase sur processeur,
  une seule relecture à la fois par instance, 3 000 caractères par demande. Le modèle peut se
  tromper : chaque proposition est soumise à l'utilisateur. Les modifications touchant un
  nombre, un nom propre probable ou la seule typographie sont écartées, ce qui peut masquer
  une correction légitime. Pas de relecture des documents importés (texte saisi seulement).
- Pas de relecture du style par modèle de langue : avec les trois modèles locaux évalués
  (Qwen3-4B, Lucie-7B, Mistral-7B), elle trouvait moins de tours critiqués que les règles des
  moteurs et modifiait des phrases correctes (ADR 0008). Le style reste traité par les règles.
- Les préférences et le dictionnaire personnel sont conservés dans le navigateur
  (stockage local) : ils ne suivent pas l'utilisateur d'un poste à l'autre.
- Test de charge réalisé sur une seule machine (voir `docs/ADMINISTRATION.md`) :
  les chiffres sont à refaire sur le serveur cible.
