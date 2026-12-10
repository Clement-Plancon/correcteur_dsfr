# ADR 0012 — PDF : correction directe lorsqu'elle est fiable

- Statut : accepté (complète l'ADR 0010)
- Date : 2026-12-07

## Contexte
L'ADR 0010 écartait toute modification du texte d'un PDF : glyphes placés un à un,
polices réduites aux caractères utilisés, justification figée. L'audit du 2026-12-07
demande d'étudier sérieusement la correction directe « lorsque techniquement fiable ».
Étude menée sur trois familles de fichiers : PDF de LibreOffice (polices TrueType
sous-ensembles sans table Unicode ni codage déclaré), PDF de navigateur (polices CID
`Identity-H`, texte justifié), PDF à glyphes placés un par un (polices Type 3, une
opération par caractère).

Constats :
- le code d'un caractère dans une police sous-ensemble est arbitraire ; il ne peut pas
  se déduire du caractère, mais il **s'apprend du document** : pdfium associe à chaque
  glyphe affiché un caractère, et chaque opération d'affichage (`Tj`, `TJ`, `'`, `"`)
  correspond à un objet texte pdfium (vérifié sur les trois familles : autant d'objets
  que d'opérations) ;
- un caractère absent de la police incorporée ne peut pas être ajouté sans modifier
  le programme de police (hors de portée fiable) ;
- un changement de largeur décale la suite de l'opération ; les opérations suivantes,
  positionnées par rapport au début de ligne, ne bougent pas.

## Décision
Export « PDF corrigé (correction directe) », en plus de la copie annotée (inchangée,
toujours proposée par défaut). Une correction est appliquée dans le flux de contenu de
la page seulement si toutes les conditions sont réunies (`documents/pdf_direct.py`) :
1. passage affiché par une seule opération de texte du flux de la page (pas dans un
   objet de formulaire), hors texte invisible ou de détourage, hors contenu balisé
   `/ActualText` ;
2. opération appariée à pdfium glyphe pour glyphe ; codes jamais associés à deux
   caractères différents dans le document ;
3. tous les caractères du remplacement déjà dessinés avec le même objet police ;
   polices simples avec `/Widths`, Type 3, ou CID `Identity-H` (largeurs `/W`) ;
4. largeur : l'écart est réparti sur les espaces de l'opération qui suivent le
   passage (réduction de 35 % au plus, élargissement de 100 % au plus par espace),
   comme une justification ; à défaut, resserrement horizontal du remplacement
   (87 % au moins) ou blanc résiduel inférieur à une demi-cadratin.

Le PDF produit est **relu par pdfium** : texte de la page identique au texte attendu,
caractères des autres lignes à la même position (au centième de point), caractères
des lignes ajustées sur la même ligne. Une page qui échoue est rétablie octet pour
octet et ses corrections sont annotées. Les corrections non applicables sont
surlignées et commentées, et le bilan (nombre et motifs, sans texte du document)
figure dans le rapport d'export.

## Conséquences
- Les PDF produits par les traitements de texte et les navigateurs sont corrigés
  directement pour la plupart des corrections d'accord et d'accent (essais sur les
  fichiers de test).
- Restent annotés : passages répartis sur plusieurs opérations (mise en forme
  différente au milieu d'un mot, glyphes placés un à un), caractère absent du
  sous-ensemble de police (fréquent pour les titres en gras), insertions ou
  suppressions longues, texte lu par OCR, PDF à restrictions d'usage.
- La signature numérique d'un PDF signé n'est plus valide dans le fichier corrigé
  (même avertissement que pour la copie annotée).
- La structure balisée (arbre logique, MCID) est conservée : l'opération modifiée est
  remplacée sur place par des opérations équivalentes.
