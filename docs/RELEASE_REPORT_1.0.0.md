# Rapport de validation de la version 1.0.0

Date : 2026-12-08, complété le 2026-12-09 (section 0). Statut : **version non publiée** ;
validation de publication réussie le 2026-12-08, à rejouer sur la version finale. Deux
critères attendent une décision du mainteneur (section 4). Aucune fusion vers `main` ni
aucune publication n'a été faite.

## 0. Version finale du 2026-12-09 (moteur propre figé)

Le présent rapport décrit la validation de publication du 2026-12-08. Depuis, le moteur
linguistique propre a été figé et les fonctions documentaires terminées (`CHANGELOG.md`). État de
la version finale, commit `79abc3a70f458e9342dd043044f90c340e468b45` (branche
`claude/elegant-gates-ot6xq5`, poussée, non fusionnée) :

| Validation | Résultat |
|---|---|
| `validate.sh --quick` (chaque commit) | réussie |
| `validate.sh --full` (hook de push, pile Docker de test, parcours de bout en bout, accessibilité, isolation, non-régression linguistique sur la configuration livrée) | **réussie : 19 contrôles réussis, 0 échec, 1 non exécuté** (shellcheck non installé) |
| `validate.sh --release` | **non rejouée sur la version finale** (voir ci-dessous) |

`--release` n'a pas été rejouée, pour deux raisons constatées :
- **espace disque** : 3,9 Go libres sur l'hôte partagé, alors que la validation de publication
  reconstruit toutes les images sans cache, exporte le paquet hors ligne et l'installe dans un
  démon isolé ; libérer de la place demanderait de purger le cache de construction Docker de
  l'hôte, ce qui est exclu sur un hôte partagé ;
- **critère P3** : l'étape `sources` (stricte) échouerait de toute façon, trois sources
  manquant (modules LanguageTool dont l'archive amont est sur GitHub, refusé par le mandataire ;
  `docs/SOURCES_COPYLEFT.md`).

Qualité linguistique de la version finale (mesure unique après gel ; `evaluation/results/`) :
test P 0,894 / R 0,851 / F0,5 0,885 ; test2 P 0,755 / R 0,748 ; apport du moteur propre : test
+17 VP / +1 FP, test2 +14 VP / +6 FP (critère M3 satisfait ; détail `docs/BENCHMARKS.md`).

À faire sur le poste de publication : `scripts/validate.sh --release --source HEAD` avec
`VALIDATION_SOURCES` pointant vers une collecte reprise (accès à GitHub nécessaire), puis
mise à jour de ce rapport.

Tous les chiffres ci-dessous proviennent de fichiers versionnés :
- `evaluation/results/publication-1.0.0/` : rapport de validation, charge, audit des images,
  licences, empreinte du paquet ;
- `evaluation/results/test.json` et `evaluation/results/dev.json` : qualité linguistique.

## 1. Validation de publication

Commande, sur un instantané propre du commit `0bac50c65b3f9a44b19cbb6b897922121b42884d` :

```bash
scripts/validate.sh --release --source HEAD
```

Lancée avec les données des fonctions facultatives : lexique, modèle OCR `tessdata_best`,
n-grammes, modèle GGUF. Le paquet précédent utilisé pour la mise à jour est décrit
section 3.

| Élément | Valeur |
|---|---|
| Résultat | réussie : **35 contrôles réussis, 0 échec, 1 non exécuté** (shellcheck, facultatif, non installé) |
| Durée | 1 730 s |
| Machine | 4 processeurs (Xeon 2,3 GHz), 15,7 Go, Linux 6.18, Docker 29.9.3 |
| Images | reconstruites sans cache, base Debian 13 (miroir `mirror.gcr.io`) |
| Paquet | `correcteur-1.0.0.tar` (818 Mo), SHA-256 `c19834bc0686f3350ae486568c8786e7bcc75a26af87b8ee91f5ee948f75c62b` |
| Rapport détaillé | `evaluation/results/publication-1.0.0/rapport.md` (chemins locaux et jeton de test masqués) |

### Résultats par domaine

**Tests**
- 218 tests de l'API, aucun ignoré ;
- 14 tests unitaires de l'interface ;
- 39 parcours de bout en bout et 10 analyses axe sur la pile de test ;
- 49 tests de bout en bout sur l'installation vierge.

