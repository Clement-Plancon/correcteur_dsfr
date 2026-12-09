# État de la boucle autonome

Mis à jour à chaque lot de travail. Lots antérieurs : `docs/historique/etat-autonome-2026-12-08.md`
et `docs/historique/etat-autonome-2026-12-07.md`. Tâches : `docs/AUTONOMOUS_BACKLOG.md` ; critères :
`docs/RELEASE_CRITERIA.md` (section 8 pour l'orientation actuelle).

## Orientation (2026-12-09)

Correcteur **complet et autonome sans IA générative** (ADR 0018) : moteur linguistique propre
(lexique libre, étiqueteur, règles, classifieur de confusions, style déterministe) aux côtés de
LanguageTool et Grammalecte ; le service `ia` reste un module expérimental facultatif, dont
aucune fonction ni aucun test du produit principal ne dépend. Les cibles P ≥ 0,95 / R ≥ 0,90
restent des cibles de recherche, elles ne bloquent pas la stabilisation fonctionnelle.

## Branche et version

- Branche `claude/elegant-gates-ot6xq5` ; demande de fusion ouverte, aucune fusion ni publication
  sans accord explicite du mainteneur. Version 1.0.0 non publiée.

## Fait depuis l'orientation

- **Moteur propre** : lexique Dicollecte (MPL-2.0) en SQLite, segmentation, étiqueteur
  perceptron (UD French-GSD, exactitude 0,975), règles G1–G17 (dont accords à distance,
  participe avec avoir, adverbes de quantité, homophones structurels, coordination, pronominaux),
  politiques P7 et P8 des mots inconnus,
  classifieur de confusions C1 (seuils par mot calibrés sur échantillon réservé), style S1–S3.
  Troisième source de la fusion, actif par défaut ; sans GPU, 0,6 à 1,4 ms par texte.
- **Fonctions rouvertes** : F5 style ✅, F6 export Word en modifications suivies ✅, F7 sessions
  révocables et préférences synchronisées ✅, F8 PDF (césures tranchées par le lexique, cellules et colonnes séparées) ✅.
- **Dictionnaires** enrichis (+319 termes), contrôle automatique.
- **Licences** : paquet séparé des sources correspondantes (`scripts/export-sources.py`), étape
  obligatoire de `validate.sh --release`, obligations par licence (`docs/SOURCES_COPYLEFT.md`).

## Résultats (dev et dev2 seulement ; test et test2 pas encore mesurés)

Source : `evaluation/results/dev.json`, `dev2-moteur-propre.json` (mesures du 2026-12-09, soir).

| Corpus | Configuration | P | R | F1 | FP | FN |
|---|---|---|---|---|---|---|
| dev | retenue (LT + GL + politique) | 0,915 | 0,883 | 0,899 | 72 | 103 |
| dev | complète (+ moteur propre) | 0,923 | 0,918 | 0,921 | 67 | 72 |
| dev | moteur propre seul | 1,000 | 0,255 | 0,406 | 0 | 654 |
| dev2 | retenue | 0,701 | 0,644 | 0,672 | 175 | 227 |
| dev2 | complète | 0,722 | 0,688 | 0,705 | 169 | 199 |
| dev2 | moteur propre seul | 0,994 | 0,248 | 0,397 | 1 | 480 |

## Prochaine tâche exacte

1. Pousser la branche après `validate.sh --full` (démon Docker à relancer après un redémarrage
   du conteneur de travail ; ne rien committer pendant un push, le hook le refuse désormais).
2. Moteur propre : participe après pronom COD (« je l'ai croisée »), sujets inversés
   (« se trouvent les fichiers »), « tout » adverbe variable ; faux positifs de dev2 restants
   (mots inconnus en minuscules, typographie des unités), mesurés sur dev / dev2 uniquement.
3. Fin du développement du moteur : mesure unique de test2 et test (critère M3), puis mise à jour
   de `BENCHMARKS.md`, de l'ADR 0018 et de la référence `test.json`.

## Blocages et limites de l'environnement

- Collecte complète des sources (Debian, plusieurs gigaoctets ; Maven limité en débit par le
  mandataire) : à faire sur le poste de publication.
- Essais en environnement réel : hôte Debian 13 (confinement), Portainer, Artifactory, audit RGAA
  humain, Microsoft Word (modifications suivies vérifiées avec LibreOffice).

## Reprise

```bash
pgrep dockerd >/dev/null || (nohup dockerd > /tmp/dockerd.log 2>&1 &)
scripts/setup-dev.sh
scripts/validate.sh --quick
scripts/validate.sh --full --source HEAD
```
