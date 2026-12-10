# ADR 0005 — Modification ciblée des documents bureautiques

- Statut : accepté
- Date : 2026-12-03

## Décision
Les documents OOXML (DOCX, PPTX, XLSX) et OpenDocument sont modifiés **dans leur
XML**, élément `w:t` / `a:t` / `text:span` par élément : seules les parties XML
contenant un texte corrigé sont réécrites ; toutes les autres entrées de
l'archive (images, styles, thèmes, macros éventuelles, signatures) sont recopiées
sans être décompressées-recompressées différemment.

Stratégie pour une correction traversant plusieurs runs :
1. le texte de remplacement est placé dans le **premier run** touché, qui garde
   sa mise en forme ; les runs suivants sont raccourcis ;
2. si les runs touchés ont des mises en forme différentes (gras, italique,
   couleur…), la correction est appliquée de la même façon mais signalée comme
   « mise en forme ambiguë » dans le rapport d'export.

Les formats historiques (DOC, XLS, PPT) seront convertis par LibreOffice headless
en format moderne, avec avertissement explicite (pas de modification « en place »).
