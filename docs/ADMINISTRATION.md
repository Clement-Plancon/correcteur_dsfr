# Administration et exploitation

## Page d'administration

Accessible depuis le lien « Administration » de l'en-tête. Elle demande le jeton
d'administration (fichier `deploy/secrets/admin_token`, créé par
`scripts/init-secrets.sh`). Le jeton est gardé dans l'onglet du navigateur
jusqu'à sa fermeture. Sans jeton configuré, l'administration est désactivée.

Elle permet :
- de consulter l'état des moteurs (disponibilité, version) et de les **activer ou
  désactiver** (au moins un moteur reste actif ; le choix est conservé en base) ;
- de suivre le nombre de documents en cours (aucun contenu n'est affiché) ;
- de consulter les limites en vigueur ;
- de gérer les **dictionnaires d'instance** : création, rattachement à des profils,
  ajout et suppression de termes, import et export.

Renouveler le jeton : remplacer le contenu du fichier secret, puis

```bash
docker compose -f deploy/docker-compose.yml --env-file deploy/.env up -d --force-recreate api
```

## Dictionnaires d'instance

Chaque entrée a un **terme**, un **statut** et, facultativement, un remplacement et
une note :
- `autorise` : le terme n'est plus signalé (noms propres, sigles, vocabulaire
  métier) ;
- `deconseille` : le terme est signalé, avec le remplacement proposé (terminologie
  de l'organisation).

Formats d'import (UTF-8) :
- **TXT** : un terme autorisé par ligne ; les lignes commençant par `#` sont ignorées ;
- **CSV** : `terme,statut,remplacement,note` (ligne d'en-tête facultative) ;
- **JSON** : liste de termes, ou objet `{"entries": [{"term": …, "status": …,
  "replacement": …, "note": …}]}`.

100 000 entrées au plus par import. L'export produit les mêmes formats.

## Variables de configuration (`deploy/.env`)

| Variable | Défaut | Rôle |
|---|---|---|
| `VERSION` | `0.1.0` | Version des images |
| `REGISTRY` | (vide) | Préfixe d'un registre interne, avec barre oblique finale |
| `BASE_IMAGE`, `NODE_IMAGE` | images Debian/Node officielles | Images de base pour la construction (miroir interne possible) |
| `WEB_BIND`, `WEB_PORT` | `127.0.0.1`, `8080` | Adresse et port publiés par `web` |
| `INSTANCE_NAME` | `Correcteur` | Nom affiché |
| `UI_THEME` | `dsfr` | `dsfr` (services de l'État) ou `neutre` (sans bloc-marque ni Marianne) |
| `MAX_TEXT_CHARS` | `500000` | Taille maximale d'un texte analysé |
| `MAX_UPLOAD_MB` | `50` | Taille maximale d'un document |
| `MAX_CONCURRENT_JOBS` | `2` | Documents traités simultanément |
| `JOB_RETENTION_MINUTES` | `60` | Suppression automatique des documents |
| `JOB_TIMEOUT_S` | `900` | Durée maximale de traitement d'un document |
| `ENGINE_TIMEOUT_S` | `60` | Délai maximal de réponse d'un moteur |
| `RATE_LIMIT_CHECK`, `RATE_LIMIT_UPLOAD` | `10r/s`, `2r/s` | Limitation de débit par adresse IP (nginx) |
| `COMPOSE_PROFILES` | `conversion` | Active le service facultatif de conversion des anciens formats (vide pour le désactiver) |
| `CONVERTER_ENABLED` | `true` (exemple) / `false` (sans variable) | Autorise l'API à accepter DOC, XLS, PPT et RTF ; à garder cohérent avec `COMPOSE_PROFILES` |
| `CONV_WORKERS` | `1` | Conversions simultanées (chacune peut utiliser plusieurs centaines de Mo) |
| `OCR_ENABLED` | `true` | Reconnaissance de caractères locale (images, PDF numérisés) |
| `OCR_MAX_PAGES` | `50` | Pages lues par OCR au plus par document (2 à 5 s par page) |
| `LT_HEAP` | `1g` | Mémoire Java de LanguageTool |
| `GL_WORKERS` | `2` | Processus Grammalecte |
| `ADMIN_TOKEN_PATH` | `./secrets/admin_token` | Fichier du jeton d'administration |
| `BUILD_CA_FILE` | (vide) | Certificat d'un mandataire TLS, construction uniquement |

Variables avancées du service `api` (à ajouter dans le fichier Compose) :
`OCR_LANG` (`fra` ; plusieurs langues : `fra+eng`, données Tesseract à installer),
`OCR_DPI` (300) ;
`SANDBOX_MEMORY_MB` (1536) et `SANDBOX_CPU_S` (= `JOB_TIMEOUT_S`) pour le
sous-processus de traitement des documents.

Après modification : `docker compose -f deploy/docker-compose.yml --env-file deploy/.env up -d`.

## Dimensionnement

Limites par défaut des conteneurs : `web` 256 Mo, `api` 2 Go, `languagetool` 2 Go,
`grammalecte` 1 Go, `convertisseur` 1,5 Go (facultatif). Prévoir 6 Go (8 Go avec la
conversion) de mémoire et 2 cœurs pour un service de
quelques dizaines d'utilisateurs simultanés. Les mesures de latence figurent dans
[BENCHMARKS.md](BENCHMARKS.md) ; aucun test de charge multi-utilisateurs n'a encore
été réalisé.

## Journaux et supervision

```bash
docker compose -f deploy/docker-compose.yml --env-file deploy/.env logs -f api
```

Les journaux contiennent méthode, chemin (sans paramètres), statut et durée, jamais
de texte ni de nom de document. Sonde de vivacité : `GET /api/v1/health`. Rotation :
3 fichiers de 10 Mo par conteneur.

## Opérations courantes

| Opération | Commande |
|---|---|
| Vérifier l'installation | `scripts/verify-airgap.sh` |
| Sauvegarder | `scripts/backup.sh [répertoire]` |
| Restaurer | `scripts/restore.sh archive.tar.gz` |
| Mettre à jour (hors ligne) | `scripts/update-airgap.sh /installation/actuelle` |
| Redémarrer | `docker compose -f deploy/docker-compose.yml --env-file deploy/.env restart` |

Voir aussi [AIRGAP.md](AIRGAP.md) et [SECURITY.md](SECURITY.md).
