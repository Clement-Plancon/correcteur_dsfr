#!/usr/bin/env bash
# Sauvegarde les données persistantes (dictionnaires et réglages SQLite), deploy/.env et les secrets
# (jeton d'administration, clé de session, secret OIDC ou mot de passe du compte LDAP).
# Aucun texte ni document d'utilisateur n'est sauvegardé (ils ne sont jamais conservés).
#   scripts/backup.sh [répertoire]   (défaut : ./sauvegardes)
source "$(dirname "$0")/lib.sh"
need docker
DEST="${1:-$ROOT/sauvegardes}"; mkdir -p "$DEST"; chmod 0700 "$DEST"
STAMP="$(date +%Y%m%d-%H%M%S)"
ARCH="$DEST/correcteur-$STAMP.tar.gz"
tmp="$(mktemp -d)"; trap 'rm -rf "$tmp"' EXIT
info "Copie cohérente de la base SQLite"
compose exec -T api python3 -c "
import os, sqlite3, sys
p = '/tmp/sauvegarde.sqlite3'
src = sqlite3.connect('/data/correcteur.sqlite3'); dst = sqlite3.connect(p)
src.backup(dst); dst.close(); src.close()
sys.stdout.buffer.write(open(p, 'rb').read()); os.remove(p)" > "$tmp/correcteur.sqlite3"
cp "$ENV_FILE" "$tmp/env" 2>/dev/null || true
for s in admin_token session_secret auth_secret; do
  cp "$ROOT/deploy/secrets/$s" "$tmp/$s" 2>/dev/null || true
done
(umask 077; tar -C "$tmp" -czf "$ARCH" .)
ok "Sauvegarde : $ARCH"
