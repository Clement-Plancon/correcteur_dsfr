# ADR 0016 — Classement des variantes par modèle de langue masqué (étudié, non intégré)

Date : 2026-12-07 · Statut : étudié, non intégré (gain réel mais faible, coût élevé)

## Contexte

La taxonomie des erreurs manquées du corpus `dev` (configuration `optimisee`) place en tête les
erreurs humaines réelles, les homophones grammaticaux (rappel 0,74 sur l'étiquette `homophone`)
et les accords sujet-verbe à distance (rappel 0,40 sur `distant`). Les règles ciblées R1-R11
(ADR 0011) ne se généralisaient pas au corpus `test`. Une méthode générale, indépendante du
corpus, a été évaluée : un modèle de langue masqué juge, en contexte, quelle forme d'un mot
est la plus vraisemblable.

## Méthode

- `evaluation/mlm_candidats.py` : pour chaque mot, les variantes sont (1) les autres membres
  d'ensembles fermés (homophones grammaticaux : a/à, et/est, ou/où, ces/ses, leur/leurs…,
  déterminants le/la/les, ce/cet/cette/ces…) et (2) les flexions du même lemme dans Lexique
  3.83 (CC BY-SA 4.0 : nombre, genre, personne au même temps, famille é/er/ez). Chaque forme
  reçoit la pseudo-vraisemblance de ses sous-mots (CamemBERT base, MIT).
- `evaluation/mlm_benchmark.py` : trois usages — ajout d'un signalement quand une variante
  dépasse le mot écrit d'un écart de log-vraisemblance supérieur à un seuil ; filtre des
  signalements des moteurs dont la proposition est nettement moins vraisemblable ;
  reclassement des propositions.
- Protocole : `dev` partagé en deux moitiés par empreinte de l'identifiant ; seuils choisis sur
  la moitié A, vérifiés sur la moitié B ; `test` mesuré une seule fois, seuils fixés.

## Résultats

Sources : `evaluation/results/mlm-dev.json`, `mlm-test.json`, `mlm-dev-toutes-variantes.json`,
`mlm-cout.json`.

- Ajout à partir de toutes les variantes : nettement nuisible (moitié A, seuil 8 : 101 faux
  positifs au lieu de 45). Cause : la pseudo-vraisemblance favorise les formes de moins de
  sous-mots (« justificatives » → « justificatif », « qu'elle » → « quelle »). Ajout restreint
  aux ensembles fermés de même nombre de segments, seuil 4,0 choisi sur A :
  - moitié A : TP 391 → 398, FP 45 → 45 ;
  - moitié B : rappel 0,867 → 0,888, précision 0,923 → 0,923 (+9 TP, +1 FP) ;
  - `test` : rappel 0,840 → 0,848, précision 0,865 → 0,865 (TP 924 → 933, FP 144 → 146).
- Filtre : aucun seuil n'améliore la précision sans faire baisser le rappel sur A (non retenu ;
  désactivé pour la mesure du `test`, seuil 1000).
- Reclassement : exactitude de la première proposition 0,819 → 0,821 sur le `test`.
- Coût (PyTorch, 4 fils, sans GPU) : toutes variantes, 2 063 s pour les 725 éléments du `test`,
  1,56 Go ; ensembles fermés seuls, 73 s pour 17 679 caractères (200 éléments), 1,13 Go, soit de
  l'ordre de 14 minutes pour 200 000 caractères (extrapolation), contre 19 s pour les moteurs.

## Décision

Non intégré : le gain se généralise mais reste faible (+0,8 point de rappel sur le `test`,
précision inchangée) au regard d'un modèle de 440 Mo, d'un service supplémentaire et d'un temps
de calcul incompatible avec l'analyse interactive de longs textes. Les accords à distance ne
sont pas résolus par cette méthode (flexions écartées).

## Pistes

- Une seule passe masquée par position (formes d'un seul sous-mot), export ONNX quantifié :
  coût à remesurer avant toute intégration, dans un service facultatif dont le modèle est fourni
  par l'exploitant (aucun téléchargement).
- Accords à distance : analyse en dépendances (sujet réel du verbe) plutôt que vraisemblance des
  flexions.
