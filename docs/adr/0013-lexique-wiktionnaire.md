# ADR 0013 — Définitions et antonymes : lexique facultatif issu du Wiktionnaire

- Statut : accepté
- Date : 2026-12-07

## Contexte

L'audit du 2026-12-07 demande des définitions et des antonymes à partir de ressources
libres. Grammalecte ne fournit qu'un thésaurus de synonymes. Ressources examinées :

| Ressource | Contenu | Licence | Retenue |
|---|---|---|---|
| Wiktionnaire francophone (extraction wiktextract, kaikki.org) | définitions, natures, antonymes, renvois des formes fléchies | CC BY-SA 4.0 | **oui** |
| Dictionnaire de l'Académie française (9ᵉ édition) | définitions | droits réservés | non (licence) |
| Littré (XMLittré) | définitions du XIXᵉ siècle | domaine public / CC BY-SA | non (langue datée, pas d'antonymes) |
| WOLF (WordNet libre du français) | synsets, quelques antonymes | CeCILL-C | non (couverture des antonymes faible, pas de définitions françaises) |
| Thésaurus de Grammalecte | synonymes | MPL-2.0 | déjà utilisé (synonymes) |

## Décision

- `scripts/construire-lexique.py` lit l'extraction brute (`raw-wiktextract-data.jsonl.gz`,
  téléchargée par l'administrateur sur un poste connecté : **aucun téléchargement par
  l'application**) et produit un fichier SQLite compact : mots français, nature, au plus
  6 sens (définition et domaine), antonymes, lemme des formes fléchies. Exemples,
  traductions, prononciations et étymologies ne sont pas repris.
- Le fichier n'est pas inclus dans les images (licence à réciprocité, mises à jour
  indépendantes, taille) : il est monté en lecture seule (`deploy/docker-compose.lexique.yml`)
  et ouvert en mode immuable. Sans lui, les onglets n'apparaissent pas.
- La source, la date d'extraction et la licence sont affichées sous chaque résultat, avec
  une mention rappelant qu'il s'agit d'un contenu collaboratif.

## Conséquences

- Couverture et qualité : celles du Wiktionnaire (très large, inégale selon les mots ;
  définitions parfois techniques). Les antonymes ne sont présents que pour une partie des
  mots.
- Redistribuer le fichier construit impose de respecter CC BY-SA 4.0 (attribution, même
  licence) ; le code du projet n'est pas concerné (données séparées, consultées).
- Aucune donnée saisie n'est transmise : la recherche est locale, sans journalisation du mot.
