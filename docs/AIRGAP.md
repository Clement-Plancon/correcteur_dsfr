# Installation hors ligne (airgap)

Le correcteur fonctionne sans aucun accès à Internet. La préparation du paquet se
fait sur un poste connecté ; l'installation, la mise à jour, la sauvegarde et la
vérification se font sur le serveur isolé, avec les seuls fichiers du paquet.

## 1. Préparer le paquet (poste connecté)

Prérequis : Docker avec BuildKit, `sha256sum`, `tar`, `python3`, ainsi que `uv` et
`npm` pour produire les nomenclatures Python et npm (sans eux, ces deux fichiers
manquent dans `sbom/`).

```bash
cp deploy/.env.example deploy/.env
```

Derrière un mandataire TLS d'entreprise, renseigner `BUILD_CA_FILE` dans
`deploy/.env` (chemin d'un bundle de certificats ; utilisé seulement pendant la
construction, jamais copié dans les images). Les images de base peuvent pointer
vers un miroir interne (`BASE_IMAGE`, `NODE_IMAGE`).

```bash
scripts/build.sh
```

```bash
scripts/export-airgap.sh
```

Résultat : `airgap-bundle/correcteur-X.Y.Z.tar` et son empreinte
`correcteur-X.Y.Z.tar.sha256`. Le paquet contient les images (`docker save`), dont
l'image facultative `correcteur/ia` (sans modèle de langue ; `IA=0 scripts/build.sh` pour
s'en passer), les fichiers Compose et leurs compléments facultatifs, les scripts, la documentation, les licences, les sources du
service Grammalecte (GPL), les nomenclatures logicielles (`sbom/`) et un fichier `SHA256SUMS`.

Construction multi-architecture (amd64 et arm64) vers un registre :
`PLATFORMS=linux/amd64,linux/arm64 PUSH=1 scripts/build.sh`.

## 2. Installer (serveur isolé)

Prérequis : Debian 13 (ou toute distribution avec Docker Engine 24+ et Compose v2),
2 cœurs, 6 Go de mémoire (8 Go avec le service de conversion), 6 Go de disque.

Transférer le `.tar` et son `.sha256`, puis :

```bash
sha256sum -c correcteur-X.Y.Z.tar.sha256
```

```bash
tar -xf correcteur-X.Y.Z.tar && cd correcteur-X.Y.Z
```

```bash
scripts/install-airgap.sh
```

Le script vérifie `SHA256SUMS`, charge les images, crée `deploy/.env` et le jeton
d'administration s'ils n'existent pas, démarre les services (`--no-build`, aucun
téléchargement) et lance la vérification. Pour pousser d'abord les images dans un
registre interne (Artifactory, Harbor…) : `REGISTRY=registre.interne/ scripts/install-airgap.sh`.

### Portainer

Créer une *stack* à partir de `deploy/docker-compose.yml`, renseigner les variables
de `deploy/.env` et créer le secret `admin_token` (fichier d'une ligne). Les images
doivent être présentes sur l'hôte ou dans le registre interne.

### Exposition

Le service `web` écoute sur `127.0.0.1:8080` (`WEB_BIND`, `WEB_PORT`). Placer
devant le mandataire inverse HTTPS de l'organisation et déclarer son adresse dans
`TRUSTED_PROXIES` (sinon la limitation de débit par adresse s'applique au mandataire,
donc à tous les utilisateurs ensemble). Aucun autre service ne
publie de port.

## 3. Vérifier

```bash
scripts/verify-airgap.sh
```

Contrôles : santé des conteneurs ; interface et CSP ; analyse de bout en bout ;
absence du texte analysé dans les journaux ; réseau interne sans sortie et échec
effectif d'une connexion sortante ; utilisateurs non privilégiés ; absence de
ressource distante dans l'interface ; seul `web` publie un port.

## 4. Mettre à jour

Décompresser le nouveau paquet à côté de l'installation actuelle, puis depuis le
nouveau répertoire :

```bash
scripts/update-airgap.sh /chemin/installation/actuelle
```

Une sauvegarde est faite d'abord ; les données (volume `donnees`), `deploy/.env` et
le jeton sont conservés ; les nouvelles images sont chargées et les services
redémarrés, puis vérifiés. Les fichiers complémentaires listés dans `COMPOSE_COMPLEMENTS` (authentification,
relecture par modèle de langue, lexique…) sont mis à jour et restent appliqués. Avec un
registre interne (`REGISTRY` dans `deploy/.env`), les nouvelles images y sont poussées
avant le redémarrage, comme à l'installation.

Retour arrière : depuis le répertoire de l'installation, `scripts/retour-arriere.sh`. La mise à
jour conserve la configuration Compose, les scripts et la version en service dans `precedent/` ;
le retour arrière les remet, redémarre et vérifie. Toutes les images d'un paquet, moteurs
compris, portent la version du correcteur dans leur étiquette (`correcteur/languagetool:6.6-1.0.0`) :
les images de la version précédente ne sont pas écrasées par la mise à jour. Les données sont
conservées ; si la nouvelle version les a rendues incompatibles, restaurer la sauvegarde faite
par `update-airgap.sh` (section 5). Un seul niveau de retour arrière est conservé.

## 5. Sauvegarder et restaurer

Seuls les dictionnaires d'instance, les réglages, `deploy/.env` et les secrets sont
sauvegardés : les textes et documents des utilisateurs ne sont jamais conservés.

```bash
scripts/backup.sh /chemin/sauvegardes
```

```bash
scripts/restore.sh /chemin/sauvegardes/correcteur-AAAAMMJJ-HHMMSS.tar.gz
```

La restauration demande confirmation, arrête l'API, remplace la base puis
redémarre ; les secrets absents ou vides sont restaurés, jamais ceux qui existent. Les
archives de sauvegarde contiennent les secrets (jeton d'administration, clé de session,
secret OIDC ou mot de passe du compte LDAP) :
les conserver avec des droits restreints (créées en mode 600).

## 6. Licences et sources

Le paquet contient les sources du service Grammalecte (GPL-3.0-or-later).
LibreOffice (MPL-2.0, service facultatif `convertisseur`) provient des paquets
Debian 13, dont les sources sont publiées par Debian.
LanguageTool (LGPL-2.1-or-later) est distribué sous forme binaire officielle ; ses
sources correspondantes sont celles de la version 6.6 publiée par le projet
LanguageTool et doivent être fournies sur demande aux destinataires du paquet.
Voir [THIRD_PARTY_LICENSES.md](../THIRD_PARTY_LICENSES.md).

## Essai d'installation vierge (poste de construction)

`scripts/test-installation-vierge.sh airgap-bundle/correcteur-X.Y.Z.tar` rejoue une
installation complète à partir du paquet : suppression des images locales, extraction
dans un répertoire vide, `install-airgap.sh` sous un autre nom de projet, vérification,
puis désinstallation. `E2E=1` ajoute les tests de bout en bout, `FORMATS=1` le parcours
de tous les formats.