**Documents** : les 21 formats ont été parcourus avec export sur l'installation vierge, et de
nouveau avec le modèle OCR `tessdata_best`.

**Isolation (`verify-airgap.sh`)**
- Aucune connexion sortante n'aboutit depuis les services.
- Le témoin positif confirme que l'hôte joint Internet : ces échecs sont donc dus à
  l'isolement configuré.
- Aucun texte analysé n'apparaît dans les journaux.
- Tous les services tournent sans privilège.
- Aucune ressource distante n'est chargée par l'interface.

**Fonctions facultatives** : authentification (LDAP), lexique, OCR `tessdata_best`,
n-grammes et relecture par modèle de langue sont toutes vérifiées.

**Exploitation**
- Installation vierge dans un démon Docker privé et sans réseau.
- Mise à jour 1.0.0-rc1 → 1.0.0, puis redémarrage, sauvegarde et restauration.
- Retour arrière vers 1.0.0-rc1, puis désinstallation complète.
- Les données témoins sont conservées à chaque étape.

### Charge (`charge.json`)

Scénario « rédaction » (`scripts/charge.py`) : paliers de 30 s, chaque utilisateur avec sa
propre adresse.

| Utilisateurs | Requêtes/s | p50 | p95 | p99 | Erreurs | Mémoire max. LanguageTool / Grammalecte / API |
|---|---|---|---|---|---|---|
| 5 | 1,12 | 0,165 s | 0,273 s | 1,234 s | 0 | 471 / 298 / 122 Mio |
| 10 | 2,21 | 0,174 s | 0,318 s | 0,370 s | 0 | 486 / 300 / 122 Mio |
| 20 | 4,27 | 0,185 s | 0,356 s | 0,413 s | 0 | 489 / 300 / 122 Mio |

Documents : 5 DOCX d'environ 19 400 caractères chacun, déposés ensemble. Tous sont prêts :
le premier en 5,2 s, le dernier en 16,5 s.

### Sécurité des images (`audit-images.json`, base OSV, 2026-12-08)

- 376 composants interrogés : 199 Debian 13, 113 Maven, 28 PyPI, 36 npm.
- **0 vulnérabilité corrigeable.**
- 1 exception justifiée, à revoir avant le 2027-06-30 : GHSA-crwc-vw2r-qr6m. Elle concerne
  OGNL 3.4.2, intégré à `mybatis.jar` de LanguageTool. La faille n'est exploitable que si une
  base de données est configurée, ce qui n'est pas le cas.
- 335 vulnérabilités Debian sans correctif publié, listées à part. Leur urgence Debian se
  répartit ainsi :
  - « not yet assigned » : 220 ;
  - « unimportant » : 111 ;
  - « low » : 4.
- Elles seront à résorber par les mises à jour Debian lors des prochaines reconstructions.
  Cet audit ne prouve pas l'absence de vulnérabilité : il reflète l'état de la base OSV à
  cette date.

## 2. Qualité linguistique

Configuration `optimisee`. Les bancs finaux ont été exécutés sur les images reconstruites ;
ils redonnent les valeurs publiées.

| Corpus | P | R | F0,5 | VP | FP | FN |
|---|---|---|---|---|---|---|
| dev | 0,910 | 0,885 | 0,905 | 777 | 77 | 101 |
| test | 0,865 | 0,840 | 0,860 | 924 | 144 | 176 |

**Objectif (P ≥ 0,95, R ≥ 0,90) : non atteint.** Les méthodes générales étudiées sont
détaillées dans les ADR 0016 et 0017 et dans `docs/RELEASE_CRITERIA.md`, section 7 :
- modèle masqué ;
- analyse en dépendances ;
- fiabilité par règle ;
- niveaux de confiance.

Aucune ne permet d'atteindre l'objectif sans suradaptation au corpus. Dans l'interface, la
précision par niveau de confiance aide l'utilisateur à trier les signalements. Sur le test,
elle vaut :
- 0,944 pour les signalements « Étayé » ;
- 0,682 et 0,872 pour les deux niveaux « À vérifier »
  (`evaluation/results/fiabilite-test.json`).

