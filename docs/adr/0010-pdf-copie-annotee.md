# ADR 0010 — PDF : analyse du texte natif et copie annotée

- Statut : accepté ; complété par l'ADR 0012 (correction directe lorsqu'elle est fiable)
- Date : 2026-12-03

## Contexte
Un PDF ne contient pas de texte éditable : les glyphes sont placés un à un, souvent
avec des polices réduites aux seuls caractères utilisés, et la justification est
figée. Remplacer un mot imposerait de recomposer la ligne, voire la page, avec un
risque élevé d'altération (glyphes absents de la police, chevauchements, structure
balisée et accessibilité cassées). La priorité du projet étant la fidélité, une
« correction directe » n'est pas fiable dans le cas général.

## Décision
- Extraction du texte natif avec **pdfium** (pypdfium2, Apache-2.0/BSD) dans le
  sous-processus isolé ; PyMuPDF (AGPL) est écarté (ADR 0003).
- Reconstitution des paragraphes d'après la géométrie : interligne comparé à
  l'interligne médian de la page, changement de taille de police, puces et
  numérotations, lignes courtes, remontée (nouvelle colonne). Les césures
  typographiques sont recollées ; les paragraphes coupés par un saut de page sont
  réunis. Les en-têtes et pieds de page répétés au même endroit et les numéros de
  page sont écartés (indiqué dans « non analysé »).
- Le texte du PDF n'est **jamais modifié**. L'export « document » produit une
  **copie annotée** : chaque correction retenue devient une annotation standard
  `Highlight` (surlignage et commentaire « Remplacer « x » par « y » ») avec une
  apparence explicite, ajoutée par **pikepdf** (qpdf, MPL-2.0). Les flux de contenu
  des pages sont recopiés tels quels (vérifié par les tests).
- Les coordonnées ne sont pas stockées : l'extraction, déterministe, est refaite au
  moment de l'export ; une correction n'est annotée que si le texte du paragraphe est
  identique à celui qui a été analysé.
- PDF protégés : refus si un mot de passe est nécessaire à l'ouverture ; si seules
  des restrictions d'usage existent, analyse possible mais pas de copie annotée (la
  réécriture retirerait la protection). PDF signés : avertissement, la copie annotée
  n'a plus de signature valide.

## Conséquences
- L'utilisateur reporte les corrections dans le document source (souvent un DOCX
  ou un ODT, que le correcteur sait corriger directement).
- Les tableaux, colonnes complexes et mises en page libres peuvent être découpés de
  façon imparfaite ; le texte des images n'est analysé qu'avec l'OCR (phase 5, à
  venir).
- Un enregistrement incrémental (conservant les octets de l'original) a été évalué
  avec pdfium : il réécrit des objets non modifiés (polices, contenus) et n'apporte
  donc pas la garantie attendue ; il n'est pas retenu.
