# État de la boucle autonome

Mis à jour à chaque lot de travail. Lots antérieurs : `docs/historique/etat-autonome-2026-12-07.md`.
Tâches et priorités : `docs/AUTONOMOUS_BACKLOG.md` ; critères de publication : `docs/RELEASE_CRITERIA.md`.

## Branche et version

- Branche de travail : `claude/elegant-gates-ot6xq5` (demande de fusion vers `main` ouverte,
  aucune fusion sans accord explicite du mainteneur).
- Version : 1.0.0 **en préparation, non publiée** (statut bêta / candidate) ; le dernier commit
  se lit avec `git log -1`.

## Fait (second audit du 2026-12-07)

- GitHub Actions supprimé ; aucune CI distante. Validation locale `scripts/validate.sh`
  (`--quick`, `--full`, `--release`), hooks `.githooks/pre-commit` et `.githooks/pre-push`,
  `scripts/setup-dev.sh`, `AGENTS.md`. Aucune règle de protection de branche n'exigeait de
  statut de CI (vérifié : branche non protégée, aucun ensemble de règles).
- Essais Docker sûrs : pile de test à projet, réseau, volumes, port et préfixe d'images dédiés ;
  installation vierge dans un démon Docker privé, vide et sans réseau
  (`scripts/lib-demon-isole.sh`) ; nettoyage vérifié en cas d'échec et d'interruption.
- Audit des vulnérabilités hors ligne de la CI (base OSV, `scripts/audit-vulnerabilites.py`),
  inventaire des licences, détection de secrets, contrôle des versions et de la documentation.
- Documentation réconciliée : backlog, limites, critères, feuille de route, `publiccode.yml`.

## Résultats

Dernière validation complète locale : commit `caf151b`, `validate.sh --full` réussie
(19 contrôles réussis, 0 échec, 1 facultatif non exécuté : shellcheck absent), 401 s.
Contenu : 218 tests pytest (aucun ignoré), 14 tests Vitest, Playwright et axe, 21 formats
sur la pile Docker, `verify-airgap`, non-régression linguistique.

Qualité (`evaluation/results/*.json`, configuration `optimisee`, 2026-12-07) :

| Corpus | Éléments | Erreurs | P | R | F0,5 | FP | FN |
|---|---|---|---|---|---|---|---|
| dev | 959 | 878 | 0,910 | 0,885 | 0,905 | 77 | 101 |
| test | 725 | 1 100 | 0,865 | 0,840 | 0,860 | 144 | 176 |

Objectif (P ≥ 0,95, R ≥ 0,90) **non atteint**.

Audit des images (OSV) : dépendances Python et npm sans vulnérabilité corrigeable connue ;
image LanguageTool : 61 vulnérabilités corrigeables (bibliothèques Java de LanguageTool 6.6,
OpenSSL Debian) ; 108 vulnérabilités Debian sans correctif publié, listées à part.

## Blocages

- Objectif de qualité linguistique non atteint (critère Q) : priorité des prochains lots.
- Vulnérabilités de l'image LanguageTool (critère S5).
- `validate.sh --release` pas encore exécuté en entier (critère E4).

## Prochaine tâche exacte

Tâche 33 : fiabilité par règle et par moteur dans l'orchestrateur (faux positifs du `dev`
concentrés sur l'orthographe des textes réels : noms propres, mots rares), niveaux de confiance
calibrés sur une partie de validation distincte. Accords par dépendances : non retenu (ADR 0017). Taxonomie
du `dev` (2026-12-07) : manques concentrés sur les erreurs humaines réelles (40/220), les
homophones (29/111) et les accords à distance (6/10). Modèle masqué : gain +0,8 point de rappel
sur le `test`, non intégré (ADR 0016). Vulnérabilités des images : corrigées (S5 à confirmer en
release).

## Reprise

```bash
pgrep dockerd >/dev/null || (nohup dockerd > /tmp/dockerd.log 2>&1 &)
scripts/setup-dev.sh
scripts/validate.sh --quick
scripts/validate.sh --full --source HEAD
```
