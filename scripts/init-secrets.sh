#!/usr/bin/env bash
# Crée le jeton d'administration (deploy/secrets/admin_token) s'il n'existe pas.
source "$(dirname "$0")/lib.sh"
f="$ROOT/deploy/secrets/admin_token"
mkdir -p "$(dirname "$f")"
if [ -s "$f" ]; then ok "Jeton existant conservé : $f"; exit 0; fi
umask 077
head -c 32 /dev/urandom | base64 | tr -d '/+=\n' > "$f"
# Lisible par l'utilisateur du conteneur (uid 10001) : le répertoire parent reste en 0700.
chmod 0444 "$f"; chmod 0700 "$(dirname "$f")"
ok "Jeton d'administration créé : $f (à conserver dans un coffre-fort)"
