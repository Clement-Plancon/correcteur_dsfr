#!/usr/bin/env bash
# Paquet hors ligne de publication, produit dans un démon Docker isolé (mode release).
#
#   scripts/lib-release-paquet.sh RÉPERTOIRE_DE_SORTIE
#
# Les images construites par la validation portent le préfixe validation.local/<arbre>/ : elles
# sont copiées dans un démon privé et vide (scripts/lib-demon-isole.sh), y reçoivent leur nom
# définitif (correcteur/…), puis les nomenclatures (SBOM) et le paquet (scripts/export-airgap.sh)
# sont produits à partir de ce démon. Les images de l'hôte ne sont ni renommées ni écrasées.
source "$(dirname "$0")/lib.sh"
source "$ROOT/scripts/lib-demon-isole.sh"
OUT="${1:?Répertoire de sortie attendu}"
PREFIXE="${VALIDATION_PREFIXE:?VALIDATION_PREFIXE non défini}"
mapfile -t IMGS < <(images; optional_images)
for i in "${IMGS[@]}"; do
  case "$i" in "$PREFIXE"*) ;; *) die "Image hors préfixe de validation : $i" ;; esac
  docker image inspect "$i" >/dev/null 2>&1 || die "Image absente : $i (construction incomplète)"
done
trap demon_isole_arreter EXIT
demon_isole_demarrer || { echo "Démon isolé indisponible : paquet non produit."; exit 77; }
info "Copie de ${#IMGS[@]} images dans le démon isolé"
(unset DOCKER_HOST; docker save "${IMGS[@]}") | docker load -q >/dev/null
for i in "${IMGS[@]}"; do docker tag "$i" "${i#"$PREFIXE"}" && docker rmi "$i" >/dev/null; done
# Configuration de référence : noms d'images sans registre (deploy/.env.example).
export ENV_FILE="$ROOT/deploy/.env.example"
unset REGISTRY
"$ROOT/scripts/sbom.sh" "$ROOT/dist/sbom"
"$ROOT/scripts/export-airgap.sh" "$OUT"
ls "$OUT"/correcteur-*.tar "$OUT"/correcteur-*.tar.sha256
