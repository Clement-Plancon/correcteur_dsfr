# Rapport de validation de la version 1.0.0

Date : 2026-12-10. Statut : **version non publiée.** Aucune fusion vers `main` ni aucune
publication n'a été faite ; elles attendent l'autorisation du mainteneur (section 7).

Version candidate : commit `66f8cf0d3ab3c205bd0bc1c29eeef0d1a8e2a407` (branche
`claude/elegant-gates-ot6xq5`, poussée). Les commits postérieurs ne modifient que ce rapport,
les résultats versionnés et les documents de suivi. Produit sans IA générative : la relecture
par modèle de langue reste une fonction facultative, désactivée par défaut et non requise
(ADR 0018).

Tous les chiffres ci-dessous proviennent de fichiers versionnés dans
`evaluation/results/publication-1.0.0/` (chemins locaux et jeton de test masqués) et
`evaluation/results/`.

## 0. Synthèse

| Validation | Commit | Résultat |
|---|---|---|
| `validate.sh --quick` (hook de commit) | chaque commit | réussie |
| `validate.sh --full` (hook de push) | `66f8cf0` | **réussie : 20 contrôles réussis, 0 échec, 0 non exécuté** |
| `validate.sh --release` | `66f8cf0` | **réussie d'un seul tenant : 37 contrôles réussis, 0 échec, 0 non exécuté** |

Livrables définitifs produits par cette validation (non versionnés, conservés sur la machine
de validation dans `build/validation/release-66f8cf0d3a-20261210-133507/paquet/` ; empreintes
versionnées dans `evaluation/results/publication-1.0.0/`) :

| Fichier | Taille | SHA-256 |
|---|---|---|
| `correcteur-1.0.0.tar` (paquet hors ligne : images, configuration, scripts, SBOM) | 914 Mo | `4d952acbe37cea460914b63b5dced21a3c38149522dd38e04955600e32ea1170` |
| `correcteur-1.0.0-sources.tar` (sources correspondantes des composants tiers) | 2,36 Go | `ea41efd9793395f79f66373eeecbc6d1585f2e61939f644570f4da14e1571790` |

## 1. Validation de publication

Commande, sur un instantané propre du commit `66f8cf0` :

```bash
scripts/validate.sh --release --source HEAD
```

Lancée avec les données des fonctions facultatives (lexique, modèle OCR `tessdata_best`,
n-grammes, modèle GGUF) et le paquet précédent 1.0.0-rc2 (section 4).

| Élément | Valeur |
|---|---|
| Résultat | **37 réussis, 0 échec, 0 non exécuté** |
| Durée | 6 129 s, dont 3 770 s pour la collecte des sources (téléchargements) |
| Machine | 4 processeurs (Xeon 2,1 GHz), 15,7 Go, Linux 6.18, Docker 29.9.3 |
| Images | reconstruites sans cache, base Debian 13 (miroir `mirror.gcr.io`) |
| Rapport détaillé | `evaluation/results/publication-1.0.0/rapport.md` |

Les deux exécutions précédentes (commits `d5475c7` et `1bf1dba`) avaient échoué à
l'installation vierge par manque d'espace disque ; la cause et sa correction sont décrites en
section 3.

### 1.1 Résultats par domaine

**Analyse statique**
- ShellCheck (niveau avertissement) sur tous les scripts shell, ruff, tsc : sans remarque ;
- détection de secrets et vérification des configurations (Compose, stack Portainer
  générée, chaque fichier complémentaire) : réussies.

**Tests**
- 491 tests de l'API, aucun ignoré, aucun échec ;
- 14 tests unitaires de l'interface ;
- 40 parcours de bout en bout et 10 analyses axe sur la pile de test ;
- 50 tests de bout en bout sur l'installation vierge (section 1.2).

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

Étape `vierge` de la validation (`evaluation/results/publication-1.0.0/installation-vierge.log`),
équivalente à :

```bash
E2E=1 FORMATS=1 OPERATIONS=1 PAQUET_PRECEDENT=…/correcteur-1.0.0-rc2.tar \
  scripts/test-installation-vierge.sh …/correcteur-1.0.0.tar
```

Résultat : **réussi** (386 s) :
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
| 5 | 1,09 | 0,221 s | 0,346 s | 1,675 s | 0 | 459 / 331 / 148 Mio |
| 10 | 2,19 | 0,212 s | 0,366 s | 0,404 s | 0 | 482 / 332 / 148 Mio |
| 20 | 4,22 | 0,224 s | 0,471 s | 0,589 s | 0 | 502 / 332 / 148 Mio |

