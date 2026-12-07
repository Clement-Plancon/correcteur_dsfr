# ADR 0017 — Accord sujet-verbe par analyse en dépendances (étudié, non retenu)

Date : 2026-12-07 · Statut : étudié, non retenu (ne se généralise pas)

## Contexte

Les accords sujet-verbe à distance sont la catégorie la moins bien détectée du `dev` (étiquette
`distant` : rappel 0,40) ; les moteurs accordent le verbe avec le nom le plus proche. Le modèle
masqué (ADR 0016) ne les traite pas (flexions écartées pour biais de longueur).

## Méthode

`evaluation/accords_dependances.py` : analyse en dépendances (spaCy `fr_core_news_md`, licence
LGPL-LR, entraîné sur UD French Sequoia et WikiNER), sujet du verbe ou de son noyau (auxiliaire,
copule), nombre et personne attendus (coordination par « et », antécédent du relatif, collectifs
à déterminant défini), lectures possibles de la forme verbale dans Lexique 3.83 ; proposition
des formes du même verbe au même temps. Abstention dans les cas ambigus (sujet inversé,
plusieurs sujets, désaccord nom/déterminant, pronoms intercalés…). `evaluation/accords_benchmark.py` :
ajout des propositions là où aucun moteur ne signale déjà le verbe. Protocole de l'ADR 0016 :
méthode corrigée au seul vu de la moitié A du `dev`, vérifiée sur la moitié B.

## Résultats (`evaluation/results/accords-dev.json`)

- Moitié A (réglage) : TP +5, FP +0 (après ajout des abstentions ; première version : +6 TP,
  +16 FP).
- Moitié B (validation) : TP +3, FP +4 ; précision 0,923 → 0,915, F0,5 0,912 → 0,907.
- Coût faible : 5 s pour les 63 784 caractères du `dev` (CPU).

## Décision

Non retenu : les abstentions définies sur A ne se généralisent pas (analyseur peu fiable sur des
phrases fautives, surtout dans les textes réels). Le `test` n'a pas été mesuré : la validation
suffit à écarter la méthode, et il reste ainsi indépendant.

## Pistes

Analyseur plus robuste (modèle à base de transformeur), ou décision combinée avec les moteurs
(proposer seulement quand l'analyse et un moteur désignent le même verbe) : à mesurer avec le
même protocole.
