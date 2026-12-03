# ADR 0009 — Conversion des formats historiques dans un conteneur dédié

- Statut : accepté
- Date : 2026-12-03

## Contexte
Les administrations conservent beaucoup de documents DOC, XLS, PPT et RTF. Ces
formats binaires (ou RTF) n'ont pas de structure XML exploitable pour une
modification ciblée ; leur analyse sûre exige un analyseur complet. LibreOffice
(MPL-2.0) est le seul convertisseur libre de qualité suffisante, mais il est
volumineux (image d'environ 800 Mo) et analyse des fichiers non fiables.

## Décision
- Un service `convertisseur` (LibreOffice sans interface + petit serveur HTTP)
  tourne dans **son propre conteneur**, sur le réseau interne, non privilégié, en
  lecture seule, avec une limite mémoire. Il est **facultatif** (profil Compose
  `conversion`, variable `CONVERTER_ENABLED`).
- Chaque conversion utilise un profil LibreOffice temporaire où l'exécution des
  macros est désactivée et la mise à jour des liaisons interdite ; durée bornée ;
  conversions sérialisées par défaut.
- L'API identifie le type réel (`olefile` : flux `WordDocument`, `Workbook`,
  `PowerPoint Document` ; refus des paquets chiffrés), convertit vers DOCX, XLSX ou
  PPTX, vérifie le type du résultat, supprime l'original converti, puis applique
  l'adaptateur moderne habituel.
- Le fichier corrigé est livré **au format moderne** et jamais reconverti vers
  l'ancien format (une seconde conversion ajouterait des pertes). L'utilisateur
  en est averti à chaque document.

## Conséquences
- Fidélité : la conversion elle-même peut modifier la mise en page ou des objets ;
  c'est signalé et documenté (`docs/FORMAT_SUPPORT.md`).
- Sécurité : une faille de LibreOffice reste confinée au conteneur, sans réseau
  sortant ni accès aux données de l'API.
- Exploitation : +800 Mo dans le paquet hors ligne, +1,5 Go de mémoire maximale ;
  désactivable.
