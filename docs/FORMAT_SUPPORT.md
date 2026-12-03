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
- **Vérification après export** : le fichier produit est relu par l'adaptateur ; s'il
  est illisible, l'export échoue au lieu de fournir un fichier abîmé.

## Tableau

| Format | Analyse | Fichier corrigé | État |
|---|---|---|---|
| Texte brut (`.txt`) | Oui | Oui, même encodage | Pris en charge |
| Markdown (`.md`) | Oui, hors code, en-tête YAML et HTML brut | Oui | Pris en charge |
| CSV (`.csv`, `.tsv`) | Cellules textuelles uniquement | Oui, guillemets respectés | Pris en charge |
| Word (`.docx`) | Corps, tableaux, en-têtes et pieds de page, notes, commentaires, zones de texte | Oui | **Pris en charge, avec limites** |
| PowerPoint (`.pptx`) | Diapositives (y compris masquées), tableaux, notes de l'orateur | Oui | **Pris en charge, avec limites** |
| Word/PowerPoint avec macros (`.docm`, `.pptm`) | — | — | Refusé par sécurité |
| Excel (`.xlsx`) | — | — | Non pris en charge (prévu, phase 4) |
| OpenDocument (`.odt`, `.odp`, `.ods`) | — | — | Non pris en charge (prévu, phase 4) |
| Anciens formats Office (`.doc`, `.ppt`, `.xls`) | — | — | Non pris en charge (prévu via conversion LibreOffice, phase 4) |
| RTF, HTML | — | — | Non pris en charge (prévu, phase 4) |
| PDF | — | — | Non pris en charge (prévu : texte natif, puis OCR local, phase 5) |
| Images (PNG, JPEG, TIFF, WebP) | — | — | Non pris en charge (prévu : OCR local, phase 5) |

## Détail : Word (DOCX)

Analysé :
- corps du document, tableaux (libellé « Tableau n, ligne l, cellule c »), titres
  détectés par leur style ;
- en-têtes, pieds de page, notes de bas de page et de fin, commentaires ;
- zones de texte (et leur copie de compatibilité, corrigée à l'identique) ;
- texte inséré en suivi des modifications.

Jamais modifié (protégé) :
- résultats de champs : sommaire, numéros de page, références croisées, dates ;
- tabulations, sauts de ligne, traits d'union insécables, symboles ;
- numéros d'appel de notes et l'espace qui les suit ;
- texte supprimé en suivi des modifications (non analysé).

Non analysé (signalé dans le rapport du document) : graphiques, SmartArt, objets
incorporés, texte présent dans les images.

Limites :
- une correction à cheval sur deux mises en forme différentes (par exemple un mot
  dont une partie est en gras) prend la mise en forme du début du passage ; un
  avertissement l'indique à l'export ;
- les numéros de page ne sont pas connus (la pagination dépend du logiciel) ;
- les corrections ne sont pas enregistrées comme modifications suivies ;
- un document signé perd la validité de sa signature (avertissement).

## Détail : PowerPoint (PPTX)

Analysé :
- diapositives dans l'ordre de la présentation (et non l'ordre des fichiers), y
  compris les diapositives masquées (signalées) ;
- zones de texte, espaces réservés (titres reconnus), tableaux ;
- notes de l'orateur (hors numéro de diapositive, en-tête, pied de page et date).

Jamais modifié (protégé) : champs (numéro de diapositive, date), sauts de ligne.

Non analysé (signalé) : masques et dispositions, graphiques, SmartArt, objets
incorporés, commentaires de relecture, texte présent dans les images et vidéos.

Limites :
- une correction peut allonger un texte : le débordement éventuel d'une zone de
  texte n'est pas vérifié ;
- même règle de mise en forme que pour Word lorsqu'une correction couvre plusieurs
  mises en forme ; les attributs sans effet visuel (langue, marques de vérification)
  ne déclenchent pas d'avertissement.

## Tests de fidélité

- `backend/tests/test_docx.py`, `backend/tests/test_pptx.py` : documents construits
  à la main couvrant les cas difficiles (runs fragmentés, champs, notes, zones de
  texte, tableaux, diapositives masquées, ordre de présentation), comparaison octet
  par octet des parties non modifiées, ouverture du fichier corrigé par LibreOffice.
- Contrôle manuel réalisé sur des documents produits par pandoc et LibreOffice :
  le texte extrait par LibreOffice du fichier corrigé ne diffère de l'original que
  par les corrections appliquées.
