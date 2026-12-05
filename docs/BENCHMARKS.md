# Benchmarks

Toutes les valeurs de ce document sont **mesurées** avec `evaluation/benchmark.py`
et proviennent des fichiers `evaluation/results/dev.json` et `evaluation/results/test.json` ;
les tableaux sont produits par `evaluation/tableaux.py` à partir de ces fichiers.
Aucune valeur n'a été estimée ou recopiée d'une source externe.

## Protocole

- **Corpus** : `evaluation/corpus/`, phrases et paragraphes synthétiques rédigés pour le
  projet (licence CC0-1.0), annotés en ligne (positions, corrections acceptables,
  catégorie). Format décrit dans `evaluation/corpus_format.py`. **1 332 erreurs
  objectives** au total : 659 en développement, 673 en test.
- **Séparation** : le corpus de **développement** (`dev`) sert à concevoir
  l'orchestrateur et sa politique. Le corpus de **test** n'a servi qu'à l'évaluation :
  première partie versionnée au commit `42192dc`, extension (`ext_*.txt`) relue de façon
  indépendante puis versionnée au commit `58d5a3b`, **avant toute mesure** ; aucune règle
  ni annotation n'a été modifiée après la mesure du 2026-12-05.
- **Rédaction** : les extensions de 2026-12-05 ont été rédigées par des agents
  d'écriture distincts, sans accès aux moteurs ni aux résultats ; l'extension de test a
  été relue par un second agent (annotations erronées, variantes acceptables, erreurs
  non annotées). La relecture de l'extension de développement s'est appuyée sur les
  signalements des moteurs (deux annotations de typographie au passage mal délimité).
- **Moteurs** : LanguageTool 6.6 (serveur HTTP, `pipelineCaching=true`, sans n-grammes),
  Grammalecte 2.3.0 (service du projet), dans leurs conteneurs de production (limites
  de ressources par défaut). Profil `standard`.
