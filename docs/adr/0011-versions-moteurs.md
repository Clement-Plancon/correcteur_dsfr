# ADR 0011 — Versions des moteurs linguistiques

- Statut : accepté
- Date : 2026-12-07

## Contexte

Le correcteur repose sur LanguageTool 6.6 (dernière version stable proposée sur
languagetool.org/download au 7 décembre 2026) et Grammalecte 2.3.0 (dernière version
publiée sur grammalecte.net). L'audit du 7 décembre 2026 demande d'évaluer les versions
plus récentes.

## Versions examinées

- **Grammalecte** : 2.3.0 est la dernière version publiée. Aucune version plus récente.
- **LanguageTool** : le journal des modifications de l'instantané de développement mentionne
  les versions 6.7 (2025-10-01) et 6.8 (2026-05-05), mais aucune archive n'est proposée sur
  la page de téléchargement (`LanguageTool-6.7.zip` et `LanguageTool-6.8.zip` : 404). Pour le
  français, ce journal ne mentionne que « added and improved rules ». L'instantané
  quotidien `LanguageTool-20261206-snapshot.zip` (6.9-SNAPSHOT, SHA-256
  `80d9064b25eec610fe4e6c61d513698c53324391c655c57ca8900c4f2f25cac1`) intègre toutes ces
  évolutions et a été évalué. L'image a été construite avec le Dockerfile du projet,
  sans modification.

## Mesure

Corpus de développement complet (959 éléments). Résultats dans
`evaluation/results/dev.json` (6.6) et `evaluation/results/dev_lt69.json` (6.9-SNAPSHOT),
politique actuelle (mesure refaite le 2026-12-07).

| Configuration | LanguageTool 6.6 | LanguageTool 6.9-SNAPSHOT |
|---|---|---|
| LanguageTool seul | P 0,806 · R 0,782 · FP 165 · FN 191 | P 0,806 · R 0,782 · FP 165 · FN 191 |
| Optimisée | P 0,910 · R 0,885 · FP 77 · FN 101 | P 0,910 · R 0,885 · FP 77 · FN 101 |

Aucune différence mesurable sur le corpus.

## Décision

Rester sur **LanguageTool 6.6**, version stable signée et publiée. Un instantané de
développement n'est pas une base de production, et il n'apporte rien de mesurable ici. Le
Dockerfile accepte d'autres versions (`LT_VERSION`, `LT_SHA256`) : la même mesure doit être
refaite avant toute montée de version, avec `evaluation/benchmark-docker.sh`.
