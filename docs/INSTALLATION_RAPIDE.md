# Installation rapide

Pour un administrateur qui découvre le correcteur. Compter 15 minutes avec le paquet hors ligne.
Détails et cas particuliers : [AIRGAP.md](AIRGAP.md) (installation, mise à jour, sauvegarde),
[ADMINISTRATION.md](ADMINISTRATION.md) (réglages, fonctions facultatives, exploitation).

## 1. Ce qu'il faut savoir avant de commencer

- Le correcteur est une application web en cinq conteneurs Docker : `web` (interface, seul port
  publié), `api`, `languagetool`, `grammalecte` et, facultatif, `convertisseur` (anciens formats
  Office). Aucun ne joint Internet à l'exécution, aucun texte n'est conservé ni journalisé.
- Aucune IA générative n'est nécessaire : toutes les fonctions principales (correction de texte
  et de documents, dictionnaires, outils, administration) fonctionnent avec les moteurs à
  règles. La relecture par modèle de langue est un module expérimental facultatif, désactivé
  par défaut ([ADMINISTRATION.md](ADMINISTRATION.md)).
- Le correcteur n'est **pas** publié sur un registre d'images public : les images viennent du
  **paquet** `correcteur-1.0.0.tar` (méthode recommandée, avec ou sans Internet) ou d'une
  construction depuis les sources (serveur connecté).

**Serveur** : Linux (Debian 13 recommandé) avec Docker Engine 24 ou plus et Docker Compose v2 ;
2 cœurs ; 8 Go de mémoire (6 Go sans le service de conversion) ; 6 Go de disque pour
l'installation, 10 Go pendant une mise à jour.

## 2. Choisir sa méthode

| Situation | Méthode | Section |
|---|---|---|
| Serveur avec ou sans Internet, ligne de commande | Paquet hors ligne + `install-airgap.sh` | 3 |
| Hôte géré par Portainer | Paquet hors ligne + stack Portainer | 4 |
| Serveur connecté, construction depuis les sources | `docker compose … up --build` | 5 |

## 3. Paquet hors ligne en ligne de commande (recommandé)

Copier sur le serveur `correcteur-1.0.0.tar` et `correcteur-1.0.0.tar.sha256`, puis :

```bash
sha256sum -c correcteur-1.0.0.tar.sha256
```

```bash
tar -xf correcteur-1.0.0.tar && cd correcteur-1.0.0
```

```bash
scripts/install-airgap.sh
```

Le script vérifie l'intégrité du paquet, charge les images, crée `deploy/.env` et le jeton
d'administration, démarre les services sans rien télécharger, puis lance la vérification
complète (isolement réseau, journaux sans texte, utilisateurs non privilégiés). Il se termine
par « Vérification réussie. ».

Ensuite :
1. Ouvrir `http://127.0.0.1:8080` sur le serveur (ou par un tunnel SSH) : la page « Texte »
   s'affiche. Saisir « Les enfant mange une pommes. » et lancer l'analyse : des accords sont
   signalés.
2. Récupérer le jeton d'administration dans `deploy/secrets/admin_token` (à conserver dans un
   coffre-fort) ; le lien « Administration » de l'en-tête le demande.
3. Rendre le service accessible aux utilisateurs : placer devant le mandataire inverse HTTPS
   de l'organisation, qui pointe vers `127.0.0.1:8080`, et déclarer son adresse dans
   `TRUSTED_PROXIES` de `deploy/.env` (section 6).

## 4. Portainer

