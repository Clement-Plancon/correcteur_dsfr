# Benchmarks

Toutes les valeurs de ce document sont **mesurées** avec `evaluation/benchmark.py`
et proviennent des fichiers `evaluation/results/dev.json` et `evaluation/results/test.json`.
Aucune n'a été estimée ou recopiée d'une source externe.

## Protocole

- **Corpus** : `evaluation/corpus/`, phrases et paragraphes synthétiques rédigés pour le
  projet (licence CC0-1.0), annotés en ligne (positions, corrections acceptables,
  catégorie). Format décrit dans `evaluation/corpus_format.py`.
- **Séparation** : le corpus de **développement** (`dev`, 206 éléments,
  143 erreurs objectives) sert à concevoir l'orchestrateur et sa politique ; le corpus de **test**
  (`test`, 111 éléments, 82 erreurs objectives) a été rédigé et versionné **avant toute mesure**
  (commit `42192dc`) et n'a servi qu'à l'évaluation finale.
- **Moteurs** : LanguageTool 6.6 (serveur HTTP, `pipelineCaching=true`, sans n-grammes),
  Grammalecte 2.3.0 (service du projet). Profil `standard`.
- **Détection** : une erreur de référence est détectée si un signalement de nature
  « erreur » recouvre son passage. Un signalement « erreur » ne recouvrant aucune erreur
  de référence est un **faux positif**. Les suggestions de style sont comptées à part.
- **F0.5** privilégie la précision : un correcteur qui signale à tort des passages
  corrects érode la confiance plus vite qu'un oubli.
- **Machine** : 4 vCPU, sans GPU (Linux-6.18.44-fc-v1157-x86_64-with-glibc2.39), Python 3.13.18. Les moteurs
  tournent hors conteneur sur la même machine ; mesures du 2026-12-03.

Reproduire :

```bash
cd backend && uv run python ../evaluation/benchmark.py --split test --perf --output ../evaluation/results/test.json
```

## Résultats sur le corpus de test (évaluation finale)

| Configuration | Précision | Rappel | F1 | F0.5 | Faux positifs | Manqués | FP / 1000 mots | 1ʳᵉ suggestion exacte | Une suggestion exacte | Latence médiane |
|---|---|---|---|---|---|---|---|---|---|---|
| LanguageTool seul | 0,972 | 0,842 | 0,902 | **0,943** | 2 | 13 | 2,15 | 0,855 | 0,942 | 52,0 ms |
| Grammalecte seul | 0,903 | 0,793 | 0,844 | **0,878** | 7 | 17 | 7,51 | 0,892 | 0,939 | 44,1 ms |
| Juxtaposition (sans fusion) | 0,897 | 0,951 | 0,923 | **0,907** | 9 | 4 | 9,66 | 0,846 | 0,923 | 52,0 ms |
| Fusion orchestrée | 0,907 | 0,951 | 0,929 | **0,915** | 8 | 4 | 8,58 | 0,885 | 0,949 | 52,2 ms |
| Fusion + politique P1/P2 | 0,963 | 0,951 | 0,957 | **0,961** | 3 | 4 | 3,22 | 0,885 | 0,949 | 52,2 ms |

Répartition pour la configuration retenue (fusion + politique) :

| Catégorie | Erreurs | Détectées | 1ʳᵉ suggestion exacte |
|---|---|---|---|
| conjugaison | 19 | 17 | 15 |
| orthographe | 28 | 28 | 25 |
| grammaire | 27 | 25 | 23 |
| typographie | 8 | 8 | 6 |

Suggestions de style (facultatives) sur le corpus de test : 4 des 5 problèmes de style annotés
couverts par la configuration retenue, 6 suggestions facultatives au total.

## Résultats sur le corpus de développement

| Configuration | Précision | Rappel | F1 | F0.5 | Faux positifs | Manqués | FP / 1000 mots | 1ʳᵉ suggestion exacte | Une suggestion exacte | Latence médiane |
|---|---|---|---|---|---|---|---|---|---|---|
| LanguageTool seul | 0,919 | 0,790 | 0,850 | **0,890** | 10 | 30 | 6,5 | 0,779 | 0,903 | 52,0 ms |
| Grammalecte seul | 0,915 | 0,832 | 0,872 | **0,897** | 11 | 24 | 7,15 | 0,765 | 0,891 | 44,1 ms |
| Juxtaposition (sans fusion) | 0,865 | 0,937 | 0,899 | **0,878** | 21 | 9 | 13,65 | 0,754 | 0,866 | 52,0 ms |
| Fusion orchestrée | 0,905 | 0,937 | 0,921 | **0,912** | 14 | 9 | 9,1 | 0,761 | 0,881 | 52,1 ms |
| Fusion + politique P1/P2 | 0,957 | 0,937 | 0,947 | **0,953** | 6 | 9 | 3,9 | 0,761 | 0,881 | 52,0 ms |

## Décisions tirées des mesures

1. **Combiner les deux moteurs** : le rappel passe de 0,84 (LanguageTool) et 0,79
   (Grammalecte) à 0,95 sur le test. La juxtaposition sans fusion fait toutefois
   **baisser la précision** : elle n'est pas acceptable seule.
2. **Fusion par modification minimale** : supprime les doublons et quelques faux
   positifs liés au découpage différent des passages.
3. **Correctif de fusion** (développement) : lorsqu'un moteur cible le déterminant et
   l'autre le nom (« Ces projet »), choisir systématiquement le passage le plus court
   perdait la bonne correction. La fusion retient désormais l'union des passages
   lorsque la première proposition d'un moteur ne s'exprime pas sur le passage court
   (F0.5 dev : 0,898 → 0,912).
4. **Politique P1** (sigles et noms propres inconnus présentés en suggestion) :
   F0.5 dev 0,912 → 0,927, sans perte de rappel.
5. **Politique P2** (erreurs en cascade d'un seul moteur près d'une erreur unanime) :
   F0.5 dev 0,912 → 0,937 seule, 0,953 combinée à P1, sans perte de rappel.
6. **Validation sur le test** : la configuration retenue améliore la F0.5 du meilleur
   moteur seul de 0,943 à 0,961, avec 3 faux positifs pour 78 erreurs détectées sur 82.

## Performances

Temps d'analyse complet (deux moteurs, fusion), texte français concaténé, configuration
ci-dessus :

| Caractères | Durée |
|---|---|
| 1000 | 0,183 s |
| 10000 | 1,138 s |
| 50000 | 2,407 s |
| 200000 | 7,938 s |

Latence médiane par phrase : environ 50 ms (voir tableaux). Les mesures de mémoire
par conteneur et de charge multi-utilisateur sont réalisées dans l'environnement
Docker (voir section suivante, complétée à chaque version).

## Limites de l'évaluation

- Corpus **petit** (82 erreurs en test) : un écart de 1 à 2 erreurs fait varier les
  scores de plus d'un point ; les intervalles de confiance sont larges. Les
  différences entre « fusion » et « optimisée » sur le test (5 faux positifs) sont
  cohérentes avec le développement mais doivent être confirmées sur un corpus plus
  large.
- Corpus **synthétique**, rédigé par les contributeurs : il ne reflète pas la
  distribution réelle des fautes. Les erreurs sont isolées (une à trois par phrase).
- Non encore mesuré : données n-grammes (ADR 0006), IA locale (ADR 0008),
  orthographe rectifiée/traditionnelle selon la variante de dictionnaire.
