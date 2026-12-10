#!/usr/bin/env bash
# Met à jour une installation existante depuis un nouveau paquet (décompressé à côté de l'ancien).
#   scripts/update-airgap.sh /chemin/installation/actuelle
# Les données (volume « donnees ») et deploy/.env de l'installation actuelle sont conservés ;
# une sauvegarde est faite avant la mise à jour.
source "$(dirname "$0")/lib.sh"
need docker
CUR="${1:?Indiquez le répertoire de l’installation actuelle}"
[ -f "$CUR/deploy/.env" ] || die "Installation introuvable : $CUR/deploy/.env"
cd "$ROOT" || exit 1
sha256sum --quiet -c SHA256SUMS || die "Paquet altéré ou incomplet."
info "Sauvegarde préalable"
ENV_FILE="$CUR/deploy/.env" COMPOSE_FILE="$CUR/deploy/docker-compose.yml" "$CUR/scripts/backup.sh"
for f in images/*.tar; do docker load -i "$f" >/dev/null; done
# Installation sur registre interne : les nouvelles images y sont poussées, comme à l'installation.
ENV_FILE="$CUR/deploy/.env" push_registry images/liste.txt
NEWVER="$(sed -n 's/.*correcteur\/api:\(.*\)/\1/p' images/liste.txt)"
# Configuration et scripts de la version en service, conservés pour scripts/retour-arriere.sh
# (les images de cette version restent chargées : leurs étiquettes portent sa version).
OLDVER="$(sed -n 's/^VERSION=//p' "$CUR/deploy/.env" | tail -n 1)"
rm -rf "$CUR/precedent"; mkdir -p "$CUR/precedent/deploy"
cp "$CUR"/deploy/docker-compose*.yml "$CUR/precedent/deploy/"; cp -r "$CUR/scripts" "$CUR/precedent/"
echo "$OLDVER" > "$CUR/precedent/VERSION"
cp deploy/docker-compose*.yml "$CUR/deploy/"
sed -i "s/^VERSION=.*/VERSION=$NEWVER/" "$CUR/deploy/.env"
cp -r scripts docs "$CUR/"
ENV_FILE="$CUR/deploy/.env" COMPOSE_FILE="$CUR/deploy/docker-compose.yml" compose up -d --no-build --pull never --remove-orphans
ENV_FILE="$CUR/deploy/.env" COMPOSE_FILE="$CUR/deploy/docker-compose.yml" "$CUR/scripts/verify-airgap.sh"
ok "Mise à jour $OLDVER → $NEWVER terminée. Retour arrière : scripts/retour-arriere.sh (depuis $CUR)."
