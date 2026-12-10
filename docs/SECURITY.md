# Sécurité et confidentialité

Ce document décrit les mesures **effectivement implémentées** et la manière de les
vérifier. Pour signaler une vulnérabilité : [SECURITY.md](../SECURITY.md).

## 1. Modèle de menace

| Menace | Mesure |
|---|---|
| Fuite de textes vers l'extérieur | Aucun appel sortant : réseaux Docker `liaison_api`, `moteurs`, `conversion` en `internal: true`, réseau `front` (service web) sans traduction d'adresse sortante ; connexion sortante effectivement tentée depuis chaque conteneur par `verify-airgap.sh`, avec un témoin positif (même tentative depuis un conteneur jetable de l'image de l'API sur le réseau par défaut : s'il joint Internet, les échecs prouvent l'isolement configuré ; sinon le script l'indique, l'hôte n'ayant lui-même aucune route) ; aucune ressource distante dans l'interface (CSP `default-src 'none'`, vérifié par `scripts/verify-airgap.sh`) ; aucune télémétrie |
| Fuite de textes dans les journaux ou la base | Journaux limités à méthode, chemin sans paramètres, statut, durée ; base SQLite réduite aux dictionnaires d'instance et réglages ; messages d'erreur génériques |
| Document piégé (XXE, bombe de décompression, chemins) | Contrôles avant lecture, analyse XML sans DTD ni entités, traitement en sous-processus limité et confiné (Landlock : seul le répertoire de la tâche est accessible, aucune connexion TCP, aucun signal vers l'API) |
| Exécution de code via un document | Macros jamais exécutées ; DOCM/PPTM/XLSM refusés ; LibreOffice confiné dans le conteneur facultatif `convertisseur` ; rendu PDFium des pages numérisées et OCR Tesseract exécutés dans le sous-processus isolé et limité de l'API |
| Accès aux documents d'un autre utilisateur | Identifiant aléatoire (128 bits) et jeton secret par document (192 bits), comparé sous forme d'empreinte ; jeton jamais placé dans une URL |
| Abus de l'administration | Jeton d'administration (secret Docker), comparaison à temps constant ; administration désactivée sans jeton |
| Déni de service | Limitation de débit nginx, tailles maximales (texte, fichier), file de tâches bornée, limites de mémoire, de CPU et de processus par conteneur |
| Compromission d'un conteneur | Utilisateurs non privilégiés (uid 10001), système de fichiers en lecture seule, `cap_drop: ALL`, `no-new-privileges`, aucun port publié hors `web` |

## 2. Confidentialité des textes

- `POST /api/v1/check` : le texte est transmis aux moteurs par le réseau interne,
  analysé en mémoire, puis oublié. Il n'est écrit ni sur disque ni dans un journal.
- Le service Grammalecte ne journalise que méthode, chemin, statut et durée ;
  l'absence du texte dans les journaux de LanguageTool et des autres conteneurs
  est vérifiée par test (voir ci-dessous).
- Documents : le fichier et ses dérivés (extraction, résultats, exports) sont
  stockés dans le volume `travail`, dans un répertoire propre à la tâche, et
  supprimés :
  - à la demande de l'utilisateur (bouton « Supprimer » ou fermeture de la page) ;
  - automatiquement après `JOB_RETENTION_MINUTES` (60 min par défaut) ;
  - au redémarrage de l'API.
- Préférences et dictionnaire personnel : stockage local du navigateur. Avec l'authentification
  activée, l'utilisateur peut choisir de les synchroniser : ils sont alors enregistrés dans la
  base de l'instance (table `preferences`), rattachés à une empreinte HMAC de son compte, et
  supprimés dès qu'il désactive la synchronisation. Les textes et documents analysés n'y sont
  jamais enregistrés.
- Sessions (authentification activée) : la base conserve, pour chaque session, l'empreinte de
  son identifiant aléatoire, l'empreinte HMAC du compte et trois dates (ouverture, dernière
  activité à la minute près, expiration). Ni identifiant de connexion, ni nom, ni adresse IP.
  Une session révoquée (par l'utilisateur, l'administrateur ou la déconnexion) est refusée à la
  requête suivante, même si son cookie est rejoué. Remplacer `session_secret` rend orphelines
  les sessions et les préférences synchronisées (empreintes calculées avec cette clé).
- Le jeton d'un document est transmis dans l'en-tête `X-Document-Token`, jamais
  dans l'adresse (qui pourrait être journalisée par un mandataire).

Vérification : `scripts/verify-airgap.sh` analyse un texte contenant un témoin
unique puis vérifie qu'il n'apparaît dans les journaux d'aucun conteneur.

## 3. Traitement des documents

1. **Identification par le contenu** (signatures binaires, `[Content_Types].xml`,
   `mimetype`), jamais par l'extension ni le type MIME déclaré.
2. **Archives** : nombre d'entrées (≤ 10 000), taille décompressée totale
   (≤ 500 Mo) et par entrée (≤ 200 Mo), taux de compression (≤ 150), chemins
   absolus ou contenant `..`, entrées chiffrées : refus avant toute lecture.
3. **XML** : lxml avec `resolve_entities=False`, `no_network=True`, `load_dtd=False`,
   `huge_tree=False` ; tout document contenant `<!DOCTYPE` ou `<!ENTITY` est refusé.
4. **Isolement** : extraction et réinjection s'exécutent dans un sous-processus
   Python lancé avec `-I`, un environnement réduit (chemins, langue, réglages OCR ;
   aucune variable héritée de l'API), le répertoire de la tâche comme
   répertoire courant, et des limites `RLIMIT_AS` (1,5 Go par défaut,
   `SANDBOX_MEMORY_MB`), `RLIMIT_CPU`, `RLIMIT_FSIZE`, `RLIMIT_NOFILE`, sans
   fichier `core`. Le processus est tué à l'expiration de `JOB_TIMEOUT_S`.
   **Confinement Landlock** (noyau ≥ 5.13 ; réseau dès 6.7 ; signaux dès 6.12),
   appliqué avant toute lecture du document et hérité par Tesseract : lecture seule
   sur le code (`/usr`, `/etc`, environnement Python), lecture et écriture sur le seul
   répertoire de la tâche ; les autres documents en cours, la base SQLite et le
   jeton d'administration sont inaccessibles ; aucune connexion ni écoute TCP ;
   aucun signal ni socket UNIX abstrait vers un processus extérieur. Vérifié par
   `backend/tests/test_confinement.py` (tentatives réelles) et `verify-airgap.sh`.
   Ces vérifications ont été exécutées sur un noyau 6.18 (machine de développement) ;
   le noyau de Debian 13 (6.12) offre le même niveau Landlock (ABI 6), mais
   l'exécution sur un hôte Debian 13 réel reste à faire : lancer `verify-airgap.sh`
   après installation, qui signale un confinement absent ou partiel
   (`SANDBOX_CONFINEMENT=requis` refuse alors de traiter les documents).
   Avec la valeur par défaut `auto`, un noyau sans Landlock laisse les traitements non
   confinés (limites de ressources seules) : l'API l'écrit dans son journal au démarrage
   et `GET /api/v1/admin/status` l'indique. Les limites de ressources sont appliquées au
   début du sous-processus, avant le confinement et toute lecture du document.
5. **Fichiers de travail** : répertoire propre à chaque tâche (droits `0700`, masque
   `077`), supprimé à la demande, à l'annulation, en cas d'échec, après
   `JOB_RETENTION_MINUTES` d'inactivité et au redémarrage ; répertoires orphelins
   supprimés chaque minute (`backend/tests/test_fichiers_temporaires.py`).
6. **Sortie** : le fichier corrigé est relu par l'adaptateur avant d'être proposé.
7. Les noms de fichiers sont normalisés (caractères de contrôle et séparateurs
   retirés, 150 caractères au plus).

## 4. Interface web

- CSP : `default-src 'none'; script-src 'self'; style-src 'self' 'unsafe-inline';
  img-src 'self' data: blob:; font-src 'self'; connect-src 'self';
  manifest-src 'self'; base-uri 'none';
  form-action 'self'; frame-ancestors 'none'; object-src 'none'`.
  `'unsafe-inline'` pour les styles est requis par le DSFR et CodeMirror (styles
  calculés) ; aucun script en ligne n'est autorisé.
- En-têtes : `X-Content-Type-Options`, `X-Frame-Options: DENY`,
  `Referrer-Policy: no-referrer`, `Permissions-Policy` restrictive,
  `Cross-Origin-Opener-Policy` et `Cross-Origin-Resource-Policy` `same-origin`.
- La documentation de l'API (Swagger UI) est servie localement sous `/api-docs/`.
- Le jeton d'administration saisi est conservé dans le stockage de session du
  navigateur (effacé à la fermeture de l'onglet).

## 5. HTTPS et authentification

L'application est prévue derrière le mandataire inverse HTTPS de l'organisation,
qui porte le certificat et, le cas échéant, l'authentification (SSO). Le service
`web` n'écoute par défaut que sur `127.0.0.1`. Une authentification
native facultative (OpenID Connect ou LDAP) peut aussi être activée : cookie de session signé
(HMAC-SHA-256, `HttpOnly`, `Secure`, `SameSite=Lax`), PKCE pour OIDC, LDAPS ou StartTLS
obligatoires, tentatives limitées, aucun mot de passe conservé (voir ADMINISTRATION.md et
l'ADR 0014). Identifiants LDAP comparés sans tenir compte de la casse (comme l'annuaire) :
la désactivation d'un compte vaut pour toutes ses graphies.

Limites connues de l'authentification native :

- la limitation des tentatives par identifiant (20 tentatives en 5 minutes) permet à un tiers
  de bloquer pendant 5 minutes la connexion d'un compte dont il connaît l'identifiant
  (compromis retenu contre la recherche de mots de passe) ;
- le rôle d'administrateur est porté par la session : un compte retiré du groupe
  d'administration le conserve jusqu'à l'expiration de la session (`SESSION_HEURES`,
  10 h par défaut), sauf fermeture de ses sessions (désactivation du compte ou
  « Fermer toutes les sessions » dans l'administration).

## 6. Chaîne d'approvisionnement

- Moteurs (LanguageTool, Grammalecte) téléchargés à la construction, vérifiés par
  empreinte SHA-256, puis intégrés aux images : **aucun téléchargement à
  l'exécution**.
- Dépendances Python figées (`uv.lock`), npm figées (`package-lock.json`).
- Paquet hors ligne accompagné de `SHA256SUMS`, vérifié par `install-airgap.sh`.
- Nomenclatures logicielles CycloneDX 1.5 (`scripts/sbom.sh`, appelé par `build.sh`,
  incluses dans le paquet hors ligne sous `sbom/`) :
  - `api-python.cdx.json` : dépendances Python d'exécution (`uv.lock`) ;
  - `web-npm.cdx.json` : dépendances npm livrées dans l'interface (hors outils de développement) ;
  - `image-*.cdx.json` : pour chaque image, paquets Debian (dpkg), moteurs tiers (version,
    empreinte SHA-256, licence) et, pour LanguageTool, bibliothèques Java (identifiants
    Maven lus dans les archives `.jar`, empreinte des archives sans métadonnées).
  Elles permettent de croiser les composants avec un outil d'analyse de vulnérabilités
  (Dependency-Track, Grype…) sur le réseau de l'organisation. Limite : les bibliothèques
  embarquées par LibreOffice ou Tesseract ne sont connues qu'au niveau du paquet Debian.
- Audit des vulnérabilités (`scripts/audit-vulnerabilites.py`, base OSV, en ligne ; appelé
  par `scripts/validate.sh --full` pour Python et npm, `--release` pour les images) : toute
  vulnérabilité ayant une version corrective publiée bloque la validation, sauf exception
  justifiée et datée dans `scripts/audit-exceptions.json`. Les vulnérabilités sans correctif
  publié sont listées à part ; une base injoignable n'est jamais lue comme une absence de
  vulnérabilité. Mesures appliquées :
  - paquets Debian mis à jour (`apt-get upgrade`) dans l'étage final de chaque image, pour ne
    pas hériter d'une image de base ancienne ;
  - bibliothèques Java de LanguageTool 6.6 (dernière version publiée) remplacées par leur
    version corrective de la même branche (`services/languagetool/bibliotheques.txt`,
    empreintes SHA-256 fixées) : Jackson, Guava, Netty, Logback, commons-lang3, OpenNLP,
    org.json, client MariaDB. Résultats identiques sur les 959 textes du corpus `dev`
    (comparaison des réponses brutes de LanguageTool, 2026-12-07) ;
  - exception : OGNL 3.4.2, relocalisé dans `mybatis.jar`, non remplaçable, appelé seulement
    pour une base de données que la configuration n'active pas (justification dans le fichier
    d'exceptions, à revoir avant le 2027-06-30).
- Un certificat d'autorité de mandataire d'entreprise peut être fourni à la
  construction (secret BuildKit `build_ca`) : il n'est jamais copié dans les images.

## 7. Limites

- Pas d'audit de sécurité externe à ce jour.
- Les dictionnaires d'instance sont visibles de tous les utilisateurs de l'instance.
- Le jeton d'administration est unique et partagé : changer le fichier secret puis
  redémarrer le service `api` pour le renouveler.
