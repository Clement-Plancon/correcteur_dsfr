# ADR 0006 — Données n-grammes françaises de LanguageTool

- Statut : accepté — **facultatives, désactivées par défaut** (mesure du 2026-12-07)
- Date : 2026-12-03, révisé le 2026-12-07

## Contexte

LanguageTool peut exploiter des données n-grammes (`ngrams-fr-20150913.zip` : 1,8 Go
compressés, 4,9 Go décompressés) pour détecter des confusions entre mots existants
(`CONFUSION_RULE_*`, par exemple « un vers d'eau » → « verre »). L'image les prend en
charge (`LT_NGRAMS_DIR`) et `deploy/docker-compose.ngrams.yml` les monte en lecture seule.

## Mesure

Sur le corpus de développement complet (959 éléments, dont 156 phrases d'erreurs humaines
réelles), avec LanguageTool 6.6 et Grammalecte 2.3.0. Les chiffres viennent de
`evaluation/results/dev.json` (sans n-grammes) et `evaluation/results/dev_ngrams.json`
(avec), politique actuelle (mesure refaite le 2026-12-07 après l'ajout des règles R1 à R11 ;
même écart qu'avant : une erreur de plus).

| Configuration | Sans n-grammes | Avec n-grammes |
|---|---|---|
| LanguageTool seul | P 0,806 · R 0,782 · FP 165 · FN 191 | P 0,807 · R 0,784 · FP 165 · FN 190 |
| Optimisée | P 0,910 · R 0,885 · FP 77 · FN 101 | P 0,910 · R 0,886 · FP 77 · FN 100 |

La règle est bien active : « Je voudrais un vers d'eau » est signalé. Sur le corpus, elle
ne détecte qu'**une** erreur de plus, sans faux positif. Les confusions qui manquent
réellement (« souffre » / « soufre », « tournoi » / « tournois », accords) ne figurent
pas dans les paires de confusion françaises de LanguageTool.

## Décision

Les n-grammes restent **facultatifs et désactivés par défaut**. Le gain mesuré (+0,1 point
de rappel) ne justifie pas 4,9 Go de disque, la mémoire de cache et un paquet hors ligne
trois fois plus lourd. L'option reste documentée pour les sites qui le souhaitent
(`docs/ADMINISTRATION.md`).

## Réexamen

À refaire si LanguageTool publie de nouvelles données françaises ou de nouvelles paires de
confusion. Les données actuelles datent de 2015.
