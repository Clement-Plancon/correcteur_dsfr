#!/usr/bin/env bash
# Revient à la version en service avant la dernière mise à jour (scripts/update-airgap.sh) :
# remet sa configuration Compose, ses scripts et sa VERSION, puis redémarre et vérifie.
#   scripts/retour-arriere.sh            (depuis le répertoire de l'installation)
# Les données sont conservées ; si la nouvelle version les a rendues incompatibles, restaurer
# la sauvegarde faite avant la mise à jour (scripts/restore.sh).
principal() {
  source "$(dirname "$0")/lib.sh"
  need docker
  local p="$ROOT/precedent" v
  [ -f "$p/VERSION" ] || die "Aucune version précédente conservée ($p) : retour arrière impossible."
  v="$(cat "$p/VERSION")"
  info "Retour arrière vers $v"
  cp "$p"/deploy/docker-compose*.yml "$ROOT/deploy/"
  sed -i "s/^VERSION=.*/VERSION=$v/" "$ENV_FILE"
  compose up -d --no-build --pull never --remove-orphans
  # Scripts de la version précédente remis en dernier (ce script est déjà entièrement lu).
  rm -rf "$ROOT/scripts"; cp -r "$p/scripts" "$ROOT/scripts"; rm -rf "$p"
  "$ROOT/scripts/verify-airgap.sh"
  ok "Version $v en service."
}
principal "$@"; exit
