#!/usr/bin/env bash
# Crée le jeton d'administration (deploy/secrets/admin_token) s'il n'existe pas.
source "$(dirname "$0")/lib.sh"
f="$ROOT/deploy/secrets/admin_token"
umask 077
mkdir -p "$(dirname "$f")"
chmod 0700 "$(dirname "$f")"
if [ -s "$f" ]; then ok "Jeton existant conservé : $f"
else
  head -c 32 /dev/urandom | base64 | tr -d '/+=\n' > "$f"
  # Lisible par l'utilisateur du conteneur (uid 10001) : le répertoire parent reste en 0700.
  chmod 0444 "$f"
  ok "Jeton d'administration créé : $f (à conserver dans un coffre-fort)"
fi
# Clé de signature des sessions (authentification facultative, deploy/docker-compose.auth.yml).
s="$ROOT/deploy/secrets/session_secret"
if [ ! -s "$s" ]; then
  head -c 48 /dev/urandom | base64 | tr -d '/+=\n' > "$s"; chmod 0444 "$s"
  ok "Clé de session créée : $s"
fi
# Secret du client OIDC ou mot de passe du compte de service LDAP : à renseigner si besoin.
a="$ROOT/deploy/secrets/auth_secret"
[ -e "$a" ] || { : > "$a"; chmod 0644 "$a"; }
chmod 0700 "$(dirname "$f")"
