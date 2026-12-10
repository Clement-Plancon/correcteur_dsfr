# Consignes pour les agents et contributeurs (Claude, Codex, humains)

Ce fichier complète `CLAUDE.md` (règles du projet) et `CONTRIBUTING.md`. Pour reprendre le travail
sans autre cahier des charges : lire `docs/AUTONOMOUS_STATE.md` (état, prochaine tâche exacte,
commandes de reprise), puis `docs/AUTONOMOUS_BACKLOG.md`, `ROADMAP.md` et `docs/RELEASE_CRITERIA.md`.

## Pas d'intégration continue distante

Le dépôt n'utilise ni GitHub Actions ni aucun autre service d'intégration continue : GitHub sert
au versionnage, au partage, au suivi des contributions et à la distribution. **Toutes les
validations s'exécutent localement, avant le commit et avant le push.** N'ajoutez pas de workflow
dans `.github/workflows/` et ne branchez pas d'autre CI distante.

## Mise en place (une fois par clone)

```bash
scripts/setup-dev.sh
```

Le script vérifie les outils (git, python3, uv, node, npm, Docker Compose, LibreOffice, Tesseract),
installe les dépendances et active les hooks versionnés (`git config core.hooksPath .githooks`).
Les hooks ne sont **jamais** actifs automatiquement après un clone. Pour vérifier leur état :
`scripts/setup-dev.sh --verifier`.

## Validations

| Mode | Quand | Contenu |
|---|---|---|
| `scripts/validate.sh --quick` | pendant le développement ; automatiquement avant chaque commit (hook `pre-commit`, sur le contenu indexé) | secrets, configurations, ruff, TypeScript, vitest, tests rapides de l'API, tests lents concernés par les fichiers modifiés |
| `scripts/validate.sh --full` | automatiquement avant chaque push (hook `pre-push`, sur chaque commit poussé) | contrôles rapides, tous les tests de l'API (aucun test ignoré toléré), construction de l'interface, images Docker, pile de test indépendante, healthchecks, isolation réseau et hors ligne, confidentialité des journaux, parcours documentaires et exports, Playwright, axe, non-régression linguistique, audits de dépendances (en ligne, à part) |
| `scripts/validate.sh --release` | avant chaque publication | contrôles complets, reconstruction sans cache, SBOM, licences, audit des images, charge, fonctions facultatives, bancs finaux, paquet hors ligne, installation vierge dans un démon Docker isolé, mise à jour, restauration, versions, documentation, rapport de publication |

- Les modes complet et release valident un **commit**, extrait dans un instantané propre
  (`build/validation/arbres/`) : des modifications non commitées ne peuvent ni masquer ni
  provoquer un résultat. Le hook `pre-push` valide chaque commit effectivement poussé.
- Rapport : `build/validation/<mode>-<commit>-<date>/rapport.md` et `rapport.json` (commandes,
  durées, réussites, échecs, contrôles non exécutés avec leur raison, commit, configuration).
- Un contrôle obligatoire non exécuté n'est **jamais** compté comme réussi. Les audits qui
  interrogent une base distante (OSV) sont identifiés à part : une base injoignable signifie
  « audit non réalisé », jamais « aucune vulnérabilité ».
- Un résultat n'est réutilisé que si le contenu (arbre Git), le mode, la configuration de
  construction, les images de base et les outils sont identiques ; `--sans-cache` force la reprise.
- La pile de test utilise un projet Compose, des réseaux, des volumes, un port, des secrets, des
  répertoires et des images (`validation.local/<arbre>/…`) qui lui sont propres. Elle ne supprime
  jamais rien d'une autre instance ; aucun `docker system prune` ni suppression globale.
- `--release` exige 20 Go libres (`VALIDATION_ESPACE_MIN_GO`) et s'arrête d'emblée sinon.
  Chaque reconstruction sans cache ajoute plusieurs Go au cache de construction de l'hôte :
  `python3 scripts/cache-construction.py` inventorie les entrées produites par les Dockerfile de
  ce dépôt (et leurs descendantes) ; `--appliquer` les retire une à une par identifiant, sans
  toucher aux images de base, aux contextes ni au cache d'un autre projet.
- L'installation vierge (`scripts/test-installation-vierge.sh`) se fait dans un démon Docker
  privé, vide et sans réseau ; si ses prérequis manquent, l'essai est refusé (code 77).

## Règles impératives

- Ne jamais contourner les hooks (`git commit --no-verify`, `git push --no-verify`,
  `core.hooksPath` modifié) ; ne jamais pousser avec un contrôle obligatoire en échec.
- Ne jamais désactiver, ignorer (`skip`) ni affaiblir un test parce qu'il échoue : corriger la
  cause ou documenter l'impossibilité démontrée.
- Avant un push : vérifier la branche et la liste des commits poussés ; le hook valide chacun.
  Regrouper les pushes plutôt que pousser chaque petit commit.
- Aucun chiffre de qualité ou de performance hors de `evaluation/results/*.json` ; le corpus
  `test` ne sert jamais à ajuster les règles.
- Aucun texte ou document d'utilisateur dans les journaux, la base, les rapports de validation ou
  les artefacts de test (seules des données synthétiques sont utilisées par les tests).
- Ne pas rendre le dépôt public, ne pas fusionner dans `main` ni publier de version distante sans
  l'accord explicite du mainteneur.

## Boucle de travail

1. Lire l'état (`docs/AUTONOMOUS_STATE.md`) ; choisir la tâche réalisable la plus prioritaire.
2. Étudier, implémenter, écrire les tests, les exécuter, corriger, vérifier les régressions et,
   pour l'interface, vérifier visuellement (captures Playwright).
3. Mettre à jour la documentation, `WORKLOG.md`, `CHANGELOG.md`, `ROADMAP.md`,
   `docs/AUTONOMOUS_STATE.md` et `docs/AUTONOMOUS_BACKLOG.md`.
4. Commit (le hook lance `--quick`), puis tâche suivante ; push groupé (le hook lance `--full`).
