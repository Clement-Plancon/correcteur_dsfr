# ADR 0014 — Authentification facultative des utilisateurs (OIDC, LDAP)

- Statut : accepté
- Date : 2026-12-07

## Contexte

Jusqu'ici, l'application s'en remettait au mandataire inverse de l'organisation pour
l'authentification, et l'administration était protégée par un jeton. Le périmètre P2
demande une authentification native facultative, par OpenID Connect ou par annuaire LDAP,
sans dépendre d'un service distant non maîtrisé et sans stocker de données personnelles
supplémentaires.

## Décision

- `AUTH_MODE` vaut `aucune` (défaut, comportement inchangé), `oidc` ou `ldap`.
- **Session sans état** : un cookie `HttpOnly`, `SameSite=Lax`, `Secure` (par défaut) contient
  l'identifiant, le nom affiché, le rôle d'administrateur et l'échéance, signés par HMAC-SHA-256 avec
  `SESSION_SECRET` (48 octets aléatoires créés par `scripts/init-secrets.sh`). Rien n'est
  écrit dans la base SQLite ; la déconnexion efface le cookie. Durée : `SESSION_HEURES` (10 h).
- **OIDC** : flux « authorization code » avec PKCE (S256), `state` et `nonce` dans un cookie
  signé à courte durée. Le jeton d'identité est reçu directement du point de terminaison
  « token » par TLS : sa signature n'a donc pas à être vérifiée (OpenID Connect Core 1.0,
  § 3.1.3.7, point 6), ce qui évite une bibliothèque JOSE ; `iss`, `aud`, `exp` et `nonce`
  sont contrôlés. Les groupes proviennent de la revendication `OIDC_ATTRIBUT_GROUPES`.
- **LDAP** : bibliothèque `ldap3` (LGPL-3.0, pur Python). Liaison directe avec un modèle de DN,
  ou recherche du DN par un compte de service. `ldaps://` ou StartTLS obligatoire ; les
  groupes proviennent de `memberOf`. Les identifiants sont échappés (RFC 4514 et 4515).
- **Autorisations** : `AUTH_GROUPE_AUTORISE` restreint la connexion, et `AUTH_GROUPE_ADMIN`
  donne accès à l'administration sans jeton. Le jeton d'administration reste valable pour
  les scripts.
- Toutes les routes `/api/` exigent une session, sauf `health`, `config` et `auth/*`.
- Configuration incomplète ou dangereuse : l'API refuse de démarrer et nomme le réglage en cause.
- Limitation des tentatives : 10 essais par adresse et par 5 minutes.
- Réseau : le fichier `deploy/docker-compose.auth.yml` ajoute au service `api` un réseau
  sortant, à restreindre au fournisseur d'identité par le pare-feu de l'hôte.

## Conséquences

- Mode `aucune` : aucun changement. Les autres modes ajoutent un seul flux sortant, vers un
  service interne de l'organisation ; le fonctionnement hors ligne est conservé.
- Aucun mot de passe n'est conservé ni journalisé, et aucune donnée d'identité n'est stockée côté serveur.
- Une session reste valable jusqu'à son échéance, même si le compte est désactivé entre-temps,
  car aucune liste de révocation n'est tenue. Pour invalider toutes les sessions, changer
  `SESSION_SECRET`.
- Pas de SAML ni de Kerberos (non demandés) ; pas de déconnexion propagée au fournisseur OIDC.
