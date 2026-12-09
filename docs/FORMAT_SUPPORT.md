# Formats de documents : état réel de la prise en charge

Ce tableau décrit **ce qui est implémenté et testé** dans la version courante. Un format
absent ou marqué « non pris en charge » est **refusé** au dépôt, avec un message
explicite : l'application ne prétend jamais traiter un format qu'elle ne traite pas.

La liste exacte des formats acceptés par une instance est fournie par l'API
(`GET /api/v1/config`, champ `formats`) et affichée dans l'interface « Documents ».

## Principes communs

- **Le fichier original n'est jamais modifié.** Les corrections acceptées produisent
  un nouveau fichier, téléchargé à part.
- **Correction ciblée** : seuls les nœuds de texte réellement corrigés sont réécrits ;
  pour les formats Office, toutes les autres parties de l'archive sont recopiées
  octet pour octet (vérifié par les tests).
- **Détection par le contenu** : l'extension et le type MIME déclarés ne décident
  jamais du traitement.
- **Contrôles de sécurité** avant toute lecture : bombes de décompression (nombre
  d'éléments, taille totale, taux de compression), chemins internes invalides,
  documents chiffrés, DTD et entités XML refusées (XXE).
- **Traitement isolé** : l'extraction et la réinjection s'exécutent dans un processus
  séparé, avec limites de mémoire et de durée.
- **Rapport de fidélité** : chaque document affiche ce qui n'a pas été analysé
  (graphiques, images…) et les avertissements (signature, suivi des modifications…).
- **Corrections incompatibles** (mêmes règles pour tous les formats et dans l'interface) :
  deux corrections dont les passages se recouvrent, une insertion à l'intérieur d'un
  passage remplacé, deux insertions au même endroit, un doublon ou une position hors
  du paragraphe : seule la première décision est appliquée, les autres figurent dans
  le rapport d'export avec leur motif. Une insertion au bord d'un passage remplacé
  reste compatible.
- **Vérification après export** : le fichier produit est relu par l'adaptateur ; s'il
  est illisible, l'export échoue au lieu de fournir un fichier abîmé.

## Aperçus de mise en page

L'interface propose, pour les documents, trois vues des signalements :

- **Mise en page** : le document est affiché page par page avec PDF.js (servi
  localement, scripts des PDF jamais exécutés) ; chaque signalement est surligné à
  l'emplacement de ses caractères et peut être sélectionné au clavier.
  - PDF : rendu de l'original ; emplacements issus de l'extraction (texte natif) ou
    de l'OCR.
  - Word, PowerPoint, Excel, OpenDocument, anciens formats et RTF : rendu PDF produit
    par le service de conversion LibreOffice (facultatif, `CONVERTER_ENABLED`). Les
    segments sont retrouvés dans ce rendu dans l'ordre du document ; un segment
    absent du rendu (texte masqué, notes de l'orateur, cellules hors zone
    d'impression, commentaires) n'est pas localisé et reste consultable dans la vue
    « Texte extrait » (nombre de passages non localisés indiqué). Le rendu de
    LibreOffice peut différer de celui de Microsoft Office (polices de remplacement,
    sauts de ligne et de page).
  - « Après corrections » : rendu du fichier exporté (copie annotée pour un PDF).
  - Sans service de conversion, la vue n'est proposée que pour les PDF.
- **Grille** (XLSX, ODS) : chaque feuille est présentée en lignes et colonnes, les
  cellules de texte analysées portent leurs signalements, les autres cellules
  affichent leur valeur enregistrée (valeur brute : nombres non formatés, résultat
  mémorisé des formules) ; la grille montre 500 lignes et 60 colonnes à la fois et
  se parcourt par pages (lignes et colonnes suivantes), et suit la cellule de la
  suggestion sélectionnée ; les valeurs non analysées sont transmises jusqu'à
  100 000 par classeur (200 caractères au plus chacune).
- **Texte extrait** : les segments, organisés par emplacement (page, diapositive,
  feuille, cellule…), disponible pour tous les formats.

## Tableau

| Format | Analyse | Fichier corrigé | État |
|---|---|---|---|
| Texte brut (`.txt`) | Oui | Oui, même encodage | Pris en charge |
| Markdown (`.md`, `.markdown`) | Oui, hors code, en-tête YAML et HTML brut | Oui | Pris en charge |
| CSV (`.csv`, `.tsv`) | Cellules textuelles uniquement | Oui, guillemets respectés | Pris en charge |
| Word (`.docx`) | Corps, tableaux, en-têtes et pieds de page, notes, commentaires, zones de texte | Oui | **Pris en charge, avec limites** |
| PowerPoint (`.pptx`) | Diapositives (y compris masquées), tableaux, notes de l'orateur, commentaires | Oui | **Pris en charge, avec limites** |
| Word/PowerPoint avec macros (`.docm`, `.pptm`) | — | — | Refusé par sécurité |
| Excel (`.xlsx`) | Cellules de texte (jamais formules, nombres, dates, codes), commentaires et notes | Oui | **Pris en charge, avec limites** |
| Excel avec macros (`.xlsm`) | — | — | Refusé par sécurité |
| OpenDocument texte (`.odt`) | Corps, titres, tableaux, notes, commentaires, en-têtes et pieds de page, zones de texte | Oui | **Pris en charge, avec limites** |
| OpenDocument présentation (`.odp`) | Diapositives, tableaux, notes de l'orateur, commentaires | Oui | **Pris en charge, avec limites** |
| OpenDocument classeur (`.ods`) | Cellules de texte (jamais formules, nombres, dates, codes), commentaires | Oui | **Pris en charge, avec limites** |
| Anciens formats Office (`.doc`, `.dot`, `.xls`, `.xlt`, `.ppt`, `.pot`, `.pps`) | Après conversion en DOCX, XLSX, PPTX | Oui, **au format moderne** | **Pris en charge par conversion** (service facultatif) |
| RTF (`.rtf`) | Après conversion en DOCX | Oui, **au format DOCX** | **Pris en charge par conversion** (service facultatif) |
| HTML (`.html`, `.htm`, `.xhtml`) | Texte visible (hors code, scripts, attributs) | Oui, source inchangé hors corrections | **Pris en charge, avec limites** |
| EPUB (`.epub`, sans DRM) | Chapitres XHTML dans l'ordre de lecture (texte visible), titre et description du livre ; titres reportés dans la table des matières | Oui, seuls les caractères corrigés réécrits | **Pris en charge, avec limites** |
| Courriel (`.eml`) | Objet, corps texte et HTML (hors texte cité, pièces jointes) | Oui, seule la partie corrigée ré-encodée | **Pris en charge, avec limites** |
| PDF | Texte des pages (natif, ou lu par OCR pour les pages numérisées), hors en-têtes et pieds de page répétés | **Copie annotée**, ou **correction directe** du texte lorsqu'elle est fiable (le reste annoté) ; texte corrigé, rapport | **Pris en charge, avec limites** |
| Images (PNG, JPEG, TIFF, WebP) | Texte lu par OCR local (Tesseract) | Non : texte corrigé et rapport | **Pris en charge, avec limites** (si l'OCR est activé) |

## Détail : Word (DOCX)

Analysé :
- corps du document, tableaux (libellé « Tableau n, ligne l, cellule c »), titres
  détectés par leur style ;
- en-têtes, pieds de page, notes de bas de page et de fin, commentaires ;
- zones de texte (et leur copie de compatibilité, corrigée à l'identique) ;
- texte inséré en suivi des modifications.

Jamais modifié (protégé) :
- résultats de champs : sommaire, numéros de page, références croisées, dates ;
  lorsqu'un titre est corrigé dans un document qui contient un sommaire (champ
  TOC), le fichier corrigé demande au traitement de texte de mettre à jour les
  champs à l'ouverture (`w:updateFields`, signalé) ;
- tabulations, sauts de ligne, traits d'union insécables, symboles ;
- numéros d'appel de notes et l'espace qui les suit ;
- texte supprimé en suivi des modifications (non analysé).

Non analysé (signalé dans le rapport du document) : graphiques, SmartArt, objets
incorporés. Texte des images : lu par OCR et signalé en lecture seule (voir la
section sur la reconnaissance de caractères).

Limites :
- une correction à cheval sur deux mises en forme différentes (par exemple un mot
  dont une partie est en gras) prend la mise en forme du début du passage ; un
  avertissement l'indique à l'export ;
- les numéros de page ne sont pas connus (la pagination dépend du logiciel) ;
- export au choix : document corrigé (texte remplacé) ou document avec modifications
  suivies (chaque correction devient une suppression suivie d'une insertion, au nom de
  « Correcteur », à accepter ou refuser ; texte d'origine conservé). Le mode suivi est
  vérifié par lecture LibreOffice dans les tests ; il n'a pas été essayé dans Microsoft
  Word faute de licence dans l'environnement de développement (le balisage employé,
  `w:ins`/`w:del`, est celui de la norme ECMA-376) ;
- les modifications suivies ne sont pas proposées pour PPTX, XLSX et OpenDocument ;
- un document signé perd la validité de sa signature (avertissement).

## Détail : PowerPoint (PPTX)

Analysé :
- diapositives dans l'ordre de la présentation (et non l'ordre des fichiers), y
  compris les diapositives masquées (signalées) ;
- zones de texte, espaces réservés (titres reconnus), formes groupées, tableaux ;
- **graphiques** : titres et textes enrichis ; noms de séries et catégories. Une
  étiquette est corrigée **à la fois** dans le graphique (valeur affichée) et dans la
  cellule correspondante du classeur incorporé, faute de quoi PowerPoint rétablirait
  l'ancien texte à la prochaine modification des données. Une étiquette répétée
  (catégories partagées par plusieurs séries) est corrigée partout. Étiquette non
  modifiable (motif affiché) si le classeur est externe, illisible, ou si la cellule
  ne contient pas le texte affiché ;
- **SmartArt** : texte des éléments, lu dans le modèle de données ; la correction est
  reportée dans le dessin mis en cache (affiché par LibreOffice et les visionneuses) ;
  si le dessin n'affiche pas ce texte, la correction n'est pas appliquée ;
- **masques et dispositions** utilisés : zones de texte fixes (mentions, pieds de page
  rédigés), regroupées sous « Masques et dispositions » ;
- notes de l'orateur (hors numéro de diapositive, en-tête, pied de page et date) ;
- commentaires de relecture de chaque diapositive : commentaires modernes (avec leurs
  réponses) et commentaires classiques, étiquetés « Commentaire, diapositive n ».

Jamais modifié (protégé) : champs (numéro de diapositive, date), sauts de ligne.

Non analysé (signalé) : texte d'invite des espaces réservés des modèles (« Cliquez
pour modifier… », jamais affiché), graphiques de type récent (`chartEx` : cascade,
compartimentage…), graphiques ou SmartArt placés hors des diapositives, objets
incorporés autres que les classeurs de graphiques, vidéos.
Texte des images : lu par OCR et signalé en lecture seule.

Débordement : après correction, la hauteur du texte de chaque zone modifiée est
estimée (largeur et marges de la zone, corps et police du texte, hérités du modèle
ou du thème). Chaque paragraphe est mesuré avec une police libre aux **mêmes
métriques** que sa police (Liberation pour Arial, Helvetica, Times New Roman et
Courier New ; Carlito pour Calibri ; Caladea pour Cambria ; en gras si le texte
l'est), installée dans l'image ; une autre police est mesurée avec Liberation Sans.
Une alerte « débordement » indique la diapositive et la zone lorsque la correction
ajoute des lignes et que le texte dépasse alors une zone de taille fixe ; pour une
zone à ajustement automatique, l'information précise que PowerPoint réduira le
texte. Il s'agit d'une **estimation** : interlignage, crénage, puces et polices non
couvertes peuvent faire différer le rendu.

Limites :
- même règle de mise en forme que pour Word lorsqu'une correction couvre plusieurs
  mises en forme ; les attributs sans effet visuel (langue, marques de vérification)
  ne déclenchent pas d'avertissement ;
- catégories à plusieurs niveaux et étiquettes de données calculées non analysées.

## Détail : Excel (XLSX)

Analysé : cellules de texte de toutes les feuilles, dans l'ordre du classeur, y
compris les feuilles masquées (signalées) ; texte enrichi (plusieurs mises en forme
dans une cellule) ; cellules à texte « en ligne » ; commentaires : notes classiques
(le nom d'auteur en tête n'est jamais modifié) et commentaires en fil de discussion
avec leurs réponses, étiquetés par feuille et cellule. Excel garde de chaque
commentaire en fil une copie de compatibilité dans les notes classiques : elle n'est
pas analysée séparément et reçoit la correction quand le texte d'origine y figure
une seule fois.

Jamais analysé ni modifié : formules et leurs résultats, nombres, dates, booléens,
sigles et codes en majuscules, identifiants contenant des chiffres, adresses
électroniques et web, noms des feuilles, texte phonétique.

Non analysé (signalé) : formes et zones de texte, graphiques, tableaux croisés dynamiques, objets incorporés.

Limites :
- Excel range un texte répété une seule fois (table des chaînes partagées) ; chaque
  cellule est néanmoins analysée et corrigée **séparément** : avant de corriger une
  cellule dont la chaîne est partagée, la chaîne est dupliquée et seule la cellule
  visée pointe vers la copie corrigée ;
- le résultat mémorisé d'une formule qui reprend une cellule corrigée n'est pas
  recalculé dans le fichier (le tableur le recalcule à l'ouverture) ;
- une cellule dont le texte contient des caractères échappés par Excel
  (`_x000D_`…) est analysée mais ces caractères ne sont jamais modifiés ;
- les caches de tableaux croisés dynamiques ne sont pas mis à jour (actualiser le
  tableau dans le tableur après correction) ;
- le texte d'une cellule est limité à 32 767 caractères : une correction qui
  dépasserait cette limite n'est pas appliquée.

## Détail : OpenDocument (ODT, ODP, ODS)

Analysé :
- ODT : corps, titres (niveau), tableaux (« Tableau « nom », ligne l, cellule c »),
  notes de bas de page et de fin, en-têtes et pieds de page, zones de texte, liens ;
- ODP : diapositives dans l'ordre, titres, zones de texte et formes, tableaux,
  notes de l'orateur ;
- ODS : cellules de texte de chaque feuille, avec la même exclusion que pour Excel
  (formules, nombres, dates, sigles et codes jamais analysés) ;
- les trois : commentaires (annotations), étiquetés « Commentaire n » avec la
  cellule ou la diapositive qui les porte, analysés et corrigés.

Table des matières (ODT) : la correction d'un titre est reportée sur chaque entrée
qui reprend exactement l'ancien titre, éventuellement précédé de sa numérotation et
suivi de la tabulation et du numéro de page (signalé) ; les autres entrées et les
autres index (alphabétique, illustrations, bibliographie) gardent leur texte
jusqu'à leur mise à jour dans la suite bureautique.

Jamais modifié (protégé) : champs (numéros de page, dates, renvois…), espaces
multiples codés, tabulations, sauts de ligne, appels de notes.

Non analysé (signalé) : tables des matières et index (texte généré), texte supprimé
en suivi des modifications, objets incorporés, pages maîtresses des
présentations. Texte des images : lu par OCR et signalé en lecture seule.

Limites :
- un paragraphe dont le fichier contient des espaces « bruts » (retours à la ligne,
  tabulations ou espaces multiples non codés, cas des fichiers produits par
  certains outils) est analysé mais **non modifiable**, car l'affichage normalise
  ces espaces ; il est signalé ;
- une correction qui introduirait des espaces multiples ou une tabulation n'est pas
  appliquée ; une correction qui toucherait des espaces multiples codés non plus ;
- ODS : une suite de cellules identiques est codée par un seul élément répété ; ces
  cellules sont dépliées (une cellule, un élément, affichage inchangé) pour être
  analysées et corrigées séparément. Au-delà de 1 000 cellules dépliées par
  document, les répétitions restantes sont analysées mais non modifiables (signalé) ;
- documents chiffrés : refusés ; documents signés : signature invalidée (signalé) ;
- mêmes règles de mise en forme que pour Word.

## Détail : anciens formats et RTF (conversion)

Si le service `convertisseur` est activé (voir `docs/ADMINISTRATION.md`, ADR 0009),
les fichiers DOC, XLS, PPT et RTF sont convertis par LibreOffice en DOCX, XLSX ou
PPTX, puis traités comme ces formats (mêmes règles et limites que ci-dessus).

- Le type réel est identifié par la structure du fichier ; les documents chiffrés
  sont refusés ; les macros ne sont jamais exécutées.
- **Le fichier corrigé est fourni au format moderne** (par exemple `rapport.doc` →
  `rapport (corrigé).docx`) : il n'est pas reconverti dans l'ancien format.
- La conversion elle-même peut modifier la mise en page, certains objets ou
  champs ; un avertissement l'indique pour chaque document. Comparer avec
  l'original reste recommandé pour les documents à mise en page complexe.
- Si le service n'est pas activé, ces formats sont refusés avec un message
  explicite.

## Détail : HTML

Le fichier n'est **jamais re-sérialisé** : balises, attributs, commentaires,
indentation et entités non corrigées restent identiques ; seuls les caractères
corrigés sont réécrits (vérifié par un test d'égalité complète du source).

- Paragraphes : éléments de type bloc (p, titres, éléments de liste, cellules,
  légendes, citations…) et titre de la page ; les éléments en ligne (liens,
  emphase…) ne coupent pas les phrases.
- Les espaces sont normalisés comme à l'affichage pour l'analyse ; les entités
  (`&eacute;`, `&nbsp;`…) sont décodées puis conservées telles quelles hors des
  passages corrigés.
- Jamais analysés : `script`, `style`, `code`, `pre`, `kbd`, `samp`, `var`,
  `textarea`, `template`, `svg`, `math`, texte supprimé (`del`), attributs
  (`alt`, `title`) et commentaires.
- Une correction traversant une balise en ligne est écrite dans le premier
  morceau de texte (signalé) ; une correction touchant un `<br>` n'est pas
  appliquée.
- L'encodage d'origine est conservé (UTF-8 ou Windows-1252) ; un caractère non
  représentable est écrit sous forme de référence numérique.
- Le texte produit dynamiquement par des scripts n'est pas analysé.

## Détail : EPUB

Archive ZIP dont l'épine (`spine`) du paquet OPF donne l'ordre de lecture. Chaque
chapitre XHTML est analysé et corrigé comme une page HTML (voir ci-dessus) ; seuls
les chapitres corrigés sont réécrits, toutes les autres parties (dont `mimetype`,
toujours en tête et non compressé) sont recopiées octet pour octet.

- Refusés : EPUB protégés par DRM (chapitres chiffrés dans `encryption.xml`),
  chapitres contenant des déclarations d'entités. Les polices simplement masquées
  (obfuscation) sont recopiées sans modification.
- Métadonnées : le titre et la description du livre (`dc:title`,
  `dc:description` du paquet OPF) sont analysés et corrigés en place ; les autres
  (auteur, éditeur, sujets) ne sont pas analysés.
- Non analysés : images, attributs (textes alternatifs), titres de fichier (`<title>`).
- Une correction qui rendrait un chapitre non bien formé (XML) n'est pas appliquée.
- Table des matières (`nav` d'EPUB 3, `toc.ncx` d'EPUB 2) : la correction d'un
  titre de chapitre est reportée sur chaque entrée dont le libellé reprend exactement
  l'ancien titre (espaces de début et de fin conservés) ; une entrée rédigée
  autrement (abrégée, numérotée, complétée) garde sa forme (signalé).
- Un livre signé (`signatures.xml`) perd la validité de sa signature (signalé).

## Détail : courriels (EML)

Le message est découpé en parties MIME **sur ses octets**, sans re-sérialisation :
en-têtes, frontières, pièces jointes et parties non corrigées restent identiques
octet pour octet (vérifié par les tests) ; seule la partie corrigée est décodée
puis ré-encodée avec son codage d'origine (quoted-printable, base64, 7 ou 8 bits).
Si une partie en 7 bits ou en US-ASCII reçoit un caractère accentué, elle passe en
quoted-printable ou en UTF-8 et son en-tête est mis à jour.

- Analysés : objet (en-tête `Subject`, réécrit en mot encodé RFC 2047 s'il n'est
  pas en ASCII), corps texte (paragraphes séparés par une ligne vide) et corps HTML
  (texte visible).
- Version HTML et version texte (`multipart/alternative`) : la version HTML est
  analysée ; chaque correction est reportée dans la version texte lorsque le
  paragraphe y figure à l'identique (aux retours à la ligne près), sinon un
  avertissement indique le nombre de paragraphes non reportés.
- Jamais analysés : texte cité (lignes commençant par « > ») et signature après
  « -- » dans la version texte, expéditeur, destinataires et autres en-têtes,
  pièces jointes (à déposer séparément), messages transférés en pièce jointe.
- Refusés : messages chiffrés (S/MIME, OpenPGP). Un message signé (S/MIME,
  OpenPGP, DKIM) n'a plus de signature valide après correction (signalé).

## Détail : PDF

Deux exports (ADR 0010 et 0012) :

- **Copie annotée** : copie de l'original dans laquelle chaque correction retenue
  est surlignée, avec un commentaire « Remplacer « x » par « y » » (annotation
  standard, affichée par tous les lecteurs PDF). Le contenu des pages est recopié
  sans modification (vérifié par les tests).
- **PDF corrigé (correction directe)** : le texte de chaque correction est remplacé
  dans la page **seulement si c'est fiable** — passage affiché par une seule
  opération de texte, caractères de remplacement déjà présents dans la police
  incorporée, écart de largeur absorbé par les espaces de la ligne (ou léger
  resserrement), aucune autre ligne déplacée. Le fichier est relu après
  réécriture ; une page qui ne passe pas le contrôle est rétablie telle quelle. Les
  corrections non applicables sont surlignées et commentées ; le bilan (nombre et
  motifs) est affiché après l'export et figure dans le rapport.

- Analysé : le texte natif des pages, regroupé en paragraphes d'après la mise en
  page ; césures recollées ; paragraphes coupés par un saut de page réunis.
- Écartés : en-têtes et pieds de page répétés au même endroit sur plusieurs pages,
  numéros de page.
- Pages numérisées (sans texte) : lues par OCR si celui-ci est activé (voir
  ci-dessous), dans la limite de `OCR_MAX_PAGES` pages ; la copie annotée surligne
  alors la zone de l'image correspondant au mot.
- Images dans des pages à texte natif (PDF « hybrides ») : lues par OCR si elles
  couvrent au moins 4 % de la page et contiennent du texte lisible ; les mots qui
  recouvrent du texte natif (PDF déjà océrisé, légende superposée) sont écartés. Ce
  texte est signalé et annoté, jamais réécrit (même en correction directe).
- Non analysés : petites images, champs de formulaire, annotations existantes, pièces jointes.
- Tableaux et mises en page en colonnes : une ligne est coupée aux grands écarts
  horizontaux (plus de deux fois le corps du texte), si bien que chaque cellule ou colonne
  forme son propre paragraphe ; seule la suite alignée sous un fragment le prolonge. Un
  tableau sans espace entre ses cellules (bordures jointives, texte collé) peut encore être
  réuni en un paragraphe.
- Tiret ordinaire en fin de ligne : tranché par le lexique du moteur propre — césure
  recollée si seul le mot soudé est attesté (« exem-ple » → « exemple »), trait d'union
  conservé si seul le composé l'est (« porte-monnaie ») ; cas indécidable (mot inconnu
  du lexique) : tiret conservé dans le texte natif, recollé dans le texte lu par OCR.
- Polices sans table Unicode : avertissement, fausses alertes possibles.
- PDF protégé par mot de passe : refusé. PDF avec restrictions d'usage : analysé,
  sans copie annotée. PDF signé : la copie annotée n'a plus de signature valide
  (l'original n'est pas modifié).

## Détail : reconnaissance de caractères (images, PDF numérisés)

OCR local avec **Tesseract** (Apache-2.0, données `fra`), inclus dans l'image de
l'API et exécuté dans le sous-processus isolé, sans réseau. Désactivable
(`OCR_ENABLED=false`) : les images sont alors refusées et les pages numérisées
signalées comme non analysées.

- Images : PNG, JPEG (orientation EXIF respectée), TIFF multipage, WebP ; 60
  millions de pixels au plus par image ; pages TIFF au-delà de `OCR_MAX_PAGES`
  non lues (signalé). Résultat : texte corrigé et rapport, l'image n'est jamais
  modifiée.
- Pages de PDF sans texte : rendues à 300 points par pouce puis lues ; le
  résultat est conservé pendant la vie du document pour l'export. Images des pages
  qui contiennent aussi du texte natif : lues de la même façon (voir PDF).
- Images intégrées aux documents Word, PowerPoint, Excel et OpenDocument (PNG,
  JPEG, GIF, BMP, TIFF, WebP) : lues, leur texte est ajouté au document dans un
  groupe « Texte des images (lecture seule) » avec l'emplacement de l'image
  (diapositive, corps, en-tête…) ; les erreurs sont signalées, mais une image n'est
  jamais modifiée (la correction est refusée à l'export, avec son motif). Écartées :
  images vectorielles (EMF, WMF, SVG), images de moins de 150 × 40 pixels, images
  sans texte lisible (moins de 12 lettres ou confiance inférieure à 60 %). Formats
  historiques (DOC, PPT…) : non lues. Désactivable avec `OCR_IMAGES=false`.
- Prétraitement (désactivable avec `OCR_PRETRAITEMENT=false`, environ une seconde
  de plus par page) : fond irrégulier (ombre, jaunissement) aplani en rapportant
  chaque pixel au fond local, contraste étiré s'il est faible, orientation par quart
  de tour détectée par Tesseract (données `osd`), inclinaison jusqu'à 8° mesurée par
  profil de projection et corrigée. Les positions des mots sont ramenées sur l'image
  d'origine (surlignage de la copie annotée au bon endroit). Le prétraitement
  appliqué est indiqué dans le rapport.
- Paragraphes : ceux détectés par Tesseract, affinés par les mêmes règles que le
  texte natif ; les puces lues comme « + », « * » ou « _ » sont normalisées en
  « • ».
- Tiret en fin de ligne suivi d'une minuscule : traité comme une césure et retiré
  (la distinction avec un trait d'union est perdue à la numérisation) ; un mot
  composé coupé à son trait d'union peut donc être signalé.
- Mots de confiance très faible (taches, bords de page) écartés. La confiance
  moyenne est indiquée ; en dessous de 75 %, un avertissement prévient que de
  nombreux signalements peuvent venir d'erreurs de lecture.
- Non pris en charge : écriture manuscrite, texte incliné de plus de 8°, pages
  déformées (courbure d'un livre photographié), langues autres que le français (configurable avec `OCR_LANG` si
  les données sont installées). Mises en page en colonnes numérisées : ordre de
  lecture parfois imparfait.

## Tests de fidélité

- `backend/tests/test_docx.py`, `test_pptx.py`, `test_xlsx.py`, `test_odf.py`, `test_html.py`, `test_pdf.py`, `test_ocr.py` : documents construits
  à la main couvrant les cas difficiles (runs fragmentés, champs, notes, zones de
  texte, tableaux, diapositives et feuilles masquées, ordre de présentation, chaînes
  partagées, texte enrichi, formules, champs, espaces codés, index générés, suivi
  des modifications, cellules répétées), comparaison octet
  par octet des parties non modifiées, ouverture du fichier corrigé par LibreOffice.
- `backend/tests/test_legacy.py` : identification des anciens formats, refus des
  fichiers endommagés, parcours API complet avec un convertisseur simulé.
- Contrôle manuel réalisé sur des documents produits par pandoc et LibreOffice :
  le texte extrait par LibreOffice du fichier corrigé ne diffère de l'original que
  par les corrections appliquées.
