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

## Justification mesurée (corpus de test élargi, 673 erreurs, profil standard, 2026-12-05)

Source : `evaluation/results/historique/test-2026-12-05.json` (mesure conservée telle
quelle ; le corpus de test et la politique ont évolué depuis, voir `docs/BENCHMARKS.md`).
| | Précision | Rappel | F0.5 |
|---|---|---|---|
| LanguageTool | 0,936 | 0,787 | 0,902 |
| Grammalecte | 0,852 | 0,767 | 0,833 |
| Juxtaposition sans fusion | 0,827 | 0,893 | 0,839 |
| Orchestrateur optimisé | 0,912 | 0,859 | 0,901 |

La juxtaposition naïve dégrade la précision ; la fusion et la politique en
restaurent l'essentiel en gardant la plus grande partie du gain de rappel
(+48 erreurs détectées par rapport à LanguageTool seul).

**Révision (2026-12-05).** La première mesure (82 erreurs) donnait une F0.5 de 0,961
contre 0,943 pour LanguageTool seul. Sur le corpus élargi, la F0.5 est équivalente
(0,901 contre 0,902) : la combinaison reste retenue pour son rappel nettement supérieur
à précision encore élevée, mais l'avantage en F0.5 n'est pas établi. Mesure actuelle :
`docs/BENCHMARKS.md`.

## Conséquences
- Deux services à maintenir ; mode dégradé si l'un est indisponible.
- La table d'unification des catégories doit suivre les évolutions des moteurs.
