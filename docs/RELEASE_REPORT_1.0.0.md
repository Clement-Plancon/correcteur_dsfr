# Rapport de validation de la version 1.0.0

Date : 2026-12-10. Statut : **version non publiée.** Aucune fusion vers `main` ni aucune
publication n'a été faite ; elles attendent l'autorisation du mainteneur.

Version candidate : commit `1bf1dbac23dd55bb9a1d8afb4feda0c7fd6c49c4` (branche
`claude/elegant-gates-ot6xq5`, poussée). Produit sans IA générative : la relecture par modèle de
langue reste une fonction facultative, désactivée par défaut et non requise (ADR 0018).

Tous les chiffres ci-dessous proviennent de fichiers versionnés dans
`evaluation/results/publication-1.0.0/` (chemins locaux et jeton de test masqués) et
`evaluation/results/`.

## 0. Synthèse

| Validation | Commit | Résultat |
|---|---|---|
| `validate.sh --quick` (hook de commit) | chaque commit | réussie |
| `validate.sh --full` (hook de push) | `1bf1dba` | **réussie : 20 contrôles réussis, 0 échec, 0 non exécuté** (ShellCheck compris) |
| `validate.sh --release` | `1bf1dba` | **35 contrôles réussis, 1 échec, 1 non exécuté** : l'installation vierge a manqué d'espace disque (section 1.2) |
| `test-installation-vierge.sh` seul, sur le paquet produit par cette validation | `1bf1dba` | **réussi** : installation, mise à jour depuis 1.0.0-rc2, 50 tests de bout en bout, tous les formats, redémarrage, sauvegarde et restauration, retour arrière, désinstallation |

**La validation `--release` n'a donc pas réussi d'un seul tenant sur le commit final.** Chaque
contrôle a réussi au moins une fois sur ce commit, mais l'installation vierge et le retour
arrière l'ont été par une exécution séparée du même script sur le même paquet, et non par
`validate.sh --release`. Une validation complète d'un seul tenant reste à rejouer sur un hôte
disposant d'au moins 20 Go libres (section 5).

Livrables produits par cette validation (non versionnés, conservés sur la machine de
validation ; empreintes versionnées) :

| Fichier | Taille | SHA-256 |
|---|---|---|
| `correcteur-1.0.0.tar` (paquet hors ligne : images, configuration, scripts, SBOM) | 914 Mo | `c1534fd42410fa63ecc1170103ba8c4d444fd7d1978e32c95c265c96034906ac` |
| `correcteur-1.0.0-sources.tar` (sources correspondantes des composants tiers) | 2,36 Go | `90edf418081d66da37c6c1ac6cc63ed19b7b1e660a314ec523502905a3c579e9` |

## 1. Validation de publication

Commande, sur un instantané propre du commit `1bf1dba` :

```bash
scripts/validate.sh --release --source HEAD
```

Lancée avec les données des fonctions facultatives (lexique, modèle OCR `tessdata_best`,
n-grammes, modèle GGUF) et le paquet précédent 1.0.0-rc2 (section 3).

| Élément | Valeur |
|---|---|
| Résultat | **35 réussis, 1 échec (installation vierge), 1 non exécuté (retour arrière, dépendant)** |
| Durée | 3 614 s, dont 1 804 s pour la collecte des sources |
| Machine | 4 processeurs (Xeon 2,3 GHz), 15,7 Go, Linux 6.18, Docker 29.9.3 |
| Images | reconstruites sans cache, base Debian 13 (miroir `mirror.gcr.io`) |
| Rapport détaillé | `evaluation/results/publication-1.0.0/rapport.md` |

### 1.1 Résultats par domaine

**Analyse statique**
- ShellCheck (niveau avertissement) sur tous les scripts shell, ruff, tsc : sans remarque ;
- détection de secrets et vérification des configurations (Compose, stack Portainer
  générée, chaque fichier complémentaire) : réussies.

**Tests**
- 488 tests de l'API, aucun ignoré, aucun échec ;
- 14 tests unitaires de l'interface ;
- 40 parcours de bout en bout et 10 analyses axe sur la pile de test ;
- 50 tests de bout en bout sur l'installation vierge (exécution séparée, section 1.2).

**Documents** : les 21 formats ont été parcourus avec export sur la pile de test, puis avec
le modèle OCR `tessdata_best`, puis sur l'installation vierge.

**Isolation (`verify-airgap.sh`)**
- Aucune connexion sortante n'aboutit depuis les services ; les réseaux internes sont
  déclarés `internal: true`.
- Aucun texte analysé n'apparaît dans les journaux des conteneurs.
- Tous les services tournent sans privilège ; le sous-processus documentaire est confiné.
- Les sept en-têtes de sécurité HTTP sont présents sur `/`, les fichiers statiques et l'API.
- Aucune ressource distante n'est chargée par l'interface.

