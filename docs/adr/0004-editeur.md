# ADR 0004 — Éditeur de texte : CodeMirror 6

- Statut : accepté
- Date : 2026-12-03

## Décision
CodeMirror 6 : modèle texte brut dont les positions (unités UTF-16) correspondent
directement à `start_utf16`/`end_utf16` de l'API ; décorations de soulignement
efficaces sur des textes de plusieurs centaines de milliers de caractères ;
historique d'annulation natif ; attributs `spellcheck="false"`,
`autocorrect="off"`, `autocapitalize="off"` pour neutraliser la correction du
navigateur (et ses éventuels services distants).

Les positions sont « transportées » à travers les modifications de l'utilisateur
(`mapPos`), ce qui permet de conserver les soulignements pendant la saisie et de
recalculer les positions après chaque correction sans attendre une nouvelle analyse.

## Alternatives écartées
ProseMirror/Tiptap (texte riche inutile ici), Slate, textarea recouverte.
