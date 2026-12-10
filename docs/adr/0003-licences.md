# ADR 0003 — Licence du projet et intégration de Grammalecte (GPL-3.0)

- Statut : accepté
- Date : 2026-12-03

## Contexte
- Grammalecte : GPL-3.0. Toute œuvre qui l'intègre dans le même programme
  (import Python) devient une œuvre dérivée soumise à la GPL.
- LanguageTool : LGPL-2.1-or-later, utilisé sans modification via son serveur HTTP.
- Les administrations françaises recommandent des licences figurant dans la liste
  du décret n° 2017-638 (dont EUPL-1.2, GPL, MPL, MIT…).

## Décision
- Le projet est publié sous **EUPL-1.2**. L'annexe de l'EUPL déclare la GPL v3,
  la LGPL et la MPL v2 comme licences compatibles.
- Le **service Grammalecte** (`services/grammalecte/server.py`) importe
  Grammalecte : il est publié sous **GPL-3.0-or-later**, dans son propre
  dossier, avec la licence GPL. Il s'exécute dans un conteneur distinct et
  communique uniquement par HTTP/JSON : l'API n'est pas une œuvre dérivée de
  Grammalecte (simple agrégation au sens de la GPL).
- Obligations de redistribution respectées dans le bundle et les images :
  texte de la GPL, code source Python de Grammalecte présent dans l'image
  (le code distribué est le code source), mention dans `NOTICE` et l'inventaire
  des licences tierces.
- Les autres dépendances sont sous licences permissives ou à copyleft faible
  (MIT, BSD, Apache-2.0, MPL-2.0, LGPL). PyMuPDF (AGPL) est exclu.
- DSFR : le code est sous licence MIT, mais la **police Marianne et le bloc-marque**
  sont réservés aux services de l'État. Le thème neutre (variable `UI_THEME=neutre`)
  n'affiche ni le bloc-marque ni la mention « République française » ; les
  réutilisateurs hors administration doivent l'utiliser.

## Conséquences
Toute modification de `services/grammalecte` reste sous GPL-3.0-or-later.