1. Sur l'hôte Docker, charger les images du paquet :

   ```bash
   tar -xf correcteur-1.0.0.tar && for f in correcteur-1.0.0/images/*.tar; do docker load -i "$f"; done
   ```

   (ou les pousser dans le registre interne et renseigner `REGISTRY` à l'étape 3).
2. Créer le jeton d'administration dans un fichier lisible par l'utilisateur `10001` :

   ```bash
   sudo install -d -m 0755 /opt/correcteur
   ```

   ```bash
   head -c 32 /dev/urandom | base64 | tr -d '/+=\n' | sudo tee /opt/correcteur/admin_token >/dev/null && sudo chmod 0444 /opt/correcteur/admin_token
   ```

3. Dans Portainer : *Stacks › Add stack › Web editor*, coller
   `correcteur-1.0.0/deploy/portainer/correcteur-stack.yml`, puis, dans *Environment
   variables*, ajouter `ADMIN_TOKEN_PATH=/opt/correcteur/admin_token`. Les autres variables ont
   des valeurs par défaut (celles de `deploy/.env.example`).
4. *Deploy the stack*, attendre que les cinq conteneurs soient *healthy*, puis ouvrir
   `http://127.0.0.1:8080` comme à la section 3.

Mise à jour : charger les images de la nouvelle version, changer `VERSION` dans les variables de
la stack, *Update the stack*. Sauvegarde : volume `donnees` de la stack. Variantes (sans
conversion, avec authentification) : [AIRGAP.md](AIRGAP.md), section Portainer.

## 5. Construction depuis les sources (serveur connecté)

Depuis le dépôt, avec accès à Docker Hub (ou à un miroir : `BASE_IMAGE`, `NODE_IMAGE`) :

```bash
cp deploy/.env.example deploy/.env
```

```bash
scripts/init-secrets.sh
```

```bash
docker compose -f deploy/docker-compose.yml --env-file deploy/.env up -d --build
```

```bash
scripts/verify-airgap.sh
```

Derrière un mandataire TLS d'entreprise, renseigner `BUILD_CA_FILE` dans `deploy/.env` avant
la construction. Puis suivre les étapes 1 à 3 de la section 3.

## 6. Réglages à relire dans `deploy/.env`

| Variable | Rôle | Défaut |
|---|---|---|
| `WEB_BIND`, `WEB_PORT` | Adresse et port publiés par `web` | `127.0.0.1`, `8080` |
| `TRUSTED_PROXIES` | Adresse du mandataire HTTPS (limitation de débit par utilisateur) | vide |
| `UI_THEME` | `dsfr` (services de l'État) ou `neutre` (autres organismes) | `dsfr` |
| `CONVERTER_ENABLED` | Anciens formats Office par LibreOffice | `true` |
| `MAX_UPLOAD_MB`, `JOB_RETENTION_MINUTES` | Taille maximale d'un document, durée de conservation | `50`, `60` |

Après modification : `docker compose -f deploy/docker-compose.yml --env-file deploy/.env up -d`.
Liste complète : [ADMINISTRATION.md](ADMINISTRATION.md).

## 7. Exploitation courante

| Opération | Commande (depuis le répertoire d'installation) |
|---|---|
| Vérifier | `scripts/verify-airgap.sh` |
| Sauvegarder | `scripts/backup.sh /chemin/sauvegardes` |
| Restaurer | `scripts/restore.sh /chemin/sauvegardes/correcteur-AAAAMMJJ-HHMMSS.tar.gz` |
| Mettre à jour | depuis le nouveau paquet décompressé : `scripts/update-airgap.sh /chemin/installation/actuelle` |
| Revenir à la version précédente | `scripts/retour-arriere.sh` |
| Journaux | `docker compose -f deploy/docker-compose.yml --env-file deploy/.env logs -f api` |

La sauvegarde ne contient que les dictionnaires d'instance, les réglages, `deploy/.env` et les
secrets : jamais de texte ni de document d'utilisateur. Elle contient des secrets : la garder
avec des droits restreints.

## 8. En cas de problème

| Symptôme | Piste |
|---|---|
| `install-airgap.sh` : « Paquet altéré ou incomplet » | Retransférer le paquet, revérifier `sha256sum -c` |
| Un conteneur reste *unhealthy* | `docker compose -f deploy/docker-compose.yml --env-file deploy/.env ps` puis `logs <service>` ; LanguageTool est le plus long à démarrer |
| Alerte « Analyse partielle : … n'a pas répondu » | Un moteur ne répond pas : l'analyse continue avec les autres (mode dégradé) ; état des moteurs dans l'administration |
| `verify-airgap.sh` signale un confinement absent | Noyau sans Landlock : les documents sont traités avec les seules limites de ressources ; `SANDBOX_CONFINEMENT=requis` les refuse ([SECURITY.md](SECURITY.md)) |
| Tous les utilisateurs limités ensemble | Renseigner `TRUSTED_PROXIES` |

Limites connues : [LIMITATIONS.md](LIMITATIONS.md).
