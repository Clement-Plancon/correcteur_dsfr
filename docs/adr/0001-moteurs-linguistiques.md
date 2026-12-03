# ADR 0001 — Combiner LanguageTool et Grammalecte

- Statut : accepté
- Date : 2026-12-03

## Contexte
La qualité des corrections est la priorité du projet. Deux moteurs libres matures
existent pour le français : LanguageTool (Java, LGPL) et Grammalecte (Python, GPL).
Hunspell et les dictionnaires Dicollecte sont déjà intégrés aux deux.

## Décision
Utiliser les deux moteurs, orchestrés (fusion, conflits, politique de réduction des
faux positifs), et ne retenir la combinaison que parce que la mesure la justifie.

## Justification mesurée (corpus de test, profil standard)
| | Précision | Rappel | F0.5 |
|---|---|---|---|
| LanguageTool | 0,972 | 0,842 | 0,943 |
| Grammalecte | 0,903 | 0,793 | 0,878 |
| Juxtaposition sans fusion | 0,897 | 0,951 | 0,907 |
| Orchestrateur optimisé | 0,963 | 0,951 | 0,961 |

La juxtaposition naïve dégrade la précision ; la fusion et la politique la
restaurent tout en gardant le gain de rappel.

## Conséquences
- Deux services à maintenir ; mode dégradé si l'un est indisponible.
- La table d'unification des catégories doit suivre les évolutions des moteurs.
