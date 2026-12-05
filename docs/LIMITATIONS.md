# Limites connues

Ce document recense honnêtement ce que l'application ne fait pas, ou fait
partiellement. Il est mis à jour à chaque lot de travail.

## Qualité linguistique

- Les scores publiés (`docs/BENCHMARKS.md`) proviennent d'un corpus **petit et
  synthétique** (82 erreurs en test) : ils indiquent une tendance, pas une garantie.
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

- Définitions et antonymes : **non disponibles** (aucune ressource libre intégrée à
  ce jour). L'interface ne propose pas ces fonctions.
- Synonymes : thésaurus de Grammalecte uniquement.

## Documents

Voir `docs/FORMAT_SUPPORT.md` pour le détail par format. En résumé :

- Formats pris en charge : TXT, Markdown, CSV, DOCX, PPTX, XLSX, ODT, ODP, ODS ; DOC,
  XLS, PPT et RTF par conversion (service facultatif), le fichier corrigé étant alors
  fourni au format moderne ; HTML (texte visible) ; PDF à texte natif (copie
  annotée, le texte du PDF n'étant jamais modifié) ; images et pages de PDF
  numérisées par OCR local (Tesseract, si activé). Tous les autres sont **refusés**
  (EPUB, courriels, archives…).
- PDF : paragraphes reconstitués d'après la mise en page (tableaux et colonnes
  imparfaits) ; en-têtes et pieds de page répétés écartés ; pas de correction
  directe du texte.
- OCR : erreurs de lecture possibles (faux signalements), écriture manuscrite et
  texte incliné non pris en charge ; images insérées dans une page qui contient du
  texte non lues ; texte des images dans les documents Office jamais analysé.
- Word et PowerPoint : graphiques, SmartArt et objets incorporés non analysés ;
  champs (sommaire, numéros, dates) jamais modifiés ; une correction couvrant
  plusieurs mises en forme prend celle du début du passage (avertissement).
- PowerPoint : masques et dispositions non analysés ; débordement d'une zone de
  texte après correction non vérifié.
- Excel : seules les cellules de texte sont analysées ; une correction s'applique à
  toutes les cellules contenant exactement le même texte ; commentaires, formes et
  graphiques non analysés.
- OpenDocument : un paragraphe contenant des espaces non normalisés dans le fichier
  est analysé mais non modifiable ; les espaces multiples codés ne sont jamais
  modifiés ; index générés et commentaires non analysés.
- Les corrections exportées ne sont pas enregistrées comme modifications suivies.
- Un document signé numériquement perd la validité de sa signature après
  correction (avertissement affiché).
- Aucun aperçu fidèle (rendu page par page) du document : l'interface présente le
  texte extrait, organisé par emplacement.

## Accessibilité

- Aucun audit RGAA n'a été réalisé : l'application est déclarée **non conforme**.
  Des contrôles automatiques (axe) sont exécutés dans les tests de bout en bout,
  ce qui ne remplace pas un audit.

## Exploitation

- Pas d'authentification des utilisateurs : l'application est prévue pour un
  réseau interne ; l'administration est protégée par un jeton. OIDC/LDAP est prévu
  en phase 6.
- Les préférences et le dictionnaire personnel sont conservés dans le navigateur
  (stockage local) : ils ne suivent pas l'utilisateur d'un poste à l'autre.
- Tests de charge multi-utilisateurs : non réalisés à ce jour.