**Fonctions facultatives** : authentification (LDAP), lexique, OCR `tessdata_best`,
n-grammes et relecture par modèle de langue, toutes vérifiées.

**Licences et sources** : nomenclatures (SBOM) de l'API, de l'interface et de chaque image ;
inventaire des licences ; **415 composants, 414 sources jointes, 0 manquante**, 1 sans objet
(archive Maven vide) — critère P3 (`docs/SOURCES_COPYLEFT.md`).

### 1.2 Installation vierge, mise à jour, sauvegarde et restauration

Dans `validate.sh --release`, l'étape a échoué pendant la mise à jour depuis 1.0.0-rc2 :
`no space left on device` au chargement des images dans le démon isolé
(`journaux/vierge.log`). Ce n'est pas un défaut du logiciel mais de la machine : l'hôte,
partagé, ne dispose que d'un disque de 252 Go dont le cache de construction Docker occupe
41 Go, que chaque reconstruction sans cache accroît d'environ 5 Go et qui ne peut pas être
purgé sur un hôte partagé. Deux corrections en ont découlé (section 3) ; elles ne suffisent
pas sur cet hôte.

Le même script a ensuite été exécuté seul, sur le paquet produit par cette validation
(`evaluation/results/publication-1.0.0/installation-vierge.log`) :

```bash
E2E=1 FORMATS=1 OPERATIONS=1 PAQUET_PRECEDENT=…/correcteur-1.0.0-rc2.tar \
  scripts/test-installation-vierge.sh …/correcteur-1.0.0.tar
```

Résultat : **réussi**, avec au plus bas environ 1 Go libre sur l'hôte :
- empreinte du paquet vérifiée, démon Docker privé, vide et sans réseau ;
- installation de 1.0.0-rc2, création du jeton d'administration et de la clé de session,
  services sains, vérification d'isolement complète ;
- données témoins (dictionnaire, entrée) ;
- **mise à jour 1.0.0-rc2 → 1.0.0** avec sauvegarde préalable : services sains, isolement
  revérifié, données conservées ;
- 50 tests de bout en bout et parcours de tous les formats sur l'installation ;
- redémarrage complet : données conservées ;
- **sauvegarde puis restauration** : dictionnaire et clé de session retrouvés (la clé
  restaurée ferme les sessions ouvertes, comportement documenté) ;
- **retour arrière vers 1.0.0-rc2** : version précédente en service, données conservées ;
- désinstallation : aucun conteneur, volume ni réseau restant.

### 1.3 Charge (`charge.json`)

Scénario « rédaction » (`scripts/charge.py`) : paliers de 30 s, chaque utilisateur avec sa
propre adresse.

| Utilisateurs | Requêtes/s | p50 | p95 | p99 | Erreurs | Mémoire max. LanguageTool / Grammalecte / API |
|---|---|---|---|---|---|---|
| 5 | 1,12 | 0,182 s | 0,278 s | 1,517 s | 0 | 473 / 299 / 148 Mio |
| 10 | 2,21 | 0,170 s | 0,299 s | 0,303 s | 0 | 489 / 300 / 148 Mio |
| 20 | 4,27 | 0,184 s | 0,356 s | 0,464 s | 0 | 509 / 300 / 148 Mio |

Documents : 5 DOCX d'environ 19 400 caractères chacun, déposés ensemble. Tous sont prêts :
le premier en 5,5 s, le dernier en 16,9 s.

### 1.4 Sécurité des images (`audit-images.json`, base OSV, 2026-12-10)

- 374 composants interrogés : 202 Debian 13, 108 Maven, 28 PyPI, 36 npm.
- **0 vulnérabilité corrigeable.** La première exécution (commit `d5475c7`) en signalait 9
  dans l'image facultative `ia` (glibc) : sa couche de mises à jour Debian venait du cache de
  construction ; corrigé (section 3).
