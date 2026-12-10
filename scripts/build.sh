#!/usr/bin/env bash
# Construit les images de la version courante.
#   scripts/build.sh                     construction locale
#   PLATFORMS=linux/amd64,linux/arm64 PUSH=1 scripts/build.sh   multi-architecture vers un registre
#   IA=0 scripts/build.sh                sans l'image facultative de relecture (service ia)
source "$(dirname "$0")/lib.sh"
need docker
[ -f "$ENV_FILE" ] || warn "Pas de $ENV_FILE : valeurs par défaut (copier deploy/.env.example)."
for z in "$ROOT/services/languagetool/vendor/LanguageTool-"*.zip "$ROOT/services/grammalecte/vendor/Grammalecte-fr-"*.zip; do
  [ -e "$z" ] || warn "Archive absente de vendor/ : elle sera téléchargée puis vérifiée (SHA-256) pendant la construction."
done
if [ -n "${PLATFORMS:-}" ]; then
  info "Construction multi-architecture ($PLATFORMS) avec docker buildx bake"
  compose config > /tmp/correcteur-compose.json
  docker buildx bake -f /tmp/correcteur-compose.json --set "*.platform=$PLATFORMS" ${PUSH:+--push}
else
  compose build "$@"
fi
# Service facultatif de relecture par modèle de langue (image sans modèle) ; IA=0 pour s'en passer.
if [ "${IA:-1}" = 1 ] && [ -z "${PLATFORMS:-}" ]; then
  info "Construction de l'image facultative $(optional_images)"
  # Même image de base que les autres services (deploy/.env : miroir interne éventuel).
  base="${BASE_IMAGE:-$( [ -f "$ENV_FILE" ] && sed -n 's/^BASE_IMAGE=//p' "$ENV_FILE" | tail -n 1 | tr -d "\"'" || true )}"
  # --no-cache s'applique aussi à cette image : sans lui, la couche de mises à jour Debian
  # (apt-get upgrade) resterait celle du cache et livrerait des correctifs de sécurité en retard.
  sans_cache=""; for a in "$@"; do [ "$a" = --no-cache ] && sans_cache=--no-cache; done
  docker build ${sans_cache:+"$sans_cache"} --build-arg BASE_IMAGE="${base:-debian:trixie-slim}" \
    -t "$(optional_images)" "$ROOT/services/ia"
fi
ok "Images construites :"; images
# Nomenclatures logicielles (CycloneDX) des dépendances et des images ; SBOM=0 pour s'en passer.
if [ "${SBOM:-1}" = 1 ] && [ -z "${PUSH:-}" ]; then "$ROOT/scripts/sbom.sh"; fi
