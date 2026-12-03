# ADR 0007 — Isolation du traitement documentaire

- Statut : accepté
- Date : 2026-12-03

## Décision
- Identification du format par sa structure, jamais par l'extension.
- Archives : nombre d'entrées, taille décompressée totale et par entrée, ratio de
  compression, chemins (`..`, absolus) et chiffrement contrôlés avant ouverture.
- XML analysé avec `resolve_entities=False`, `no_network=True`, sans DTD (XXE).
- Adaptateurs exécutés dans un sous-processus : `RLIMIT_AS`, `RLIMIT_CPU`,
  `RLIMIT_FSIZE`, `RLIMIT_NOFILE`, pas de core dump, nouvelle session,
  environnement vide, délai maximal, répertoire de travail privé.
- Documents à macros (DOCM, XLSM, PPTM) : **refusés**. Les macros ne sont jamais
  exécutées ; dans les formats sans macros, les parties `vbaProject.bin` éventuelles
  sont signalées et conservées telles quelles (jamais exécutées).
- Accès à une tâche : identifiant aléatoire de 128 bits **et** jeton secret
  (comparaison à temps constant).
