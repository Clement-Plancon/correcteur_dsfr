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
| `VERSION` | `1.0.0` | Version des images de l'application (web, api, convertisseur) |
| `LT_VERSION`, `GRAMMALECTE_VERSION` | `6.6`, `2.3.0` | Étiquettes des images des moteurs (ne pas modifier sans reconstruire les images) |
| `REGISTRY` | (vide) | Préfixe d'un registre interne, avec barre oblique finale |
| `BASE_IMAGE`, `NODE_IMAGE` | images Debian/Node officielles | Images de base pour la construction (miroir interne possible) |
| `WEB_BIND`, `WEB_PORT` | `127.0.0.1`, `8080` | Adresse et port publiés par `web` |
| `INSTANCE_NAME` | `Correcteur` | Nom affiché |
| `UI_THEME` | `dsfr` | `dsfr` (services de l'État) ou `neutre` (sans bloc-marque ni Marianne) |
| `MAX_TEXT_CHARS` | `500000` | Taille maximale d'un texte analysé |
| `MAX_UPLOAD_MB` | `50` | Taille maximale de chaque document (20 documents au plus par envoi) |
| `MAX_CONCURRENT_JOBS` | `2` | Documents traités simultanément |
| `JOB_RETENTION_MINUTES` | `60` | Suppression automatique des documents |
| `JOB_TIMEOUT_S` | `900` | Durée maximale de traitement d'un document |
| `ENGINE_TIMEOUT_S` | `60` | Délai maximal de réponse d'un moteur |
| `RATE_LIMIT_CHECK`, `RATE_LIMIT_UPLOAD` | `10r/s`, `2r/s` | Limitation de débit par adresse IP (nginx) |
| `TRUSTED_PROXIES` | (vide) | Mandataires inverses de confiance (adresses ou CIDR) : l'adresse du client est lue dans `X-Forwarded-For`. **À renseigner derrière un mandataire**, sinon tous les utilisateurs partagent une seule limite de débit |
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
`OCR_LANG` (`fra` ; une autre langue, par exemple `fra+eng`, exige de reconstruire
l'image `api` avec le paquet `tesseract-ocr-eng`, sinon l'OCR est désactivé),
`OCR_DPI` (300), `OCR_PAGE_TIMEOUT_S` (180, délai par page), `OCR_PRETRAITEMENT`
(`true` : orientation, redressement et contraste corrigés avant la lecture, environ une
seconde de plus par page), `OCR_IMAGES` (`true` : images des PDF à texte natif et images
des documents bureautiques lues aussi ; chaque image compte dans `OCR_MAX_PAGES`) ;
`CONVERTER_TIMEOUT_S` (240), `CHUNK_CHARS` (20000, découpage des longs textes),
`LANGUAGETOOL_ENABLED` / `GRAMMALECTE_ENABLED` (`true` ; `false` retire le moteur de l'instance) ;
`SANDBOX_MEMORY_MB` (1536) et `SANDBOX_CPU_S` (= `JOB_TIMEOUT_S`) pour le
sous-processus de traitement des documents ; `SANDBOX_CONFINEMENT` (`auto` : confinement
Landlock appliqué si le noyau le permet ; `requis` : refuser de traiter un document sans
confinement, recommandé sur un noyau ≥ 6.7 ; `desactive`). L'état effectif du
confinement est affiché dans la page d'administration.

Après modification : `docker compose -f deploy/docker-compose.yml --env-file deploy/.env up -d`.

## Dimensionnement

Limites par défaut des conteneurs : `web` 256 Mo, `api` 2 Go, `languagetool` 2 Go,
`grammalecte` 1 Go, `convertisseur` 1,5 Go (facultatif). Prévoir 6 Go (8 Go avec la
conversion) de mémoire.

### Mesure de charge

Script reproductible : `scripts/charge.py` (voir son en-tête) ; résultats bruts :
`evaluation/results/charge.json`. Mesure du 2026-12-05 sur une machine de 4 cœurs
(Xeon 2,3 GHz) et 16 Go, limites de conteneurs par défaut, les deux moteurs actifs.
Chaque utilisateur virtuel envoie un paragraphe de ~600 caractères puis réfléchit 2 à
6 s (l'interface n'analyse qu'après une pause de saisie, et seulement les paragraphes
modifiés) ; 60 s par palier, chaque utilisateur avec sa propre adresse.

| Utilisateurs actifs | Requêtes/s | Latence p50 | p95 | p99 | Erreurs | CPU LanguageTool | CPU Grammalecte |
|---|---|---|---|---|---|---|---|
| 5 | 1,1 | 0,12 s | 0,21 s | 0,24 s | 0 | 18 % | 10 % |
| 10 | 2,3 | 0,12 s | 0,20 s | 0,23 s | 0 | 29 % | 19 % |
| 20 | 4,6 | 0,12 s | 0,24 s | 0,27 s | 0 | 54 % | 36 % |
| 40 | 8,9 | 0,16 s | 0,34 s | 0,47 s | 0 | 106 % | 75 % |
| 80 | 16,3 | 0,44 s | 1,23 s | 2,03 s | 0 | 180 % | 120 % |

(CPU moyen sur le palier, 100 % = un cœur.) Mémoire maximale observée : LanguageTool
549 Mio, Grammalecte 324 Mio, API 59 Mio, web 7 Mio.

Documents : 10 DOCX d'environ 19 000 caractères (≈ 6 pages) déposés en même temps,
`MAX_CONCURRENT_JOBS=2` : premier prêt en 4,2 s, dernier en 18,6 s, aucun échec.

Lecture :
- LanguageTool est le facteur limitant : à 80 utilisateurs actifs, il approche sa
  limite de 2 cœurs et la latence p95 dépasse la seconde.
- **Jusqu'à 40 utilisateurs en train de rédiger en même temps** (soit, en pratique,
  plusieurs centaines de comptes, tous n'écrivant pas au même instant), 4 cœurs
  suffisent avec une latence p95 inférieure à 0,5 s.
- Au-delà : relever la limite de cœurs de `languagetool` et `grammalecte`
  (`deploy.resources.limits.cpus`) et `GL_WORKERS`, puis refaire la mesure ;
  ou déployer une seconde instance.
- Ces chiffres valent pour cette machine ; refaire la mesure sur le serveur cible
  (`TRUSTED_PROXIES` doit couvrir le réseau Docker pendant le test, voir le script).

### Données n-grammes de LanguageTool (facultatives)

Les données n-grammes françaises de LanguageTool permettent de détecter quelques confusions
entre mots existants (« un vers d'eau » → « verre »). Leur apport mesuré sur le corpus de
développement est faible : une erreur de plus sur 959 éléments (voir
`docs/adr/0006-donnees-ngrammes.md`). Elles sont donc désactivées par défaut. Pour les
activer :

1. récupérer `ngrams-fr-20150913.zip` (1,8 Go, sur languagetool.org) sur un poste connecté,
   puis le transférer et le décompresser sur le serveur (4,9 Go) : le répertoire obtenu
   contient `fr/1grams`, `fr/2grams` et `fr/3grams` ;
2. démarrer la pile avec le fichier complémentaire :

       NGRAMS_DIR=/chemin/vers/ngrams docker compose -f deploy/docker-compose.yml \
         -f deploy/docker-compose.ngrams.yml --env-file deploy/.env up -d

Le journal du service `languagetool` indique « données n-grammes activées ».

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