- 1 exception justifiée, à revoir avant le 2027-06-30 : GHSA-crwc-vw2r-qr6m (OGNL 3.4.2,
  intégré à `mybatis.jar` de LanguageTool ; exploitable seulement si une base de données est
  configurée, ce qui n'est pas le cas).
- 342 vulnérabilités Debian sans correctif publié, listées à part ; urgence Debian :
  « not yet assigned » 227, « unimportant » 111, « low » 4. Elles seront résorbées par les
  mises à jour Debian lors des prochaines reconstructions.

Cet audit ne prouve pas l'absence de vulnérabilité : il reflète l'état de la base OSV à cette
date.

## 2. Qualité linguistique

Bancs finaux exécutés par la validation sur les images reconstruites
(`banc-test-complet.json`, `banc-dev-complet.json` ; mêmes valeurs que
`evaluation/results/`).

| Corpus | Configuration | P | R | F0,5 | VP | FP |
|---|---|---|---|---|---|---|
| dev | `optimisee` | 0,924 | 0,884 | 0,915 | 776 | 64 |
| dev | `complete` (avec le moteur propre) | 0,937 | 0,933 | 0,936 | 819 | 55 |
| test | `optimisee` | 0,893 | 0,836 | 0,881 | 919 | 110 |
| test | `complete` (avec le moteur propre) | 0,894 | 0,851 | 0,885 | 936 | 111 |

Corpus test2, gelé avant le développement du moteur propre, mesuré une seule fois après gel :
P 0,755 / R 0,748 (`docs/BENCHMARKS.md`).

**Objectif de recherche (P ≥ 0,95, R ≥ 0,90) : non atteint.** Depuis l'ADR 0018, il ne bloque
plus la publication ; il reste affiché comme cible. Aucun corpus de test n'a servi à ajuster
les règles.

## 3. Défauts trouvés et corrigés pendant la finalisation

Par l'audit indépendant du code (détail dans `CHANGELOG.md`) :
- identifiants LDAP sensibles à la casse : un compte désactivé restait accessible en changeant
  la casse ;
- fichiers déposés mis en attente hors du volume de travail ;
- restauration n'appliquant pas la clé de session sauvegardée ;
- réanalyse d'un document hors de la file de tâches, exports concurrents d'un même document ;
- modèles OCR hors de `/usr` illisibles par le sous-processus confiné ;
- limites de ressources appliquées par `preexec_fn` (remplacées par le sous-processus
  lui-même) ;
- avertissement absent quand le confinement Landlock est indisponible ;
- paramètre `limit` non borné sur une route d'administration ;
- en-têtes de sécurité HTTP absents de certaines réponses de nginx.

Par ShellCheck : 16 remarques corrigées, l'analyse est désormais obligatoire en `--release`.

Par la validation de publication :
- **image `ia` reconstruite depuis le cache** malgré `--no-cache` (9 vulnérabilités glibc
  corrigeables) : `scripts/build.sh` transmet l'option à cette image ;
- **espace disque** : l'archive des sources (2,4 Go) est désormais produite après
  l'installation vierge, pour ne pas cumuler leurs volumes ;
- **sources manquantes** de trois modules LanguageTool (`-standalone`, `-commandline`,
  `-tools`) : modules inutiles au serveur, retirés de l'image (vérifié à la construction
  d'après le `Class-Path` du serveur).

## 4. Paquet précédent utilisé pour l'essai de mise à jour

La 1.0.0 est la première version : il n'existe pas de version antérieure publiée. Le paquet
1.0.0-rc2 a été construit par `scripts/build.sh` et `scripts/export-airgap.sh` depuis le commit
`0c1a8f6` (état de la branche au début de la finalisation), avec `VERSION=1.0.0-rc2`
(SHA-256 `74f643f274cbad8c1de8807f906012b117f435545591489b8a239314b35db81e`). L'essai démontre
la mise à jour et le retour arrière entre deux états réels du logiciel, pas entre deux
versions publiées.

## 5. Critères de publication (`docs/RELEASE_CRITERIA.md`)

Satisfaits : sections 1 à 6 sauf E4, dont **P3** (sources correspondantes) ; éléments R, D, O et F de
la section 7. **E4** (validation de publication) est atteint contrôle par contrôle, mais pas
d'un seul tenant (section 0).

Restent, avant publication :
1. **Rejouer `scripts/validate.sh --release --source <commit>`** sur un hôte disposant d'au
   moins 20 Go libres (ou après purge du cache de construction, si l'hôte n'est pas partagé),
   avec les mêmes données facultatives et le paquet 1.0.0-rc2.
2. **Autorisation du mainteneur** pour la fusion dans `main`, l'étiquette `v1.0.0` et la
   publication des deux livrables.

## 6. Limites de cette validation

- **Une seule machine**, de 4 vCPU et 16 Go. La limite de 8 Go n'a pas été mesurée
  directement : elle est bornée par la somme des limites des conteneurs.
- **Noyau.** Le confinement Landlock a été vérifié sur un noyau 6.18 ; reste à le vérifier sur
  un hôte Debian 13 réel (noyau 6.12).
- **Témoin positif d'isolement** non concluant dans le démon isolé (l'hôte de l'essai ne joint
  pas Internet) : l'isolement y est démontré par les réseaux `internal`, et par le témoin
  positif sur la pile de test.
- **Accessibilité.** Seuls des contrôles automatiques ont été réalisés. L'audit RGAA humain
  n'est pas fait (`docs/ACCESSIBILITE.md`) et l'application reste déclarée non conforme.
- **Word** : documents vérifiés par LibreOffice, pas par Microsoft Word.
- **Portainer** : stack essayée réellement (Portainer CE 2.45.5, `scripts/essai-portainer.sh`) ;
  un registre d'entreprise (Artifactory, Harbor) n'a pas été essayé.
- **Images de base** tirées du miroir `mirror.gcr.io`, pour éviter les limites de débit de
  Docker Hub. Leur contenu est identique, mais leur provenance est à adapter au registre de
  l'organisation.
