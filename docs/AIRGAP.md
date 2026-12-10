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

Portainer déploie une *stack* à partir d'un seul fichier, sans le reste du dépôt : utiliser
`deploy/portainer/correcteur-stack.yml` (fourni dans le paquet), et non
`deploy/docker-compose.yml`, qui contient des contextes de construction et des chemins
relatifs. Ce fichier est généré depuis `deploy/docker-compose.yml` par
`scripts/portainer-stack.py` ; `scripts/validate.sh` vérifie qu'il est à jour et valide.

1. Sur l'hôte Docker, charger les images (`scripts/install-airgap.sh`, ou `docker load -i`
   de chaque fichier de `images/`) ou les pousser dans le registre interne.
2. Créer le jeton d'administration dans un fichier d'une ligne, lisible par l'utilisateur
   `10001` des conteneurs, par exemple :

   ```bash
   sudo install -d -m 0755 /opt/correcteur
   ```

   ```bash
   head -c 32 /dev/urandom | base64 | tr -d '/+=\n' | sudo tee /opt/correcteur/admin_token >/dev/null && sudo chmod 0444 /opt/correcteur/admin_token
   ```

3. Dans Portainer : *Stacks › Add stack › Web editor* (ou *Upload*), coller le fichier, puis
   dans *Environment variables* renseigner au moins `ADMIN_TOKEN_PATH=/opt/correcteur/admin_token`.
   Les autres variables ont les valeurs par défaut de `deploy/.env.example` (copiables avec
   *Load variables from .env file*) ; `REGISTRY` si les images viennent d'un registre interne,
   `WEB_BIND` et `WEB_PORT` pour l'exposition.
4. *Deploy the stack*. Le service `web` publie seul un port (`127.0.0.1:8080` par défaut).

Essai réel (2026-12-10, Portainer CE 2.45.5) : `scripts/essai-portainer.sh` déploie ce fichier
par l'API de Portainer sous un nom de stack dédié, vérifie l'interface, une analyse, le jeton
d'administration et un dépôt de document, puis supprime tout.

Le fichier inclut le convertisseur LibreOffice. Sans lui, ou avec une fonction facultative
(authentification, lexique…), générer une variante depuis le paquet ou le dépôt :
`scripts/portainer-stack.py --sans-conversion --complement auth --sortie stack.yml`. Les
fichiers secrets et répertoires des compléments sont alors exigés en chemins absolus
(`SESSION_SECRET_PATH`, `AUTH_SECRET_PATH`, `LEXIQUE_DIR`…). Les scripts de mise à jour, de
sauvegarde et de vérification (sections 3 à 5) supposent une installation par
`scripts/install-airgap.sh` ; avec Portainer, mettre à jour en chargeant les nouvelles images
puis en changeant `VERSION` dans les variables de la stack (*Update the stack*), et sauvegarder
le volume `donnees` de la stack.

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
redémarre ; les secrets absents ou vides sont restaurés, jamais ceux qui existent, sauf la clé
de session : elle est remise avec la base, dont les comptes (désactivations, sessions,
préférences) sont désignés par une empreinte calculée avec cette clé. Les
archives de sauvegarde contiennent les secrets (jeton d'administration, clé de session,
secret OIDC ou mot de passe du compte LDAP) :
les conserver avec des droits restreints (créées en mode 600).

## 6. Licences et sources

Le paquet contient les sources du service Grammalecte (GPL-3.0-or-later), les nomenclatures
logicielles (`sbom/`) et l'inventaire des licences. Les sources correspondantes de tous les
composants tiers livrés sous licence à réciprocité (paquets Debian des images, bibliothèques
Java de LanguageTool, LibreOffice…) forment un paquet séparé, produit par
`scripts/export-sources.py` et décrit dans [SOURCES_COPYLEFT.md](SOURCES_COPYLEFT.md).
Voir [THIRD_PARTY_LICENSES.md](../THIRD_PARTY_LICENSES.md).

## Essai d'installation vierge (poste de construction)

`scripts/test-installation-vierge.sh airgap-bundle/correcteur-X.Y.Z.tar` rejoue une
installation complète à partir du paquet dans un démon Docker privé, vide et sans aucune route
réseau : les images ne peuvent provenir que du paquet, et rien n'est arrêté, supprimé ni modifié
sur le démon Docker de l'hôte. Extraction dans un répertoire vide, `install-airgap.sh`,
vérification, puis nettoyage du démon privé. `E2E=1` ajoute les tests de bout en bout,
`FORMATS=1` le parcours de tous les formats, `OPERATIONS=1` le redémarrage, la sauvegarde, la
restauration, la mise à jour et le retour arrière ; `PAQUET_PRECEDENT=chemin.tar` installe
d'abord la version précédente puis met à jour vers ce paquet.