Documents : 5 DOCX d'environ 19 400 caractères chacun, déposés ensemble. Tous sont prêts :
le premier en 8,0 s, le dernier en 20,4 s.

### 1.4 Sécurité des images (`audit-images.json`, base OSV, 2026-12-10)

- 374 composants interrogés : 202 Debian 13, 108 Maven, 28 PyPI, 36 npm.
- **0 vulnérabilité corrigeable.** La première exécution (commit `d5475c7`) en signalait 9
  dans l'image facultative `ia` (glibc) : sa couche de mises à jour Debian venait du cache de
  construction ; corrigé (section 3).
- 1 exception justifiée, à revoir avant le 2027-06-30 : GHSA-crwc-vw2r-qr6m (OGNL 3.4.2,
  intégré à `mybatis.jar` de LanguageTool ; exploitable seulement si une base de données est
  configurée, ce qui n'est pas le cas).
- 349 vulnérabilités Debian sans correctif publié, listées à part ; urgence Debian :
  « not yet assigned » 234, « unimportant » 111, « low » 4. Elles seront résorbées par les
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
- **espace disque insuffisant pour l'installation vierge** (deux exécutions en échec) : le
  cache de construction Docker de l'hôte, partagé, atteignait 41 Go. Corrections :
  - `scripts/cache-construction.py` inventorie et, avec `--appliquer`, supprime uniquement
    les entrées de cache produites par les Dockerfiles de ce projet (reconnues à leurs
    instructions), des feuilles vers les racines, sans jamais toucher une entrée partagée ni
    une image, un volume ou un conteneur ; sur l'hôte de validation : 497 entrées, environ
    24 Go libérés ;
  - `validate.sh --release` refuse de démarrer sous 20 Go libres et indique cette commande ;
  - l'archive des sources (2,4 Go) est produite après l'installation vierge ;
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

Satisfaits : sections 1 à 6, dont **E4** (validation de publication d'un seul tenant) et
**P3** (sources correspondantes) ; éléments R, D, O et F de la section 7.

Reste, avant publication : **l'autorisation du mainteneur** pour la fusion dans `main`,
l'étiquette `v1.0.0` et la publication des deux livrables (section 7).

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

## 7. Procédure de publication (à n'exécuter qu'après autorisation)

1. Fusion : la branche contient `main` (`86ea97c`) ; la fusion de la demande de fusion n° 1
   est une avance rapide, sans conflit.
2. Dans un commit de publication sur `main` : titre `## [1.0.0] — <date>` dans `CHANGELOG.md`
   (à la place de la mention « non publiée »), `releaseDate` dans `publiccode.yml`, statut de
   ce rapport ; puis `scripts/validate.sh --quick`.
3. Étiquette annotée `v1.0.0` sur ce commit, poussée.
4. Version GitHub `v1.0.0` avec les livrables et leurs empreintes. GitHub limite chaque
   fichier à 2 Gio : l'archive des sources (2,36 Go) doit être découpée, par exemple :

   ```bash
   split -b 1900M -d correcteur-1.0.0-sources.tar correcteur-1.0.0-sources.tar.part-
   sha256sum correcteur-1.0.0-sources.tar.part-* > correcteur-1.0.0-sources.parts.sha256
   ```

   L'administrateur la reconstitue par `cat correcteur-1.0.0-sources.tar.part-* >
   correcteur-1.0.0-sources.tar`, puis vérifie l'empreinte ci-dessus.

Le paquet publié doit être celui dont l'empreinte figure en section 0 ; s'il est reconstruit,
ses empreintes changent (horodatages des images) et la validation `--release` doit être
rejouée sur le commit publié.

### Reproduire la validation sur une autre machine

Prérequis : Docker et Compose v2, Python 3.12 et `uv`, Node 22, ShellCheck, Chromium pour
Playwright, accès réseau aux registres et à la base OSV, **au moins 20 Go libres**
(`python3 scripts/cache-construction.py` indique la place récupérable dans le cache de ce
projet). Données facultatives : modèles `tessdata_best`, n-grammes, lexique, modèle GGUF de
la relecture par modèle de langue, paquet précédent.

```bash
VALIDATION_TESSDATA_DIR=/chemin/tessdata_best VALIDATION_NGRAMS_DIR=/chemin/ngrams VALIDATION_LEXIQUE_DIR=/chemin/lexique VALIDATION_IA_MODELE=/chemin/modele.gguf VALIDATION_PAQUET_PRECEDENT=/chemin/correcteur-1.0.0-rc2.tar scripts/validate.sh --release --source 66f8cf0d3ab3c205bd0bc1c29eeef0d1a8e2a407
```
