#!/usr/bin/env bash
# Essai d'installation vierge à partir d'un paquet hors ligne, sur le poste de construction.
#
#   scripts/test-installation-vierge.sh airgap-bundle/correcteur-X.Y.Z.tar
#
# 1. arrête la pile de développement (volumes conservés) ;
# 2. supprime toutes les images du correcteur présentes localement : elles ne peuvent
#    provenir que du paquet ;
# 3. extrait le paquet dans un répertoire vide et l'installe sous un autre nom de projet
#    (aucun volume existant réutilisé) avec scripts/install-airgap.sh, qui vérifie
#    l'installation (scripts/verify-airgap.sh) ;
# 4. facultatif : E2E=1 lance les tests de bout en bout (Playwright) et FORMATS=1 le parcours
#    de tous les formats (scripts/verifier-formats.py) sur l'installation ;
# 5. désinstalle (volumes compris) et supprime le répertoire, sauf GARDER=1.
#
# Les images restent chargées à la fin : la pile de développement peut être relancée.
source "$(dirname "$0")/lib.sh"
need docker; need tar
BUNDLE="$(cd "$(dirname "${1:?Chemin du paquet .tar attendu}")" && pwd)/$(basename "$1")"
[ -f "$BUNDLE" ] || die "Paquet introuvable : $BUNDLE"
PROJET="${PROJET:-correcteur-vierge}"

info "Vérification de l'empreinte du paquet, comme sur le serveur après transfert"
[ -f "$BUNDLE.sha256" ] || die "Empreinte absente : $BUNDLE.sha256"
T="$(mktemp -d)"; ln -s "$BUNDLE" "$T/$(basename "$BUNDLE")"; cp "$BUNDLE.sha256" "$T/"
(cd "$T" && sha256sum --quiet -c "$(basename "$BUNDLE").sha256") || die "Empreinte du paquet invalide hors du poste de construction."
rm -rf "$T"

info "Arrêt de la pile de développement"
compose down >/dev/null 2>&1 || true

info "Suppression des images locales du correcteur"
mapfile -t IMAGES < <(tar -xOf "$BUNDLE" --wildcards '*/images/liste.txt')
[ "${#IMAGES[@]}" -gt 0 ] || die "Liste des images absente du paquet."
for img in "${IMAGES[@]}"; do docker rmi -f "$img" >/dev/null 2>&1 || true; done
for img in "${IMAGES[@]}"; do
  docker image inspect "$img" >/dev/null 2>&1 && die "Image encore présente : $img"
done
ok "${#IMAGES[@]} images supprimées"

DIR="$(mktemp -d)"
trap '[ "${GARDER:-0}" = 1 ] || { (cd "$DIR"/correcteur-* 2>/dev/null && COMPOSE_PROJECT_NAME="$PROJET" \
  docker compose -f deploy/docker-compose.yml --env-file deploy/.env down -v >/dev/null 2>&1); rm -rf "$DIR"; }' EXIT
info "Extraction dans un répertoire vide : $DIR"
tar -xf "$BUNDLE" -C "$DIR"
cd "$DIR"/correcteur-*
info "Installation (projet Compose « $PROJET »)"
COMPOSE_PROJECT_NAME="$PROJET" scripts/install-airgap.sh

PORT="$(grep -E '^WEB_PORT=' deploy/.env | cut -d= -f2)"; PORT="${PORT:-8080}"
if [ "${E2E:-0}" = 1 ]; then
  info "Tests de bout en bout sur l'installation"
  (cd "$ROOT/frontend" && E2E_BASE_URL="http://127.0.0.1:$PORT" E2E_ADMIN_TOKEN="$(cat "$DIR"/correcteur-*/deploy/secrets/admin_token)" \
    PW_CHROMIUM_PATH="${PW_CHROMIUM_PATH:-/opt/pw-browsers/chromium}" npx playwright test --trace off --reporter=line)
fi
if [ "${FORMATS:-0}" = 1 ]; then
  info "Parcours de tous les formats sur l'installation"
  (cd "$ROOT/backend" && uv run python ../scripts/verifier-formats.py --base "http://127.0.0.1:$PORT")
fi
ok "Installation vierge réussie à partir de $(basename "$BUNDLE")"
