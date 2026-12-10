# État de la boucle autonome

État figé au 2026-12-08 (avant l’orientation « sans IA générative »). Lots antérieurs : `docs/historique/etat-autonome-2026-12-07.md`.
Tâches et priorités : `docs/AUTONOMOUS_BACKLOG.md` ; critères de publication : `docs/RELEASE_CRITERIA.md` ;
rapport de validation : `docs/RELEASE_REPORT_1.0.0.md`.

## Branche et version

- Branche de travail : `claude/elegant-gates-ot6xq5`. La demande de fusion vers `main` est
  ouverte ; aucune fusion sans accord explicite du mainteneur.
- Version : 1.0.0 **validée techniquement, non publiée** (statut bêta / candidate). Le dernier
  commit se lit avec `git log -1`.

## Fait (2026-12-07 et 2026-12-08)

- **Validation locale** (`scripts/validate.sh`, hooks), GitHub Actions supprimé ; essais
  Docker isolés, documentation réconciliée.
- **Qualité linguistique** :
  - taxonomie des erreurs manquées ;
  - méthodes générales évaluées avec un protocole A/B, sans intégration : modèle masqué
    (ADR 0016), dépendances (ADR 0017), fiabilité par règle ;
  - niveaux de confiance mesurés et affichés (« Étayé » / « À vérifier »).
- **Sécurité** :
  - bibliothèques Java de LanguageTool remplacées et Debian mis à jour (0 vulnérabilité
    corrigeable) ;
  - témoin réseau positif dans `verify-airgap.sh` ;
  - masquage des secrets dans les rapports de validation.
- **Accessibilité et UX** : tests 320 px, espacement du texte, langue et titres ;
  `docs/ACCESSIBILITE.md` ; revue visuelle.
- **Performances** : image LanguageTool corrigée sans régression ; document de 480 000
  caractères mesuré.
- **Exploitation** : étiquettes des images des moteurs versionnées ; retour arrière fiable
  (`scripts/retour-arriere.sh`).
- **Licences** : sources copyleft recensées (`docs/SOURCES_COPYLEFT.md`), données d'évaluation
  inventoriées.

## Résultats

Validation de publication réussie le 2026-12-08 sur `0bac50c` : `validate.sh --release`,
35 contrôles réussis, 0 échec, 1 facultatif non exécuté (shellcheck absent), 1 730 s.
Détail : `docs/RELEASE_REPORT_1.0.0.md` et `evaluation/results/publication-1.0.0/`.

Qualité (`evaluation/results/*.json`, configuration `optimisee`), redonnée à l'identique par
les bancs finaux de la validation :

| Corpus | Éléments | Erreurs | P | R | F0,5 | FP | FN |
|---|---|---|---|---|---|---|---|
| dev | 959 | 878 | 0,910 | 0,885 | 0,905 | 77 | 101 |
| test | 725 | 1 100 | 0,865 | 0,840 | 0,860 | 144 | 176 |

Objectif (P ≥ 0,95, R ≥ 0,90) **non atteint**.

## Blocages (décisions du mainteneur)

- **Objectif de qualité linguistique** : non atteignable sans suradaptation avec les moteurs
  actuels. Options : bêta avec les mesures publiées, modèle de correction plus lourd ou
  corpus plus large (`docs/RELEASE_CRITERIA.md`, section 7).
- **P3, sources copyleft** : soit les joindre au paquet, soit faire une offre écrite, qui
  exige un contact du mainteneur (`docs/SOURCES_COPYLEFT.md`).
- **Essais qui demandent un environnement réel** : hôte Debian 13 (confinement), Portainer et
  Artifactory, audit RGAA humain.

## Prochaine tâche exacte

Attendre l'arbitrage du mainteneur sur les deux blocages. Aucune tâche du périmètre actuel
ne reste exécutable sans lui : les tâches 35, 36, 37 et 42 sont reportées, car ce sont de
nouvelles fonctions. Si la publication est décidée, il faut successivement :
1. relancer `scripts/validate.sh --release` sur le commit final ;
2. mettre à jour `CHANGELOG.md` (date) et `publiccode.yml` (`releaseDate`, contacts fournis
   par le mainteneur) ;
3. créer l'étiquette et la release, avec l'autorisation du mainteneur.

## Reprise

```bash
pgrep dockerd >/dev/null || (nohup dockerd > /tmp/dockerd.log 2>&1 &)
scripts/setup-dev.sh
scripts/validate.sh --quick
scripts/validate.sh --full --source HEAD
```