- **Détection** : une erreur de référence est détectée si un signalement de nature
  « erreur » recouvre son passage. Un signalement « erreur » ne recouvrant aucune erreur
  de référence est un **faux positif** (y compris un signalement « en cascade » sur le
  mot voisin d'une vraie erreur). Les suggestions de style sont comptées à part.
- **F0.5** privilégie la précision : un correcteur qui signale à tort des passages
  corrects érode la confiance plus vite qu'un oubli.
- **Machine** : 4 vCPU (Xeon 2,3 GHz), sans GPU, 16 Go.

Reproduire (pile démarrée) :

```bash
evaluation/benchmark-docker.sh --split test --perf --output /out/test.json
python3 evaluation/tableaux.py evaluation/results/test.json
```

(Hors conteneur, moteurs locaux : `cd backend && uv run python ../evaluation/benchmark.py --split test`.)

## Résultats sur le corpus de test (évaluation finale)

Corpus `test` : 429 éléments, 9168 mots, 673 erreurs objectives, 97 éléments sans erreur ; mesure du 2026-12-05.

| Configuration | Précision | Rappel | F1 | F0.5 | Faux positifs | Manqués | FP / 1000 mots | Éléments corrects signalés à tort | 1ʳᵉ suggestion exacte | Une suggestion exacte | Latence médiane |
|---|---|---|---|---|---|---|---|---|---|---|---|
| LanguageTool seul | 0,936 | 0,787 | 0,856 | **0,902** | 36 | 143 | 3,93 | 9 | 0,802 | 0,924 | 51,9 ms |
| Grammalecte seul | 0,852 | 0,767 | 0,807 | **0,833** | 90 | 157 | 9,82 | 11 | 0,872 | 0,952 | 48,0 ms |
| Juxtaposition (sans fusion) | 0,827 | 0,893 | 0,859 | **0,839** | 126 | 72 | 13,74 | 16 | 0,812 | 0,922 | 55,6 ms |
| Fusion orchestrée | 0,863 | 0,891 | 0,877 | **0,869** | 95 | 73 | 10,36 | 16 | 0,852 | 0,947 | 55,5 ms |
| Fusion + politique P1/P2 | 0,912 | 0,859 | 0,884 | **0,901** | 56 | 95 | 6,11 | 11 | 0,850 | 0,945 | 52,3 ms |

Répartition par catégorie :

| Catégorie | Erreurs | Détectées (LanguageTool seul) | Détectées (Grammalecte seul) | Détectées (Juxtaposition (sans fusion)) | Détectées (Fusion orchestrée) | Détectées (Fusion + politique P1/P2) |
|---|---|---|---|---|---|---|
| conjugaison | 118 | 91 (0,77) | 94 (0,80) | 108 (0,92) | 108 (0,92) | 100 (0,85) |
| grammaire | 294 | 220 (0,75) | 205 (0,70) | 251 (0,85) | 250 (0,85) | 236 (0,80) |
| orthographe | 221 | 202 (0,91) | 183 (0,83) | 205 (0,93) | 205 (0,93) | 205 (0,93) |
| typographie | 40 | 17 (0,42) | 34 (0,85) | 37 (0,93) | 37 (0,93) | 37 (0,93) |

Style (facultatif), configuration retenue : 7 des 9 problèmes annotés couverts, 34 suggestions au total.

## Résultats sur le corpus de développement

Corpus `dev` : 803 éléments, 6348 mots, 659 erreurs objectives, 123 éléments sans erreur ; mesure du 2026-12-05.

| Configuration | Précision | Rappel | F1 | F0.5 | Faux positifs | Manqués | FP / 1000 mots | Éléments corrects signalés à tort | 1ʳᵉ suggestion exacte | Une suggestion exacte | Latence médiane |
|---|---|---|---|---|---|---|---|---|---|---|---|
| LanguageTool seul | 0,922 | 0,774 | 0,842 | **0,888** | 43 | 149 | 6,77 | 13 | 0,784 | 0,902 | 52,1 ms |
| Grammalecte seul | 0,904 | 0,774 | 0,834 | **0,875** | 54 | 149 | 8,51 | 5 | 0,802 | 0,910 | 44,2 ms |
| Juxtaposition (sans fusion) | 0,857 | 0,879 | 0,867 | **0,861** | 97 | 80 | 15,28 | 15 | 0,779 | 0,889 | 52,0 ms |
| Fusion orchestrée | 0,885 | 0,879 | 0,882 | **0,884** | 75 | 80 | 11,81 | 15 | 0,807 | 0,907 | 52,0 ms |
| Fusion + politique P1/P2 | 0,928 | 0,876 | 0,901 | **0,917** | 45 | 82 | 7,09 | 11 | 0,806 | 0,906 | 51,9 ms |

## Lecture des résultats

1. **Combiner les deux moteurs augmente nettement le rappel** : 0,859 pour la
   configuration retenue contre 0,787 (LanguageTool) et 0,767 (Grammalecte) sur le test,
   soit 48 erreurs de plus détectées sur 673. Les deux moteurs sont complémentaires :
   Grammalecte couvre la typographie, LanguageTool l'orthographe lexicale.
2. **La juxtaposition brute n'est pas acceptable** : 126 faux positifs sur le test.
   La fusion (modification minimale, doublons) en retire 31, la politique P1/P2 39 de plus.
3. **À F0.5 égal, le système combiné ne dépasse pas LanguageTool seul sur le test**
   (0,901 contre 0,902) : il échange de la précision (0,912 contre 0,936) contre du
   rappel. La première mesure sur 82 erreurs (résultats du commit `883ef6a` : 0,961
   contre 0,943) n'est **pas confirmée** par le corpus élargi ; elle reposait sur trop
   peu d'erreurs.
4. **La politique P2** (écarter les signalements isolés d'un moteur près d'une erreur
   signalée par les deux) retire des faux positifs mais aussi des détections justes
   sur le test (rappel 0,891 → 0,859). Elle reste active : à rappel comparable, la
   précision est le critère retenu (F0.5), et elle est meilleure sur le développement.
   Un réglage plus fin est possible sur le corpus de développement élargi ;
   il ne doit pas être évalué sur ce même corpus de test.
5. **Faux positifs restants** (développement) : surtout des signalements en cascade
   autour d'une vraie erreur (accord d'un participe après un sujet fautif) et des
   règles d'accord de LanguageTool (`ETRE_VPPA_OU_ADJ`) sur des participes de verbes
   pronominaux invariables (« elles se sont parlé »).

## Performances

Temps d'analyse complet (deux moteurs, fusion), texte français concaténé :

| Caractères | Durée |
|---|---|
| 1000 | 0,133 s |
| 10000 | 0,685 s |
| 50000 | 1,810 s |
| 200000 | 9,534 s |

Charge multi-utilisateur et dimensionnement : voir
[ADMINISTRATION.md](ADMINISTRATION.md#mesure-de-charge) (`evaluation/results/charge.json`).

## Limites de l'évaluation

- Corpus **synthétique**, rédigé pour le projet : il ne reflète pas la distribution
  réelle des fautes d'un service. Aucun corpus libre de fautes réelles en français n'a
  été intégré à ce jour.
- Les rédacteurs et le relecteur du corpus sont des modèles de langage : des erreurs
  d'annotation subsistent probablement (une erreur d'annotation compte comme un faux
  positif ou un oubli).
- Non encore mesuré : données n-grammes (ADR 0006), IA locale (ADR 0008).

## Orthographe traditionnelle et rectifiée

Mesure : `SCRIPT=variantes.py evaluation/benchmark-docker.sh --output /out/variantes.json`,
30 paires traditionnelle / rectifiée en contexte (`evaluation/corpus/variantes/paires.tsv`),
résultats dans `evaluation/results/variantes.json` (2026-12-05). Nombre de formes signalées
comme erreur, sur 30 :

| Option | Formes traditionnelles signalées | Formes rectifiées signalées |
|---|---|---|
| Toutes variantes acceptées | 0 | 0 |
| Orthographe classique | 0 | 22 |
| Orthographe rectifiée (1990) | 26 | 0 |

Toutes les détections viennent de Grammalecte : LanguageTool accepte les deux graphies
quelle que soit l'option. Aucune forme de la variante choisie n'est signalée à tort.
Formes non signalées : voir `docs/LIMITATIONS.md`.
