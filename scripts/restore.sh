#!/usr/bin/env bash
# Restaure une sauvegarde produite par backup.sh.
#   scripts/restore.sh sauvegardes/correcteur-AAAAMMJJ-HHMMSS.tar.gz
source "$(dirname "$0")/lib.sh"
need docker
ARCH="${1:?Indiquez l’archive à restaurer}"
[ -f "$ARCH" ] || die "Archive introuvable : $ARCH"
tmp="$(mktemp -d)"; trap 'rm -rf "$tmp"' EXIT
tar -C "$tmp" -xzf "$ARCH"
[ -f "$tmp/correcteur.sqlite3" ] || die "Archive invalide (base absente)."
python3 - "$tmp/correcteur.sqlite3" <<'PY' || die "Base SQLite corrompue."
import sqlite3, sys
assert sqlite3.connect(sys.argv[1]).execute("PRAGMA integrity_check").fetchone()[0] == "ok"
PY
read -r -p "Remplacer les dictionnaires et réglages actuels ? [o/N] " r; [ "$r" = o ] || die "Abandon."
compose stop api
# Écriture par l'utilisateur du conteneur (uid 10001), à travers l'entrée standard.
compose run --rm --no-deps -T --entrypoint sh api -c \
  'cat > /data/restauration.tmp && rm -f /data/correcteur.sqlite3-wal /data/correcteur.sqlite3-shm \
   && mv /data/restauration.tmp /data/correcteur.sqlite3 && chmod 0600 /data/correcteur.sqlite3' < "$tmp/correcteur.sqlite3"
[ -f "$tmp/env" ] && [ ! -f "$ENV_FILE" ] && cp "$tmp/env" "$ENV_FILE"
# Secrets restaurés s'ils manquent ou sont vides (jamais écrasés s'ils existent déjà), sauf la clé
# de session : les comptes de la base (désactivations, sessions, préférences) sont désignés par une
# empreinte calculée avec elle. Une clé différente (installation refaite) rendrait ces empreintes
# inopérantes : des comptes désactivés seraient réactivés sans avertissement.
(umask 077; mkdir -p "$ROOT/deploy/secrets")
for s in admin_token session_secret auth_secret; do
  if [ -s "$tmp/$s" ] && [ ! -s "$ROOT/deploy/secrets/$s" ]; then
    rm -f "$ROOT/deploy/secrets/$s"; install -m 0444 "$tmp/$s" "$ROOT/deploy/secrets/$s"
  elif [ "$s" = session_secret ] && [ -s "$tmp/$s" ] && ! cmp -s "$tmp/$s" "$ROOT/deploy/secrets/$s"; then
    rm -f "$ROOT/deploy/secrets/$s"; install -m 0444 "$tmp/$s" "$ROOT/deploy/secrets/$s"
    warn "Clé de session de la sauvegarde restaurée (comptes de la base) : les sessions ouvertes sont fermées."
  fi
done
# Conteneur recréé : un secret remplacé est un nouveau fichier, qu'un conteneur existant ne voit pas.
compose up -d --no-deps --force-recreate --no-build --pull never api
ok "Restauration terminée."