## 3. Paquet précédent utilisé pour l'essai de mise à jour

La 1.0.0 est la première version : il n'existe pas de version antérieure publiée. Pour essayer
réellement la mise à jour et le retour arrière, l'essai a utilisé le paquet construit le
2026-12-07, depuis l'état du dépôt de ce jour-là.

Il a été renuméroté 1.0.0-rc1 par un script ad hoc. Seuls les éléments suivants ont changé :
- les étiquettes des images `api`, `web` et `convertisseur` (couches et configurations
  inchangées : mêmes empreintes) ;
- la `VERSION` par défaut de sa configuration ;
- ses sommes de contrôle.

Le code, les scripts, le schéma de données et les images des moteurs sont donc ceux de cette
version antérieure. L'essai démontre la mise à jour et le retour arrière entre deux états
réels du logiciel, pas entre deux versions publiées.

Défauts trouvés en préparant cet essai, corrigés avant la validation :
- **Étiquettes des moteurs réutilisées malgré un contenu différent.** Elles portent désormais
  la version du correcteur.
- **Retour arrière incomplet.** Il relançait les anciennes images avec la nouvelle
  configuration Compose. La mise à jour conserve désormais la configuration précédente, que
  `scripts/retour-arriere.sh` restaure.

Ces deux corrections figurent dans le CHANGELOG.

Défauts trouvés par la première exécution de la validation (commit 4a37416, 34 contrôles
réussis, 1 échec), corrigés :
- **Essai de l'option d'authentification.** Il utilisait un annuaire `ldap://`, que l'API
  refuse au démarrage parce que les mots de passe passeraient en clair. C'est un défaut du
  test : l'essai utilise désormais `ldaps://`.
- **Jeton d'administration de la pile de test.** Il était consigné en clair dans les commandes
  du rapport. Les valeurs secrètes sont désormais masquées (`scripts/lib-validation.sh`) ; la
  correction est postérieure au commit validé.

## 4. Critères de publication (`docs/RELEASE_CRITERIA.md`)

Satisfaits :
- toutes les sections 1 à 5, dont **S5** (audit des images) et **E4** (validation de
  publication), confirmés par cette validation ;
- **P1** et **P2** ;
- les éléments R, D, O et F de la section 7.

**Non satisfaits, à arbitrer par le mainteneur :**

1. **Objectif de qualité linguistique** (section 7, P1). Options consignées :
   - publier en version bêta avec les mesures publiées ;
   - intégrer un modèle de correction plus lourd, en service facultatif, avec un coût mesuré
     (ADR 0016 : environ 14 minutes pour 200 000 caractères sur 4 vCPU) ;
   - constituer un corpus d'erreurs réelles plus large.

   L'objectif lui-même n'a pas été modifié.
2. **P3 — sources correspondantes des composants copyleft** (`docs/SOURCES_COPYLEFT.md`).
   État au 2026-12-08 : seules les sources de Grammalecte étaient jointes (au 2026-12-09 : 417
   jointes, 3 manquantes, section 0). Deux voies sont possibles :
   - joindre les autres sources (plusieurs centaines de mégaoctets) ;
   - faire une offre écrite, qui exige une adresse de contact du mainteneur. Aucune adresse
     n'a été inventée.

## 5. Limites de cette validation

- **Une seule machine**, de 4 vCPU et 16 Go. La limite de 8 Go n'a pas été mesurée
  directement : elle est bornée par la somme des limites des conteneurs.
- **Noyau.** Le confinement Landlock a été vérifié sur un noyau 6.18 ; reste à le vérifier
  sur un hôte Debian 13 réel (noyau 6.12).
- **Accessibilité.** Seuls des contrôles automatiques ont été réalisés. L'audit RGAA humain
  n'est pas fait (`docs/ACCESSIBILITE.md`) et l'application reste déclarée non conforme.
- **shellcheck** n'est pas installé sur la machine de validation : l'analyse des scripts shell
  n'a pas été exécutée.
- **Images de base** tirées du miroir `mirror.gcr.io`, pour éviter les limites de débit de
  Docker Hub. Leur contenu est identique, mais leur provenance est à adapter au registre de
  l'organisation.
