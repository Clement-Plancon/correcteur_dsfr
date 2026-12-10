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

- **Moteur propre figé le 2026-12-09** : lexique Dicollecte (MPL-2.0) en SQLite, segmentation,
  étiqueteur perceptron (UD French-GSD, exactitude 0,975), règles G1–G25 (accords à distance,
  participe avec avoir, sujets inversés, homophones grammaticaux, subjonctif, impératif,
  locutions), politiques P1–P9, classifieur de confusions C1 avec abstention, style S1–S3.
  Troisième source de la fusion, actif par défaut, sans GPU.
- **Mesure unique après gel** (critères M1–M5 cochés, `docs/RELEASE_CRITERIA.md`) : voir le
  tableau ci-dessous et `docs/BENCHMARKS.md`.
- **Fonctions** : F5 style, F6 Word en modifications suivies, F7 sessions et préférences, F8 PDF ;
  documents : commentaires XLSX, PPTX et ODF, EPUB (métadonnées, nav et NCX), table des matières
  ODT, sommaire Word mis à jour à l'ouverture, débordement PPTX par polices métriquement
  compatibles, grille Excel par pages.
- **Licences (P3)** : paquet séparé des sources (`scripts/export-sources.py`, étape obligatoire
  de `validate.sh --release`) ; archives Java identifiées par SHA-1, dictionnaires sans code
  joints tels quels.

## Résultats (mesure unique du 2026-12-09, configuration livrée « complète »)

Sources : `evaluation/results/{dev,dev2,test,test2}.json`.

| Corpus | P | R | F0,5 | FP |
|---|---|---|---|---|
| dev | 0,937 | 0,933 | 0,936 | 55 |
| dev2 | 0,743 | 0,696 | — | 154 |
| test | 0,894 | 0,851 | 0,885 | 111 |
| test2 | 0,755 | 0,748 | 0,754 | 241 |

Apport du moteur propre (complète contre LT + GL + politique) : test +17 VP / +1 FP, test2 +14 VP
/ +6 FP. Cible de recherche 0,95 / 0,90 non atteinte.

## Finalisation 1.0.0 (2026-12-10)

- Audit indépendant du code : 12 constats traités (LDAP sensible à la casse, fichiers déposés
  hors volume de travail, clé de session non restaurée, réanalyse hors file, exports
  concurrents, modèles OCR hors `/usr`, `preexec_fn`, avertissement Landlock, en-têtes nginx).
- ShellCheck installé, 16 remarques corrigées, contrôle obligatoire en `--release`.
- Stack Portainer générée (`deploy/portainer/`), essayée sur un vrai Portainer CE 2.45.5.
- Modules LanguageTool inutiles au serveur retirés : sources complètes (P3 coché : 414 jointes,
  0 manquante).
- Validations `--release` sur `d5475c7` et `1bf1dba` en échec à l'installation vierge (disque
  plein : cache de construction Docker de 41 Go). Corrigé sans nettoyage global :
  `scripts/cache-construction.py` retire les seules entrées produites par les Dockerfiles du
  projet (497 entrées, environ 24 Go) ; `--release` exige 20 Go libres ; sources après
  l'installation vierge.
- Documentation de livraison : `docs/INSTALLATION_RAPIDE.md`, `docs/RECETTE.md`,
  `docs/CONFORMITE.md` (aucune conformité déclarée sans preuve) ; revue de cohérence du code,
  de l'interface et de la documentation.
- **Validation `--release` sur `66f8cf0` réussie d'un seul tenant : 37 réussis, 0 échec,
  0 non exécuté** (E4 coché). Livrables `correcteur-1.0.0.tar` et
  `correcteur-1.0.0-sources.tar`, empreintes dans `evaluation/results/publication-1.0.0/`.

## Prochaine tâche exacte

1. Décision du mainteneur : publication (fusion, étiquette `v1.0.0`, livrables) selon la
   procédure de `docs/RELEASE_REPORT_1.0.0.md` (section 7) — aucune sans accord explicite.
2. Après publication : participe après « l' » (genre de l'antécédent), sur dev / dev2 seulement.

## Blocages et limites de l'environnement

- Disque de l'hôte de validation : 252 Go partagés ; chaque reconstruction sans cache accroît le
  cache de construction d'environ 5 Go (`python3 scripts/cache-construction.py` pour la part
  de ce projet).
- Essais non réalisés en environnement réel : hôte Debian 13 (confinement Landlock sur noyau
  6.12), registre d'entreprise (Artifactory, Harbor), audit RGAA humain, Microsoft Word
  (modifications suivies et sommaire vérifiés avec LibreOffice ou par lecture du fichier).

## Reprise

```bash
pgrep dockerd >/dev/null || (nohup dockerd > /tmp/dockerd.log 2>&1 &)
scripts/setup-dev.sh
scripts/validate.sh --quick
scripts/validate.sh --full --source HEAD
```
